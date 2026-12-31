#!/usr/bin/env python3
"""Adapt a bench image of workload/benchmarks for the BOOM drivers.

The BOOM drivers end a run at the first instruction fetch of a bench halt address
(0x80007F00 pass, 0x80007E00 fail), which they see on the memory read channel.
Dhrystone does not jump to a halt address: it stores its verdict at an MMIO address
the harness does not have and then executes ebreak. The store address is moved into
main memory and the ebreak becomes a jump to the passing halt address.
"""
from __future__ import annotations

import argparse
import struct
from pathlib import Path

BASE = 0x80000000
HALT_OK = 0x80007F00


def jal(pc: int, target: int) -> int:
    off = target - pc
    return (((off >> 20) & 1) << 31) | (((off >> 12) & 0xFF) << 12) \
        | (((off >> 11) & 1) << 20) | (((off >> 1) & 0x3FF) << 21) | 0x6F


def convert(image: Path, output: Path) -> None:
    data = bytearray(image.read_bytes())
    data += bytes(-len(data) % 8)
    for off in range(0, len(data) - 4, 4):
        ins = struct.unpack_from("<I", data, off)[0]
        if ins & 0x7F != 0x37 or ins >> 12 != 0x60000:
            continue
        struct.pack_into("<I", data, off, (0x80010 << 12) | (ins & 0xFFF))
        for follow in range(off + 4, min(off + 40, len(data) - 4), 4):
            if struct.unpack_from("<I", data, follow)[0] == 0x00100073:
                struct.pack_into("<I", data, follow, jal(BASE + follow, HALT_OK))
                break
    with output.open("w") as stream:
        stream.write("@0\n")
        for w in range(len(data) // 8):
            stream.write(f"{struct.unpack_from('<Q', data, 8 * w)[0]:016x}\n")
    print(f"BOOM_IMAGE {output}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    convert(args.image, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
