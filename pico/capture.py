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


def capture(seconds, switch_relay):
    if not 1 <= seconds <= 30:
        raise ValueError("Capture duration must be 1–30 seconds")

    capacity = 32768
    samples = bytearray(capacity * 4)
    sda = Pin(0, Pin.IN, pull=None)
    Pin(1, Pin.IN, pull=None)
    clock_hz = freq()
    sm = rp2.StateMachine(0, sample_bus, freq=clock_hz, in_base=sda)
    dma = rp2.DMA()
    relay = None
    try:
        if switch_relay:
            relay = Pin(2, Pin.OUT, value=0)
        # DREQ 4 is PIO0 RX FIFO 0 on RP2040. StateMachine exports its RX address.
        ctrl = dma.pack_ctrl(size=2, inc_read=False, inc_write=True, treq_sel=4)
        dma.config(read=sm, write=samples, count=capacity, ctrl=ctrl, trigger=True)
        sm.active(1)
        print("OSMO_CAPTURE_READY")
        if relay is not None:
            time.sleep_ms(250)
            relay.on()
        time.sleep_ms(seconds * 1000)
    finally:
        if relay is not None:
            relay.off()
        sm.active(0)
        # Let DMA empty the final FIFO words. Aborting the channel clears count.
        time.sleep_us(10)
        count = capacity - dma.count
        dma.close()
        rp2.PIO(0).remove_program(sample_bus)

    print("OSMO_TRACE_V2", count, "LIMIT" if count == capacity else "WINDOW", clock_hz)
    for start in range(0, count, 32):
        end = min(start + 32, count)
        row = (int.from_bytes(samples[4 * index : 4 * index + 4], "little") for index in range(start, end))
        print(" ".join("%08x" % word for word in row))
