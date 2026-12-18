"""Crop a registered raster, enlarge with Lanczos, and save its pixel-to-BU calibration."""

import argparse
import json
import math
import os
from pathlib import Path

from PIL import Image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Registered drawing or matched orthographic render.")
    parser.add_argument("--view", required=True, help="View label, e.g. front or left profile.")
    parser.add_argument("--part", required=True, help="Feature being examined.")
    parser.add_argument("--box", type=int, nargs=4, required=True,
                        metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"),
                        help="Source pixel edges from the top left; right and bottom are exclusive.")
    parser.add_argument("--scale", type=int, required=True, help="Integer enlargement factor.")
    parser.add_argument("--pixels-per-unit", type=float, required=True,
                        help="Pixels per Blender unit in the registered full-size source.")
    parser.add_argument("--output", type=Path, required=True, help="Output PNG, accompanied by a .json sidecar.")
    args = parser.parse_args()

    source = args.source.resolve()
    output = args.output.resolve()
    sidecar = output.with_suffix(".json")
    if output.suffix.lower() != ".png":
        parser.error("--output must be a PNG path.")
    if not source.is_file():
        parser.error(f"Source raster does not exist: {source}")
    if any(p == source or (p.exists() and p.samefile(source)) for p in (output, sidecar)):
        parser.error("Choose an output distinct from the source file.")
    if args.scale < 1 or not math.isfinite(args.pixels_per_unit) or args.pixels_per_unit <= 0:
        parser.error("Use a positive integer scale and a finite positive source pixels-per-unit.")

    left, top, right, bottom = args.box
    with Image.open(source) as image:
        width, height = image.size
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            parser.error(f"Crop must have positive area inside the {width} x {height} source.")
        if image.getexif().get(274, 1) != 1:
            parser.error("Apply the EXIF orientation before registering and cropping this raster.")
        has_alpha = "A" in image.getbands() or "transparency" in image.info
        crop = image.crop(args.box).convert("RGBA" if has_alpha else "RGB")
        enlarged = crop.resize((crop.width * args.scale, crop.height * args.scale), Image.Resampling.LANCZOS)
        output.parent.mkdir(parents=True, exist_ok=True)
        enlarged.save(output, icc_profile=image.info.get("icc_profile"))

    try:
        source_path = os.path.relpath(source, sidecar.parent)
    except ValueError:  # Paths on different Windows volumes have no relative path.
        source_path = str(source)
    record = {
        "source_path": source_path,
        "view": args.view,
        "part": args.part,
        "source_size_px": [width, height],
        "source_box_ltrb_px": args.box,
        "output_size_px": list(enlarged.size),
        "scale_xy": [args.scale, args.scale],
        "source_pixels_per_BU": args.pixels_per_unit,
        "detail_pixels_per_BU": args.pixels_per_unit * args.scale,
        "coordinates": "Pixel edges from upper left. Right and bottom are exclusive. Source path is relative to this JSON when possible.",
        "detail_to_source": "x = left + u / scale_x, y = top + v / scale_y",
        "resampling": "Lanczos",
    }
    sidecar.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
