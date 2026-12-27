"""Capture or decode the first-generation Osmo Pocket battery bus."""

import argparse
from pathlib import Path
import subprocess
import sys


TRACE_HEADER = "OSMO_TRACE_V1"
SAMPLER = Path(__file__).resolve().parents[1] / "pico" / "capture.py"


def parse_trace(trace):
    lines = iter(trace.splitlines())
    header = next((line.split() for line in lines if line.startswith(TRACE_HEADER)), [])
    if len(header) != 3 or header[0] != TRACE_HEADER or header[2] not in {"LIMIT", "WINDOW"}:
        raise ValueError("Missing or invalid Pico trace header")
    samples = "".join(lines)
    if len(samples) != int(header[1]) or set(samples) - set("0123"):
        raise ValueError("Incomplete or invalid Pico trace data")
    return [int(sample) for sample in samples], header[2] == "LIMIT"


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


def show_trace(samples, limit):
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
    args = parser.parse_args()

    try:
        if args.command == "capture":
            if not 1 <= args.seconds <= 30:
                parser.error("--seconds must be between 1 and 30")
            if args.output.exists():
                parser.error(f"output already exists: {args.output}")
            trace = capture(args.port, args.seconds, args.relay)
            samples, limit = parse_trace(trace)
            with args.output.open("x") as output:
                output.write(trace)
        else:
            samples, limit = parse_trace(args.trace.read_text())
        show_trace(samples, limit)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
