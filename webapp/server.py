"""Run with python3 -m webapp.server. No third-party runtime dependencies."""

import argparse
import json
import logging
import secrets
from collections import Counter
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import combinations
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from webapp.hybrid import build_recipe, generate_sets

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "webapp/static"
THEMES = {
    "hybrid": "I'm feeling lucky",
    "random": "완전 무작위", "frequent": "자주 나온 번호", "rare": "적게 나온 번호",
    "recent": "최근 1년", "pair": "함께 나온 두 번호", "triple": "함께 나온 세 번호",
    "monthly": "월별 번호", "event": "명절·공휴일·선거",
    "sales": "판매량이 높았던 회차", "prize": "1등 당첨금이 높았던 회차",
}
PHASES = {"before": "직전", "during": "기간 중", "after": "직후"}
ELECTIONS = {"elections", "presidential", "assembly", "local"}


class InputError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def integer(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise InputError(f"{name}: {low}~{high} 사이 정수를 입력해 주세요.")
    try:
        parsed = int(value)
    except (ValueError, TypeError):
        raise InputError(f"{name}: 정수를 입력해 주세요.") from None
    if not low <= parsed <= high:
        raise InputError(f"{name}: {low}~{high} 사이 정수를 입력해 주세요.")
    return parsed


class LotteryData:
    def __init__(self, root=ROOT):
        self.root = root
        self.draws = json.loads((root / "data/lotto_draws.json").read_text())
        for row in self.draws:
            row["numbers"] = [row[f"number_{i}"] for i in range(1, 7)]
        self.by_round = {r["draw_no"]: r for r in self.draws}
        self.events = json.loads((root / "data/analysis/event_statistics.json").read_text())
        self.metadata = json.loads((root / "data/metadata.json").read_text())
        for scope in self.events["scopes"].values():
            if not set(scope["baseline"]["draw_numbers"]) <= self.by_round.keys():
                raise ValueError("Event statistics refer to missing draws; rebuild statistics.")

    def scope(self, name):
        if name not in {"all", "year"}:
            raise InputError("분석 기간이 올바르지 않습니다.")
        return [self.by_round[n] for n in self.events["scopes"][name]["baseline"]["draw_numbers"]]

    @lru_cache(maxsize=2)
    def hybrid_recipe(self, scope):
        return build_recipe(self, scope)

    @lru_cache(maxsize=32)
    def combination_counts(self, scope, size):
        return Counter(c for r in self.scope(scope) for c in combinations(r["numbers"], size))

    def combination_result(self, query):
        scope = query.get("scope", "all")
        size = integer(query.get("size", 2), "조합 크기", 2, 4)
        minimum = integer(query.get("min_count", 2), "최소 출현", 1, len(self.draws))
        limit = integer(query.get("limit", 20), "표시 개수", 5, 100)
        counts = self.combination_counts(scope, size)
        ordered = sorted(((c, n) for c, n in counts.items() if n >= minimum), key=lambda item: (-item[1], item[0]))
        base = len(self.scope(scope))
        return {"scope": scope, "size": size, "draw_count": base,
                "matching_count": len(ordered), "observed_count": len(counts),
                "rows": [{"numbers": c, "count": n, "rate": n / base} for c, n in ordered[:limit]],
                "pair_counts": [[a, b, n] for (a, b), n in self.combination_counts(scope, 2).items()]}

    def cohort(self, options):
        theme = options.get("theme", "frequent")
        if theme not in THEMES:
            raise InputError("지원하지 않는 테마입니다.")
        scope = options.get("scope", "all")
        rows = self.scope(scope)
        if theme == "hybrid":
            preview = self.hybrid_recipe(scope)["preview"]
            return preview, Counter(dict(enumerate(preview["counts"], 1))), []
        label = THEMES[theme]
        notes = []
        anchors = []
        if theme == "recent":
            scope = "year"
            rows = self.scope(scope)
        elif theme == "monthly":
            month = integer(options.get("month", 1), "월", 1, 12)
            rows = [r for r in rows if int(r["draw_date"][5:7]) == month]
            label = f"{month}월 번호"
        elif theme == "event":
            group = options.get("event", "seollal")
            if group not in self.events["groups"]:
                raise InputError("행사 종류가 올바르지 않습니다.")
            phase = options.get("phase", "before")
            if phase not in PHASES or (group in ELECTIONS and phase == "during"):
                raise InputError("해당 행사에서 지원하지 않는 추첨 시점입니다.")
            result = self.events["scopes"][scope]["events"][group]
            rows = [self.by_round[n] for n in result["phases"][phase]["draw_numbers"]]
            label = f"{result['label'].removesuffix(' 전후')} · {PHASES[phase]}"
            notes.append(f"조건에 맞는 행사 {result['event_count']}건. 같은 회차는 한 번만 집계합니다.")
        elif theme in {"sales", "prize"}:
            field = "sold_games_derived" if theme == "sales" else "rank_1_prize_krw"
            usable = sorted((r for r in rows if r[field] is not None), key=lambda r: r[field], reverse=True)
            if usable:
                cutoff = usable[max(0, (len(usable) + 3) // 4 - 1)][field]
                rows = [r for r in usable if r[field] >= cutoff]
            else:
                rows = []
            notes.append("해당 지표의 상위 25% 회차(경계 동률 포함)를 사용합니다. 금액 자료는 공식 대조가 완료되지 않았습니다.")
        elif theme in {"pair", "triple"}:
            size = 2 if theme == "pair" else 3
            anchors = [(c, n) for c, n in self.combination_counts(scope, size).items() if n >= 2]
            notes.append(f"2회 이상 함께 나온 {size}개 조합을 먼저 뽑고, 나머지 번호를 채웁니다.")
        counts = Counter(n for r in rows for n in r["numbers"])
        reason = ""
        if not rows:
            reason = "이 조건에 해당하는 추첨이 없습니다. 전체 이력이나 다른 행사를 선택해 주세요."
        elif theme in {"pair", "triple"} and not anchors:
            reason = "2회 이상 반복된 조합이 없습니다. 분석 기간을 넓혀 주세요."
        if 0 < len(rows) < 10:
            notes.append(f"표본이 {len(rows)}회로 작습니다. 과거 출현율은 크게 달라질 수 있습니다.")
        if theme == "random":
            method = "1~45에서 같은 가중치로 6개를 무작위 선택합니다."
        elif theme == "rare":
            method = "최다 출현 횟수 − 각 번호 출현 횟수 + 1을 가중치로 사용합니다."
        elif theme in {"pair", "triple"}:
            method = "반복 조합은 출현 횟수에 비례해 선택하고, 나머지는 번호별 출현 횟수 + 1을 가중치로 선택합니다."
        else:
            method = "각 번호의 출현 횟수 + 1을 가중치로 사용합니다. 모든 번호를 선택할 수 있습니다."
        preview = {"theme": theme, "label": label, "scope": scope, "draw_count": len(rows),
                   "period_start": min((r["draw_date"] for r in rows), default=None),
                   "period_end": max((r["draw_date"] for r in rows), default=None),
                   "counts": [counts[n] for n in range(1, 46)], "notes": notes,
                   "method": method, "can_generate": not reason, "reason": reason}
        return preview, counts, anchors

    def generate(self, options, rng=None):
        count = integer(options.get("count", 5), "세트 수", 1, 100)
        preview, frequencies, anchors = self.cohort(options)
        if not preview["can_generate"]:
            raise InputError(preview["reason"], 422)
        rng = rng or secrets.SystemRandom()
        theme = preview["theme"]
        if theme == "hybrid":
            return {"sets": generate_sets(self.hybrid_recipe(preview["scope"]), count, rng),
                    "count": count, "basis": preview,
                    "notice": "통계 점수는 과거 기록에 맞는 정도이며 당첨 확률이 아닙니다."}
        maximum = max(frequencies.values(), default=0)
        weights = {n: 1 if theme == "random" else maximum - frequencies[n] + 1 if theme == "rare"
                   else frequencies[n] + 1 for n in range(1, 46)}
        sets, seen = [], set()
        for _ in range(count * 100):
            anchor = rng.choices([c for c, _ in anchors], weights=[w for _, w in anchors], k=1)[0] if anchors else ()
            chosen = set(anchor)
            while len(chosen) < 6:
                available = [n for n in range(1, 46) if n not in chosen]
                chosen.add(rng.choices(available, weights=[weights[n] for n in available], k=1)[0])
            numbers = tuple(sorted(chosen))
            if numbers in seen:
                continue
            seen.add(numbers)
            sets.append({"numbers": numbers, "anchor": anchor})
            if len(sets) == count:
                break
        if len(sets) != count:
            raise InputError("중복 없는 세트를 충분히 만들지 못했습니다. 세트 수를 줄여 주세요.", 422)
        return {"sets": sets, "count": len(sets), "basis": preview,
                "notice": "테마는 선택 방식입니다. 당첨 확률을 높이는 예측 모델이 아닙니다."}

    def bootstrap(self):
        return {"draws": self.draws, "events": self.events, "metadata": self.metadata, "themes": THEMES}


def handler_factory(data):
    class Handler(BaseHTTPRequestHandler):
        server_version = "LottoLab/1.0"

        def send_body(self, content, content_type, status=200, filename=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-cache")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(content)

        def send_json(self, result, status=200):
            self.send_body(json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode(),
                           "application/json; charset=utf-8", status)

        def do_GET(self):
            url = urlsplit(self.path)
            query = {k: v[-1] for k, v in parse_qs(url.query).items()}
            try:
                if url.path == "/api/health":
                    self.send_json({"status": "ok", "draw_count": len(data.draws)})
                elif url.path == "/api/data":
                    self.send_json(data.bootstrap())
                elif url.path == "/api/combinations":
                    self.send_json(data.combination_result(query))
                elif url.path == "/api/generator-preview":
                    self.send_json(data.cohort(query)[0])
                elif url.path == "/fonts/PretendardVariable.woff2":
                    self.send_body((STATIC / "fonts/PretendardVariable.woff2").read_bytes(), "font/woff2")
                elif url.path in {"/", "/index.html", "/app.js", "/theme.js", "/static-api.js", "/hybrid.js", "/styles.css", "/favicon.svg"}:
                    name = "index.html" if url.path == "/" else url.path[1:]
                    mime = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}
                    self.send_body((STATIC / name).read_bytes(), mime[Path(name).suffix] + "; charset=utf-8")
                elif url.path.startswith("/downloads/"):
                    files = {"lotto_draws.csv": "data/lotto_draws.csv",
                             "monthly_number_statistics.csv": "data/analysis/monthly_number_statistics.csv",
                             "event_number_statistics.csv": "data/analysis/event_number_statistics.csv",
                             "event_draw_memberships.csv": "data/analysis/event_draw_memberships.csv"}
                    name = url.path.removeprefix("/downloads/")
                    if name not in files:
                        raise InputError("파일을 찾을 수 없습니다.", 404)
                    self.send_body((ROOT / files[name]).read_bytes(), "text/csv; charset=utf-8", filename=name)
                else:
                    raise InputError("페이지를 찾을 수 없습니다.", 404)
            except InputError as exc:
                self.send_json({"error": str(exc)}, exc.status)
            except Exception:
                logging.exception("Request failed")
                self.send_json({"error": "데이터를 읽지 못했습니다. 서버 로그를 확인해 주세요."}, 500)

        def do_POST(self):
            if urlsplit(self.path).path != "/api/generate":
                self.send_json({"error": "지원하지 않는 요청입니다."}, 404)
                return
            try:
                length = integer(self.headers.get("Content-Length", "0"), "요청 크기", 1, 8192)
                options = json.loads(self.rfile.read(length))
                if not isinstance(options, dict):
                    raise InputError("번호 생성 조건을 객체로 전달해 주세요.")
                self.send_json(data.generate(options))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self.send_json({"error": "요청 형식이 올바르지 않습니다."}, 400)
            except InputError as exc:
                self.send_json({"error": str(exc)}, exc.status)
            except (TypeError, ValueError):
                self.send_json({"error": "번호 생성 조건이 올바르지 않습니다."}, 400)
            except Exception:
                logging.exception("Generation failed")
                self.send_json({"error": "번호 생성에 실패했습니다. 다시 시도해 주세요."}, 500)

    return Handler


def main():
    parser = argparse.ArgumentParser(description="로또 번호 생성·통계 웹앱")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    data = LotteryData()
    server = ThreadingHTTPServer((args.host, args.port), handler_factory(data))
    print(f"Lotto Lab → http://{args.host}:{args.port} ({len(data.draws):,} draws)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Lotto Lab.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
