#!/usr/bin/env python3
r"""
hdog_verify.py - check what is ACTUALLY inside the installed footlong.base.hdog.

For every bundle in the 'modded' folder it looks at that bundle's slot in the
game file and reports whether the slot holds your MODDED bundle, the ORIGINAL
bundle, or something else. Reads only small slices; the file is not changed.

Usage:
    python hdog_verify.py "<game>\footlong.base.hdog" C:\hdog_out\modded C:\hdog_out\bundles
"""
import datetime
import sys
from pathlib import Path


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    hdog, modded, originals = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    st = hdog.stat()
    print(f"installed file: {hdog}")
    print(f"  size: {st.st_size:,} bytes   modified: {datetime.datetime.fromtimestamp(st.st_mtime)}")
    for p in (Path(r"C:\hdog_backup\footlong.base.hdog"),):
        if p.exists():
            s2 = p.stat()
            print(f"backup:         {p}  size {s2.st_size:,}  modified "
                  f"{datetime.datetime.fromtimestamp(s2.st_mtime)}")
    print()
    with open(hdog, "rb") as f:
        for b in sorted(modded.glob("*.bundle")):
            try:
                off = int(b.stem, 16)
            except ValueError:
                continue
            new = b.read_bytes()
            f.seek(off)
            here = f.read(len(new))
            orig_path = originals / b.name
            orig = orig_path.read_bytes()[:len(new)] if orig_path.exists() else None
            if here == new:
                status = "MODDED  (your patched bundle is in the file)"
            elif orig is not None and here == orig:
                status = "ORIGINAL (not patched - the game file does not contain your change)"
            else:
                status = "DIFFERENT from both modded and original"
            print(f"{b.name}  @0x{off:x}  ->  {status}")


if __name__ == "__main__":
    main()
