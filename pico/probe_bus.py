import time

from machine import Pin


HALF_CLOCK_US = 8


def wait_bus_idle(sda, scl):
    deadline = time.ticks_add(time.ticks_us(), 20_000)
    idle_since = time.ticks_us()
    while time.ticks_diff(deadline, time.ticks_us()) > 0:
        now = time.ticks_us()
        if not sda.value() or not scl.value():
            idle_since = now
        elif time.ticks_diff(now, idle_since) >= 1000:
            return True
    return False


def release_clock(scl):
    scl.value(1)
    deadline = time.ticks_add(time.ticks_us(), 2000)
    while not scl.value():
        if time.ticks_diff(deadline, time.ticks_us()) <= 0:
            raise OSError("SCL_TIMEOUT")
    time.sleep_us(HALF_CLOCK_US)


def probe_address(sda, scl, address):
    if not wait_bus_idle(sda, scl):
        return "BUS_BUSY"

    # Send START, the address with its write bit, one ACK clock, then STOP.
    try:
        sda.value(0)
        time.sleep_us(HALF_CLOCK_US)
        byte = address << 1
        for shift in range(7, -1, -1):
            scl.value(0)
            bit = (byte >> shift) & 1
            sda.value(bit)
            time.sleep_us(HALF_CLOCK_US)
            release_clock(scl)
            if bit and not sda.value():
                return "ARBITRATION_LOST"

        scl.value(0)
        sda.value(1)
        time.sleep_us(HALF_CLOCK_US)
        release_clock(scl)
        ack = not sda.value()

        scl.value(0)
        sda.value(0)
        time.sleep_us(HALF_CLOCK_US)
        release_clock(scl)
        sda.value(1)
        return "ACK" if ack else "NACK"
    except OSError as error:
        return str(error)
    finally:
        sda.value(1)
        scl.value(1)


def probe_powered_bus(cycle):
    time.sleep_ms(300)
    sda = Pin(0, Pin.OPEN_DRAIN, pull=None, value=1)
    scl = Pin(1, Pin.OPEN_DRAIN, pull=None, value=1)
    try:
        for address in (0x0B, 0x36, 0x55):
            result = probe_address(sda, scl, address)
            print("OSMO_PROBE_V1", cycle, "%02x" % address, result)
            if result not in ("ACK", "NACK"):
                break
    finally:
        sda.init(Pin.IN, pull=None)
        scl.init(Pin.IN, pull=None)
