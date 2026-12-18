"""Compare two already-registered silhouette masks. Requires NumPy and Pillow."""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image


def read_mask(path, alpha=False):
    with Image.open(path) as image:
        if alpha and "A" not in image.getbands():
            raise ValueError(f"{path} requires an alpha channel")
        channel = image.getchannel("A") if alpha else image.convert("L")
        mask = np.asarray(channel) > 127
    if mask.all() or not mask.any():
        raise ValueError(f"Check the foreground and background in {path}")
    return mask


def section_width(mask, spec, pixels_per_unit):
    axis = spec["axis"]
    if axis not in ("x", "y"):
        raise ValueError("A section axis must be x or y")
    plane = mask if axis == "x" else mask.T
    position = spec["at"]
    start, stop = spec.get("span", [0, plane.shape[1]])
    if not (0 <= position < plane.shape[0] and 0 <= start < stop <= plane.shape[1]):
        raise ValueError(f"Section lies outside the image: {spec}")
    # Include the two adjacent scanlines to stabilize antialiased silhouette edges.
    band = plane[max(0, position - 1):position + 2, start:stop]
    locations = np.flatnonzero(band.any(axis=0))
    if not locations.size:
        return None
    first, last = int(locations[0]) + start, int(locations[-1]) + start
    return {"interval_px": [first, last], "size_BU": (last - first + 1) / pixels_per_unit}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-mask", type=Path, required=True, help="White subject on black.")
    parser.add_argument("--render", type=Path, required=True, help="Registered RGBA render.")
    parser.add_argument("--pixels-per-unit", type=float, required=True)
    parser.add_argument("--sections", type=Path, help="JSON list of sections in registered pixels.")
    parser.add_argument("--output", type=Path, required=True, help="JSON measurement report.")
    parser.add_argument("--overlay", type=Path, help="Optional PNG showing the mask differences.")
    args = parser.parse_args()
    if not math.isfinite(args.pixels_per_unit) or args.pixels_per_unit <= 0:
        parser.error("--pixels-per-unit must be finite and positive")
    target = read_mask(args.reference_mask)
    actual = read_mask(args.render, alpha=True)
    if target.shape != actual.shape:
        parser.error("Match the camera gate, crop and raster dimensions before measuring.")
    intersection = target & actual
    union = target | actual
    result = {
        "pixels_per_BU": args.pixels_per_unit,
        "size_px": [target.shape[1], target.shape[0]],
        "silhouette_IoU": float(intersection.sum() / union.sum()),
        "sections": [],
    }
    sections = json.loads(args.sections.read_text(encoding="utf-8-sig")) if args.sections else []
    for spec in sections:
        reference = section_width(target, spec, args.pixels_per_unit)
        model = section_width(actual, spec, args.pixels_per_unit)
        error = model["size_BU"] - reference["size_BU"] if reference and model else None
        result["sections"].append(dict(spec, reference=reference, model=model, error_BU=error))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if args.overlay:
        rgb = np.zeros((*target.shape, 3), dtype=np.uint8)
        rgb[:] = (27, 35, 43)
        rgb[intersection] = (172, 184, 190)
        rgb[target & ~actual] = (234, 151, 73)
        rgb[actual & ~target] = (64, 177, 188)
        args.overlay.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(rgb).save(args.overlay)


if __name__ == "__main__":
    main()

