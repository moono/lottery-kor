import { staticApi } from "./static-api.js";

const $ = (selector, parent = document) => parent.querySelector(selector);
const $$ = (selector, parent = document) => [
  ...parent.querySelectorAll(selector),
];
const fmt = new Intl.NumberFormat("ko-KR");
const escapeHTML = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const pct = (value) => (value == null ? "—" : `${(value * 100).toFixed(1)}%`);
const won = (value) =>
  value == null
    ? "자료 없음"
    : value >= 1e8
      ? `${(value / 1e8).toFixed(2)}억 원`
      : `${fmt.format(value)}원`;
const compact = (value) =>
  value == null
    ? "—"
    : Math.abs(value) >= 1e8
      ? `${+(value / 1e8).toFixed(1)}억`
      : Math.abs(value) >= 1e4
        ? `${+(value / 1e4).toFixed(1)}만`
        : fmt.format(value);
const phaseNames = {
  before: "직전",
  during: "기간 중",
  after: "직후",
  baseline: "전체 기간",
};
const electionGroups = new Set([
  "elections",
  "presidential",
  "assembly",
  "local",
]);
const pages = {
  generate: [
    "YOUR NEXT SIX",
    "나만의 기준으로, 여섯 개의 번호.",
    "과거 기록에서 테마를 고르고 새로운 조합을 만들어 보세요.",
    "번호 만들기",
  ],
  frequency: [
    "NUMBER FREQUENCY",
    "어떤 번호가 자주 나왔을까요?",
    "1부터 45까지. 번호를 선택해 출현 횟수와 추첨 기록을 살펴보세요.",
    "번호 출현 통계",
  ],
  combinations: [
    "BETTER TOGETHER",
    "함께 등장한 번호들의 기록.",
    "두 개, 세 개, 네 개의 번호가 같은 회차에 등장한 횟수를 비교합니다.",
    "함께 나온 번호",
  ],
  yearly: [
    "A YEAR IN NUMBERS",
    "한 해의 추첨을 한눈에.",
    "날짜를 선택하면 그날의 번호와 당첨 정보를 확인할 수 있습니다.",
    "연간 추첨 기록",
  ],
  monthly: [
    "MONTH BY MONTH",
    "같은 달, 서로 다른 여섯 개.",
    "월별 추첨 횟수가 다르므로 출현 횟수와 출현율을 함께 비교합니다.",
    "월별 패턴",
  ],
  events: [
    "DAYS THAT MATTER",
    "명절과 특별한 날, 그 전후.",
    "대한민국 공휴일과 전국 단위 선거를 기준으로 추첨 기록을 모았습니다.",
    "명절·이벤트",
  ],
  finance: [
    "BEHIND THE NUMBERS",
    "판매에서 당첨까지의 흐름.",
    "회차별 판매액, 판매 게임 수와 1등 당첨 정보를 탐색합니다.",
    "판매·당첨금",
  ],
  about: [
    "ABOUT THE DATA",
    "어떤 데이터로 만들었나요?",
    "출처, 집계 기준과 번호를 생성하는 방식을 공개합니다.",
    "데이터와 집계 기준",
  ],
};
const themes = [
  ["hybrid", "✦", "I'm feeling lucky", "여러 통계를 함께 반영한 종합 생성"],
  ["random", "↝", "완전 무작위", "모든 번호에 같은 가중치"],
  ["frequent", "↗", "자주 나온 번호", "출현 빈도에 가중치"],
  ["rare", "↘", "적게 나온 번호", "낮은 출현 빈도에 가중치"],
  ["recent", "◷", "최근 1년", "최근 52회 안팎의 기록"],
  ["pair", "∶", "함께 나온 두 번호", "반복 출현한 2개 조합"],
  ["triple", "∴", "함께 나온 세 번호", "반복 출현한 3개 조합"],
  ["monthly", "▦", "월별 번호", "선택한 달의 추첨 기록"],
  ["event", "⚑", "명절·공휴일·선거", "특별한 날 전후의 번호"],
  ["sales", "▥", "판매량 상위 회차", "판매 게임 수 상위 25%"],
  ["prize", "◇", "당첨금 상위 회차", "1등 1게임당 금액 상위 25%"],
];
const state = {
  page: "generate",
  scope: "all",
  theme: "frequent",
  count: 5,
  month: 12,
  event: "seollal",
  phase: "before",
  number: 1,
  pairNumber: 1,
  comboSize: 2,
  comboMin: 2,
  comboLimit: 20,
  selectedCombo: null,
  year: "rolling",
  selectedDraw: null,
  yearNumber: 0,
  monthlyNumber: 1,
  eventNumber: 1,
  metric: "sales_amount_krw",
  financeIndex: -1,
  generated: null,
};
let data,
  byRound,
  previewSequence = 0,
  combinationSequence = 0,
  chartObserver,
  toastTimer;
const combinationCache = new Map();
const content = $("#content");

async function api(path, options) {
  if (document.querySelector('meta[name="lotto-runtime"]').content === "static")
    return staticApi(path, options);
  const response = await fetch(
    new URL(path.replace(/^\//, ""), import.meta.url),
    options,
  );
  const result = await response.json();
  if (!response.ok)
    throw new Error(result.error || "요청을 처리하지 못했습니다.");
  return result;
}
function showError(message) {
  const node = $("#app-error");
  node.textContent = message;
  node.hidden = !message;
}
function toast(message) {
  clearTimeout(toastTimer);
  $("#toast").textContent = message;
  $("#toast").hidden = false;
  toastTimer = setTimeout(() => {
    $("#toast").hidden = true;
  }, 3000);
}
function ball(n, small = false) {
  return `<span class="ball ball-${Math.ceil(n / 10)} ${small ? "small-ball" : ""}">${n}</span>`;
}
function balls(numbers, small = false) {
  return `<span class="balls" aria-label="번호 ${numbers.join(", ")}">${numbers.map((n) => ball(n, small)).join("")}</span>`;
}
function rowsForScope() {
  return data.events.scopes[state.scope].baseline.draw_numbers.map((n) =>
    byRound.get(n),
  );
}
function tally(rows) {
  const counts = Array(45).fill(0);
  rows.forEach((r) => r.numbers.forEach((n) => counts[n - 1]++));
  return counts;
}
function stat(label, value, note) {
  return `<div class="stat"><label>${label}</label><strong class="mono">${value}</strong><small>${note}</small></div>`;
}
function empty(message) {
  return `<div class="empty"><span class="empty-symbol">∅</span><h3>${escapeHTML(message)}</h3><p>기간이나 필터를 바꾸어 다른 기록을 살펴보세요.</p></div>`;
}
function drawList(rows, limit = 6) {
  if (!rows.length)
    return '<p class="small muted">조건에 맞는 추첨이 없습니다.</p>';
  return `<div class="draw-list">${rows
    .slice()
    .sort((a, b) => b.draw_no - a.draw_no)
    .slice(0, limit)
    .map(
      (r) =>
        `<div class="draw-line"><span><strong>${r.draw_no}회</strong><small>${r.draw_date}</small></span>${balls(r.numbers, true)}</div>`,
    )
    .join("")}</div>`;
}
const ratePalettes = {
  light: [
    [241, 249, 245],
    [195, 230, 209],
    [127, 193, 157],
    [48, 137, 101],
    [7, 76, 57],
  ],
  dark: [
    [25, 40, 36],
    [35, 73, 59],
    [47, 115, 83],
    [89, 174, 124],
    [172, 230, 189],
  ],
};
function ratePalette() {
  return ratePalettes[
    document.documentElement.dataset.theme === "dark" ? "dark" : "light"
  ];
}
function rateGradient() {
  return `linear-gradient(90deg,${ratePalette()
    .map((rgb) => `rgb(${rgb.join(",")})`)
    .join(",")})`;
}
function rateScale(rates) {
  const observed = rates.filter(Number.isFinite);
  return {
    min: observed.length ? Math.min(...observed) : null,
    max: observed.length ? Math.max(...observed) : null,
    hasMissing: observed.length < rates.length,
  };
}
function rateColorStyle(rate, scale) {
  if (!Number.isFinite(rate)) return "";
  const palette = ratePalette();
  const fraction =
    scale.max > scale.min
      ? (rate - scale.min) / (scale.max - scale.min)
      : rate > 0
        ? 0.5
        : 0;
  const position = Math.max(0, Math.min(1, fraction)) * (palette.length - 1);
  const index = Math.min(Math.floor(position), palette.length - 2);
  const rgb = palette[index].map((channel, i) =>
    Math.round(
      channel + (palette[index + 1][i] - channel) * (position - index),
    ),
  );
  const linear = rgb.map((channel) => {
    const value = channel / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  const luminance =
    linear[0] * 0.2126 + linear[1] * 0.7152 + linear[2] * 0.0722;
  const text =
    (luminance + 0.05) / 0.05 >= 1.05 / (luminance + 0.05)
      ? "#000000"
      : "#ffffff";
  return `--rate-fill:rgb(${rgb.join(",")});--rate-text:${text}`;
}
function rateLegend(scale) {
  if (scale.min == null) return '<div class="heat-legend">표본 없음</div>';
  return `<div class="heat-legend" data-color-min="${scale.min}" data-color-max="${scale.max}">
    ${
      scale.min === scale.max
        ? `<span>출현율 ${pct(scale.min)} · 모든 값 동일</span>`
        : `<span>낮음 ${pct(scale.min)}</span><span class="legend-gradient" style="background:${rateGradient()}" aria-hidden="true"></span><span>높음 ${pct(scale.max)}</span><span class="legend-note">현재 화면의 최저~최고</span>`
    }
    ${scale.hasMissing ? '<span class="legend-note">— 표본 없음</span>' : ""}
  </div>`;
}
function refreshRateColors() {
  // Recolor in place so theme changes preserve selections, scroll and generated sets.
  $$("[data-color-min][data-color-max]").forEach((legend) => {
    const scale = {
      min: Number(legend.dataset.colorMin),
      max: Number(legend.dataset.colorMax),
    };
    $$("[data-rate]", legend.previousElementSibling).forEach((cell) => {
      const rate = cell.dataset.rate === "" ? null : Number(cell.dataset.rate);
      cell.style.cssText = rateColorStyle(rate, scale);
    });
    const gradient = $(".legend-gradient", legend);
    if (gradient) gradient.style.background = rateGradient();
  });
}
window.addEventListener("lotto:themechange", refreshRateColors);
function numberGrid(
  counts,
  total,
  { selected = 0, attr = "number", omit = 0 } = {},
) {
  const max = Math.max(...counts, 1);
  const scale = rateScale(
    counts.flatMap((c, i) =>
      i + 1 === omit ? [] : [total ? c / total : null],
    ),
  );
  return `<div class="number-grid">${counts.map((c, i) => (i + 1 === omit ? "" : `<button class="number-tile ${selected === i + 1 ? "selected" : ""}" style="${rateColorStyle(total ? c / total : null, scale)}" data-rate="${total ? c / total : ""}" data-${attr}="${i + 1}" aria-pressed="${selected === i + 1}" aria-label="${i + 1}번, ${total}회 중 ${c}회, ${pct(total ? c / total : null)}"><span class="num">${String(i + 1).padStart(2, "0")}</span><span class="freq">${c}회 · ${pct(total ? c / total : null)}</span><span class="mini-track"><i style="width:${(c / max) * 100}%"></i></span></button>`)).join("")}</div>${rateLegend(scale)}`;
}
function bars(
  items,
  { selected = "", attr = "", format = (v) => `${v}회` } = {},
) {
  const max = Math.max(...items.map((x) => x.value), 1);
  return `<div class="bars">${items.map((item) => `<${attr ? "button" : "div"} class="bar-row ${String(item.key) === String(selected) ? "selected" : ""}" ${attr ? `data-${attr}="${escapeHTML(item.key)}"` : ""} ${item.title ? `title="${escapeHTML(item.title)}"` : ""}><span>${escapeHTML(item.label)}</span><span class="bar-track"><span class="bar-fill" style="display:block;width:${(item.value / max) * 100}%"></span></span><span class="bar-value">${format(item.value)}</span></${attr ? "button" : "div"}>`).join("")}</div>`;
}
function download(name, text, type = "text/csv;charset=utf-8") {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast("번호를 복사했습니다.");
  } catch {
    showError("클립보드에 접근할 수 없습니다. CSV 저장을 이용해 주세요.");
  }
}
function eventOptions(selected) {
  return Object.entries(data.events.groups)
    .map(
      ([key, label]) =>
        `<option value="${key}" ${selected === key ? "selected" : ""}>${label}</option>`,
    )
    .join("");
}
function phaseOptions(group, selected) {
  return (
    electionGroups.has(group)
      ? ["before", "after"]
      : ["before", "during", "after"]
  )
    .map(
      (key) =>
        `<option value="${key}" ${selected === key ? "selected" : ""}>${phaseNames[key]}</option>`,
    )
    .join("");
}
function monthOptions(selected) {
  return Array.from(
    { length: 12 },
    (_, i) =>
      `<option value="${i + 1}" ${selected === i + 1 ? "selected" : ""}>${i + 1}월</option>`,
  ).join("");
}
function normalizePhase() {
  if (electionGroups.has(state.event) && state.phase === "during")
    state.phase = "before";
}
function go(page) {
  if (!pages[page]) page = "generate";
  state.page = page;
  if (location.hash !== `#${page}`) history.pushState(null, "", `#${page}`);
  render();
  window.scrollTo({ top: 0, behavior: "auto" });
}
function useTheme(theme, options = {}) {
  Object.assign(state, { theme }, options);
  go("generate");
  window.scrollTo({ top: 0, behavior: "auto" });
}

function render() {
  if (!data) return;
  chartObserver?.disconnect();
  chartObserver = null;
  previewSequence++;
  combinationSequence++;
  showError("");
  const page = pages[state.page];
  $("#eyebrow").textContent = page[0];
  $("#page-title").textContent = page[1];
  $("#page-description").textContent = page[2];
  $("#breadcrumb").textContent = page[3];
  $$(".nav-item").forEach((node) => {
    const active = node.dataset.page === state.page;
    node.classList.toggle("active", active);
    if (active) node.setAttribute("aria-current", "page");
    else node.removeAttribute("aria-current");
  });
  $(".scope-field").hidden = ["about", "yearly"].includes(state.page);
  content.setAttribute("aria-busy", "false");
  ({
    generate: renderGenerator,
    frequency: renderFrequency,
    combinations: renderCombinations,
    yearly: renderYearly,
    monthly: renderMonthly,
    events: renderEvents,
    finance: renderFinance,
    about: renderAbout,
  })[state.page]();
}

function renderGenerator() {
  const latest = data.draws.at(-1);
  content.innerHTML = `<div class="latest-strip"><div><span class="latest-title">최근 추첨 <strong>${latest.draw_no}회</strong></span><small>${latest.draw_date}</small></div><div class="row">${balls(latest.numbers)}<span class="bonus-plus">+</span>${ball(latest.bonus_number)}<span class="small muted">보너스</span></div></div>
    <div class="section-grid"><section class="card"><div class="card-header"><div><h2>어떤 기록에서 시작할까요?</h2><p>테마의 기준에 따라 번호를 무작위로 조합합니다.</p></div><span class="pill">${themes.length} THEMES</span></div>
    <div class="step-label"><span>01</span> 생성 테마 선택</div><div class="theme-grid">${themes.map(([id, icon, label, note]) => `<button class="theme ${id === "hybrid" ? "lucky-theme" : ""}" data-theme="${id}" aria-pressed="${state.theme === id}"><span class="theme-icon" aria-hidden="true">${icon}</span><span><strong>${label}</strong><small>${note}</small></span></button>`).join("")}</div>
    ${state.theme === "monthly" ? `<div class="sub-controls"><label>추첨월<select id="generator-month">${monthOptions(state.month)}</select></label></div>` : ""}
    ${state.theme === "event" ? `<div class="sub-controls"><label>행사<select id="generator-event">${eventOptions(state.event)}</select></label><label>추첨 시점<select id="generator-phase">${phaseOptions(state.event, state.phase)}</select></label></div>` : ""}
    <div class="divider"></div><div class="step-label"><span>02</span> 몇 개의 세트를 만들까요?</div><div class="quantity-row">${[1, 5, 10, 15, 20].map((n) => `<button class="quantity ${state.count === n ? "active" : ""}" data-count="${n}" aria-pressed="${state.count === n}">${n}개</button>`).join("")}<label class="small muted" for="custom-count">직접 입력</label><input id="custom-count" type="number" min="1" max="100" step="1" value="${state.count}" aria-label="생성 세트 수, 1부터 100"></div>
    <div id="generator-basis" class="basis" aria-live="polite">테마의 기준을 확인하고 있습니다.</div><button id="generate-button" class="primary wide" disabled>${state.count}개 세트 만들기 <span aria-hidden="true">↗</span></button><p class="generation-disclaimer">1세트 = 서로 다른 번호 6개 · 한 번에 최대 100세트<br>테마는 선택 방식이며, 당첨 확률을 높이는 예측 모델이 아닙니다.</p></section>
    <div><section class="card"><div class="card-header"><div><h2>나의 여섯 개</h2><p>이번에 생성한 번호 모음</p></div><span id="result-count" class="result-count"></span></div><div id="generation-results" aria-live="polite"></div></section><div class="tip-card"><h3>궁금한 테마는 통계에서 더 자세히.</h3><p>출현 횟수, 실제 추첨일, 집계한 회차까지 확인할 수 있습니다.</p><button class="text-button" id="explore-theme">이 테마의 기록 살펴보기 →</button></div></div></div>`;
  $$("[data-theme]", content).forEach(
    (b) =>
      (b.onclick = () => {
        state.theme = b.dataset.theme;
        renderGenerator();
      }),
  );
  $$("[data-count]", content).forEach(
    (b) =>
      (b.onclick = () => {
        state.count = Number(b.dataset.count);
        updateQuantity();
      }),
  );
  $("#custom-count").oninput = () => {
    state.count = Number($("#custom-count").value);
    updateQuantity(false);
  };
  if ($("#generator-month"))
    $("#generator-month").onchange = (e) => {
      state.month = +e.target.value;
      updatePreview();
    };
  if ($("#generator-event"))
    $("#generator-event").onchange = (e) => {
      state.event = e.target.value;
      normalizePhase();
      renderGenerator();
    };
  if ($("#generator-phase"))
    $("#generator-phase").onchange = (e) => {
      state.phase = e.target.value;
      updatePreview();
    };
  $("#generate-button").onclick = generate;
  $("#explore-theme").onclick = () => {
    if (state.theme === "hybrid") {
      go("about");
      return;
    }
    if (["pair", "triple"].includes(state.theme))
      state.comboSize = state.theme === "pair" ? 2 : 3;
    if (state.theme === "recent") state.year = "rolling";
    if (["sales", "prize"].includes(state.theme))
      state.metric =
        state.theme === "sales" ? "sold_games_derived" : "rank_1_prize_krw";
    go(
      ["pair", "triple"].includes(state.theme)
        ? "combinations"
        : state.theme === "event"
          ? "events"
          : state.theme === "monthly"
            ? "monthly"
            : state.theme === "recent"
              ? "yearly"
              : ["sales", "prize"].includes(state.theme)
                ? "finance"
                : "frequency",
    );
  };
  renderGenerationResults();
  updatePreview();
}
function generatorOptions() {
  return {
    theme: state.theme,
    scope: state.scope,
    month: state.month,
    event: state.event,
    phase: state.phase,
    count: state.count,
  };
}
function validCount() {
  return (
    Number.isInteger(state.count) && state.count >= 1 && state.count <= 100
  );
}
function updateQuantity(sync = true) {
  if (sync) $("#custom-count").value = state.count;
  $$("[data-count]").forEach((b) => {
    b.classList.toggle("active", +b.dataset.count === state.count);
    b.setAttribute("aria-pressed", +b.dataset.count === state.count);
  });
  const button = $("#generate-button");
  button.textContent = validCount()
    ? state.theme === "hybrid"
      ? `I'm feeling lucky · ${state.count}세트 ↗`
      : `${state.count}개 세트 만들기 ↗`
    : "1~100 사이 정수를 입력해 주세요";
  button.disabled = !validCount() || button.dataset.allowed !== "true";
}
async function updatePreview() {
  const seq = ++previewSequence;
  const button = $("#generate-button");
  button.disabled = true;
  button.dataset.allowed = "false";
  try {
    const result = await api(
      `/api/generator-preview?${new URLSearchParams(generatorOptions())}`,
    );
    if (seq !== previewSequence || state.page !== "generate") return;
    $("#generator-basis").innerHTML =
      `<strong>${escapeHTML(result.label)} · ${fmt.format(result.draw_count)}회 기준</strong><br>${result.period_start ? `${result.period_start} ~ ${result.period_end}<br>` : ""}${escapeHTML(result.method)}${result.notes.length ? `<br>${result.notes.map(escapeHTML).join("<br>")}` : ""}${result.reason ? `<div class="warning">${escapeHTML(result.reason)}</div>` : ""}`;
    if (result.theme === "hybrid") {
      const context = result.event_contexts
        .map((c) => `${c.name} · ${phaseNames[c.phase]} (${c.group_label})`)
        .join(" / ");
      $("#generator-basis").insertAdjacentHTML(
        "beforeend",
        `<p class="lucky-context">기준 추첨일 <strong>${escapeHTML(result.target_date)}</strong><br>저장된 최신 회차의 다음 추첨일${context ? `<br>${escapeHTML(context)}` : ""}</p><details class="lucky-breakdown"><summary>통계별 반영 비중 보기</summary><ul>${result.components.map((c) => `<li><span>${escapeHTML(c.label)} <small>· ${fmt.format(c.draw_count)}회</small></span><strong>${(c.weight / 100).toFixed(1)}%</strong>${c.reason ? `<small class="lucky-reason">${escapeHTML(c.reason)}</small>` : ""}</li>`).join("")}</ul><p class="small">표본 수를 보정한 생성 비중입니다. 검증된 최적 비중이나 당첨 확률이 아닙니다.</p></details>`,
      );
    }
    button.dataset.allowed = String(result.can_generate);
    updateQuantity(false);
  } catch (error) {
    if (seq === previewSequence && state.page === "generate") {
      showError(error.message);
      $("#generator-basis").textContent =
        "기준을 불러오지 못했습니다. 테마를 다시 선택해 주세요.";
    }
  }
}
async function generate() {
  if (!validCount()) return;
  const button = $("#generate-button");
  const submitted = generatorOptions();
  button.disabled = true;
  button.textContent = "번호를 조합하고 있습니다…";
  try {
    const result = await api("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(submitted),
    });
    state.generated = result;
    if (state.page === "generate") {
      renderGenerationResults();
      toast(`${result.count}개 세트를 만들었습니다.`);
    }
  } catch (error) {
    showError(error.message);
  } finally {
    if (state.page === "generate") updateQuantity(false);
  }
}
function luckySetDetails(set) {
  if (set.score == null) return "";
  return `<details class="lucky-breakdown"><summary>통계 점수 ${set.score.toFixed(2)} / 100 · 반영 내역</summary><ul>${set.contributions.map((c) => `<li><span>${escapeHTML(c.label)}</span><strong>${c.points.toFixed(2)}점</strong></li>`).join("")}</ul><p class="small">과거 통계와의 부합 점수이며 당첨 확률이 아닙니다. 항목별 반올림으로 합계에 차이가 있을 수 있습니다.</p></details>`;
}
function renderGenerationResults() {
  const result = state.generated;
  $("#result-count").textContent = result ? `${result.count} SETS` : "";
  if (!result) {
    $("#generation-results").innerHTML =
      '<div class="empty"><span class="empty-symbol">✧</span><h3>아직 비어 있는 여섯 자리</h3><p>마음에 드는 테마를 선택한 다음<br>번호 만들기를 눌러 보세요.</p></div>';
    return;
  }
  $("#generation-results").innerHTML =
    `<p class="result-basis">${escapeHTML(result.basis.label)} · ${fmt.format(result.basis.draw_count)}회 기록 기반</p>${result.sets.map((set, i) => `<div class="ticket"><div class="ticket-heading"><span>SET ${String(i + 1).padStart(2, "0")}</span><button class="text-button" data-copy-set="${i}" aria-label="${i + 1}번 세트 복사">복사</button></div>${balls(set.numbers)}${set.anchor.length ? `<p class="ticket-note">함께 나온 조합 ${set.anchor.join(" · ")} 포함</p>` : ""}${luckySetDetails(set)}</div>`).join("")}<div class="result-actions"><button class="secondary" id="copy-all">전체 복사</button><button class="secondary" id="download-sets">CSV 저장 ↓</button></div>`;
  $$("[data-copy-set]").forEach(
    (b) =>
      (b.onclick = () =>
        copy(result.sets[+b.dataset.copySet].numbers.join(", "))),
  );
  $("#copy-all").onclick = () =>
    copy(
      result.sets.map((s, i) => `${i + 1}. ${s.numbers.join(", ")}`).join("\n"),
    );
  $("#download-sets").onclick = () => {
    const csvEscape = (v) => `"${String(v).replaceAll('"', '""')}"`;
    download(
      "lotto-generated-sets.csv",
      "\ufeff세트,번호1,번호2,번호3,번호4,번호5,번호6,테마,기준회차수\n" +
        result.sets
          .map((s, i) =>
            [
              i + 1,
              ...s.numbers,
              csvEscape(result.basis.label),
              result.basis.draw_count,
            ].join(","),
          )
          .join("\n"),
    );
  };
}

function renderFrequency() {
  const rows = rowsForScope(),
    counts = tally(rows),
    max = Math.max(...counts),
    min = Math.min(...counts);
  const top = counts.flatMap((v, i) => (v === max ? [i + 1] : [])),
    bottom = counts.flatMap((v, i) => (v === min ? [i + 1] : []));
  const odd = Array(7).fill(0),
    sumBins = Array(9).fill(0);
  rows.forEach((r) => {
    odd[r.numbers.filter((n) => n % 2).length]++;
    sumBins[
      Math.min(8, Math.floor(r.numbers.reduce((a, b) => a + b, 0) / 30))
    ]++;
  });
  content.innerHTML = `<div class="stats-row">${stat("집계한 추첨", `${fmt.format(rows.length)}회`, `${rows[0].draw_date} ~ ${rows.at(-1).draw_date}`)}${stat("가장 자주 나온 번호", top.join(" · "), `${max}회 출현 · ${pct(max / rows.length)}`)}${stat("가장 적게 나온 번호", bottom.join(" · "), `${min}회 출현 · ${pct(min / rows.length)}`)}</div><div class="analysis-grid"><section class="card"><div class="card-header"><div><h2>번호별 출현 빈도</h2><p>출현 회차 ÷ 전체 ${fmt.format(rows.length)}회 · 보너스 제외</p></div><button class="text-button" id="frequency-generate">이 테마로 생성 →</button></div><div id="frequency-grid">${numberGrid(counts, rows.length, { selected: state.number })}</div><div id="frequency-detail" class="detail"></div></section><div class="stack"><section class="card"><div class="card-header"><div><h2>홀수와 짝수</h2><p>여섯 번호의 홀짝 구성별 회차 수</p></div></div>${bars(odd.map((value, i) => ({ label: `홀 ${i} · 짝 ${6 - i}`, value })))}</section><section class="card"><div class="card-header"><div><h2>여섯 번호의 합</h2><p>30 단위 구간별 회차 수</p></div></div>${bars(sumBins.map((value, i) => ({ label: `${i * 30}~${i * 30 + 29}`, value })))}</section></div></div>`;
  function detail() {
    const matched = rows.filter((r) => r.numbers.includes(state.number));
    $("#frequency-detail").innerHTML =
      `<h3>${state.number}번 · ${matched.length}회 출현</h3><p class="small muted">해당 번호가 나온 최근 추첨</p>${drawList(matched)}`;
    $$("[data-number]").forEach((b) => {
      b.classList.toggle("selected", +b.dataset.number === state.number);
      b.setAttribute("aria-pressed", +b.dataset.number === state.number);
    });
  }
  $$("[data-number]").forEach(
    (b) =>
      (b.onclick = () => {
        state.number = +b.dataset.number;
        detail();
      }),
  );
  $("#frequency-generate").onclick = () => useTheme("frequent");
  detail();
}

async function renderCombinations() {
  const seq = ++combinationSequence;
  content.innerHTML = `<div class="filters"><label>조합 크기<select id="combo-size">${[2, 3, 4].map((n) => `<option value="${n}" ${state.comboSize === n ? "selected" : ""}>${n}개 번호</option>`).join("")}</select></label><label>최소 출현 횟수<select id="combo-min">${[1, 2, 3, 5, 10].map((n) => `<option value="${n}" ${state.comboMin === n ? "selected" : ""}>${n}회 이상</option>`).join("")}</select></label><label>상위 조합<select id="combo-limit">${[10, 20, 50].map((n) => `<option value="${n}" ${state.comboLimit === n ? "selected" : ""}>${n}개 표시</option>`).join("")}</select></label>${state.comboSize < 4 ? '<button id="combo-generate" class="secondary">이 조합 테마로 생성 →</button>' : ""}</div><div id="combo-content"><div class="loading"><span class="loader"></span>같은 회차의 조합을 집계하고 있습니다.</div></div>`;
  $("#combo-size").onchange = (e) => {
    state.comboSize = +e.target.value;
    state.selectedCombo = null;
    renderCombinations();
  };
  $("#combo-min").onchange = (e) => {
    state.comboMin = +e.target.value;
    renderCombinations();
  };
  $("#combo-limit").onchange = (e) => {
    state.comboLimit = +e.target.value;
    renderCombinations();
  };
  if ($("#combo-generate"))
    $("#combo-generate").onclick = () =>
      useTheme(state.comboSize === 2 ? "pair" : "triple");
  try {
    const key = new URLSearchParams({
      scope: state.scope,
      size: state.comboSize,
      min_count: state.comboMin,
      limit: state.comboLimit,
    }).toString();
    let result = combinationCache.get(key);
    if (!result) {
      result = await api("/api/combinations?" + key);
      combinationCache.set(key, result);
    }
    if (seq !== combinationSequence || state.page !== "combinations") return;
    const rows = rowsForScope();
    if (!result.rows.some((r) => r.numbers.join("-") === state.selectedCombo))
      state.selectedCombo = result.rows[0]?.numbers.join("-") || null;
    $("#combo-content").innerHTML =
      `<div class="analysis-grid"><section class="card"><div class="card-header"><div><h2>가장 자주 함께 나온 조합</h2><p>${fmt.format(result.draw_count)}회 기준 · 조건에 맞는 ${fmt.format(result.matching_count)}개 중 상위 ${result.rows.length}개</p></div></div>${
        result.rows.length
          ? bars(
              result.rows.map((r) => ({
                key: r.numbers.join("-"),
                label: r.numbers.join(" · "),
                value: r.count,
                title: `${result.draw_count}회 중 ${r.count}회 · ${pct(r.rate)}`,
              })),
              { selected: state.selectedCombo, attr: "combo" },
            )
          : empty("조건에 맞는 반복 조합이 없습니다.")
      }<div id="combo-detail" class="detail"></div></section><section class="card"><div class="card-header"><div><h2>한 번호의 짝꿍 찾기</h2><p>선택한 번호와 같은 회차에 나온 횟수</p></div></div><div class="filters"><label>기준 번호<select id="pair-number">${Array.from({ length: 45 }, (_, i) => `<option value="${i + 1}" ${state.pairNumber === i + 1 ? "selected" : ""}>${i + 1}번</option>`).join("")}</select></label></div><div id="pair-grid"></div><p id="pair-detail" class="small muted detail" aria-live="polite"></p></section></div>`;
    const showCombo = () => {
      if (!state.selectedCombo) {
        $("#combo-detail").innerHTML = "";
        return;
      }
      const numbers = state.selectedCombo.split("-").map(Number),
        matches = rows.filter((r) =>
          numbers.every((n) => r.numbers.includes(n)),
        );
      $("#combo-detail").innerHTML =
        `<h3>${numbers.join(" · ")} 조합</h3><p class="small muted">${rows.length}회 중 ${matches.length}회 · ${pct(matches.length / rows.length)}</p>${drawList(matches)}`;
      $$("[data-combo]").forEach((b) =>
        b.classList.toggle("selected", b.dataset.combo === state.selectedCombo),
      );
    };
    $$("[data-combo]").forEach(
      (b) =>
        (b.onclick = () => {
          state.selectedCombo = b.dataset.combo;
          showCombo();
        }),
    );
    function showPairs() {
      const counts = Array(45).fill(0);
      result.pair_counts.forEach(([a, b, n]) => {
        if (a === state.pairNumber) counts[b - 1] = n;
        if (b === state.pairNumber) counts[a - 1] = n;
      });
      $("#pair-grid").innerHTML = numberGrid(counts, rows.length, {
        attr: "partner",
        omit: state.pairNumber,
      });
      $("#pair-detail").textContent =
        "상대 번호를 선택하면 두 번호의 출현율을 확인합니다.";
      $$("[data-partner]").forEach(
        (b) =>
          (b.onclick = () => {
            $("#pair-detail").textContent =
              `${state.pairNumber} · ${b.dataset.partner} 조합: ${rows.length}회 중 ${counts[+b.dataset.partner - 1]}회 (${pct(counts[+b.dataset.partner - 1] / rows.length)})`;
          }),
      );
    }
    $("#pair-number").onchange = (e) => {
      state.pairNumber = +e.target.value;
      showPairs();
    };
    showCombo();
    showPairs();
  } catch (error) {
    if (seq === combinationSequence && state.page === "combinations") {
      $("#combo-content").innerHTML = empty("조합을 불러오지 못했습니다.");
      showError(error.message);
    }
  }
}

function renderYearly() {
  const years = [
    ...new Set(data.draws.map((r) => r.draw_date.slice(0, 4))),
  ].reverse();
  const rows =
    state.year === "rolling"
      ? data.events.scopes.year.baseline.draw_numbers.map((n) => byRound.get(n))
      : data.draws.filter((r) => r.draw_date.startsWith(state.year));
  if (!rows.some((r) => r.draw_no === state.selectedDraw))
    state.selectedDraw = rows.at(-1).draw_no;
  const latestYear = years[0];
  content.innerHTML = `<div class="filters"><label>연도·기간<select id="calendar-year"><option value="rolling" ${state.year === "rolling" ? "selected" : ""}>최근 1년</option>${years.map((y) => `<option value="${y}" ${state.year === y ? "selected" : ""}>${y}년${y === latestYear ? " (현재 적재분)" : ""}</option>`).join("")}</select></label><label>강조할 번호<select id="year-number"><option value="0">전체 번호</option>${Array.from({ length: 45 }, (_, i) => `<option value="${i + 1}" ${state.yearNumber === i + 1 ? "selected" : ""}>${i + 1}번</option>`).join("")}</select></label></div><div class="stats-row">${stat("기간 내 추첨", `${rows.length}회`, `${rows[0].draw_date} ~ ${rows.at(-1).draw_date}`)}${stat("집계한 번호", `${rows.length * 6}개`, "회차별 본번호 6개 합계")}${stat("강조 번호 출현", state.yearNumber ? `${rows.filter((r) => r.numbers.includes(state.yearNumber)).length}회` : "전체", state.yearNumber ? `${state.yearNumber}번 기준` : "번호를 선택해 흐름을 확인하세요")}</div><section class="card"><div class="card-header"><div><h2>날짜별 당첨 번호</h2><p>행은 추첨일, 열은 1~45번 · 색이 있는 칸이 당첨 번호입니다.</p></div></div><div class="timeline-wrap"><div class="timeline"><div class="timeline-row timeline-head"><span>추첨일 / 번호</span>${Array.from({ length: 45 }, (_, i) => `<span>${i + 1}</span>`).join("")}</div>${rows.map((r) => `<div class="timeline-row ${r.draw_no === state.selectedDraw ? "chosen" : ""}" data-timeline-row="${r.draw_no}"><button class="draw-date" data-draw="${r.draw_no}" aria-label="${r.draw_date}, ${r.draw_no}회, 번호 ${r.numbers.join(", ")}">${r.draw_date}</button>${Array.from({ length: 45 }, (_, i) => `<span aria-hidden="true" class="timeline-dot ${r.numbers.includes(i + 1) ? "hit" : ""} ${r.numbers.includes(i + 1) && state.yearNumber === i + 1 ? "highlight" : ""}"></span>`).join("")}</div>`).join("")}</div></div><div id="year-detail" class="detail" aria-live="polite"></div></section>`;
  const showDraw = () => {
    const r = byRound.get(state.selectedDraw);
    $("#year-detail").innerHTML =
      `<div class="row between"><div><h3>${r.draw_no}회 · ${r.draw_date}</h3><p class="small muted">1등 ${r.rank_1_winners == null ? "자료 없음" : r.rank_1_winners + "게임"} · 1게임당 ${won(r.rank_1_prize_krw)}</p></div><div class="row">${balls(r.numbers)}<span class="bonus-plus">+</span>${ball(r.bonus_number)}</div></div>`;
    $$("[data-timeline-row]").forEach((n) =>
      n.classList.toggle(
        "chosen",
        +n.dataset.timelineRow === state.selectedDraw,
      ),
    );
  };
  $$("[data-draw]").forEach(
    (b) =>
      (b.onclick = () => {
        state.selectedDraw = +b.dataset.draw;
        showDraw();
      }),
  );
  $("#calendar-year").onchange = (e) => {
    state.year = e.target.value;
    renderYearly();
  };
  $("#year-number").onchange = (e) => {
    state.yearNumber = +e.target.value;
    renderYearly();
  };
  showDraw();
}

function heatTable(cohorts, { type, selectedNumber, selectedKey }) {
  // All columns, including the baseline, share the visible range.
  const scale = rateScale(cohorts.flatMap((c) => c.number_rates));
  return `<div class="heat-wrap"><table class="heat-table ${type}"><thead><tr><th scope="col">번호</th>${cohorts.map((c) => `<th scope="col">${c.label}<br><span class="muted">${fmt.format(c.draw_count)}회</span></th>`).join("")}</tr></thead><tbody>${Array.from(
    { length: 45 },
    (_, i) =>
      `<tr><th scope="row">${i + 1}</th>${cohorts
        .map((c) => {
          const rate = c.number_rates[i];
          return `<td><button class="heat-cell ${rate == null ? "empty-cell" : ""}" style="${rateColorStyle(rate, scale)}" data-rate="${rate ?? ""}" data-heat-key="${c.key}" data-heat-number="${i + 1}" aria-pressed="${selectedNumber === i + 1 && String(selectedKey) === String(c.key)}" aria-label="${c.label}, ${i + 1}번, ${c.draw_count}회 중 ${c.number_counts[i]}회, ${pct(rate)}" title="${c.label} · ${i + 1}번: ${c.number_counts[i]} / ${c.draw_count}회">${pct(rate)}</button></td>`;
        })
        .join("")}</tr>`,
  ).join("")}</tbody></table></div>${rateLegend(scale)}`;
}
function renderMonthly() {
  const scope = data.events.scopes[state.scope],
    cohorts = scope.monthly.map((m) => ({
      ...m,
      key: m.month,
      label: `${m.month}월`,
    }));
  content.innerHTML = `<div class="analysis-grid"><section class="card"><div class="card-header"><div><h2>월 × 번호 출현율</h2><p>칸을 선택하면 정확한 횟수와 해당 추첨을 확인합니다.</p></div><a class="text-button" href="./downloads/monthly_number_statistics.csv">CSV ↓</a></div>${heatTable(cohorts, { type: "monthly", selectedNumber: state.monthlyNumber, selectedKey: state.month })}</section><section class="card"><div id="monthly-detail" aria-live="polite"></div></section></div>`;
  function detail() {
    const cohort = scope.monthly[state.month - 1],
      n = state.monthlyNumber;
    const rows = cohort.draw_numbers
      .map((id) => byRound.get(id))
      .filter((r) => r.numbers.includes(n));
    $("#monthly-detail").innerHTML =
      `<div class="card-header"><div><h2>${state.month}월의 ${n}번</h2><p>${cohort.draw_count}회 중 ${cohort.number_counts[n - 1]}회 출현 · ${pct(cohort.number_rates[n - 1])}</p></div></div>${cohort.draw_count < 10 ? '<p class="warning">월별 표본이 10회 미만입니다. 작은 차이도 큰 비율로 나타납니다.</p>' : ""}<div class="detail"><h3>해당 번호가 나온 최근 추첨</h3>${drawList(rows, 8)}</div><button class="primary wide" id="monthly-generate" style="margin-top:20px">${state.month}월 테마로 번호 생성 →</button>`;
    $("#monthly-generate").onclick = () => useTheme("monthly");
  }
  $$("[data-heat-key]").forEach(
    (b) =>
      (b.onclick = () => {
        state.month = +b.dataset.heatKey;
        state.monthlyNumber = +b.dataset.heatNumber;
        $$("[data-heat-key]").forEach((c) =>
          c.setAttribute("aria-pressed", c === b),
        );
        detail();
      }),
  );
  detail();
}

function renderEvents() {
  normalizePhase();
  const scope = data.events.scopes[state.scope],
    event = scope.events[state.event];
  const cohorts = Object.entries(event.phases).map(([key, s]) => ({
    ...s,
    key,
    label: phaseNames[key],
  }));
  content.innerHTML = `<div class="filters"><label>행사 종류<select id="event-group">${eventOptions(state.event)}</select></label><label>살펴볼 추첨 시점<select id="event-phase">${phaseOptions(state.event, state.phase)}</select></label><a class="text-button" href="./downloads/event_number_statistics.csv">전체 통계 CSV ↓</a></div><div class="analysis-grid"><section class="card"><div class="card-header"><div><h2>${escapeHTML(event.label)}</h2><p>조건에 맞는 행사 ${event.event_count}건 · 전후 추첨이 모두 기간 안에 있는 행사</p></div></div><div class="phase-stats">${cohorts.map((c) => `<div class="phase-stat"><small>${c.label}</small><strong class="mono">${fmt.format(c.draw_count)}<span class="small muted"> 회</span></strong></div>`).join("")}</div>${event.event_count === 0 ? '<p class="warning">이 기간에는 비교 가능한 행사가 없습니다. 공란은 0%가 아닌 표본 없음을 의미합니다.</p>' : ""}${heatTable(cohorts, { type: "events", selectedNumber: state.eventNumber, selectedKey: state.phase })}</section><section class="card"><div id="event-detail" aria-live="polite"></div><div class="detail"><h3>전후를 나누는 기준</h3><p class="small muted" style="margin-top:8px">공휴일과 이어진 토·일요일을 하나의 기간으로 묶습니다. 직전 1회, 기간 중 모든 추첨, 직후 1회를 비교합니다. 선거는 투표일 전후를 비교합니다.</p><p class="small muted" style="margin-top:10px">다른 행사나 시점에 같은 추첨이 포함될 수 있습니다. 각 그룹은 독립된 표본이 아닙니다.</p></div></section></div>`;
  function detail(phase = state.phase) {
    const c = event.phases[phase],
      n = state.eventNumber,
      rows = c.draw_numbers
        .map((id) => byRound.get(id))
        .filter((r) => r.numbers.includes(n));
    $("#event-detail").innerHTML =
      `<div class="card-header"><div><h2>${phaseNames[phase]} · ${n}번</h2><p>${c.draw_count}회 중 ${c.number_counts[n - 1]}회 · ${pct(c.number_rates[n - 1])}</p></div></div>${c.draw_count < 10 ? '<p class="warning">표본이 10회 미만입니다. 과거 기록을 살펴보는 용도로 사용하세요.</p>' : ""}${drawList(rows, 8)}${phase !== "baseline" ? `<button class="primary wide" id="event-generate" style="margin-top:20px" ${!c.draw_count ? "disabled" : ""}>이 행사·시점으로 번호 생성 →</button>` : '<p class="small muted detail">전체 기간은 비교를 위한 기준 열입니다.</p>'}`;
    if ($("#event-generate"))
      $("#event-generate").onclick = () => useTheme("event", { phase });
  }
  $("#event-group").onchange = (e) => {
    state.event = e.target.value;
    normalizePhase();
    renderEvents();
  };
  $("#event-phase").onchange = (e) => {
    state.phase = e.target.value;
    renderEvents();
  };
  $$("[data-heat-key]").forEach(
    (b) =>
      (b.onclick = () => {
        state.eventNumber = +b.dataset.heatNumber;
        const phase = b.dataset.heatKey;
        if (phase !== "baseline") {
          state.phase = phase;
          $("#event-phase").value = phase;
        }
        $$("[data-heat-key]").forEach((c) =>
          c.setAttribute("aria-pressed", c === b),
        );
        detail(phase);
      }),
  );
  detail();
}

const metrics = {
  sales_amount_krw: ["판매액", "원"],
  sold_games_derived: ["판매 게임 수", "게임"],
  rank_1_prize_krw: ["1등 1게임당 당첨금", "원"],
  rank_1_winners: ["1등 당첨 게임 수", "게임"],
};
function renderFinance() {
  const rows = rowsForScope();
  if (state.financeIndex < 0 || state.financeIndex >= rows.length)
    state.financeIndex = rows.length - 1;
  const values = rows.map((r) => r[state.metric]).filter((v) => v != null),
    average = values.reduce((a, b) => a + b, 0) / values.length;
  const money = metrics[state.metric][1] === "원",
    format = money ? won : (v) => `${fmt.format(Math.round(v))}게임`;
  content.innerHTML = `<div class="filters"><label>비교 지표<select id="finance-metric">${Object.entries(
    metrics,
  )
    .map(
      ([key, [label]]) =>
        `<option value="${key}" ${state.metric === key ? "selected" : ""}>${label}</option>`,
    )
    .join(
      "",
    )}</select></label><button id="finance-generate" class="secondary">${state.metric === "rank_1_prize_krw" ? "당첨금" : "판매량"} 테마로 생성 →</button></div><div class="stats-row">${stat("기간 평균", format(average), `자료가 있는 ${values.length}회 기준`)}${stat("기간 최댓값", format(Math.max(...values)), metrics[state.metric][0])}${stat("누락된 회차", `${rows.length - values.length}회`, "누락값은 0으로 계산하지 않습니다")}</div><section class="card"><div class="card-header"><div><h2>${metrics[state.metric][0]} 추이</h2><p>${rows[0].draw_date} ~ ${rows.at(-1).draw_date} · 그래프나 슬라이더로 회차 선택</p></div></div><div class="line-chart" id="finance-chart"></div><div class="chart-controls"><label for="finance-slider" class="small muted">선택한 추첨 회차 <strong id="finance-selected-label"></strong></label><input id="finance-slider" type="range" min="0" max="${rows.length - 1}" value="${state.financeIndex}" aria-label="추첨 회차 선택"></div><div id="finance-detail" class="detail" aria-live="polite"></div></section><p class="warning">판매액·당첨금은 수집 원본의 값이며 공식 대조가 완료되지 않았습니다. 판매 게임 수는 판매액 ÷ 당시 1게임 가격으로 계산한 값입니다.</p>`;
  const node = $("#finance-chart");
  const draw = () =>
    drawTrend(node, rows, state.metric, state.financeIndex, (index) => {
      state.financeIndex = index;
      $("#finance-slider").value = index;
      update();
    });
  const update = () => {
    const r = rows[state.financeIndex];
    $("#finance-selected-label").textContent =
      `${r.draw_no}회 · ${r.draw_date}`;
    $("#finance-slider").setAttribute(
      "aria-valuetext",
      `${r.draw_no}회 ${r.draw_date}`,
    );
    $("#finance-detail").innerHTML =
      `<div class="row between"><h3>${r.draw_no}회 당첨 번호</h3>${balls(r.numbers, true)}</div><div class="finance-detail"><div><small>판매액</small><strong>${won(r.sales_amount_krw)}</strong></div><div><small>판매 게임 수</small><strong>${fmt.format(r.sold_games_derived)}게임</strong></div><div><small>1등 · 1게임당</small><strong>${won(r.rank_1_prize_krw)}</strong></div></div>`;
    draw();
  };
  $("#finance-slider").oninput = (e) => {
    state.financeIndex = +e.target.value;
    update();
  };
  $("#finance-metric").onchange = (e) => {
    state.metric = e.target.value;
    renderFinance();
  };
  $("#finance-generate").onclick = () =>
    useTheme(state.metric === "rank_1_prize_krw" ? "prize" : "sales");
  chartObserver?.disconnect();
  chartObserver = new ResizeObserver(draw);
  chartObserver.observe(node);
  update();
}
function drawTrend(node, rows, metric, selected, onSelect) {
  const width = Math.max(node.clientWidth, 230),
    height = 290,
    left = 50,
    right = 14,
    top = 16,
    bottom = 36,
    pw = width - left - right,
    ph = height - top - bottom;
  const max = Math.max(...rows.map((r) => r[metric] ?? 0), 1) * 1.05;
  const x = (i) => left + (i / (rows.length - 1 || 1)) * pw,
    y = (v) => top + (1 - v / max) * ph;
  let path = "",
    gap = true;
  rows.forEach((r, i) => {
    if (r[metric] == null) {
      gap = true;
      return;
    }
    path += `${gap ? "M" : "L"}${x(i).toFixed(1)},${y(r[metric]).toFixed(1)} `;
    gap = false;
  });
  const tickIndexes = [0, Math.floor((rows.length - 1) / 2), rows.length - 1];
  node.innerHTML = `<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-label="${metrics[metric][0]} 추이. 아래 슬라이더로 모든 회차를 확인할 수 있습니다.">${Array.from(
    { length: 5 },
    (_, i) => {
      const value = (max * i) / 4;
      return `<line class="chart-grid" x1="${left}" x2="${width - right}" y1="${y(value)}" y2="${y(value)}"/><text class="chart-axis" x="${left - 7}" y="${y(value) + 4}" text-anchor="end">${compact(value)}</text>`;
    },
  ).join(
    "",
  )}<path class="chart-line" d="${path}"/><line class="chart-selection" x1="${x(selected)}" x2="${x(selected)}" y1="${top}" y2="${height - bottom}"/>${rows[selected][metric] != null ? `<circle class="chart-point" cx="${x(selected)}" cy="${y(rows[selected][metric])}" r="4"/>` : ""}${tickIndexes.map((i, j) => `<text class="chart-axis" x="${x(i)}" y="${height - 10}" text-anchor="${j === 0 ? "start" : j === 2 ? "end" : "middle"}">${rows[i].draw_date.slice(0, 7)}</text>`).join("")}</svg>`;
  node.onclick = (event) => {
    const rect = node.getBoundingClientRect(),
      ratio = Math.max(0, Math.min(1, (event.clientX - rect.left - left) / pw));
    onSelect(Math.round(ratio * (rows.length - 1)));
  };
}

function renderAbout() {
  const m = data.metadata;
  content.innerHTML = `<article class="card methodology"><section><h2>현재 데이터 스냅샷</h2><p>${m.first_draw_date}부터 ${m.last_draw_date}까지 ${fmt.format(m.draw_count)}회가 저장되어 있습니다. 분석 기준일은 ${data.events.as_of}입니다. 최근 1년은 이 기준일로부터 1년 전까지이며, 페이지를 열 때 자동으로 새 회차를 수집하지 않습니다.</p><p>번호와 날짜는 두 공개 데이터의 ${fmt.format(m.validation.matched_number_and_date_rows)}개 행을 대조했습니다. 공식 결과와 직접 대조한 데이터는 아니며, 두 자료의 수집 경로가 서로 독립적인지도 확인하지 못했습니다. 판매액·당첨금은 별도의 공식 검증이 완료되지 않았습니다.</p><div class="download-links"><a class="secondary" href="./downloads/lotto_draws.csv">전체 추첨 CSV ↓</a><a class="secondary" href="./downloads/monthly_number_statistics.csv">월별 통계 CSV ↓</a><a class="secondary" href="./downloads/event_number_statistics.csv">행사 통계 CSV ↓</a><a class="secondary" href="./downloads/event_draw_memberships.csv">행사·추첨 연결 CSV ↓</a></div></section><section><h2>번호를 생성하는 방식</h2><p>I'm feeling lucky는 기간·최근 1년·월·연중 시기·행사·판매량·당첨금과 2·3·4개 반복 조합을 함께 반영합니다. 기준일은 저장된 최신 회차의 다음 추첨일이며, 표본 수가 적은 항목의 비중을 낮추고 같은 추첨 목록은 중복 반영하지 않습니다. 여러 후보 중 종합 점수를 가중치로 무작위 선택합니다. 점수는 과거 기록과의 부합 정도이며 당첨 확률이 아닙니다.</p><p>모든 세트는 1~45 중 중복 없는 번호 6개이며, 한 번의 생성 안에서 동일한 세트도 중복되지 않습니다. 무작위 테마는 동일 가중치, 빈도 테마는 해당 번호의 출현 횟수 + 1을 가중치로 뽑습니다. 저빈도 테마는 최다 출현 횟수 − 해당 번호의 횟수 + 1을 사용합니다.</p><p>조합 테마는 2회 이상 반복된 2개/3개 조합을 출현 횟수에 비례해 먼저 뽑고 나머지를 채웁니다. 월별·행사·판매량·당첨금 테마는 조건에 맞는 회차에서 번호별 빈도를 계산합니다. 판매량과 당첨금 테마는 각 지표 상위 25% 회차를 사용하며 경계의 동률을 포함합니다.</p><p>표본이 없는 조건은 생성하지 않습니다. 이 방식은 과거 기록을 활용한 선택 규칙이며 예측 모델이 아닙니다. 공정한 6/45 추첨에서 개별 6개 조합의 1등 확률은 모두 1 / 8,145,060입니다.</p></section><section><h2>통계의 분모와 행사 기간</h2><p>출현율은 그 번호 또는 조합이 나온 회차 수 ÷ 집계한 서로 다른 추첨 회차 수입니다. 보너스 번호는 제외합니다. 표본이 0이면 0% 대신 공란으로 표시합니다. 월별 통계는 양력 추첨월로 묶습니다.</p><p>공휴일과 인접한 토요일·일요일을 연속 기간으로 묶고 직전 1회, 기간 중 추첨 전부, 직후 1회를 비교합니다. 전후 추첨이 모두 분석 범위 안에 있는 행사만 포함합니다. 주 5일제 기준을 모든 연도에 같은 방식으로 적용한 분석 정의로, 과거 실제 근무 형태를 복원한 것은 아닙니다. 그룹과 시점 사이에 회차가 겹칠 수 있으므로 통계를 더하면 안 됩니다.</p><p>선거는 대통령선거·국회의원선거·전국동시지방선거이며 재보궐·사전투표는 제외합니다. 달력은 holidays 0.110의 규칙으로 생성 후 주요 날짜를 공식 자료와 대조했습니다. 전체 날짜를 공식 API에서 받은 자료는 아닙니다.</p></section><section><h2>출처</h2><ul><li><a href="${escapeHTML(m.sources.lotto_data.url)}" target="_blank" rel="noreferrer">회차별 번호·판매·당첨 데이터</a></li><li><a href="${escapeHTML(m.sources.project_l.url)}" target="_blank" rel="noreferrer">번호·날짜 교차 확인 자료</a></li><li><a href="https://www.kasi.re.kr/publication/post/newsMaterial/32031?cPage=3" target="_blank" rel="noreferrer">한국천문연구원 월력요항</a></li><li><a href="https://www.index.go.kr/unity/potal/main/EachDtlPageDetail.do?idx_cd=1747" target="_blank" rel="noreferrer">e-나라지표 공직선거 실시현황</a></li></ul></section></article>`;
}

$$("[data-page]").forEach(
  (button) => (button.onclick = () => go(button.dataset.page)),
);
$(".brand").onclick = (event) => {
  event.preventDefault();
  go("generate");
};
$("#global-scope").onchange = (event) => {
  state.scope = event.target.value;
  state.financeIndex = -1;
  render();
};
window.addEventListener("popstate", () => {
  state.page = pages[location.hash.slice(1)]
    ? location.hash.slice(1)
    : "generate";
  render();
});
async function boot() {
  try {
    data = await api("/api/data");
    byRound = new Map(data.draws.map((r) => [r.draw_no, r]));
    $("#snapshot").textContent =
      `${data.metadata.last_draw_date} 기준 · ${fmt.format(data.metadata.draw_count)}회`;
    $("#global-scope").disabled = false;
    $("#global-scope").options[0].textContent =
      `전체 이력 · ${fmt.format(data.events.scopes.all.baseline.draw_count)}회`;
    $("#global-scope").options[1].textContent =
      `최근 1년 · ${data.events.scopes.year.baseline.draw_count}회`;
    state.month = Number(data.events.as_of.slice(5, 7));
    state.page = pages[location.hash.slice(1)]
      ? location.hash.slice(1)
      : "generate";
    render();
  } catch (error) {
    showError(error.message);
    content.setAttribute("aria-busy", "false");
    content.innerHTML =
      '<div class="empty"><h3>데이터를 불러오지 못했습니다.</h3><p>서버 실행 상태를 확인한 뒤 다시 시도해 주세요.</p><button class="secondary" id="retry" style="margin-top:20px">다시 불러오기</button></div>';
    $("#retry").onclick = boot;
  }
}
boot();
