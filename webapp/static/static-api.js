// The build exports cohorts from Python; only filtering and random sampling run here.
import { generateHybrid } from "./hybrid.js";
function integer(value, name, low, high) {
  if (
    !["number", "string"].includes(typeof value) ||
    (typeof value === "string" && !/^[+-]?\d+$/.test(value.trim())) ||
    !Number.isInteger(Number(value)) ||
    Number(value) < low ||
    Number(value) > high
  )
    throw new Error(`${name}: ${low}~${high} 사이 정수를 입력해 주세요.`);
  return Number(value);
}

function scopeName(value = "all") {
  if (!["all", "year"].includes(value))
    throw new Error("분석 기간이 올바르지 않습니다.");
  return value;
}

function cryptoInteger(maximum) {
  // Rejection sampling avoids modulo bias, including for equal-weight draws.
  const limit = 2 ** 32 - (2 ** 32 % maximum);
  const buffer = new Uint32Array(1);
  do {
    crypto.getRandomValues(buffer);
  } while (buffer[0] >= limit);
  return buffer[0] % maximum;
}

function weighted(items, weights) {
  let ticket = cryptoInteger(weights.reduce((sum, weight) => sum + weight, 0));
  for (let i = 0; i < items.length; i++) {
    ticket -= weights[i];
    if (ticket < 0) return items[i];
  }
  throw new Error("번호 선택 가중치가 올바르지 않습니다.");
}

async function fetchJSON(name) {
  const response = await fetch(new URL(`data/${name}.json`, import.meta.url));
  if (!response.ok)
    throw new Error("통계 파일을 읽지 못했습니다. 잠시 후 새로고침해 주세요.");
  return response.json();
}

export function createStaticApi(loader = fetchJSON) {
  const cache = new Map();
  const load = (name) => {
    if (!cache.has(name))
      cache.set(
        name,
        Promise.resolve()
          .then(() => loader(name))
          .catch((error) => {
            cache.delete(name);
            throw error;
          }),
      );
    return cache.get(name);
  };
  async function preview(options) {
    const theme = options.theme ?? "frequent";
    const scope = scopeName(options.scope);
    const catalog = await load("previews");
    let key = `${theme}:${scope}`;
    if (theme === "monthly")
      key += `:${integer(options.month ?? 1, "월", 1, 12)}`;
    if (theme === "event")
      key += `:${options.event ?? "seollal"}:${options.phase ?? "before"}`;
    if (!Object.hasOwn(catalog, key))
      throw new Error("지원하지 않는 테마 또는 행사 조건입니다.");
    return catalog[key];
  }
  async function generate(options) {
    const count = integer(options.count ?? 5, "세트 수", 1, 100);
    const basis = await preview(options);
    if (!basis.can_generate) throw new Error(basis.reason);
    if (basis.theme === "hybrid") {
      const recipe = await load(`hybrid-${basis.scope}`);
      return {
        sets: generateHybrid(recipe, count, cryptoInteger),
        count,
        basis,
        notice: "통계 점수는 과거 기록에 맞는 정도이며 당첨 확률이 아닙니다.",
      };
    }
    const anchors = ["pair", "triple"].includes(basis.theme)
      ? (
          await load(
            `combinations-${basis.scope}-${basis.theme === "pair" ? 2 : 3}`,
          )
        ).rows.filter((r) => r.count >= 2)
      : [];
    const maximum = Math.max(...basis.counts);
    const numbers = Array.from({ length: 45 }, (_, index) => index + 1);
    const weights = basis.counts.map((n) =>
      basis.theme === "random"
        ? 1
        : basis.theme === "rare"
          ? maximum - n + 1
          : n + 1,
    );
    const anchorNumbers = anchors.map((r) => r.numbers);
    const anchorWeights = anchors.map((r) => r.count);
    const sets = [],
      seen = new Set();
    for (
      let attempt = 0;
      attempt < count * 100 && sets.length < count;
      attempt++
    ) {
      const anchor = anchors.length
        ? weighted(anchorNumbers, anchorWeights)
        : [];
      const chosen = new Set(anchor);
      while (chosen.size < 6) {
        const available = numbers.filter((n) => !chosen.has(n));
        chosen.add(
          weighted(
            available,
            available.map((n) => weights[n - 1]),
          ),
        );
      }
      const result = [...chosen].sort((a, b) => a - b);
      const key = result.join(",");
      if (!seen.has(key)) {
        seen.add(key);
        sets.push({ numbers: result, anchor: [...anchor] });
      }
    }
    if (sets.length !== count)
      throw new Error(
        "중복 없는 세트를 충분히 만들지 못했습니다. 세트 수를 줄여 주세요.",
      );
    return {
      sets,
      count,
      basis,
      notice:
        "테마는 선택 방식입니다. 당첨 확률을 높이는 예측 모델이 아닙니다.",
    };
  }
  return async (path, options = {}) => {
    const [route, search = ""] = path.split("?");
    const query = Object.fromEntries(new URLSearchParams(search));
    if (route === "/api/data") return load("bootstrap");
    if (route === "/api/generator-preview") return preview(query);
    if (route === "/api/generate") return generate(JSON.parse(options.body));
    if (route === "/api/combinations") {
      const scope = scopeName(query.scope);
      const size = integer(query.size ?? 2, "조합 크기", 2, 4);
      const source = await load(`combinations-${scope}-${size}`);
      const bootstrap = await load("bootstrap");
      const minimum = integer(
        query.min_count ?? 2,
        "최소 출현",
        1,
        bootstrap.draws.length,
      );
      const limit = integer(query.limit ?? 20, "표시 개수", 5, 100);
      const matching = source.rows.filter((row) => row.count >= minimum);
      return {
        scope,
        size,
        draw_count: source.draw_count,
        matching_count: matching.length,
        observed_count: source.rows.length,
        pair_counts: source.pair_counts,
        rows: matching
          .slice(0, limit)
          .map((row) => ({ ...row, rate: row.count / source.draw_count })),
      };
    }
    throw new Error("지원하지 않는 요청입니다.");
  };
}

export const staticApi = createStaticApi();
