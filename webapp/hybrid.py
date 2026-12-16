"""Descriptive hybrid sampling. Scores are preferences, never win probabilities."""

from collections import Counter
import csv
from datetime import date, timedelta
from itertools import combinations
import json
from math import comb, prod

LABEL = "I'm feeling lucky"
NOTICE = "통계 점수는 과거 기록에 맞는 정도이며 당첨 확률이 아닙니다."
POINT_DENOMINATOR = 6_000_000


def seasonal_distance(first, second):
    # A leap reference year preserves February 29 and wraps December/January.
    distance = abs((first.replace(year=2000) - second.replace(year=2000)).days)
    return min(distance, 366 - distance)


def event_context(data, target):
    folder = data.root / "data/events"
    metadata = json.loads((folder / "calendar_metadata.json").read_text())
    if not metadata["calendar_years"][0] <= target.year <= metadata["calendar_years"][1]:
        return [], "기준 추첨일이 검토된 달력 범위 밖이어서 행사 통계를 제외합니다."
    periods = json.loads((folder / "holiday_periods.json").read_text())
    with (folder / "elections.csv").open(encoding="utf-8-sig", newline="") as handle:
        periods += [{"start": r["date"], "end": r["date"], "name": r["name"],
                     "groups": [r["event_type"]]} for r in csv.DictReader(handle)]
    contexts = []
    for event in periods:
        start, end = date.fromisoformat(event["start"]), date.fromisoformat(event["end"])
        if start <= target <= end:
            phase = "during"
        elif 0 < (start - target).days <= 7:
            phase = "before"
        elif 0 < (target - end).days <= 7:
            phase = "after"
        else:
            continue
        # A named holiday is one context, not three votes for overlapping groups.
        group = next(g for g in ("seollal", "chuseok", "presidential", "assembly", "local",
                                "long_breaks", "all_holidays") if g in event["groups"])
        contexts.append({"group": group, "phase": phase, "name": event["name"],
                         "group_label": data.events["groups"][group]})
    return contexts, "" if contexts else "기준 추첨일에 해당하는 행사 전후 조건이 없어 행사 통계를 제외합니다."


def build_recipe(data, scope):
    rows = data.scope(scope)
    target = date.fromisoformat(data.draws[-1]["draw_date"]) + timedelta(days=7)
    counts = Counter(n for row in rows for n in row["numbers"])
    components, seen_cohorts = [], set()

    def add_numbers(key, label, budget, cohort, reason=""):
        ids = frozenset(r["draw_no"] for r in cohort)
        n = len(ids)
        duplicate = n > 0 and ids in seen_cohorts
        if n:
            seen_cohorts.add(ids)
        frequency = Counter(number for r in cohort for number in r["numbers"])
        # 20 uniform pseudo-draws smooth sparse cohorts. Scores lie in [0, 1000].
        scores = [round(1000 * (frequency[i] * 45 + 120) /
                        (frequency[i] * 45 + 120 + (n + 20) * 6)) for i in range(1, 46)]
        raw_weight = budget * n * 100 // (n + 30) if n and not duplicate else 0
        components.append({"key": key, "label": label, "kind": "number", "draw_count": n,
                           "raw_weight": raw_weight, "scores": scores,
                           "reason": "다른 항목과 추첨 목록이 같아 중복 반영하지 않습니다." if duplicate
                           else reason if not n else ""})

    add_numbers("base", "선택 기간 번호 빈도", 15, rows)
    recent_ids = set(data.events["scopes"]["year"]["baseline"]["draw_numbers"])
    add_numbers("recent", "최근 1년 빈도", 20, [r for r in rows if r["draw_no"] in recent_ids])
    add_numbers("month", f"{target.month}월 빈도", 12,
                [r for r in rows if int(r["draw_date"][5:7]) == target.month], "해당 월의 추첨이 없습니다.")
    add_numbers("season", "연중 같은 시기 ±28일", 8,
                [r for r in rows if seasonal_distance(date.fromisoformat(r["draw_date"]), target) <= 28])
    contexts, event_reason = event_context(data, target)
    event_ids = set()
    for context in contexts:
        phases = data.events["scopes"][scope]["events"][context["group"]]["phases"]
        event_ids.update(phases.get(context["phase"], {}).get("draw_numbers", []))
    add_numbers("event", "명절·공휴일·선거", 15,
                [r for r in rows if r["draw_no"] in event_ids], event_reason or "행사 조건의 과거 표본이 없습니다.")
    for key, field, label in [("sales", "sold_games_derived", "판매량 상위 25%"),
                              ("prize", "rank_1_prize_krw", "당첨금 상위 25%")]:
        usable = sorted((r for r in rows if r[field] is not None), key=lambda r: r[field], reverse=True)
        cutoff = usable[(len(usable) + 3) // 4 - 1][field] if usable else None
        add_numbers(key, label, 4, [r for r in usable if r[field] >= cutoff], "금액 표본이 없습니다.")
    for size, budget in [(2, 12), (3, 7), (4, 3)]:
        observed = data.combination_counts(scope, size)
        scores = {}
        for numbers, frequency in observed.items():
            if frequency < 2:
                continue
            # Approximate frequency-adjusted reference; not a fitted probability model.
            expected = len(rows) * comb(6, size) / comb(45, size)
            expected *= prod((counts[n] + 20 * 6 / 45) / ((len(rows) + 20) * 6 / 45) for n in numbers)
            score = max(0, round(1000 * (frequency - expected) / (frequency + expected + 4)))
            if score:
                scores[",".join(map(str, numbers))] = score
        components.append({"key": f"combo{size}", "label": f"{size}개 반복 조합", "kind": "combination",
                           "size": size, "draw_count": len(rows), "scores": scores,
                           "raw_weight": budget * len(rows) * 100 // (len(rows) + 30) if scores else 0,
                           "reason": "" if scores else "보정 후 반영할 반복 조합이 없습니다."})
    total = sum(c["raw_weight"] for c in components)
    for c in components:
        c["weight"] = c["raw_weight"] * 10000 // total if total else 0
    if total:
        remaining = 10000 - sum(c["weight"] for c in components)
        for c in sorted(components, key=lambda c: c["raw_weight"] * 10000 % total, reverse=True)[:remaining]:
            c["weight"] += 1
    number_weights = [1000 + sum(c["weight"] * c["scores"][i] for c in components
                                if c["kind"] == "number") // 1000 for i in range(45)]
    reason = "" if rows and total else "이 조건에 해당하는 추첨이 없습니다."
    notes = ["비중은 표본 수에 따라 조정하며, 동일한 추첨 목록은 한 번만 반영합니다.",
             "다빈도 방향의 종합 생성입니다. 금액 자료는 공식 대조가 완료되지 않았습니다.", NOTICE]
    if event_reason:
        notes.append(event_reason)
    preview = {"theme": "hybrid", "label": LABEL, "scope": scope, "draw_count": len(rows),
               "period_start": min((r["draw_date"] for r in rows), default=None),
               "period_end": max((r["draw_date"] for r in rows), default=None),
               "counts": [counts[n] for n in range(1, 46)], "can_generate": not reason, "reason": reason,
               "target_date": target.isoformat(), "event_contexts": contexts,
               "method": "기간·최근·월·시기·행사·금액과 2·3·4개 조합을 함께 평가하고, 점수를 가중치로 무작위 선택합니다.",
               "notes": notes,
               "components": [{k: c[k] for k in ("key", "label", "weight", "draw_count", "reason")} for c in components]}
    return {"preview": preview, "number_weights": number_weights, "components": components}


def score_set(recipe, numbers):
    contributions, total = [], 0
    for c in recipe["components"]:
        if not c["weight"]:
            continue
        values = ([c["scores"][n - 1] for n in numbers] if c["kind"] == "number" else
                  [c["scores"].get(",".join(map(str, group)), 0) for group in combinations(numbers, c["size"])])
        numerator = c["weight"] * sum(values) * (60 // len(values))
        total += numerator
        points = ((numerator * 100 + POINT_DENOMINATOR // 2) // POINT_DENOMINATOR) / 100
        contributions.append({"key": c["key"], "label": c["label"], "points": points})
    score = ((total * 100 + POINT_DENOMINATOR // 2) // POINT_DENOMINATOR) / 100
    return {"score": score, "contributions": contributions, "sampling_weight": 1000 + total // 60000}


def generate_sets(recipe, count, rng):
    def choose(items, weights):
        ticket = rng.randrange(sum(weights))
        for item, weight in zip(items, weights):
            ticket -= weight
            if ticket < 0:
                return item
        raise ValueError("Invalid sampling weights")

    pool, seen = [], set()
    pool_size = max(240, count * 8)
    for _ in range(pool_size * 100):
        chosen = set()
        while len(chosen) < 6:
            available = [n for n in range(1, 46) if n not in chosen]
            chosen.add(choose(available, [recipe["number_weights"][n - 1] for n in available]))
        numbers = tuple(sorted(chosen))
        if numbers not in seen:
            seen.add(numbers)
            pool.append({"numbers": numbers, "anchor": (), **score_set(recipe, numbers)})
        if len(pool) == pool_size:
            break
    if len(pool) < count:
        raise ValueError("중복 없는 후보를 충분히 만들지 못했습니다.")
    result = []
    for _ in range(count):
        index = choose(list(range(len(pool))), [r["sampling_weight"] for r in pool])
        selected = pool.pop(index)
        selected.pop("sampling_weight")
        result.append(selected)
    return result
