"""Timestamped watchdog log lines (Level A, 2026-11-30).

watchdog_cron.log had 17,561 lines and not a single date: a run could not be
placed in time, so "is this failing now?" was unanswerable. Every line must
carry exactly one timestamp, including prints that emit several lines and
lines written in pieces.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from central_bus.monitor_watchdog import TimestampedWriter


def test_prefixes_each_line() -> None:
    buf = io.StringIO()
    writer = TimestampedWriter(buf, fmt="%Y")
    writer.write("first\nsecond\n")

    lines = buf.getvalue().splitlines()
    assert len(lines) == 2
    for line in lines:
        assert line.startswith("[") and "]" in line
    assert lines[0].endswith(" first")
    assert lines[1].endswith(" second")


def test_one_prefix_per_line_across_partial_writes() -> None:
    buf = io.StringIO()
    writer = TimestampedWriter(buf, fmt="%Y")
    writer.write("ab")
    writer.write("c\nd")
    writer.write("e")

    out = buf.getvalue()
    assert out.count("] ") == 2, out
    assert out.endswith(" de")


def test_blank_lines_are_not_stamped() -> None:
    buf = io.StringIO()
    writer = TimestampedWriter(buf, fmt="%Y")
    writer.write("\n")

    assert buf.getvalue() == "\n"


def test_stream_attributes_pass_through() -> None:
    buf = io.StringIO()
    writer = TimestampedWriter(buf, fmt="%Y")
    writer.write("x")
    writer.flush()

    assert writer.encoding == buf.encoding
