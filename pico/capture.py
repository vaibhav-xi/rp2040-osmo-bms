import time

import rp2
from machine import Pin, freq


@rp2.asm_pio(in_shiftdir=rp2.PIO.SHIFT_LEFT, fifo_join=rp2.PIO.JOIN_RX)
def sample_bus():
    mov(x, invert(null))  # Elapsed sample intervals count down from all ones.
    set(y, 4)  # Sentinel outside the range of GPIO samples.
    wrap_target()
    label("sample")
    mov(osr, x)
    mov(isr, null)
    in_(pins, 2)  # GP0 is bit 0 (SDA); GP1 is bit 1 (SCL).
    mov(x, isr)
    jmp(x_not_y, "changed")
    mov(x, osr)
    jmp(x_dec, "sample")[4]  # Both paths use 11 PIO cycles per sample.
    label("changed")
    mov(y, x)
    mov(x, osr)
    mov(isr, x)
    in_(y, 2)  # The low two bits hold the bus state. The upper bits hold time.
    push(block)
    jmp(x_dec, "sample")
    wrap()


def prepare_bus_capture(samples):
    sda = Pin(0, Pin.IN, pull=None)
    Pin(1, Pin.IN, pull=None)
    clock_hz = freq()
    sm = rp2.StateMachine(0, sample_bus, freq=clock_hz, in_base=sda)
    dma = None
    try:
        dma = rp2.DMA()
        # DREQ 4 is PIO0 RX FIFO 0 on RP2040. StateMachine exports its RX address.
        ctrl = dma.pack_ctrl(size=2, inc_read=False, inc_write=True, treq_sel=4)
        dma.config(read=sm, write=samples, count=len(samples) // 4, ctrl=ctrl, trigger=True)
    except BaseException:
        if dma is not None:
            dma.close()
        rp2.PIO(0).remove_program(sample_bus)
        raise
    return sm, dma, clock_hz


def finish_bus_capture(sm, dma, capacity):
    sm.active(0)
    # Let DMA empty the final FIFO words. Aborting the channel clears count.
    time.sleep_us(10)
    count = capacity - dma.count
    dma.close()
    rp2.PIO(0).remove_program(sample_bus)
    return count


def print_bus_trace(samples, count, clock_hz, relay_events):
    for level, elapsed_us in relay_events:
        print("OSMO_RELAY_V1", level, elapsed_us)
    print("OSMO_TRACE_V2", count, "LIMIT" if count == len(samples) // 4 else "WINDOW", clock_hz)
    for start in range(0, count, 32):
        end = min(start + 32, count)
        row = (int.from_bytes(samples[4 * index : 4 * index + 4], "little") for index in range(start, end))
        print(" ".join("%08x" % word for word in row))


def capture(seconds, switch_relay, cycles=1, off_ms=1000, on_power=None):
    if not 1 <= seconds <= 30:
        raise ValueError("Capture duration must be 1–30 seconds")

    capacity = 32768
    samples = bytearray(capacity * 4)
    sm, dma, clock_hz = prepare_bus_capture(samples)
    relay = None
    relay_events = []
    try:
        if switch_relay:
            relay = Pin(2, Pin.OUT, value=0)
        sm.active(1)
        armed_at = time.ticks_us()
        print("OSMO_CAPTURE_READY")
        if relay is None:
            time.sleep_ms(seconds * 1000)
        else:
            time.sleep_ms(250)
            for cycle in range(cycles):
                relay.on()
                relay_events.append((1, time.ticks_diff(time.ticks_us(), armed_at)))
                deadline = time.ticks_add(time.ticks_ms(), seconds * 1000)
                if on_power is not None:
                    on_power(cycle + 1)
                time.sleep_ms(max(0, time.ticks_diff(deadline, time.ticks_ms())))
                relay.off()
                relay_events.append((0, time.ticks_diff(time.ticks_us(), armed_at)))
                if cycle + 1 < cycles:
                    time.sleep_ms(off_ms)
    finally:
        if relay is not None:
            relay.off()
        count = finish_bus_capture(sm, dma, capacity)

    print_bus_trace(samples, count, clock_hz, relay_events)
