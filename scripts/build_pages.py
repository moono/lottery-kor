#!/usr/bin/env python3
"""Build a self-contained static app using the server's exact statistical rules."""

import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from webapp.server import LotteryData, THEMES


def preview_options(data):
    for scope in ("all", "year"):
        for theme in THEMES:
            base = {"theme": theme, "scope": scope}
            if theme == "monthly":
                for month in range(1, 13):
                    yield {**base, "month": month}
            elif theme == "event":
                for group, event in data.events["scopes"][scope]["events"].items():
                    for phase in event["phases"]:
                        if phase != "baseline":
                            yield {**base, "event": group, "phase": phase}
            else:
                yield base


def preview_key(options):
    parts = [options["theme"], options["scope"]]
    if parts[0] == "monthly":
        parts.append(str(options["month"]))
    elif parts[0] == "event":
        parts.extend([options["event"], options["phase"]])
    return ":".join(parts)


def build(output, root=ROOT):
    data = LotteryData(root)
    output.mkdir(parents=True, exist_ok=True)
    # Explicit allowlist: never copy .env, raw mirrors, source code or Git files.
    for name in ("index.html", "styles.css", "app.js", "theme.js", "static-api.js", "hybrid.js", "favicon.svg"):
        shutil.copyfile(root / "webapp/static" / name, output / name)
    shutil.copytree(root / "webapp/static/fonts", output / "fonts", dirs_exist_ok=True)
    index = output / "index.html"
    html = index.read_text()
    marker = '<meta name="lotto-runtime" content="server" />'
    if marker not in html:
        raise ValueError("Runtime marker missing from index.html")
    index.write_text(html.replace(marker, '<meta name="lotto-runtime" content="static" />'))
    (output / ".nojekyll").touch()
    (output / "data").mkdir(exist_ok=True)

    def save(name, value):
        (output / "data" / name).write_text(
            json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")

    save("bootstrap.json", data.bootstrap())
    save("previews.json", {preview_key(o): data.cohort(o)[0] for o in preview_options(data)})
    for scope in ("all", "year"):
        save(f"hybrid-{scope}.json", data.hybrid_recipe(scope))
        for size in (2, 3, 4):
            counts = data.combination_counts(scope, size)
            ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
            save(f"combinations-{scope}-{size}.json", {
                "draw_count": len(data.scope(scope)),
                "rows": [{"numbers": c, "count": n} for c, n in ordered],
                "pair_counts": [[a, b, n] for (a, b), n in data.combination_counts(scope, 2).items()],
            })
    (output / "downloads").mkdir(exist_ok=True)
    for name in ("lotto_draws.csv", "analysis/monthly_number_statistics.csv",
                 "analysis/event_number_statistics.csv", "analysis/event_draw_memberships.csv"):
        shutil.copyfile(root / "data" / name, output / "downloads" / Path(name).name)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error("Output directory must be empty; use a new directory or remove the previous build")
    data = build(output)
    print(f"Built {len(data.draws)} draws → {output}")


if __name__ == "__main__":
    main()
