#!/usr/bin/env python3
"""Bring secrets['bins'] start/end dates forward to the most recent past collection.

Runs on desktop Python (not CircuitPython). Each bin's start_date/end_date pair is
moved forward by whole multiples of frequency_in_days to the latest occurrence whose
end date has already passed, so the firmware's cold-boot catch-up loop stays short.
Dates are never moved backwards. Comments and formatting in secrets.py are kept.

Usage (from repo root):
    py -3 scripts/reset_bin_dates.py            # update secrets.py
    py -3 scripts/reset_bin_dates.py --dry-run  # print only
    py -3 scripts/reset_bin_dates.py --now 2026-12-14T09:00
"""

from __future__ import annotations

import argparse
import ast
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATE_KEYS = ("start_date", "end_date")


def parse_encoded(value: str) -> tuple[datetime, str]:
    """Parse Y/M/D/H/M/S/wday/yday/isdst; return the datetime and the isdst field."""
    parts = value.split("/")
    if len(parts) != 9:
        raise ValueError("expected 9 '/'-separated fields, got %r" % value)
    y, mo, d, h, mi, s = (int(p) for p in parts[:6])
    return datetime(y, mo, d, h, mi, s), parts[8]


def encode(value: datetime, isdst: str) -> str:
    """Encode as Y/M/D/H/M/S/wday/yday/isdst (struct_time order, wday Mon=0)."""
    return "{}/{:02d}/{:02d}/{}/{}/{}/{}/{}/{}".format(
        value.year,
        value.month,
        value.day,
        value.hour,
        value.minute,
        value.second,
        value.weekday(),
        value.timetuple().tm_yday,
        isdst,
    )


def ordinal(day: int) -> str:
    if 11 <= day % 100 <= 13:
        return "%dth" % day
    return "%d%s" % (day, {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th"))


def human(value: datetime) -> str:
    """e.g. Thursday December 17th, 12:00 PM"""
    hour = value.hour % 12 or 12
    return "{} {} {}, {}:{:02d} {}".format(
        value.strftime("%A"),
        value.strftime("%B"),
        ordinal(value.day),
        hour,
        value.minute,
        "AM" if value.hour < 12 else "PM",
    )


def find_bins(tree: ast.Module) -> list[ast.Dict]:
    """Return the dict nodes inside secrets['bins']."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        for key, val in zip(node.keys, node.values):
            if isinstance(key, ast.Constant) and key.value == "bins" and isinstance(val, ast.List):
                return [item for item in val.elts if isinstance(item, ast.Dict)]
    raise SystemExit("Could not find a 'bins' list in secrets.py")


def literal_fields(bin_node: ast.Dict) -> dict[str, ast.expr]:
    return {
        key.value: val
        for key, val in zip(bin_node.keys, bin_node.values)
        if isinstance(key, ast.Constant)
    }


def offset_of(lines: list[str], lineno: int, col: int) -> int:
    """Character offset for an ast (1-based line, UTF-8 byte column) position."""
    prefix = lines[lineno - 1].encode("utf-8")[:col].decode("utf-8")
    return sum(len(line) for line in lines[: lineno - 1]) + len(prefix)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, default=ROOT / "secrets.py")
    parser.add_argument("--now", help="ISO local time to treat as now (default: this machine's local time)")
    parser.add_argument("--dry-run", action="store_true", help="print new dates without writing")
    args = parser.parse_args()

    now = datetime.fromisoformat(args.now) if args.now else datetime.now()
    # Read bytes so CRLF line endings survive the round trip.
    source = args.file.read_bytes().decode("utf-8")
    lines = source.splitlines(keepends=True)
    tree = ast.parse(source)

    replacements: list[tuple[int, int, str]] = []
    report: list[str] = []

    for bin_node in find_bins(tree):
        fields = literal_fields(bin_node)
        label = ast.literal_eval(fields["label"])
        frequency_days = int(ast.literal_eval(fields["frequency_in_days"]))
        start, start_dst = parse_encoded(ast.literal_eval(fields["start_date"]))
        end, end_dst = parse_encoded(ast.literal_eval(fields["end_date"]))
        if frequency_days <= 0:
            raise SystemExit("%s: frequency_in_days must be > 0" % label)
        if end <= start:
            raise SystemExit("%s: end_date must be after start_date" % label)

        period = timedelta(days=frequency_days)
        # Whole periods to add so end is the latest occurrence <= now; never go backwards.
        steps = max(0, (now - end) // period)
        new_start = start + period * steps
        new_end = end + period * steps

        for key, new_value, dst in (
            ("start_date", new_start, start_dst),
            ("end_date", new_end, end_dst),
        ):
            node = fields[key]
            begin = offset_of(lines, node.lineno, node.col_offset)
            finish = offset_of(lines, node.end_lineno, node.end_col_offset)
            quote = source[begin]
            replacements.append((begin, finish, quote + encode(new_value, dst) + quote))

        status = "moved forward %d x %d days" % (steps, frequency_days) if steps else "unchanged"
        report.append(
            "{}\nNew Start Date: {}\nNew End Date: {}\n({})".format(
                label, human(new_start), human(new_end), status
            )
        )

    updated = source
    for begin, finish, text in sorted(replacements, reverse=True):
        updated = updated[:begin] + text + updated[finish:]

    if not args.dry_run and updated != source:
        args.file.write_bytes(updated.encode("utf-8"))

    print("Now: %s%s\n" % (human(now), " (dry run, nothing written)" if args.dry_run else ""))
    print("\n\n".join(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
