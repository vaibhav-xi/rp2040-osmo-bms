import gc


def capture_logic(seconds, rate, switch_relay, first_on_ms=0, off_ms=0):
    pairs = seconds * rate
    if not 1 <= pairs <= 24000 or not 1000 <= rate <= 48_000 or ADC_CLOCK % (2 * rate):
        raise ValueError("Invalid rate or sample count")

    gc.collect()
    adc_samples = bytearray(pairs * 4)
    edge_capacity = 4096
    edge_samples = bytearray(edge_capacity * 4)
    sm, edge_dma, clock_hz = prepare_bus_capture(edge_samples)
    adc_dma = None
    relay = None
    relay_events = []
    try:
        adc_dma, previous = prepare_adc_capture(adc_samples, 2 * rate, dual=True)
        if switch_relay:
            relay = Pin(2, Pin.OUT, value=0)
        sm.active(1)
        armed_at = time.ticks_us()
        # AINSEL is zero, so the round-robin FIFO starts with GP26 (TH).
        mem32[ADC_CS] = ADC_ENABLE | ADC_RUN | (0b11 << 16)
        adc_offset_us = time.ticks_diff(time.ticks_us(), armed_at)
        deadline = time.ticks_add(time.ticks_ms(), seconds * 1000 + 500)
        if relay is not None:
            time.sleep_ms(100)
            relay.on()
            relay_events.append((1, time.ticks_diff(time.ticks_us(), armed_at)))
            if first_on_ms:
                time.sleep_ms(first_on_ms)
                relay.off()
                relay_events.append((0, time.ticks_diff(time.ticks_us(), armed_at)))
                time.sleep_ms(off_ms)
                relay.on()
                relay_events.append((1, time.ticks_diff(time.ticks_us(), armed_at)))
        while adc_dma.active():
            if time.ticks_diff(deadline, time.ticks_ms()) <= 0:
                raise RuntimeError("ADC capture timed out")
            time.sleep_ms(1)
    finally:
        if relay is not None:
            relay.off()
            relay_events.append((0, time.ticks_diff(time.ticks_us(), armed_at)))
        edge_count = finish_bus_capture(sm, edge_dma, edge_capacity)
        if adc_dma is not None:
            finish_adc_capture(adc_dma, previous)

    print("OSMO_ANALOG_PAIR_V1", rate, pairs, adc_offset_us)
    print_adc_samples(adc_samples)
    print("OSMO_BUS_SECTION")
    print_bus_trace(edge_samples, edge_count, clock_hz, relay_events)
