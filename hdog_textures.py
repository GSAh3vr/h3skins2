#!/usr/bin/env python3
r"""
hdog_textures.py - find, export and replace Texture2D assets in the Unity
bundles carved out of an .hdog file by hdog_unpack.py.

Setup:   pip install UnityPy pillow

  index    build a searchable list of every texture (slow once)
             python hdog_textures.py index C:\hdog_out\bundles
  find     search that list
             python hdog_textures.py find C:\hdog_out\bundles akm
  export   save one texture as PNG (use --size when two textures share a name)
             python hdog_textures.py export C:\hdog_out\bundles\006fe229e1.bundle AKMUpper_BC -o C:\edits
             python hdog_textures.py export C:\hdog_out\bundles\0026d06e9d.bundle AKMagazine_762x39_Stamped30rd --size 1024x512 -o C:\edits
  replace  put one or MORE edited PNGs back into a bundle (writes a NEW bundle):
             python hdog_textures.py replace C:\hdog_out\bundles\006fe229e1.bundle ^
                 AKMUpper_BC=C:\edits\AKMUpper_BC.png AKMLower_BC=C:\edits\AKMLower_BC.png ^
                 --format ASTC_RGB_8x8 --packer lzma -o C:\hdog_out\modded
           Use  Name@1024x512=file.png  to pick one of two same-named textures.
           (The older form  replace BUNDLE NAME FILE.png  still works.)

Keep each PNG the same width/height as the original.
"""
import argparse
import csv
import sys
from pathlib import Path

try:
    import UnityPy
    from PIL import Image
except ImportError:
    sys.exit("Missing deps. Run:  pip install UnityPy pillow")

INDEX_NAME = "texture_index.csv"
FORMATS = ["ASTC_RGB_4x4", "ASTC_RGB_5x5", "ASTC_RGB_6x6", "ASTC_RGB_8x8",
           "ASTC_RGB_10x10", "ASTC_RGB_12x12"]


def textures_in(env):
    for obj in env.objects:
        if obj.type.name == "Texture2D":
            yield obj


def parse_size(s):
    if not s:
        return None
    try:
        w, h = s.lower().split("x")
        return int(w), int(h)
    except ValueError:
        sys.exit(f"bad size '{s}', expected something like 1024x512")


def find_texture(env, name, size=None):
    for obj in textures_in(env):
        t = obj.read()
        if t.m_Name == name and (size is None or (t.m_Width, t.m_Height) == size):
            return obj
    return None


def cmd_index(args):
    root = Path(args.bundles)
    files = sorted(root.glob("*.bundle"))
    out_csv = root.parent / INDEX_NAME
    print(f"scanning {len(files):,} bundles -> {out_csv}")
    n_tex = 0
    with open(out_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["bundle", "name", "width", "height", "format"])
        for i, f in enumerate(files, 1):
            try:
                env = UnityPy.load(str(f))
                for obj in textures_in(env):
                    t = obj.read()
                    w.writerow([f.name, t.m_Name, t.m_Width, t.m_Height,
                                t.m_TextureFormat.name if hasattr(t.m_TextureFormat, "name")
                                else t.m_TextureFormat])
                    n_tex += 1
            except Exception as e:
                print(f"  skip {f.name}: {e}")
            if i % 100 == 0:
                fh.flush()
                print(f"  {i:,}/{len(files):,} bundles, {n_tex:,} textures", flush=True)
    print(f"done: {n_tex:,} textures indexed in {out_csv}")


def cmd_find(args):
    csv_path = Path(args.bundles).parent / INDEX_NAME
    if not csv_path.exists():
        sys.exit("No index yet. Run the 'index' command first.")
    q = args.query.lower()
    hits = 0
    with open(csv_path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if q in row["name"].lower():
                print(f'{row["bundle"]}  {row["name"]}  {row["width"]}x{row["height"]}  {row["format"]}')
                hits += 1
                if hits >= args.limit:
                    print(f"(stopped at {args.limit} results)")
                    break
    if not hits:
        print("no matches")


def cmd_export(args):
    env = UnityPy.load(args.bundle)
    obj = find_texture(env, args.name, parse_size(args.size))
    if obj is None:
        sys.exit(f"texture '{args.name}' not found in {args.bundle}")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    t = obj.read()
    dest = out / f"{t.m_Name}.png"
    t.image.save(dest)
    print(f"exported {dest}  ({t.m_Width}x{t.m_Height}, {t.m_TextureFormat})")


def parse_specs(items):
    """Accept  NAME=file.png ...  (NAME may be NAME@WxH)  or legacy  NAME file.png."""
    if len(items) == 2 and "=" not in items[0]:
        items = [f"{items[0]}={items[1]}"]
    specs = []
    for it in items:
        if "=" not in it:
            sys.exit(f"bad argument '{it}': use  TextureName=path\\to\\file.png")
        left, png = it.split("=", 1)
        name, _, size = left.partition("@")
        specs.append((name, parse_size(size), png))
    return specs


def cmd_replace(args):
    from UnityPy.enums import TextureFormat
    specs = parse_specs(args.items)
    env = UnityPy.load(args.bundle)
    target = TextureFormat[args.format] if args.format else None  # None = keep original format

    for name, size, png in specs:
        obj = find_texture(env, name, size)
        if obj is None:
            sys.exit(f"texture '{name}' not found in {args.bundle}")
        t = obj.read()
        img = Image.open(png).convert("RGBA")
        if img.size != (t.m_Width, t.m_Height):
            print(f"WARNING: {name}: size {img.size} differs from original "
                  f"{(t.m_Width, t.m_Height)}; resize your PNG to match to be safe.")
        mips = args.mips if args.mips is not None else max(1, int(getattr(t, "m_MipCount", 1) or 1))
        print(f"encoding {name}: format={args.format or t.m_TextureFormat}, mip levels={mips} "
              "(can take a minute or two)...", flush=True)
        try:
            t.set_image(img, target_format=target, mipmap_count=mips)
            t.save()
        except Exception as e:
            sys.exit(f"could not re-encode {name} ({t.m_TextureFormat}): {e}\n"
                     "Try: pip install --upgrade UnityPy astc-encoder-py etcpak")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    dest = out / Path(args.bundle).name
    print(f"compressing bundle ({args.packer}) ...", flush=True)
    dest.write_bytes(env.file.save(packer=args.packer))
    new_size, old_size = dest.stat().st_size, Path(args.bundle).stat().st_size
    print(f"wrote {dest} ({new_size:,} bytes; original {old_size:,})")
    if new_size <= old_size:
        print(f"FITS: {old_size - new_size:,} bytes smaller than the original slot. "
              "Next: run hdog_patch.py.")
    else:
        print(f"TOO BIG by {new_size - old_size:,} bytes. Try --format ASTC_RGB_8x8, "
              "--packer lzma, or fewer --mips.")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("index"); p.add_argument("bundles"); p.set_defaults(fn=cmd_index)
    p = sub.add_parser("find"); p.add_argument("bundles"); p.add_argument("query")
    p.add_argument("--limit", type=int, default=50); p.set_defaults(fn=cmd_find)
    p = sub.add_parser("export"); p.add_argument("bundle"); p.add_argument("name")
    p.add_argument("--size", default=None, help="WxH, to pick between same-named textures")
    p.add_argument("-o", "--out", default="edits"); p.set_defaults(fn=cmd_export)
    p = sub.add_parser("replace")
    p.add_argument("bundle")
    p.add_argument("items", nargs="+", help="Name=file.png (repeatable)")
    p.add_argument("-o", "--out", default="modded")
    p.add_argument("--format", default=None, choices=FORMATS,
                   help="re-encode in a smaller texture format (default: keep the original)")
    p.add_argument("--mips", type=int, default=None,
                   help="mip levels to generate (default: same as the original texture)")
    p.add_argument("--packer", default="original",
                   choices=["original", "lz4", "lz4hc", "lzma", "none"],
                   help="bundle compression; try lz4hc or lzma if the result is too big to fit")
    p.set_defaults(fn=cmd_replace)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
