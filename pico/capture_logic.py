import gc
from machine import PWM


def capture_logic(seconds, rate, switch_relay, first_on_ms=0, off_ms=0, th_pwm=None, gp27_signal="id"):
    pairs = seconds * rate
    if not 1 <= pairs <= 24000 or not 1000 <= rate <= 48_000 or ADC_CLOCK % (2 * rate):
        raise ValueError("Invalid rate or sample count")
    if th_pwm is not None and (not 0 <= th_pwm <= 100 or not switch_relay or not first_on_ms or off_ms < 150):
        raise ValueError("TH PWM comparison requires two relay power-ups and at least 150 ms off")

    gc.collect()
    adc_samples = bytearray(pairs * 4)
    edge_capacity = 4096
    edge_samples = bytearray(edge_capacity * 4)
    sm, edge_dma, clock_hz = prepare_bus_capture(edge_samples)
    adc_dma = None
    relay = None
    bias_pin = None
    pwm = None
    pwm_at = None
    relay_events = []
    try:
        adc_dma, previous = prepare_adc_capture(adc_samples, 2 * rate, dual=True)
        if switch_relay:
            relay = Pin(2, Pin.OUT, value=0)
        if th_pwm is not None:
            bias_pin = Pin(16, Pin.IN, pull=None)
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
                off_deadline = time.ticks_add(time.ticks_ms(), off_ms)
                if bias_pin is not None:
                    time.sleep_ms(50)  # The relay takes about 25 ms to open at this bench.
                    pwm = PWM(bias_pin, freq=50_000, duty_u16=(65_535 * th_pwm + 50) // 100)
                    pwm_at = time.ticks_diff(time.ticks_us(), armed_at)
                time.sleep_ms(max(0, time.ticks_diff(off_deadline, time.ticks_ms())))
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
        if pwm is not None:
            pwm.deinit()
        if bias_pin is not None:
            bias_pin.init(Pin.IN, pull=None)
        edge_count = finish_bus_capture(sm, edge_dma, edge_capacity)
        if adc_dma is not None:
            finish_adc_capture(adc_dma, previous)

    print("OSMO_ANALOG_PAIR_V1", rate, pairs, adc_offset_us)
    print_adc_samples(adc_samples)
    print("OSMO_BUS_SECTION")
    if gp27_signal != "id":
        print("OSMO_GP27_SIGNAL_V1", gp27_signal)
    if pwm_at is not None:
        print("OSMO_TH_PWM_V1", th_pwm, pwm_at)
    print_bus_trace(edge_samples, edge_count, clock_hz, relay_events)
