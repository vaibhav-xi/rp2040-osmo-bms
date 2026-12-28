import time
from binascii import b2a_base64

import rp2
from machine import ADC, Pin, mem32


# RP2040 datasheet sections 2.5 and 4.9. GP26 is ADC input 0.
ADC_CS = 0x4004C000
ADC_FCS = 0x4004C008
ADC_FIFO = 0x4004C00C
ADC_DIV = 0x4004C010
ADC_ENABLE = 1
ADC_RUN = 1 << 3
ADC_READY = 1 << 8
FIFO_EMPTY = 1 << 8
FIFO_CONFIG = (1 << 24) | (1 << 3) | (1 << 2) | 1  # Threshold 1, DREQ, errors, enable.
ADC_DREQ = 36
ADC_CLOCK = 48_000_000


def prepare_adc_capture(samples, rate, dual=False):
    ADC(Pin(26))  # Put the pad into analog input mode before touching the ADC registers.
    if dual:
        ADC(Pin(27))
    previous_div = mem32[ADC_DIV]
    previous_fifo = mem32[ADC_FCS] & 0x0F00000F
    previous_cs = mem32[ADC_CS] & 0x001F7003
    previous = (previous_div, previous_fifo, previous_cs)
    dma = rp2.DMA()
    try:
        mem32[ADC_CS] = ADC_ENABLE
        while not mem32[ADC_FCS] & FIFO_EMPTY:
            _ = mem32[ADC_FIFO]
        mem32[ADC_DIV] = (ADC_CLOCK // rate - 1) << 8
        mem32[ADC_FCS] = FIFO_CONFIG
        ctrl = dma.pack_ctrl(size=1, inc_read=False, inc_write=True, treq_sel=ADC_DREQ)
        dma.config(read=ADC_FIFO, write=samples, count=len(samples) // 2, ctrl=ctrl, trigger=True)
    except BaseException:
        finish_adc_capture(dma, previous)
        raise
    return dma, previous


def finish_adc_capture(dma, previous):
    mem32[ADC_CS] = ADC_ENABLE
    dma.close()
    while not mem32[ADC_CS] & ADC_READY:
        time.sleep_us(1)
    while not mem32[ADC_FCS] & FIFO_EMPTY:
        _ = mem32[ADC_FIFO]
    mem32[ADC_DIV], mem32[ADC_FCS], mem32[ADC_CS] = previous


def print_adc_samples(samples):
    for start in range(0, len(samples), 768):
        print(b2a_base64(samples[start : start + 768]).decode().rstrip())


def capture_id(seconds, rate, switch_relay, first_on_ms=0, off_ms=0):
    count = seconds * rate
    if not 1 <= count <= 60000 or not 1000 <= rate <= 500_000 or ADC_CLOCK % rate:
        raise ValueError("Invalid rate or sample count")

    samples = bytearray(count * 2)
    dma, previous = prepare_adc_capture(samples, rate)
    relay = None
    relay_sample = -1
    relay_events = []
    try:
        if switch_relay:
            relay = Pin(2, Pin.OUT, value=0)
        mem32[ADC_CS] = ADC_ENABLE | ADC_RUN

        if relay is not None:
            time.sleep_ms(100)
            relay_sample = count - dma.count
            relay.on()
            relay_events.append((relay_sample, 1))
            if first_on_ms:
                time.sleep_ms(first_on_ms)
                relay.off()
                relay_events.append((count - dma.count, 0))
                time.sleep_ms(off_ms)
                relay.on()
                relay_events.append((count - dma.count, 1))

        deadline = time.ticks_add(time.ticks_ms(), seconds * 1000 + 500)
        while dma.active():
            if time.ticks_diff(deadline, time.ticks_ms()) <= 0:
                raise RuntimeError("ADC capture timed out")
            time.sleep_ms(1)
    finally:
        if relay is not None:
            relay.off()
        finish_adc_capture(dma, previous)

    for index, level in relay_events:
        print("OSMO_ADC_RELAY_V1", index, level)
    print("OSMO_ID_V1", rate, relay_sample, count)
    print_adc_samples(samples)
