#!/usr/bin/env python3
"""Build descriptive month/holiday/election statistics from saved local inputs."""

import argparse
import csv
import hashlib
import json
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
DAY = timedelta(days=1)
GROUPS = {
    "all_holidays": "전체 공휴일 전후",
    "long_breaks": "3일 이상 연휴 전후",
    "seollal": "설날 연휴 전후",
    "chuseok": "추석 연휴 전후",
    "elections": "전체 전국 선거 전후",
    "presidential": "대통령선거 전후",
    "assembly": "국회의원선거 전후",
    "local": "전국동시지방선거 전후",
}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def make_holiday_periods(calendar):
    """Merge adjacent weekends/public holidays; omit ordinary weekends."""
    cursor, stop = min(calendar), max(calendar)
    while (cursor - DAY).weekday() >= 5:
        cursor -= DAY
    while (stop + DAY).weekday() >= 5:
        stop += DAY
    periods = []
    while cursor <= stop:
        if cursor not in calendar and cursor.weekday() < 5:
            cursor += DAY
            continue
        first = cursor
        names = set()
        named_dates = []
        while cursor <= stop and (cursor in calendar or cursor.weekday() >= 5):
            if cursor in calendar:
                names.update(calendar[cursor].split("; "))
                named_dates.append(cursor.isoformat())
            cursor += DAY
        if not names:
            continue
        last = cursor - DAY
        groups = ["all_holidays"]
        if (last - first).days >= 2:
            groups.append("long_breaks")
        if any("설날" in name for name in names):
            groups.append("seollal")
        if any("추석" in name for name in names):
            groups.append("chuseok")
        periods.append({
            "event_id": f"holiday-{first.isoformat()}", "start": first.isoformat(),
            "end": last.isoformat(), "name": " / ".join(sorted(names)),
            "groups": groups, "named_holiday_dates": named_dates,
        })
    return periods


def summarize(draw_numbers, by_round):
    identifiers = sorted(set(draw_numbers))
    counts = Counter(number for draw_no in identifiers for number in by_round[draw_no]["numbers"])
    n = len(identifiers)
    if sum(counts.values()) != 6 * n:
        raise ValueError("Unexpected six-number total")
    return {
        "draw_count": n, "draw_numbers": identifiers,
        "number_counts": [counts[number] for number in range(1, 46)],
        "number_rates": [counts[number] / n if n else None for number in range(1, 46)],
    }


def check_period_examples(periods):
    for first, last, group in [
        ("2017-09-30", "2017-10-09", "chuseok"),
        ("2023-09-28", "2023-10-03", "chuseok"),
        ("2025-01-25", "2025-01-30", "seollal"),
        ("2025-10-03", "2025-10-09", "chuseok"),
        ("2026-02-14", "2026-02-18", "seollal"),
        ("2026-09-24", "2026-09-27", "chuseok"),
    ]:
        if not any(p["start"] == first and p["end"] == last and group in p["groups"] for p in periods):
            raise ValueError(f"Unexpected holiday boundary: {first}~{last}")


def build(root, as_of):
    source = root / "data/lotto_draws.json"
    raw = json.loads(source.read_text(encoding="utf-8"))
    draws = [{"round": r["draw_no"], "date": date.fromisoformat(r["draw_date"]),
              "numbers": [r[f"number_{i}"] for i in range(1, 7)]} for r in raw]
    if any(len(set(r["numbers"])) != 6 or any(n < 1 or n > 45 for n in r["numbers"]) for r in draws):
        raise ValueError("Invalid winning numbers")
    if [r["round"] for r in draws] != list(range(1, len(draws) + 1)):
        raise ValueError("Draw sequence has gaps or duplicates")
    calendar_path = root / "data/events/kr_public_holidays.csv"
    calendar_meta = json.loads((root / "data/events/calendar_metadata.json").read_text())
    if as_of.year > calendar_meta["calendar_years"][1]:
        raise ValueError("Public holiday calendar has expired; update the reviewed calendar first.")
    calendar = {date.fromisoformat(r["date"]): r["name"] for r in read_csv(calendar_path)}
    periods = make_holiday_periods(calendar)
    check_period_examples(periods)
    elections = [{
        "event_id": f"election-{r['date']}", "start": r["date"], "end": r["date"],
        "name": r["name"], "groups": ["elections", r["event_type"]],
    } for r in read_csv(root / "data/events/elections.csv")]
    by_round = {r["round"]: r for r in draws}
    draw_dates = [r["date"] for r in draws]
    events = periods + elections
    # Pair each event with the nearest strictly preceding/following draw in the full dataset.
    joined = []
    for event in events:
        first, last = date.fromisoformat(event["start"]), date.fromisoformat(event["end"])
        before_idx = bisect_left(draw_dates, first) - 1
        after_idx = bisect_right(draw_dates, last)
        if before_idx < 0 or after_idx >= len(draws):
            continue
        if (first - draw_dates[before_idx]).days > 7 or (draw_dates[after_idx] - last).days > 7:
            raise ValueError("Nearest event draw is too far away")
        during = draws[before_idx + 1:after_idx]
        joined.append({**event, "before": [draws[before_idx]["round"]],
                       "during": [r["round"] for r in during],
                       "after": [draws[after_idx]["round"]]})
    try:
        recent_start = as_of.replace(year=as_of.year - 1)
    except ValueError:
        recent_start = as_of.replace(year=as_of.year - 1, day=28)
    scopes = {
        "all": (draws[0]["date"], as_of, "전체 이력"),
        "year": (recent_start, as_of, "최근 1년"),
    }
    result = {"as_of": as_of.isoformat(), "groups": GROUPS, "scopes": {}}
    monthly_csv, event_csv, memberships = [], [], []
    for scope, (first, last, label) in scopes.items():
        included = [r for r in draws if first <= r["date"] <= last]
        allowed = {r["round"] for r in included}
        if not included:
            raise ValueError(f"No draws in scope: {scope}")
        baseline = summarize(allowed, by_round)
        monthly = []
        for month in range(1, 13):
            summary = summarize((r["round"] for r in included if r["date"].month == month), by_round)
            monthly.append({"month": month, **summary})
            for number in range(1, 46):
                monthly_csv.append({"scope": scope, "month": month, "number": number,
                                    "appearances": summary["number_counts"][number - 1],
                                    "draw_count": summary["draw_count"],
                                    "appearance_rate": summary["number_rates"][number - 1]})
        group_results = {}
        for group, group_label in GROUPS.items():
            # Require both before/after draws inside the selected scope (paired events only).
            eligible = [e for e in joined if group in e["groups"]
                        and set(e["before"] + e["after"]) <= allowed
                        and first <= date.fromisoformat(e["start"])
                        and date.fromisoformat(e["end"]) <= last]
            phases = ("before", "after") if group in {"elections", "presidential", "assembly", "local"} else ("before", "during", "after")
            summaries = {}
            for phase in phases:
                identifiers = {n for e in eligible for n in e[phase] if n in allowed}
                summaries[phase] = summarize(identifiers, by_round)
                for e in eligible:
                    for n in e[phase]:
                        if n in allowed:
                            memberships.append({"scope": scope, "group": group, "event_id": e["event_id"],
                                                "event_name": e["name"], "event_start": e["start"],
                                                "event_end": e["end"], "phase": phase, "draw_no": n,
                                                "draw_date": by_round[n]["date"].isoformat()})
            summaries["baseline"] = baseline
            for phase, summary in summaries.items():
                for number in range(1, 46):
                    event_csv.append({"scope": scope, "group": group, "phase": phase, "number": number,
                                      "event_count": len(eligible), "appearances": summary["number_counts"][number - 1],
                                      "draw_count": summary["draw_count"], "appearance_rate": summary["number_rates"][number - 1]})
            group_results[group] = {"label": group_label, "event_count": len(eligible),
                                    "event_ids": [e["event_id"] for e in eligible], "phases": summaries}
        result["scopes"][scope] = {
            "label": label, "period_start": first.isoformat(), "period_end": last.isoformat(),
            "actual_start": included[0]["date"].isoformat(), "actual_end": included[-1]["date"].isoformat(),
            "baseline": baseline, "monthly": monthly, "events": group_results,
        }
    destination = root / "data/analysis"
    destination.mkdir(parents=True, exist_ok=True)
    for filename, table in [("monthly_number_statistics.csv", monthly_csv),
                            ("event_number_statistics.csv", event_csv),
                            ("event_draw_memberships.csv", memberships)]:
        write_csv(destination / filename, list(table[0]), table)
    (destination / "event_statistics.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (root / "data/events/holiday_periods.json").write_text(
        json.dumps(periods, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    metadata = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(), "as_of": as_of.isoformat(),
        "source_draws_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "source_calendar_sha256": hashlib.sha256(calendar_path.read_bytes()).hexdigest(),
        "source_elections_sha256": hashlib.sha256((root / "data/events/elections.csv").read_bytes()).hexdigest(),
        "bonus_included": False,
        "rate_definition": "number of distinct draws containing this number / number of distinct draws in the cohort",
        "holiday_period_definition": "Consecutive named public holidays and adjacent Saturday/Sunday days; ordinary weekends alone excluded. Five-day-week comparison convention applied uniformly to all years, not a claim about historical work schedules.",
        "event_window_definition": "One nearest draw strictly before the start; all draws within the period; one nearest draw strictly after the end. Both before/after draws must be in the scope.",
        "election_scope": "Presidential, National Assembly and nationwide local elections; excludes by-elections and early voting dates.",
        "deduplication": "Within each group/phase, count every draw once even if linked to several events.",
        "overlap": "Groups and phases can overlap; they are not independent samples and must not be added together.",
        "zero_sample_policy": "Zero eligible draws gives null rates, not 0%.",
        "small_sample_display_threshold": 10,
        "interpretation": "Descriptive exploration only. No causal attribution, predictive claim or statistical significance test.",
        "output_rows": {"monthly": len(monthly_csv), "events": len(event_csv), "memberships": len(memberships)},
    }
    (destination / "event_statistics_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for key, scope in result["scopes"].items():
        print(key, "draws", scope["baseline"]["draw_count"], "monthly n", [m["draw_count"] for m in scope["monthly"]])
        for group in ["seollal", "chuseok", "elections", "presidential", "assembly", "local"]:
            event = scope["events"][group]
            print(group, "events", event["event_count"], "cohorts",
                  {p: s["draw_count"] for p, s in event["phases"].items() if p != "baseline"})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--as-of", type=date.fromisoformat,
                        default=datetime.now(ZoneInfo("Asia/Seoul")).date())
    args = parser.parse_args()
    build(ROOT, args.as_of)


if __name__ == "__main__":
    main()
