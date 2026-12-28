"""Capture or decode the first-generation Osmo Pocket battery bus."""

import argparse
import base64
from bisect import bisect_right
import csv
import math
from pathlib import Path
import struct
import subprocess
import sys


PICO_DIR = Path(__file__).resolve().parents[1] / "pico"


def parse_trace(trace):
    lines = iter(trace.splitlines())
    header = next((line.split() for line in lines if line.startswith("OSMO_TRACE_")), [])
    if len(header) < 3 or header[2] not in {"LIMIT", "WINDOW"}:
        raise ValueError("Missing or invalid Pico trace header")
    count = int(header[1])
    if header[0] == "OSMO_TRACE_V1" and len(header) == 3:
        states = "".join(lines)
        if len(states) != count or set(states) - set("0123"):
            raise ValueError("Incomplete or invalid Pico trace data")
        return [int(state) for state in states], header[2] == "LIMIT", None
    if header[0] != "OSMO_TRACE_V2" or len(header) != 4:
        raise ValueError("Unsupported Pico trace format")

    clock_hz = int(header[3])
    words = [int(word, 16) for line in lines for word in line.split()]
    if len(words) != count or clock_hz <= 0 or any(not 0 <= word <= 0xFFFFFFFF for word in words):
        raise ValueError("Incomplete or invalid Pico trace data")
    ticks = [word >> 2 for word in words]
    if any(later >= earlier for earlier, later in zip(ticks, ticks[1:])):
        raise ValueError("Invalid Pico trace timestamps")
    # V2 records a 30-bit down counter driven by an 11-cycle PIO loop.
    times_ms = [(ticks[0] - tick) * 11000 / clock_hz for tick in ticks]
    return [word & 3 for word in words], header[2] == "LIMIT", times_ms


def decode(samples):
    """Yield byte/ACK pairs, ending, extra clock count, and START index."""
    if not samples:
        return

    previous = samples[0]
    fields = None
    bit_count = word = 0
    start_index = 0
    for index, current in enumerate(samples[1:], 1):
        change = previous ^ current
        if change == 1 and current & 2:
            start = (current & 1) == 0
            if fields is not None:
                yield fields, "RESTART" if start else "STOP", max(0, bit_count - 1), start_index
            fields = [] if start else None
            start_index = index
            bit_count = word = 0
        elif change == 3 and fields is not None:
            # These edges cannot establish SDA's value at the clock transition.
            yield fields, "DESYNC", bit_count, start_index
            fields = None
        elif change == 2 and current & 2 and fields is not None:
            if bit_count == 8:
                fields.append((word, (current & 1) == 0))
                bit_count = word = 0
            else:
                word = (word << 1) | (current & 1)
                bit_count += 1
        previous = current

    if fields is not None:
        yield fields, "END OF TRACE", bit_count, start_index


def show_trace(samples, limit, times_ms, show_edges, relay_events):
    print(f"{len(samples)} bus samples" + (" (buffer filled)" if limit else ""))
    for level, elapsed_us in relay_events:
        print(f"Relay {'on' if level else 'off'} at {elapsed_us / 1000:.3f} ms")
    if not samples:
        return

    if len(set(samples)) == 1:
        state = samples[0]
        print(f"Steady levels: SDA={state & 1}, SCL={state >> 1}")

    stages = list(decode(samples))
    if not stages:
        print("No I²C START detected")
    for index, (fields, end, extra_bits, start_index) in enumerate(stages, 1):
        if fields:
            address, ack = fields[0]
            direction = "read" if address & 1 else "write"
            status = "ACK" if ack else "NACK"
            data = " ".join(f"{value:02x}({'A' if ack else 'N'})" for value, ack in fields[1:])
            summary = f"0x{address >> 1:02x} {direction} {status} {data}".rstrip()
        else:
            summary = "START without complete address"
        extra = f", {extra_bits} extra bits" if extra_bits else ""
        timestamp = "" if times_ms is None else f"{times_ms[start_index]:12.6f} ms  "
        print(f"{index:4d}  {timestamp}{summary}  [{end}{extra}]")
    if show_edges:
        for index, state in enumerate(samples):
            timestamp = "" if times_ms is None else f"{times_ms[index]:12.6f} ms  "
            print(f"{index:5d}  {timestamp}SDA={state & 1} SCL={state >> 1}")


def run_sampler(port, seconds, filenames, call, *, reset=False):
    source = "\n".join((PICO_DIR / filename).read_text() for filename in filenames)
    script = f"{source}\n{call}\n"
    print(f"Starting {seconds:g}s capture on {port}", flush=True)
    command = [sys.executable, "-m", "mpremote", "connect", port]
    if not reset:
        command.append("resume")
    result = subprocess.run([*command, "exec", script], capture_output=True, text=True, timeout=seconds + 20)
    if result.returncode:
        raise ValueError((result.stderr or result.stdout).strip() or "Pico capture failed")
    return result.stdout


def read_relay_events(trace):
    return [tuple(map(int, line.split()[1:])) for line in trace.splitlines() if line.startswith("OSMO_RELAY_V1 ")]


def write_logic_csv(trace, output, reference, gp26_scale, gp27_scale):
    analog, separator, digital = trace.partition("OSMO_BUS_SECTION\n")
    lines = analog.splitlines()
    header = lines[0].split() if lines else []
    if not separator or len(header) != 4 or header[0] != "OSMO_ANALOG_PAIR_V1":
        raise ValueError("Missing four-pin capture header")
    rate, pairs, adc_offset_us = map(int, header[1:])
    payload = base64.b64decode("".join(lines[1:]), validate=True)
    if rate <= 0 or not 1 <= pairs <= 24000 or len(payload) != 4 * pairs:
        raise ValueError("Incomplete or invalid four-pin capture")

    analog_pairs = list(struct.iter_unpack("<HH", payload))
    if any(th > 4095 or ident > 4095 for th, ident in analog_pairs):
        raise ValueError("Pico reported ADC conversion errors")
    states, limit, edges_ms = parse_trace(digital)
    if not states or edges_ms is None:
        raise ValueError("Missing timestamped SDA/SCL samples")
    digital_lines = digital.splitlines()
    gp27_signal = next((line.partition(" ")[2].strip() for line in digital_lines if line.startswith("OSMO_GP27_SIGNAL_V1 ")), "id")
    if gp27_signal not in {"id", "pwm-filter", "th"}:
        raise ValueError("Unknown GP27 signal in four-pin capture")
    gp27_label = gp27_signal.replace("-", "_")
    gp26_label = "pwm_filter" if gp27_label == "th" else "th"

    relay_events = read_relay_events(digital)
    relay_times = [us / 1_000_000 for _, us in relay_events]
    relay_levels = [0, *(level for level, _ in relay_events)]
    offset = adc_offset_us / 1_000_000
    gp27_delay = 1 / (2 * rate)
    gp26_volts_per_count = reference * gp26_scale / 4096
    gp27_volts_per_count = reference * gp27_scale / 4096
    fields = [f"{gp26_label}_seconds", f"{gp26_label}_volts_estimate", f"{gp27_label}_seconds", f"{gp27_label}_volts_estimate",
              "sda", "scl", "relay_enable"]
    with output.open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        for index, (gp26, gp27) in enumerate(analog_pairs):
            time_s = offset + index / rate
            edge = bisect_right(edges_ms, time_s * 1000) - 1
            sda = scl = ""
            if edge >= 0 and (not limit or time_s * 1000 <= edges_ms[-1]):
                sda, scl = states[edge] & 1, states[edge] >> 1
            relay = relay_levels[bisect_right(relay_times, time_s)] if relay_events else ""
            writer.writerow([f"{time_s:.8f}", f"{gp26 * gp26_volts_per_count:.5f}", f"{time_s + gp27_delay:.8f}",
                             f"{gp27 * gp27_volts_per_count:.5f}", sda, scl, relay])
    labels = ["PWM filter" if label == "pwm_filter" else label.upper() for label in (gp26_label, gp27_label)]
    print(f"Saved {pairs} {labels[0]} and {labels[1]} samples per channel at {rate} samples/s to {output}")
    if any(4095 in pair for pair in analog_pairs):
        print("An ADC channel reached full scale. Peak voltage is uncertain.")


def write_voltage_csv(trace, output, reference, divider_scale, signal):
    lines = iter(trace.splitlines())
    relay_events = []
    header = []
    for line in lines:
        if line.startswith("OSMO_ID_V1 "):
            header = line.split()
            break
        if line.startswith("OSMO_ADC_RELAY_V1 "):
            index, level = map(int, line.split()[1:])
            relay_events.append((index, level))
    if len(header) != 4:
        raise ValueError("Missing Pico ADC trace header")
    rate, relay_sample, count = map(int, header[1:])
    data = base64.b64decode("".join(lines), validate=True)
    if len(data) != 2 * count or not 1 <= count <= 60000 or rate <= 0 or not -1 <= relay_sample < count:
        raise ValueError("Incomplete or invalid Pico ADC trace")

    samples = [sample for (sample,) in struct.iter_unpack("<H", data)]
    if any(sample > 4095 for sample in samples):
        raise ValueError("Pico reported ADC conversion errors")

    zero = max(0, relay_sample)
    scale = reference * divider_scale / 4096
    fields = ["seconds", f"{signal}_volts_estimate", "adc_counts"]
    show_relay = signal == "rail" and bool(relay_events)
    if show_relay:
        fields.append("relay_enable")
    event_indices = [index for index, _ in relay_events]
    event_levels = [0, *(level for _, level in relay_events)]
    with output.open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        for index, sample in enumerate(samples):
            row = [f"{(index - zero) / rate:.8f}", f"{sample * scale:.5f}", sample]
            if show_relay:
                row.append(event_levels[bisect_right(event_indices, index)])
            writer.writerow(row)
    low, high = min(samples), max(samples)
    print(f"{count} samples at {rate} samples/s, estimated {signal.upper()} range {low * scale:.3f}–{high * scale:.3f} V")
    for index, level in relay_events:
        print(f"Relay {'on' if level else 'off'} at {(index - zero) / rate:.6f} s ({index} samples)")
    if high == 4095:
        print("The ADC reached full scale. Peak voltage is uncertain.")
    print(f"Saved {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    live = commands.add_parser("capture", help="run the sampler in Pico RAM")
    live.add_argument("--port", required=True)
    live.add_argument("--seconds", type=int, default=10)
    live.add_argument("--relay", action="store_true", help="switch the verified GP2 relay for the capture")
    live.add_argument("--cycles", type=int, choices=(1, 2), default=1, help="number of relay power-ups")
    live.add_argument("--off-ms", type=int, default=1000, help="relay-off interval between two power-ups")
    live.add_argument("--probe", action="store_true", help="send address-only probes to 0x0b, 0x36 and 0x55 on each boot")
    live.add_argument("--output", type=Path, required=True)
    offline = commands.add_parser("decode", help="decode a saved Pico capture")
    offline.add_argument("trace", type=Path)
    analog = commands.add_parser("id", help="capture divided ID on GP26 to CSV")
    thermistor = commands.add_parser("th", help="capture divided TH on GP26 to CSV")
    rail = commands.add_parser("rail", help="capture divided camera-side P+ on GP26 to CSV")
    logic = commands.add_parser("logic", help="record SDA, SCL, TH and ID together")
    logic.add_argument("--port", required=True)
    logic.add_argument("--seconds", type=int, default=4)
    logic.add_argument("--rate", type=int, choices=(3000, 6000, 12000, 24000), default=6000)
    logic.add_argument("--relay", action="store_true", help="switch the verified GP2 relay for the capture")
    logic.add_argument("--output", type=Path, required=True)
    logic.add_argument("--cycles", type=int, choices=(1, 2), default=1)
    logic.add_argument("--off-ms", type=int, default=1250)
    logic.add_argument("--th-pwm", type=int, help="GP16 PWM duty percent on boot two with the external TH filter wired")
    logic.add_argument("--gp27-signal", choices=("id", "pwm-filter", "th"), default="id",
                       help="signal wired through GP27; choose th when GP26 is the PWM filter")
    logic.add_argument("--vref", type=float, default=3.3)
    for gpio, original_signal in (("gp26", "th"), ("gp27", "id")):
        logic.add_argument(f"--{gpio}-top-ohms", f"--{original_signal}-top-ohms", type=float, default=100_000,
                           help=f"upper {gpio.upper()} divider resistor")
        logic.add_argument(f"--{gpio}-bottom-ohms", f"--{original_signal}-bottom-ohms", type=float, default=47_000,
                           help=f"lower {gpio.upper()} divider resistor")
    rail.add_argument("--cycles", type=int, choices=(1, 2), default=2)
    rail.add_argument("--off-ms", type=int, default=1250, help="relay-off interval between the two power-ups")
    for command, seconds, rate in ((analog, 4, 12000), (thermistor, 4, 12000), (rail, 10, 6000)):
        command.add_argument("--port", required=True)
        command.add_argument("--seconds", type=int, default=seconds)
        command.add_argument("--rate", type=int, choices=(6000, 12000, 24000, 48000, 96000), default=rate)
        command.add_argument("--relay", action="store_true", help="switch the verified GP2 relay for the capture")
        command.add_argument("--output", type=Path, required=True)
        command.add_argument("--top-ohms", type=float, default=100_000)
        command.add_argument("--bottom-ohms", type=float, default=47_000)
        command.add_argument("--vref", type=float, default=3.3)
    for command in (live, offline, logic):
        command.add_argument("--edges", action="store_true", help="show every sampled state and any timestamp")
    args = parser.parse_args()

    try:
        if args.command != "decode" and args.output.exists():
            parser.error(f"output already exists: {args.output}")
        if args.command in {"id", "th", "rail"}:
            if not 1 <= args.seconds <= 30 or args.seconds * args.rate > 60000:
                parser.error("the requested duration and rate must fit in 60,000 samples")
            if any(not math.isfinite(value) or value <= 0 for value in (args.top_ohms, args.bottom_ohms, args.vref)):
                parser.error("divider resistances and reference voltage must be positive and finite")
            scale = (args.top_ohms + args.bottom_ohms) / args.bottom_ohms
            first_on_ms = off_ms = 0
            if args.command == "rail" and args.cycles == 2:
                off_ms = args.off_ms
                first_on_ms = (args.seconds * 1000 - 100 - off_ms) // 2
                if not args.relay or off_ms <= 0 or first_on_ms < 100:
                    parser.error("two rail power-ups require --relay and a positive off interval that fits in the capture")
            call = f"capture_id({args.seconds}, {args.rate}, {args.relay}, {first_on_ms}, {off_ms})"
            trace = run_sampler(args.port, args.seconds, ("capture_id.py",), call)
            write_voltage_csv(trace, args.output, args.vref, scale, args.command)
            return
        if args.command == "logic":
            if args.seconds < 1 or args.seconds * args.rate > 24000:
                parser.error("the requested duration and rate must fit in 24,000 samples per analog channel")
            analog_output = args.output.with_suffix(".analog.csv")
            if analog_output.exists():
                parser.error(f"output already exists: {analog_output}")
            resistances = (args.gp26_top_ohms, args.gp26_bottom_ohms, args.gp27_top_ohms, args.gp27_bottom_ohms)
            if any(not math.isfinite(value) or value <= 0 for value in (*resistances, args.vref)):
                parser.error("divider resistances and reference voltage must be positive and finite")
            gp26_scale = 1 + args.gp26_top_ohms / args.gp26_bottom_ohms
            gp27_scale = 1 + args.gp27_top_ohms / args.gp27_bottom_ohms
            first_on_ms = off_ms = 0
            if args.cycles == 2:
                off_ms = args.off_ms
                first_on_ms = (args.seconds * 1000 - 100 - off_ms) // 2
                if not args.relay or off_ms <= 0 or first_on_ms < 100:
                    parser.error("two power-ups require --relay and a positive off interval that fits in the capture")
            if args.th_pwm is not None and (not 0 <= args.th_pwm <= 100 or args.cycles != 2 or off_ms < 150):
                parser.error("--th-pwm requires a duty of 0–100 percent and two power-ups with at least 150 ms off")
            files = ("capture.py", "capture_id.py", "capture_logic.py")
            call = (f"capture_logic({args.seconds}, {args.rate}, {args.relay}, {first_on_ms}, {off_ms}, "
                    f"{args.th_pwm}, {args.gp27_signal!r})")
            trace = run_sampler(args.port, args.seconds, files, call, reset=True)
            write_logic_csv(trace, analog_output, args.vref, gp26_scale, gp27_scale)
        elif args.command == "capture":
            if args.seconds < 1 or args.off_ms < 0:
                parser.error("use a positive capture window and a nonnegative off interval")
            if (args.cycles == 2 or args.probe) and not args.relay:
                parser.error("--cycles 2 and --probe require --relay")
            duration = args.seconds * args.cycles + ((args.cycles - 1) * args.off_ms / 1000)
            if duration > 30:
                parser.error("total capture must be at most 30 seconds")
            files = ("capture.py", "probe_bus.py") if args.probe else ("capture.py",)
            callback = "probe_powered_bus" if args.probe else "None"
            call = f"capture({args.seconds}, {args.relay}, {args.cycles}, {args.off_ms}, {callback})"
            trace = run_sampler(args.port, duration, files, call)
        else:
            trace = args.trace.read_text()
        samples, limit, times_ms = parse_trace(trace)
        if args.command != "decode":
            with args.output.open("x") as output:
                output.write(trace)
        lines = trace.splitlines()
        relay_events = read_relay_events(trace)
        for line in lines:
            if line.startswith("OSMO_PROBE_V1 "):
                _, cycle, address, result = line.split()
                print(f"Pico probe on boot {cycle}: 0x{address} {result}")
            if line.startswith("OSMO_TH_PWM_V1 "):
                _, duty, elapsed_us = line.split()
                print(f"TH bias PWM enabled at {int(elapsed_us) / 1000:.3f} ms, duty {duty}%")
        show_trace(samples, limit, times_ms, args.edges, relay_events)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
