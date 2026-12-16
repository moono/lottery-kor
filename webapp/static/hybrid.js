// Integer scores and weights are exported by Python for identical runtime rules.
const POINT_DENOMINATOR = 6000000;

function combinations(numbers, size) {
  const result = [];
  function visit(start, chosen) {
    if (chosen.length === size) {
      result.push(chosen);
      return;
    }
    for (let i = start; i <= numbers.length - size + chosen.length; i++)
      visit(i + 1, [...chosen, numbers[i]]);
  }
  visit(0, []);
  return result;
}

export function scoreHybrid(recipe, numbers) {
  let total = 0;
  const contributions = [];
  const points = (value) =>
    Math.floor((value * 100 + POINT_DENOMINATOR / 2) / POINT_DENOMINATOR) / 100;
  for (const component of recipe.components) {
    if (!component.weight) continue;
    const values =
      component.kind === "number"
        ? numbers.map((n) => component.scores[n - 1])
        : combinations(numbers, component.size).map(
            (group) => component.scores[group.join(",")] ?? 0,
          );
    const numerator =
      component.weight *
      values.reduce((sum, value) => sum + value, 0) *
      (60 / values.length);
    total += numerator;
    contributions.push({
      key: component.key,
      label: component.label,
      points: points(numerator),
    });
  }
  return {
    score: points(total),
    contributions,
    sampling_weight: 1000 + Math.floor(total / 60000),
  };
}

export function generateHybrid(recipe, count, randomInteger) {
  function choose(items, weights) {
    let ticket = randomInteger(weights.reduce((sum, value) => sum + value, 0));
    for (let i = 0; i < items.length; i++) {
      ticket -= weights[i];
      if (ticket < 0) return items[i];
    }
    throw new Error("번호 선택 가중치가 올바르지 않습니다.");
  }
  const pool = [],
    seen = new Set();
  const poolSize = Math.max(240, count * 8);
  for (
    let attempt = 0;
    attempt < poolSize * 100 && pool.length < poolSize;
    attempt++
  ) {
    const chosen = new Set();
    while (chosen.size < 6) {
      const available = Array.from({ length: 45 }, (_, i) => i + 1).filter(
        (n) => !chosen.has(n),
      );
      chosen.add(
        choose(
          available,
          available.map((n) => recipe.number_weights[n - 1]),
        ),
      );
    }
    const numbers = [...chosen].sort((a, b) => a - b);
    const key = numbers.join(",");
    if (!seen.has(key)) {
      seen.add(key);
      pool.push({ numbers, anchor: [], ...scoreHybrid(recipe, numbers) });
    }
  }
  if (pool.length < count)
    throw new Error("중복 없는 후보를 충분히 만들지 못했습니다.");
  const sets = [];
  for (let i = 0; i < count; i++) {
    const index = choose(
      pool.map((_, index) => index),
      pool.map((row) => row.sampling_weight),
    );
    const [selected] = pool.splice(index, 1);
    delete selected.sampling_weight;
    sets.push(selected);
  }
  return sets;
}
