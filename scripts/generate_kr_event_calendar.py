#!/usr/bin/env python3
"""Generate a versioned KR public-holiday snapshot, with official spot checks."""

import csv
import hashlib
import json
from datetime import date, datetime, timezone
from pathlib import Path

import holidays

ROOT = Path(__file__).resolve().parents[1]


def main():
    if holidays.__version__ != "0.110":
        raise RuntimeError("Install the pinned requirements-events.txt dependencies")
    calendar = holidays.country_holidays(
        "KR", years=range(2002, 2028), language="ko", categories=("public",), observed=True
    )
    # Dates checked against KASI calendar information and government announcements.
    checks = {
        "2025-01-27": "임시공휴일", "2025-01-28": "설날 전날",
        "2025-01-29": "설날", "2025-01-30": "설날 다음날",
        "2025-10-05": "추석 전날", "2025-10-06": "추석",
        "2025-10-07": "추석 다음날", "2025-10-08": "추석 대체 휴일",
        "2026-02-16": "설날 전날", "2026-02-17": "설날",
        "2026-02-18": "설날 다음날", "2026-09-24": "추석 전날",
        "2026-09-25": "추석", "2026-09-26": "추석 다음날",
        "2026-05-01": "노동절", "2026-07-17": "제헌절",
        "2023-10-02": "임시공휴일",
    }
    for day, name in checks.items():
        if name not in calendar.get(date.fromisoformat(day), ""):
            raise ValueError(f"Calendar check failed: {day}, {name}")
    if date(2025, 5, 1) in calendar or date(2025, 7, 17) in calendar:
        raise ValueError("2026 holiday changes incorrectly applied to 2025")
    event_dir = ROOT / "data/events"
    event_dir.mkdir(parents=True, exist_ok=True)
    with (event_dir / "elections.csv").open(encoding="utf-8", newline="") as handle:
        elections = list(csv.DictReader(handle))
    actual_elections = {
        d.isoformat() for d, name in calendar.items()
        if "선거" in name and date(2002, 12, 7) <= d <= date(2026, 11, 28)
    }
    if actual_elections != {r["date"] for r in elections}:
        raise ValueError("Election calendar disagrees with official event list")
    target = event_dir / "kr_public_holidays.csv"
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["date", "name", "calendar_provider", "provider_version"])
        writer.writerows((d.isoformat(), name, "holidays", holidays.__version__)
                         for d, name in sorted(calendar.items()))
    metadata = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "calendar_provider": "holidays", "version": holidays.__version__,
        "calendar_documentation": "https://holidays.readthedocs.io/en/latest/auto_gen_docs/south_korea/",
        "calendar_years": [2002, 2027], "holiday_date_count": len(calendar),
        "category": "public", "observed": True,
        "official_api_download": False, "all_dates_individually_officially_verified": False,
        "official_spot_checks": checks,
        "official_election_dates_verified": len(elections),
        "official_sources": {
            "kasi_2025": "https://astro.kasi.re.kr/kor/life/post/calendarData?search_year=2025",
            "kasi_2026": "https://www.kasi.re.kr/publication/post/newsMaterial/32031?cPage=3",
            "temporary_2025_01_27": "https://www.korea.kr/news/policyNewsView.do?newsId=148938953",
            "temporary_2023_10_02": "https://www.korea.kr/briefing/stateCouncilView.do?newsId=148919801",
            "holiday_changes_2026": "https://m.korea.kr/briefing/pressReleaseView.do?newsId=156768474",
            "elections_through_2025": "https://www.index.go.kr/unity/potal/main/EachDtlPageDetail.do?idx_cd=1747",
            "election_2026": "https://www.korea.kr/news/policyNewsView.do?newsId=148963711",
            "kasi_api_reference": "https://www.data.go.kr/data/15012690/openapi.do",
        },
        "calendar_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "note": "Rule-generated calendar; official spot checks and all 18 in-range national election dates checked. Not an official API extract.",
    }
    (event_dir / "calendar_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Saved {len(calendar)} holiday dates; checked {len(elections)} national elections")


if __name__ == "__main__":
    main()
