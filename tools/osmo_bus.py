"""Capture or decode the first-generation Osmo Pocket battery bus."""

import argparse
import base64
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


def run_sampler(port, seconds, filename, call):
    script = f"{(PICO_DIR / filename).read_text()}\n{call}\n"
    print(f"Starting {seconds:g}s capture on {port}", flush=True)
    result = subprocess.run(
        [sys.executable, "-m", "mpremote", "connect", port, "resume", "exec", script],
        capture_output=True,
        text=True,
        timeout=seconds + 20,
    )
    if result.returncode:
        raise ValueError((result.stderr or result.stdout).strip() or "Pico capture failed")
    return result.stdout


def write_id_csv(trace, output, reference, divider_scale):
    lines = iter(trace.splitlines())
    header = next((line.split() for line in lines if line.startswith("OSMO_ID_V1 ")), [])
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
    with output.open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["seconds", "id_volts_estimate", "adc_counts"])
        writer.writerows(
            (f"{(index - zero) / rate:.8f}", f"{sample * scale:.5f}", sample)
            for index, sample in enumerate(samples)
        )
    low, high = min(samples), max(samples)
    print(f"{count} samples at {rate} samples/s, estimated ID range {low * scale:.3f}–{high * scale:.3f} V")
    if high == 4095:
        print("The ADC reached full scale. Peak ID voltage is uncertain.")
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
    live.add_argument("--output", type=Path, required=True)
    offline = commands.add_parser("decode", help="decode a saved Pico capture")
    offline.add_argument("trace", type=Path)
    analog = commands.add_parser("id", help="capture divided ID on GP26 to CSV")
    analog.add_argument("--port", required=True)
    analog.add_argument("--seconds", type=int, default=4)
    analog.add_argument("--rate", type=int, choices=(6000, 12000, 24000, 48000, 96000), default=12000)
    analog.add_argument("--relay", action="store_true", help="switch the verified GP2 relay for the capture")
    analog.add_argument("--output", type=Path, required=True)
    analog.add_argument("--top-ohms", type=float, default=100_000)
    analog.add_argument("--bottom-ohms", type=float, default=47_000)
    analog.add_argument("--vref", type=float, default=3.3)
    for command in (live, offline):
        command.add_argument("--edges", action="store_true", help="show every sampled state and any timestamp")
    args = parser.parse_args()

    try:
        if args.command in {"capture", "id"} and args.output.exists():
            parser.error(f"output already exists: {args.output}")
        if args.command == "id":
            if not 1 <= args.seconds <= 30 or args.seconds * args.rate > 60000:
                parser.error("the requested duration and rate must fit in 60,000 samples")
            if any(not math.isfinite(value) or value <= 0 for value in (args.top_ohms, args.bottom_ohms, args.vref)):
                parser.error("divider resistances and reference voltage must be positive and finite")
            scale = (args.top_ohms + args.bottom_ohms) / args.bottom_ohms
            call = f"capture_id({args.seconds}, {args.rate}, {args.relay})"
            trace = run_sampler(args.port, args.seconds, "capture_id.py", call)
            write_id_csv(trace, args.output, args.vref, scale)
            return
        if args.command == "capture":
            if args.seconds < 1 or args.off_ms < 0 or (args.cycles == 2 and not args.relay):
                parser.error("use a positive window and enable --relay for two power-ups")
            duration = args.seconds * args.cycles + ((args.cycles - 1) * args.off_ms / 1000)
            if duration > 30:
                parser.error("total capture must be at most 30 seconds")
            call = f"capture({args.seconds}, {args.relay}, {args.cycles}, {args.off_ms})"
            trace = run_sampler(args.port, duration, "capture.py", call)
            samples, limit, times_ms = parse_trace(trace)
            with args.output.open("x") as output:
                output.write(trace)
        else:
            trace = args.trace.read_text()
            samples, limit, times_ms = parse_trace(trace)
        relay_events = [tuple(map(int, line.split()[1:])) for line in trace.splitlines() if line.startswith("OSMO_RELAY_V1 ")]
        show_trace(samples, limit, times_ms, args.edges, relay_events)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
