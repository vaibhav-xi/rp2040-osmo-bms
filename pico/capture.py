import time

import rp2
from machine import Pin


@rp2.asm_pio(in_shiftdir=rp2.PIO.SHIFT_LEFT, fifo_join=rp2.PIO.JOIN_RX)
def sample_bus():
    set(x, 4)  # Sentinel outside the range of GPIO samples.
    wrap_target()
    label("sample")
    mov(isr, null)
    in_(pins, 2)  # GP0 is bit 0 (SDA); GP1 is bit 1 (SCL).
    mov(y, isr)
    jmp(x_not_y, "changed")
    jmp("sample")
    label("changed")
    push(block)
    mov(x, y)
    wrap()


def capture(seconds, switch_relay):
    if not 1 <= seconds <= 30:
        raise ValueError("Capture duration must be 1–30 seconds")

    capacity = 32768
    samples = bytearray(capacity * 4)
    sda = Pin(0, Pin.IN, pull=None)
    Pin(1, Pin.IN, pull=None)
    sm = rp2.StateMachine(0, sample_bus, in_base=sda)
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

    print("OSMO_TRACE_V1", count, "LIMIT" if count == capacity else "WINDOW")
    for start in range(0, count, 128):
        end = min(start + 128, count)
        print("".join("0123"[samples[4 * index]] for index in range(start, end)))
