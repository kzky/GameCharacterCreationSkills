"""Plan caps or check companion count_geometry.py reports in LOD order."""
import argparse
import json
import re
from pathlib import Path


def limit(value):
    match = re.fullmatch(r"([0-9]+)([Kk]?)", value.strip())
    if not match or int(match[1]) < 1:
        raise argparse.ArgumentTypeError("Use positive integer limits such as 25000 or 25K.")
    return int(match[1]) * (1000 if match[2] else 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limits", type=limit, nargs="+", default=[100000, 50000, 25000])
    parser.add_argument("--metric", choices=["evaluated_faces", "editable_faces", "evaluated_triangles"],
                        default="evaluated_faces")
    parser.add_argument("--counts", type=Path, nargs="+", help="Companion JSON files, highest detail first")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    caps = sorted(set(args.limits), reverse=True)
    if args.counts and len(caps) != len(args.counts):
        parser.error("Supply one count report for each distinct limit, highest detail first.")
    levels = []
    frame = None
    previous = None
    for n, cap in enumerate(caps):
        row = {"level": f"LOD{n}", "limit": cap}
        levels.append(row)
        if not args.counts:
            continue
        path = args.counts[n]
        try:
            report = json.loads(path.read_text(encoding="utf-8-sig"))
            totals = report["totals"]
            counts = {key: totals[key] for key in ("evaluated_faces", "evaluated_triangles")}
            counts["editable_faces"] = totals.get("editable_faces", 0)
            if any(type(x) is not int or x < 0 for x in counts.values()) or min(
                    counts["evaluated_faces"], counts["evaluated_triangles"]) == 0:
                raise ValueError("Invalid subject counts")
            if type(report["frame"]) is not int or not report["collection"]:
                raise ValueError("Missing frame or collection")
            if frame is None:
                frame = report["frame"]
            actual = counts[args.metric]
            problems = []
            if report["frame"] != frame:
                problems.append("Frame mismatch")
            if report["modifiers_with_different_viewport_render_settings"]:
                problems.append("Viewport and render settings differ")
            if actual > cap:
                problems.append(f"Over cap by {actual-cap}")
            if previous is not None and actual > previous:
                problems.append("Count increased at a lower detail level")
            row.update(counts, report=str(path), frame=report["frame"], collection=report["collection"],
                       remaining=cap-actual, same_count_as_previous=(previous == actual),
                       passed=not problems, issues=problems)
            previous = actual
        except (OSError, KeyError, ValueError, TypeError, AttributeError) as exc:
            parser.error(f"{path}: {exc}")
    result = {"metric": args.metric, "levels": levels}
    if args.counts:
        result["passed"] = all(item["passed"] for item in levels)
    encoded = json.dumps(result, indent=2)
    if args.out:
        if args.counts and args.out.resolve() in {f.resolve() for f in args.counts}:
            parser.error("Output must be separate from input reports.")
        args.out.parent.mkdir(exist_ok=True, parents=True)
        args.out.write_text(encoded + "\n", encoding="utf-8")
    print(encoded)
    return 0 if result.get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
