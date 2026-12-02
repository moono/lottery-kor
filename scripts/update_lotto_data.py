#!/usr/bin/env python3
"""Fetch both mirrors, validate and rebuild in staging, then publish changed files."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import time
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import bootstrap_lotto_data as bootstrap
from scripts.build_event_statistics import build
from webapp.server import LotteryData


def fetch_with_retry(item):
    for attempt in range(3):
        try:
            return bootstrap.fetch(item)
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def expected_round(as_of):
    # Only require draws whose date has passed by at least one day.
    return max(0, (as_of - timedelta(days=1) - bootstrap.FIRST_DRAW_DATE).days // 7 + 1)


def publish(source, destination, names):
    """Replace whole files; restore earlier files if publication raises an error."""
    backups = {name: (destination / name).read_bytes() if (destination / name).exists() else None
               for name in names}
    replaced = []
    try:
        for name in names:
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(target.name + ".updating")
            try:
                temporary.write_bytes((source / name).read_bytes())
                temporary.replace(target)
                replaced.append(name)
            finally:
                temporary.unlink(missing_ok=True)
    except BaseException:
        for name in reversed(replaced):
            target = destination / name
            if backups[name] is None:
                target.unlink()
            else:
                target.write_bytes(backups[name])
        raise


def update(root=ROOT, as_of=None, fetcher=fetch_with_retry, rebuild=build):
    as_of = as_of or datetime.now(ZoneInfo("Asia/Seoul")).date()
    with ThreadPoolExecutor(max_workers=2) as pool:
        fetched = list(pool.map(fetcher, bootstrap.SOURCES.items()))
    rows, artifacts = bootstrap.build_artifacts(fetched)
    saved = json.loads((root / "data/lotto_draws.json").read_text())
    if len(rows) < len(saved):
        raise ValueError("Source regression: refusing to remove saved draws")
    if rows[-1]["draw_no"] < expected_round(as_of):
        raise ValueError(f"Sources are stale: expected at least round {expected_round(as_of)}")
    if date.fromisoformat(rows[-1]["draw_date"]) > as_of:
        raise ValueError("Source contains future draws")
    immutable = ["draw_no", "draw_date", "bonus_number"] + [f"number_{i}" for i in range(1, 7)]
    for old, new in zip(saved, rows):
        if any(old[key] != new[key] for key in immutable):
            raise ValueError(f"Historical winning numbers changed: {old['draw_no']}; manual review required")
    calendar_meta = json.loads((root / "data/events/calendar_metadata.json").read_text())
    if as_of.year > calendar_meta["calendar_years"][1]:
        raise ValueError("Public holiday calendar expired; extend the reviewed calendar before updating")
    analysis_meta = json.loads((root / "data/analysis/event_statistics_metadata.json").read_text())
    dependencies_changed = any(
        analysis_meta.get(key) != hashlib.sha256((root / name).read_bytes()).hexdigest()
        for key, name in [
            ("source_draws_sha256", "data/lotto_draws.json"),
            ("source_calendar_sha256", "data/events/kr_public_holidays.csv"),
            ("source_elections_sha256", "data/events/elections.csv"),
        ]
    )
    result = {"status": "unchanged", "changed": False, "draw_count": len(rows),
              "last_draw": rows[-1]["draw_no"], "as_of": as_of.isoformat()}
    if rows == saved and not dependencies_changed:
        return result
    with TemporaryDirectory(prefix="lottery-update-") as temporary:
        staging = Path(temporary)
        shutil.copytree(root / "data", staging / "data")
        # A calendar-only change must not rewrite the draw provenance timestamp.
        if rows != saved:
            for name, body in artifacts.items():
                (staging / "data" / name).parent.mkdir(parents=True, exist_ok=True)
                (staging / "data" / name).write_bytes(body)
        rebuild(staging, as_of)
        data = LotteryData(staging)
        if len(data.scope("all")) != len(rows):
            raise ValueError("Rebuilt statistics omit saved draws")
        changed = sorted(str(p.relative_to(staging / "data"))
                         for p in (staging / "data").rglob("*") if p.is_file()
                         and (not (root / "data" / p.relative_to(staging / "data")).exists()
                              or p.read_bytes() != (root / "data" / p.relative_to(staging / "data")).read_bytes()))
        publish(staging / "data", root / "data", changed)
        result.update(status="updated", changed=True, files=changed)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat)
    parser.add_argument("--report", type=Path, help="Write a machine-readable run result (not tracked)")
    args = parser.parse_args()
    # A per-checkout advisory lock also covers local scheduled/manual overlap.
    lock_id = hashlib.sha256(str(ROOT).encode()).hexdigest()[:16]
    with open(f"/tmp/lottery-update-{lock_id}.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            result = update(as_of=args.as_of)
        except Exception as exc:
            result = {"status": "failed", "changed": False, "error": str(exc)}
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_bytes(bootstrap.json_bytes(result))
        print(json.dumps(result, ensure_ascii=False))
        if result["status"] == "failed":
            raise SystemExit(1)
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as output:
                output.write(f"changed={str(result['changed']).lower()}\n")


if __name__ == "__main__":
    main()
