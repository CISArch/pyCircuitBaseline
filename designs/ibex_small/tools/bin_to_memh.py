#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert a raw binary to byte-addressed readmemh")
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--base", type=lambda value: int(value, 0), default=0)
    args = parser.parse_args()

    data = args.binary.read_bytes()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as stream:
        stream.write(f"@{args.base:08x}\n")
        for byte in data:
            stream.write(f"{byte:02x}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

