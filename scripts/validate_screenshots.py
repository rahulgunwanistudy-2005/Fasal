#!/usr/bin/env python3
"""Validate the required deterministic submission screenshot set."""

from __future__ import annotations

import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCREENSHOTS = ROOT / "submission" / "assets" / "screenshots"
REQUIRED = {
    "01-farmer-input.png": (1200, 700),
    "02-decision-receipt.png": (500, 600),
    "03-risk-comparison.png": (1000, 500),
    "04-judge-mode.png": (1000, 700),
    "05-mobile-receipt.png": (350, 700),
    "06-evidence-drawer.png": (1000, 700),
    "07-evidence-chart.png": (1000, 500),
    "08-decision-flow.png": (1000, 500),
}


def png_dimensions(path: Path) -> tuple[int, int]:
    with path.open("rb") as handle:
        header = handle.read(24)
    if header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValueError(f"{path.name} is not a valid PNG")
    return struct.unpack(">II", header[16:24])


def main() -> None:
    for filename, minimum in REQUIRED.items():
        path = SCREENSHOTS / filename
        if not path.is_file():
            raise FileNotFoundError(f"missing required screenshot: {path}")
        width, height = png_dimensions(path)
        if width < minimum[0] or height < minimum[1]:
            raise ValueError(
                f"{filename} is {width}x{height}; minimum is {minimum[0]}x{minimum[1]}"
            )
        if path.stat().st_size > 3_000_000:
            raise ValueError(f"{filename} exceeds the 3 MB submission budget")
    print(f"validated {len(REQUIRED)} required screenshots")


if __name__ == "__main__":
    main()
