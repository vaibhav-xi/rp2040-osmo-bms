"""Capture or decode the first-generation Osmo Pocket battery bus."""

import argparse
from pathlib import Path
import subprocess
import sys


SAMPLER = Path(__file__).resolve().parents[1] / "pico" / "capture.py"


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
    """Yield (byte/ACK pairs, ending, extra clock count) for each address phase."""
    if not samples:
        return

    previous = samples[0]
    fields = None
    bit_count = word = 0
    for current in samples[1:]:
        change = previous ^ current
        if change == 1 and current & 2:
            start = (current & 1) == 0
            if fields is not None:
                yield fields, "RESTART" if start else "STOP", max(0, bit_count - 1)
            fields = [] if start else None
            bit_count = word = 0
        elif change == 3 and fields is not None:
            # These edges cannot establish SDA's value at the clock transition.
            yield fields, "DESYNC", bit_count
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
        yield fields, "END OF TRACE", bit_count


def show_trace(samples, limit, times_ms, show_edges):
    print(f"{len(samples)} bus samples" + (" (buffer filled)" if limit else ""))
    if not samples:
        return

    if len(set(samples)) == 1:
        state = samples[0]
        print(f"Steady levels: SDA={state & 1}, SCL={state >> 1}")

    stages = list(decode(samples))
    if not stages:
        print("No I²C START detected")
    for index, (fields, end, extra_bits) in enumerate(stages, 1):
        if fields:
            address, ack = fields[0]
            direction = "read" if address & 1 else "write"
            status = "ACK" if ack else "NACK"
            data = " ".join(f"{value:02x}({'A' if ack else 'N'})" for value, ack in fields[1:])
            summary = f"0x{address >> 1:02x} {direction} {status} {data}".rstrip()
        else:
            summary = "START without complete address"
        extra = f", {extra_bits} extra bits" if extra_bits else ""
        print(f"{index:4d}  {summary}  [{end}{extra}]")
    if show_edges:
        for index, state in enumerate(samples):
            timestamp = "" if times_ms is None else f"{times_ms[index]:12.6f} ms  "
            print(f"{index:5d}  {timestamp}SDA={state & 1} SCL={state >> 1}")


def capture(port, seconds, relay):
    script = f"{SAMPLER.read_text()}\ncapture({seconds}, {relay})\n"
    print(f"Starting {seconds}s capture on {port}", flush=True)
    result = subprocess.run(
        [sys.executable, "-m", "mpremote", "connect", port, "resume", "exec", script],
        capture_output=True,
        text=True,
        timeout=seconds + 20,
    )
    if result.returncode:
        raise ValueError((result.stderr or result.stdout).strip() or "Pico capture failed")
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    live = commands.add_parser("capture", help="run the sampler in Pico RAM")
    live.add_argument("--port", required=True)
    live.add_argument("--seconds", type=int, default=10)
    live.add_argument("--relay", action="store_true", help="switch the verified GP2 relay for the capture")
    live.add_argument("--output", type=Path, required=True)
    offline = commands.add_parser("decode", help="decode a saved Pico capture")
    offline.add_argument("trace", type=Path)
    for command in (live, offline):
        command.add_argument("--edges", action="store_true", help="show every sampled state and any timestamp")
    args = parser.parse_args()

    try:
        if args.command == "capture":
            if not 1 <= args.seconds <= 30:
                parser.error("--seconds must be between 1 and 30")
            if args.output.exists():
                parser.error(f"output already exists: {args.output}")
            trace = capture(args.port, args.seconds, args.relay)
            samples, limit, times_ms = parse_trace(trace)
            with args.output.open("x") as output:
                output.write(trace)
        else:
            samples, limit, times_ms = parse_trace(args.trace.read_text())
        show_trace(samples, limit, times_ms, args.edges)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
