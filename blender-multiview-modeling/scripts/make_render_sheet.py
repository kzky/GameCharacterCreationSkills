"""Build a labeled five-pass sheet from render_passes.py and count_geometry.py. Requires Pillow."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

PASSES = [
    ("01 - Gray clay.png", "Gray clay"),
    ("02 - Camera normals.png", "Camera normals"),
    ("03 - Wireframe.png", "Wireframe"),
    ("04 - Base color.png", "Base color"),
    ("05 - PBR.png", "PBR"),
]


def font(size):
    for filename in ("DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(filename, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--passes", required=True, type=Path)
    parser.add_argument("--counts", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--title", help="Display name for the model")
    parser.add_argument("--detail-box", nargs=4, type=int, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"),
                        help="Add the same pixel crop below every full view.")
    args = parser.parse_args()
    report = json.loads(args.counts.read_text(encoding="utf-8-sig"))
    stats = report["totals"]
    if report["modifiers_with_different_viewport_render_settings"]:
        raise ValueError("Resolve the reported viewport/render differences and recount, or caption the two configurations separately.")
    frames = []
    for path, label in PASSES:
        with Image.open(args.passes / path) as image:
            frames.append((image.convert("RGBA"), label))
    if len({im.size for im, _ in frames}) != 1:
        raise ValueError("The passes have different frame dimensions.")
    margin, width, gutter = 44, 436, 24
    image_width, image_height = frames[0][0].size
    height = min(760, max(220, round(width * image_height / image_width)))
    details = 0
    if args.detail_box:
        left, top, right, bottom = args.detail_box
        if not (0 <= left < right <= image_width and 0 <= top < bottom <= image_height):
            parser.error("--detail-box must fall inside the source images.")
        details = min(450, max(120, round(width * (bottom - top) / (right - left))))
    sheet_width = 2 * margin + len(frames) * width + (len(frames)-1) * gutter
    sheet_height = height + 246 + (details + 36 if details else 0)
    sheet = Image.new("RGB", (sheet_width, sheet_height), "#24323a")
    d = ImageDraw.Draw(sheet)
    d.rectangle((0, 0, sheet_width, 132), fill="#f2eee6")
    d.text((margin, 17), args.title or report["collection"], fill="#16262f", font=font(39))
    caption = (f"Frame {report['frame']}     |     {stats.get('editable_faces', 0):,} editable mesh faces"
               f"     |     {stats['evaluated_faces']:,} evaluated faces"
               f"     |     {stats['evaluated_triangles']:,} evaluated triangles")
    d.text((margin, 81), caption, fill="#384d54", font=font(25))
    for i, (frame, label) in enumerate(frames):
        x = margin + i * (width + gutter)
        d.text((x, 157), label, fill="#f2eee6", font=font(28))
        d.line((x, 201, x + width, 201), fill="#74868e", width=1)
        tile = ImageOps.contain(frame, (width, height), Image.Resampling.LANCZOS)
        pos = (x + (width - tile.width)//2, 215 + (height - tile.height)//2)
        sheet.paste(tile, pos, tile.getchannel("A"))
        if details:
            y = height + 239
            d.line((x, y, x + width, y), fill="#74868e", width=1)
            closeup = ImageOps.contain(frame.crop(args.detail_box), (width, details), Image.Resampling.LANCZOS)
            pos = (x + (width - closeup.width)//2, y + 16 + (details - closeup.height)//2)
            sheet.paste(closeup, pos, closeup.getchannel("A"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(args.output)


if __name__ == "__main__":
    main()

