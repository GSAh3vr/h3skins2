#!/usr/bin/env python3
r"""
hdog_patch.py - write one or more modified UnityFS bundles back into an .hdog
file, each in the SAME slot as the original bundle (no index rewrite needed).

Each new bundle must be the same size or smaller than the original; spare
space is zero-filled. The input .hdog is never modified - a patched copy is
written to a new file. The offset comes from the bundle's file name (as
written by hdog_unpack.py), e.g. 007d0182c2.bundle -> offset 0x7d0182c2.

Usage:
    python hdog_patch.py footlong.base.hdog A.bundle B.bundle C.bundle -o patched.hdog

If a slot was patched before and you are patching it AGAIN, add
    --originals C:\\hdog_out\\bundles
so the patcher uses the original bundle's size as the slot size.

To keep earlier mods (e.g. the gold M1911), use your already-patched file as
the input:
    python hdog_patch.py C:\hdog_out\footlong.base.patched.hdog ^
        C:\hdog_out\modded\006fe229e1.bundle C:\hdog_out\modded\0026d06e9d.bundle ^
        -o C:\hdog_out\footlong.base.patched2.hdog
"""
import argparse
import shutil
import struct
import sys
from pathlib import Path

UFS = b"UnityFS\x00"


def ufs_size(buf: bytes):
    """Return total bundle size from a UnityFS header, or None."""
    if buf[:8] != UFS:
        return None
    p = 8 + 4
    for _ in range(2):
        end = buf.find(b"\x00", p, p + 64)
        if end == -1:
            return None
        p = end + 1
    return struct.unpack_from(">q", buf, p)[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("hdog", type=Path)
    ap.add_argument("bundles", type=Path, nargs="+")
    ap.add_argument("-o", "--out", type=Path, required=True)
    ap.add_argument("--originals", type=Path, default=None,
                    help="folder of the ORIGINAL carved bundles (e.g. C:\\hdog_out\\bundles). Needed when "
                         "re-patching a slot that was already patched, so the true slot size is used.")
    args = ap.parse_args()

    if args.out.resolve() == args.hdog.resolve():
        sys.exit("Refusing to overwrite the input; choose a different -o file.")

    # ---- validate everything before copying anything -----------------------
    jobs = []
    ok = True
    with open(args.hdog, "rb") as f:
        for b in args.bundles:
            try:
                offset = int(b.stem, 16)
            except ValueError:
                print(f"{b.name}: can't read the offset from the file name")
                ok = False
                continue
            new = b.read_bytes()
            if new[:8] != UFS:
                print(f"{b.name}: not a UnityFS bundle")
                ok = False
                continue
            f.seek(offset)
            slot = ufs_size(f.read(256))
            if slot is None:
                print(f"{b.name}: no UnityFS bundle at offset 0x{offset:x} in {args.hdog.name}")
                ok = False
                continue
            if args.originals is not None:
                orig = args.originals / b.name
                if orig.exists():
                    true_slot = orig.stat().st_size
                    if true_slot != slot:
                        print(f"{b.name}: slot is {true_slot:,} bytes per the original "
                              f"(bundle currently in the file is {slot:,})")
                    slot = true_slot
                else:
                    print(f"{b.name}: original not found in {args.originals}; using the size in the file")
            status = "fits" if len(new) <= slot else f"TOO BIG by {len(new) - slot:,}"
            print(f"{b.name}: slot {slot:,} bytes, new {len(new):,} bytes -> {status}")
            if len(new) > slot:
                ok = False
            jobs.append((offset, slot, new))
    if not ok:
        sys.exit("Nothing written. For 'too big' bundles, re-run hdog_textures.py replace with "
                 "--format ASTC_RGB_8x8 and/or --packer lzma.")

    print(f"copying {args.hdog} -> {args.out} ...", flush=True)
    shutil.copyfile(args.hdog, args.out)
    with open(args.out, "r+b") as f:
        for offset, slot, new in jobs:
            f.seek(offset)
            f.write(new)
            f.write(b"\x00" * (slot - len(new)))
    print(f"patched {len(jobs)} bundle(s). Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
