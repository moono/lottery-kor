#!/usr/bin/env python3
"""Download, cross-check, and save the initial Korean Lotto 6/45 dataset."""

import csv
import hashlib
import io
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "lotto_data": "https://papaya5rhw1984.github.io/lotto-data/all.json",
    "project_l": "https://raw.githubusercontent.com/youngeun9100/project-l-data/main/data/winning_numbers.json",
}
PRICE_SOURCE = "https://m.korea.kr/news/policyNewsView.do?newsId=60009911"
FIRST_DRAW_DATE = date(2002, 12, 7)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonnegative_integer(value, label):
    require(type(value) is int and value >= 0, f"Invalid {label}: {value!r}")
    return value


def fetch(item):
    name, url = item
    request = Request(url, headers={"User-Agent": "lottery-kor-bootstrap/1.0"})
    with urlopen(request, timeout=30) as response:
        raw = response.read(5_000_001)
        require(len(raw) <= 5_000_000, f"Unexpectedly large response: {url}")
        metadata = {
            "url": url,
            "final_url": response.url,
            "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
            "http_status": response.status,
            "etag": response.headers.get("ETag"),
            "last_modified": response.headers.get("Last-Modified"),
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "raw_file": f"raw/{name}.json",
        }
    return name, raw, json.loads(raw), metadata


def normalize(primary, reference):
    require(isinstance(primary, list) and primary, "Primary dataset is empty")
    reference_rows = reference["draws"]
    require(len(primary) == len(reference_rows), "Source lengths differ")
    require(reference["latestDraw"] == len(reference_rows), "Invalid latestDraw")
    require(
        reference["latestDrawDate"] == reference_rows[-1]["date"],
        "Invalid latestDrawDate",
    )
    rows = []
    missing_prizes = []
    for expected, (raw, other) in enumerate(zip(primary, reference_rows), start=1):
        draw_no = raw["draw_no"]
        require(type(draw_no) is int and draw_no == expected, "Draw gap or duplicate")
        require(other["draw"] == draw_no, f"Reference draw mismatch: {draw_no}")
        draw_date = date.fromisoformat(raw["date"][:10])
        require(
            draw_date == FIRST_DRAW_DATE + timedelta(weeks=draw_no - 1),
            f"Unexpected draw date: {draw_no}",
        )
        numbers, bonus = raw["numbers"], raw["bonus_no"]
        require(
            isinstance(numbers, list)
            and len(numbers) == 6
            and all(type(n) is int and 1 <= n <= 45 for n in numbers)
            and len(set(numbers)) == 6,
            f"Invalid winning numbers: {draw_no}",
        )
        require(
            type(bonus) is int and 1 <= bonus <= 45 and bonus not in numbers,
            f"Invalid bonus: {draw_no}",
        )
        require(
            draw_date.isoformat() == other["date"]
            and sorted(numbers) == sorted(other["numbers"])
            and bonus == other["bonus"],
            f"Source disagreement: {draw_no}",
        )
        sales = nonnegative_integer(raw["total_sales_amount"], "sales amount")
        price = 2000 if draw_no < 88 else 1000
        require(sales > 0 and sales % price == 0, f"Invalid sales amount: {draw_no}")
        row = {"draw_no": draw_no, "draw_date": draw_date.isoformat()}
        row.update({f"number_{i}": n for i, n in enumerate(sorted(numbers), 1)})
        row.update({
            "bonus_number": bonus,
            "sales_amount_krw": sales,
            "game_price_krw": price,
            "sold_games_derived": sales // price,
        })
        divisions = raw["divisions"]
        require(len(divisions) == 5, f"Expected five prize ranks: {draw_no}")
        for rank, division in enumerate(divisions, 1):
            missing_fields = []
            for source_key, suffix in (("winners", "winners"), ("prize", "prize_krw")):
                value = division.get(source_key)
                if value is None:
                    missing_fields.append(source_key)
                else:
                    nonnegative_integer(value, f"draw {draw_no} rank {rank} {source_key}")
                row[f"rank_{rank}_{suffix}"] = value
            if missing_fields:
                missing_prizes.append({
                    "draw_no": draw_no, "rank": rank, "missing_fields": missing_fields,
                })
        methods = raw.get("winners_combination", {})
        require(set(methods) <= {"auto", "semi_auto", "manual"}, "Unknown selection method")
        for method in ("auto", "semi_auto", "manual"):
            value = methods.get(method)
            if value is not None:
                nonnegative_integer(value, f"draw {draw_no} {method}")
            row[f"rank_1_{method}_winners"] = value
        if methods and row["rank_1_winners"] is not None:
            require(
                sum(methods.values()) <= row["rank_1_winners"],
                f"Selection counts exceed first-prize winners: {draw_no}",
            )
            if len(methods) == 3:
                require(sum(methods.values()) == row["rank_1_winners"],
                        f"Selection count mismatch: {draw_no}")
        rows.append(row)
    return rows, missing_prizes


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def build_artifacts(fetched):
    """Prepare a validated snapshot in memory, without touching saved data."""
    documents = {name: parsed for name, _, parsed, _ in fetched}
    rows, missing_prizes = normalize(documents["lotto_data"], documents["project_l"])
    csv_buffer = io.StringIO(newline="")
    writer = csv.DictWriter(csv_buffer, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    artifacts = {f"raw/{name}.json": raw for name, raw, _, _ in fetched}
    artifacts["lotto_draws.csv"] = csv_buffer.getvalue().encode("utf-8-sig")
    artifacts["lotto_draws.json"] = json_bytes(rows)
    metadata = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "draw_timezone": "Asia/Seoul",
        "draw_count": len(rows),
        "first_draw": rows[0]["draw_no"],
        "last_draw": rows[-1]["draw_no"],
        "first_draw_date": rows[0]["draw_date"],
        "last_draw_date": rows[-1]["draw_date"],
        "sources": {name: meta for name, _, _, meta in fetched},
        "official_results_url": "https://www.dhlottery.co.kr/lt645/result",
        "official_data_verified": False,
        "monetary_data_cross_checked": False,
        "source_collection_independence_verified": False,
        "sales_volume_derivation": {
            "formula": "sold_games_derived = sales_amount_krw / game_price_krw",
            "unit": "games (six-number selections), not physical tickets or buyers",
            "price_rules": [
                {"first_draw": 1, "last_draw": 87, "price_krw": 2000},
                {"first_draw": 88, "last_draw": None, "price_krw": 1000},
            ],
            "price_change_source": PRICE_SOURCE,
            "price_change_effective_date": "2004-08-01",
        },
        "validation": {
            "continuous_draw_numbers": True,
            "weekly_draw_dates": True,
            "valid_numbers_and_bonus": True,
            "matched_number_and_date_rows": len(rows),
            "missing_sales_amount_rows": 0,
            "sales_exactly_divisible_by_game_price": True,
            "missing_prize_entries_count": len(missing_prizes),
            "missing_prize_entries": missing_prizes,
            "null_counts_by_column": {
                key: sum(row[key] is None for row in rows) for key in rows[0]
            },
        },
        "missing_value_policy": "Preserve missing source fields as JSON null / CSV empty; do not infer zero.",
        "files": {
            name: {"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
            for name, body in artifacts.items()
        },
    }
    artifacts["metadata.json"] = json_bytes(metadata)
    return rows, artifacts


def main():
    with ThreadPoolExecutor(max_workers=2) as pool:
        fetched = list(pool.map(fetch, SOURCES.items()))
    rows, artifacts = build_artifacts(fetched)
    output = ROOT / "data"
    output.mkdir(parents=True, exist_ok=True)
    # Download and validate everything before replacing any saved snapshot.
    with TemporaryDirectory(prefix=".bootstrap-", dir=output) as temporary:
        staging = Path(temporary)
        for name, body in artifacts.items():
            target = staging / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
        for name in artifacts:
            target = output / name
            target.parent.mkdir(parents=True, exist_ok=True)
            (staging / name).replace(target)
    print(f"Saved {len(rows)} draws ({rows[0]['draw_date']} to {rows[-1]['draw_date']}) to {output}")
    print(f"Number/date cross-check: {len(rows)} matched")


if __name__ == "__main__":
    main()
