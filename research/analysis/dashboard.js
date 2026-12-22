// M8 history dashboard. Pure functions first (node-tested), then the page code.
// What a visitor types stays in this browser (localStorage) and is never sent anywhere.
"use strict";

const DAYS_PER_YEAR = 365.2425; // Bostadsförmedlingen's own queue-years figures use this
const MIN_CELL = 5; // fewer winners or contracts than this: only the count is shown
const LIMITS = { days: 36500, rent: 100000, points: 100000 };
const MAX_STORED = 2000; // longer stored values are ignored and swept (a full type pick fits)
const MAX_PICK = 4; // types or sizes ticked at once: side by side stays readable

// Where `mine` falls among the past winners of a cell: its quartiles say how often it
// would have been enough. Too-small cells (no quartiles) get no verdict.
function verdict(mine, cell) {
  if (typeof mine !== "number" || !Number.isFinite(mine)) return null;
  if (!cell || typeof cell.median !== "number") return null;
  if (mine >= cell.p75) return { level: 3, text: "won ≥ 3 in 4" };
  if (mine >= cell.median) return { level: 2, text: "won ≥ 1 in 2" };
  if (mine >= cell.p25) return { level: 1, text: "won ≥ 1 in 4" };
  return { level: 0, text: "won < 1 in 4" };
}

// Förvaltaren publishes only the average points of those who got a contract.
function fvVerdict(points, avg) {
  if (typeof points !== "number" || !Number.isFinite(points)) return null;
  if (typeof avg !== "number") return null;
  return points >= avg
    ? { level: 2, text: "at or above the average" }
    : { level: 0, text: "below the average" };
}

// BF counts queue time in days too; its statistics are in years.
function daysToYears(days) {
  return typeof days === "number" && Number.isFinite(days) ? days / DAYS_PER_YEAR : null;
}

// A typed whole number: spaces as thousands separators and a trailing "kr" are fine; anything
// else (signs, decimals, exponents, other digits) is refused with a short reason.
function parseWhole(text, max) {
  if (typeof text !== "string") return { value: null, error: null };
  if (text.length > 40) return { value: null, error: "Too long" };
  const t = text.replace(/[\s']/g, "").replace(/kr$/i, "");
  if (t === "") return { value: null, error: null };
  if (!/^[0-9]{1,9}$/.test(t)) return { value: null, error: "A whole number, e.g. 300" };
  const v = Number(t);
  if (v > max) return { value: null, error: `At most ${max.toLocaleString("en-GB")}` };
  return { value: v, error: null };
}

// A month range never mixes sources: the month the visitor just picked stays (even when the
// two ends swap), the other end moves inside its source. Unknown months give null (the caller
// falls back to the default).
function clampRange(months, from, to, changed) {
  const at = (m) => months.findIndex((x) => x.month === m);
  let a = at(from);
  let b = at(to);
  if (a < 0 || b < 0) return null;
  const keep = changed === "from" ? a : b;
  if (a > b) [a, b] = [b, a];
  let snapped = false;
  if (months[a].source !== months[b].source) {
    snapped = true;
    const src = months[keep].source;
    if (keep === a) while (months[b].source !== src) b -= 1;
    else while (months[a].source !== src) a += 1;
  }
  return { from: months[a].month, to: months[b].month, snapped };
}

// Förvaltaren over a span of years: contracts added up, averages weighted by contracts.
// rows: [year, area, rooms, contracts, avg points].
function fvRange(rows, from, to) {
  const [lo, hi] = from <= to ? [from, to] : [to, from];
  const cells = new Map();
  for (const [year, area, rooms, contracts, avg] of rows) {
    if (year < lo || year > hi) continue;
    const key = JSON.stringify([area, rooms]);
    const c = cells.get(key) || { area, rooms, contracts: 0, weighted: 0, counted: 0 };
    c.contracts += contracts;
    if (typeof avg === "number") {
      c.weighted += avg * contracts;
      c.counted += contracts;
    }
    cells.set(key, c);
  }
  return [...cells.values()]
    .sort((x, y) => (x.area < y.area ? -1 : x.area > y.area ? 1 : Number(x.rooms) - Number(y.rooms)))
    .map((c) => ({
      area: c.area,
      rooms: c.rooms,
      contracts: c.contracts,
      avg: c.counted >= MIN_CELL ? Math.round(c.weighted / c.counted) : null,
    }));
}

// A saved pick of types or sizes: a JSON list (or, as saved before, one value), kept only
// where it names a value offered now, in the offered order. Never empty while anything is
// offered: the fallback, else the first value.
function parsePick(saved, allowed, fallback) {
  const known = (list) => allowed.filter((v) => list.includes(v));
  let list = [];
  if (typeof saved === "string" && saved.length <= MAX_STORED) {
    if (saved.startsWith("[")) {
      try {
        const v = JSON.parse(saved);
        if (Array.isArray(v)) list = v.filter((x) => typeof x === "string");
      } catch (e) {
        list = [];
      }
    } else list = [saved];
  }
  let out = known(list).slice(0, MAX_PICK);
  if (!out.length) out = known(Array.isArray(fallback) ? fallback : []).slice(0, MAX_PICK);
  if (!out.length && allowed.length) out = [allowed[0]];
  return out;
}

// A tick or untick: the new pick in the offered order, or null when refused (unknown value,
// a fifth tick, or unticking the last one).
function nextPick(now, value, checked, allowed) {
  if (!allowed.includes(value)) return null;
  const set = new Set(now.filter((v) => v !== value));
  if (checked) set.add(value);
  const next = allowed.filter((v) => set.has(v));
  if (!next.length || next.length > MAX_PICK) return null;
  return next;
}

function niceMax(x) {
  if (!(x > 0) || !Number.isFinite(x)) return 1;
  const step = Math.pow(10, Math.floor(Math.log10(x)));
  for (const k of [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (k * step >= x) return k * step;
  return 10 * step;
}

const byMedian = (a, b) => (a.median - b.median) || (b.n - a.n) || String(a.label).localeCompare(String(b.label));

// Several picked types side by side, never pooled: one group per type in the picked order,
// each sorted by median; groups with no rows are left out.
function groupRows(rows, order) {
  return order
    .map((group) => ({ group, rows: rows.filter((r) => r.group === group).sort(byMedian) }))
    .filter((g) => g.rows.length);
}

function hasWhiskers(r) {
  return Number.isFinite(r.p10) && Number.isFinite(r.p90);
}

// One axis for every group, so the types compare at a glance.
function axisMax(rows) {
  return niceMax(Math.max(0, ...rows.map((r) => (hasWhiskers(r) ? r.p90 : (r.p75 ?? r.median)))));
}

// Inputs are for one area and type. Each rolling period belongs to its end year.
// Keep the latest first even if it is in conflict. Older periods are detail only.
function annualChart(leaders, official) {
  const years = new Map();
  function entry(year) {
    if (!years.has(year)) years.set(year, { year, periods: [] });
    return years.get(year);
  }
  for (const r of leaders) entry(r.year).leader = r;
  for (const r of official) entry(r.end.slice(0, 4)).periods.push(r);
  const rows = [...years.values()].sort((a, b) => a.year.localeCompare(b.year));
  for (const r of rows) r.periods.sort((a, b) => b.end.localeCompare(a.end));
  const visible = leaders.filter((r) => r.median != null);
  const averages = rows.map((r) => r.periods[0]?.avg).filter(Number.isFinite);
  const max = visible.length || averages.length ? niceMax(Math.max(axisMax(visible), ...averages)) : null;
  return { rows, max };
}

if (typeof module !== "undefined") {
  module.exports = {
    verdict, fvVerdict, daysToYears, parseWhole, clampRange, fvRange, parsePick, nextPick,
    groupRows, axisMax, hasWhiskers, annualChart, MAX_PICK,
  };
}

if (typeof document !== "undefined") {
  const D = JSON.parse(document.getElementById("data").textContent);
  const $ = (id) => document.getElementById(id);
  const ICONS = ["✕", "◔", "◑", "✓"]; // with the text, never color alone
  const fmt = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 1 });
  const MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
  const monthName = (ym) => `${MONTHS[+ym.slice(5, 7) - 1]} ${ym.slice(0, 4)}`;
  const dayName = (ymd) => `${+ymd.slice(8, 10)} ${monthName(ymd)}`;
  const SOURCE = { collector: "a 2026 collector of SSSB listings (sssb-stats)", own: "our own watch" };

  const store = {
    get(k) {
      try {
        const v = localStorage.getItem("hw." + k);
        return typeof v === "string" && v.length <= MAX_STORED ? v : null;
      } catch (e) {
        return null; // storage off or full: the page still works, it just forgets
      }
    },
    set(k, v) {
      try {
        if (v === "" || v === null) localStorage.removeItem("hw." + k);
        else localStorage.setItem("hw." + k, v);
      } catch (e) {
        /* storage off */
      }
    },
  };

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  const TYPED = { "sssb-days": LIMITS.days, "bf-days": LIMITS.days, "max-rent": LIMITS.rent, "fv-points": LIMITS.points };
  function typed(id) {
    const r = parseWhole($(id).value, TYPED[id]);
    $(id + "-err").textContent = r.error || "";
    $(id).setAttribute("aria-invalid", r.error ? "true" : "false");
    return r.value;
  }

  function options(s, values, label) {
    s.replaceChildren(...values.map((v) => {
      const o = el("option", "", label ? label(v) : String(v));
      o.value = String(v);
      return o;
    }));
  }

  function restore(id, values, fallback) {
    const saved = store.get(id);
    const all = values.map(String);
    if (saved !== null && all.includes(saved)) $(id).value = saved;
    else if (fallback !== undefined && all.includes(String(fallback))) $(id).value = String(fallback);
  }

  const shown = (r) => typeof r.median === "number";
  const money = (v) => (typeof v === "number" ? `${fmt.format(v)} kr` : "–");
  const spread = (r, unit) => `${fmt.format(r.median)} ${unit} (${fmt.format(r.p25)}–${fmt.format(r.p75)}) · n ${r.n}`;

  function drawBox(track, r, pos) {
    if (hasWhiskers(r)) {
      const whiskers = el("span", "whiskers");
      whiskers.style.left = pos(r.p10);
      whiskers.style.width = `calc(${pos(r.p90)} - ${pos(r.p10)})`;
      track.append(whiskers);
    }
    if (typeof r.p25 === "number" && typeof r.p75 === "number") {
      const band = el("span", "band");
      band.style.left = pos(r.p25);
      band.style.width = `calc(${pos(r.p75)} - ${pos(r.p25)})`;
      track.append(band);
    }
    const med = el("span", "median");
    med.style.left = pos(r.median);
    track.append(med);
  }

  // One row per cell: label · range bar (middle half, median tick, your marker) · numbers · rent · verdict
  function rangeTable(sections, o) {
    const t = el("table", "range");
    const h = el("thead");
    const hr = el("tr");
    for (const [cls, text] of [["label", o.head], ["bar", ""], ["nums", o.numsHead], ["rent", o.rent ? "Rent" : ""], ["verdict", o.mine === null ? "" : "You"]]) {
      hr.append(el("th", cls, text));
    }
    h.append(hr);
    t.append(h);
    const body = el("tbody");
    const pos = (v) => `${Math.max(0, Math.min(100, (v / o.max) * 100))}%`;
    for (const r of sections.flatMap((s) => [s, ...s.rows])) {
      if (r.rows) { // a section: a subheading only when several types are picked
        if (o.grouped) {
          const g = el("tr", "group");
          const th = el("th", "", o.groupName(r.group));
          th.colSpan = 5;
          g.append(th);
          body.append(g);
        }
        continue;
      }
      const tr = el("tr");
      const th = el("th", "label", r.label);
      th.title = r.label;
      tr.append(th);
      const bar = el("td", "bar");
      const track = el("div", "track");
      drawBox(track, r, pos);
      if (o.mine !== null) {
        const m = el("div", "mine");
        m.style.left = pos(o.mine);
        track.append(m);
      }
      bar.append(track);
      bar.setAttribute("aria-hidden", "true");
      const numbers = el("td", "nums", o.numbers(r));
      if (hasWhiskers(r)) {
        numbers.append(el("small", "tails", `P10–P90: ${fmt.format(r.p10)}–${fmt.format(r.p90)} ${o.unit}`));
      }
      tr.append(bar, numbers, el("td", "rent", o.rent ? money(r.rent) : ""));
      const v = o.verdict(r);
      const vc = el("td", "verdict");
      if (v) vc.append(el("span", `icon l${v.level}`, ICONS[v.level]), el("span", "", " " + v.text));
      tr.append(vc);
      body.append(tr);
    }
    const foot = el("tr", "axisrow");
    const a = el("div", "axis");
    a.append(el("span", "", "0"), el("span", "", fmt.format(o.max / 2)), el("span", "", `${fmt.format(o.max)} ${o.unit}`));
    const cell = el("td", "bar");
    cell.append(a);
    foot.append(el("th", "label"), cell, el("td", "nums"), el("td", "rent"), el("td", "verdict"));
    body.append(foot);
    t.append(body);
    return t;
  }

  // The main rows, then folded away: rows over the visitor's rent, and rows without figures
  // (too few homes, or held back so two tables can't be compared to single out one home).
  // Rows carry a `group` (their type); o.order lists the picked groups.
  function cellsBlock(target, rows, o) {
    target.replaceChildren();
    const grouped = o.order.length > 1;
    const name = (g) => (o.groupName ? o.groupName(g) : String(g));
    const big = rows.filter(shown);
    const isOver = (r) => o.maxRent !== null && typeof r.rent === "number" && r.rent > o.maxRent;
    const main = groupRows(big.filter((r) => !isOver(r)), o.order);
    const over = groupRows(big.filter(isOver), o.order);
    const small = rows.filter((r) => !shown(r));
    const opts = { ...o, max: axisMax(big), grouped, groupName: name };
    if (main.length) target.append(rangeTable(main, opts));
    else if (big.length) target.append(el("p", "muted", "Every row is over your max rent: see below."));
    else target.append(el("p", "muted", o.empty));
    if (over.length) {
      const d = el("details", "fold");
      const count = over.reduce((s, g) => s + g.rows.length, 0);
      d.append(el("summary", "", `Over your max rent (${count})`), rangeTable(over, opts));
      target.append(d);
    }
    if (small.length) {
      const d = el("details", "fold");
      d.append(el("summary", "", `Not shown (${small.length})`));
      const full = (r) => (grouped ? `${r.label} · ${name(r.group)}` : String(r.label));
      const names = small.map(full).map((t, i) => [t, small[i].n]).sort((x, y) => x[0].localeCompare(y[0])).map(([t, n]) => `${t} (n ${n})`);
      d.append(el("p", "muted", names.join(" · ")));
      target.append(d);
    }
  }

  // Type and size pickers: a <details class="pick"> holding one checkbox per value. `picks`
  // keeps what the visitor ticked (as saved); `drawPick` returns what applies now.
  const picks = {};
  const shownPick = {};
  const roomLabel = (v) => `${v} room${v === "1" ? "" : "s"}`;
  const typeLabel = (v) => (v === "" ? "(no type)" : v);

  function summaryText(picked, label, noun) {
    if (!picked.length) return "–";
    const joined = picked.map(label).join(" + ");
    return picked.length === 1 || joined.length <= 34 ? joined : `${picked.length} ${noun}`;
  }

  function drawPick(id, values, fallback, label, noun) {
    const picked = parsePick(picks[id] === undefined ? store.get(id) : picks[id], values, fallback);
    shownPick[id] = { picked, values };
    const box = $(id);
    const panel = box.querySelector(".panel");
    const key = JSON.stringify(values);
    if (panel.dataset.values !== key) {
      panel.dataset.values = key;
      panel.replaceChildren(el("p", "hint", `Up to ${MAX_PICK} at a time.`), ...values.map((v) => {
        const row = el("label", "check");
        const c = el("input");
        c.type = "checkbox";
        c.value = v;
        c.addEventListener("change", () => togglePick(id, v, c));
        row.append(c, el("span", "", label(v)));
        return row;
      }));
    }
    for (const c of panel.querySelectorAll("input")) {
      c.checked = picked.includes(c.value);
      c.disabled = !c.checked && picked.length >= MAX_PICK; // a fifth can't be ticked
    }
    box.querySelector("summary").textContent = summaryText(picked, label, noun);
    return picked;
  }

  function togglePick(id, value, box) {
    const now = shownPick[id] || { picked: [], values: [] };
    const next = nextPick(now.picked, value, box.checked, now.values);
    if (!next) { // refused: at least one stays ticked, at most MAX_PICK
      box.checked = !box.checked;
      return;
    }
    picks[id] = JSON.stringify(next);
    store.set(id, picks[id]);
    renderAll();
  }

  // A From–To pair of selects; returns the checked range or the default.
  function pickRange(prefix, values, fallback, clamp) {
    const f = $(prefix + "-from").value;
    const t = $(prefix + "-to").value;
    let r = clamp(f, t);
    if (!r) r = { ...fallback, snapped: false };
    $(prefix + "-from").value = String(r.from);
    $(prefix + "-to").value = String(r.to);
    store.set(prefix + "-from", String(r.from));
    store.set(prefix + "-to", String(r.to));
    return r;
  }

  function renderSssb(changed) {
    const months = D.sssb.months;
    if (!months.length) {
      $("sssb-table").replaceChildren(el("p", "muted", "No SSSB data."));
      return;
    }
    const types = drawPick("sssb-type", D.sssb.types, [D.sssb.types[0]], String, "types");
    const range = pickRange("sssb", months, D.sssb.default, (f, t) => clampRange(months, f, t, changed));
    const src = (months.find((m) => m.month === range.from) || {}).source;
    $("sssb-note").textContent = (range.snapped
      ? "A range can't cross from November to December 2026 (two different sources), so it was shortened. "
      : "") + `These months come from ${SOURCE[src] || "–"}` + (src === "own" && D.sssb.own_range
      ? `, which has looked since ${dayName(D.sssb.own_range.from)} (last ${dayName(D.sssb.own_range.to)}).`
      : ".");
    const mine = typed("sssb-days");
    const inRange = D.sssb.cells[`${range.from}..${range.to}`] || [];
    $("sssb-n").textContent = String(new Set(inRange.map((c) => c.area)).size);
    const cells = inRange.filter((c) => types.includes(c.type));
    cellsBlock($("sssb-table"), cells.map((c) => ({ ...c, label: c.area, group: c.type })), {
      mine, order: types, maxRent: typed("max-rent"), unit: "days", rent: true, head: "Area",
      numsHead: "Winner's days: median (middle half)",
      numbers: (r) => spread(r, "days"),
      verdict: (r) => verdict(mine, r),
      empty: "No closed listings of the picked types in these months.",
    });
    const byMonth = D.sssb.by_month.filter((r) => types.includes(r.type) && r.month >= range.from && r.month <= range.to);
    cellsBlock($("sssb-month"), byMonth.map((r) => ({ ...r, label: monthName(r.month), group: r.type })), {
      mine, order: types, maxRent: null, unit: "days", rent: false, head: "Month", numsHead: "Winner's days",
      numbers: (r) => spread(r, "days"),
      verdict: (r) => verdict(mine, r),
      empty: "No closed listings of the picked types in these months.",
    });
  }

  const bfCells = (key) => (D.bf.cells[key] || []).map((row) => Object.fromEntries(D.bf.cols.map((c, i) => [c, row[i]])));

  function drawAnnual(leaders, official) {
    const target = $("annual");
    const { rows, max } = annualChart(leaders, official);
    const pos = (v) => (100 * v / max) + "%";
    const days = (v) => v == null ? "–" : fmt.format(v);
    const dates = (r) => dayName(r.start) + " – " + dayName(r.end);
    target.replaceChildren();
    if (!leaders.length) target.append(el("p", "note", "No archived leaders for this area and type."));
    else if (!leaders.some(shown)) target.append(el("p", "note", "All archive figures except counts are hidden for privacy."));
    if (!official.length) target.append(el("p", "note", "No published averages captured for this area and type."));

    const head = el("div", "year-line year-head");
    const axis = el("div", "axis");
    if (max != null) axis.append(el("span", "", "0"), el("span", "", days(max / 2)), el("span", "", days(max)));
    head.append(el("span", "", "Year"), axis, el("span", "", "Median"), el("span", "", "SSSB"), el("span", "", "n"));
    target.append(head);

    let previous;
    for (const { year, leader, periods } of rows) {
      if (previous && +year > previous + 1) {
        const first = previous + 1, last = +year - 1;
        const gap = first === last ? first : first + "–" + last;
        target.append(el("div", "year-gap", gap + " · No observations"));
      }
      previous = +year;
      const latest = periods[0];
      const fold = el("details");
      const summary = el("summary", "year-line");
      const label = el("span", "", year);
      if (year === "2026") label.append(el("small", "", "Jan–May"));
      const track = el("span", max == null ? "" : "annual-track");
      track.setAttribute("aria-hidden", "true");
      if (leader && shown(leader)) drawBox(track, leader, pos);
      if (latest?.avg != null) {
        const dot = el("i", "official-dot");
        dot.style.left = pos(latest.avg);
        track.append(dot);
      }
      if (latest) summary.title = "SSSB · " + dates(latest);
      const median = days(leader?.median);
      const avg = latest && latest.avg == null ? "!" : days(latest?.avg);
      const n = leader?.n ?? 0;
      summary.append(label, track, el("span", "", median), el("span", "", avg), el("span", "", n));
      summary.setAttribute("aria-label", [
        year === "2026" ? "January to May 2026" : year, "archive median " + median, "SSSB average " + avg, n + " archived listings",
      ].join(", "));

      const detail = el("div", "annual-detail");
      if (leader && shown(leader)) {
        const tails = hasWhiskers(leader) ? " · P10–P90 " + days(leader.p10) + "–" + days(leader.p90) : "";
        detail.append(el("p", "", "Archive · Median " + median + " days · P25–P75 " +
          days(leader.p25) + "–" + days(leader.p75) + tails));
      } else {
        detail.append(el("p", "muted", leader ? "Archive figures hidden for privacy." : "No archived leaders."));
      }
      if (latest) {
        detail.append(el("p", "muted", "SSSB winning averages · Latest first"));
        for (const r of periods) {
          const line = el("div", "period");
          line.append(el("span", "", dates(r)), el("strong", "", r.avg == null ? "Conflict" : days(r.avg) + " days"));
          detail.append(line);
        }
      } else detail.append(el("p", "muted", "No official period captured."));
      fold.append(summary, detail);
      target.append(fold);
    }
  }

  function setupOlder() {
    const { leaders, official } = D.older;
    const all = [...leaders, ...official];
    const area = $("older-area"), type = $("older-type");
    options(area, [...new Set(all.map((r) => r.area))].sort(), (a) => a || "Unknown area");
    if (all.some((r) => r.area === "Lappkärrsberget")) area.value = "Lappkärrsberget";

    function draw() {
      const matches = (r) => r.area === area.value && r.type === type.value;
      drawAnnual(leaders.filter(matches), official.filter(matches));
    }

    function chooseArea() {
      const previous = type.value || "Rum i korridor";
      const types = [...new Set(all.filter((r) => r.area === area.value).map((r) => r.type))].sort();
      options(type, types);
      if (types.includes(previous)) type.value = previous;
      draw();
    }
    area.addEventListener("change", chooseArea);
    type.addEventListener("change", draw);
    chooseArea();
  }

  function renderBf() {
    if (!D.bf.years.length) {
      $("bf-table").replaceChildren(el("p", "muted", "No BF data."));
      return;
    }
    const range = pickRange("bf", D.bf.years, D.bf.default, (f, t) => {
      if (!D.bf.years.includes(f) || !D.bf.years.includes(t)) return null;
      return f <= t ? { from: f, to: t } : { from: t, to: f };
    });
    const all = bfCells(`${range.from}..${range.to}`);
    $("bf-n").textContent = String(new Set(all.map((c) => c.kommun)).size);
    // the visitor's picks, where this range has them
    const types = [...new Set(all.map((c) => c.type))].sort();
    const bfTypes = drawPick("bf-type", types, ["Studentlägenhet"], typeLabel, "types");
    const rooms = [...new Set(all.filter((c) => bfTypes.includes(c.type)).map((c) => c.rooms))].sort((a, b) => Number(a) - Number(b));
    const bfRooms = drawPick("bf-rooms", rooms, ["1"], roomLabel, "sizes");
    const order = bfTypes.flatMap((t) => bfRooms.map((r) => JSON.stringify([t, r])));
    const days = typed("bf-days");
    const mine = daysToYears(days);
    $("bf-mine").textContent = mine === null ? "" : `Your ${fmt.format(days)} days are ${fmt.format(mine)} queue years.`;
    const rows = all.filter((c) => bfTypes.includes(c.type) && bfRooms.includes(c.rooms))
      .map((c) => ({ ...c, label: c.kommun, group: JSON.stringify([c.type, c.rooms]) }));
    cellsBlock($("bf-table"), rows, {
      mine, order, groupName: (g) => {
        const [t, r] = JSON.parse(g);
        return `${typeLabel(t)} · ${roomLabel(r)}`;
      },
      maxRent: typed("max-rent"), unit: "years", rent: true, head: "Municipality",
      numsHead: "Tenant's queue years: median (middle half)",
      numbers: (r) => spread(r, "yrs"),
      verdict: (r) => verdict(mine, r),
      empty: "No municipality had 10 or more lettings of the picked types and sizes in these years.",
    });
  }

  function renderFv() {
    const show = $("show-fv").checked;
    $("fv").hidden = !show;
    if (!show) return;
    if (!D.fv.years.length) {
      $("fv-table").replaceChildren(el("p", "muted", "No Förvaltaren data."));
      return;
    }
    const years = D.fv.years.map(String);
    const range = pickRange("fv", years, D.fv.default, (f, t) => {
      if (!years.includes(f) || !years.includes(t)) return null;
      return f <= t ? { from: f, to: t } : { from: t, to: f };
    });
    const cells = fvRange(D.fv.rows, Number(range.from), Number(range.to));
    const rooms = [...new Set(cells.map((c) => c.rooms))].sort((a, b) => Number(a) - Number(b));
    const fvRooms = drawPick("fv-rooms", rooms, ["1"], roomLabel, "sizes");
    const mine = typed("fv-points");
    const rows = cells.filter((c) => fvRooms.includes(c.rooms)).map((c) => ({
      label: c.area, group: c.rooms, n: c.contracts, median: c.avg, p25: null, p75: null, rent: null,
    }));
    cellsBlock($("fv-table"), rows, {
      mine, order: fvRooms, groupName: roomLabel, maxRent: null, unit: "points", rent: false, head: "Area", numsHead: "Average points",
      numbers: (r) => `${fmt.format(r.median)} · ${r.n} contracts`,
      verdict: (r) => fvVerdict(mine, r.median),
      empty: "No contracts of the picked sizes in these years.",
    });
  }

  function renderAll(changed) {
    try {
      renderSssb(changed);
      renderBf();
      renderFv();
      $("oops").hidden = true;
    } catch (e) {
      $("oops").hidden = false; // never a silent blank: say so, keep what was drawn
    }
  }

  // Setup: selects from the data; saved values are checked like typed ones.
  setupOlder();
  $("areas-sssb").textContent = D.sssb.areas.join(", ") || "–";
  $("areas-bf").textContent = D.bf.kommuner.join(", ") || "–";
  $("areas-fv").textContent = D.fv.areas.join(", ") || "–";
  $("fv-n").textContent = String(D.fv.areas.length);
  const closePicks = (except) => {
    for (const d of document.querySelectorAll("details.pick[open]")) if (d !== except) d.open = false;
  };
  const pickOf = (node) => (node && node.closest ? node.closest("details.pick") : null);
  // pointerdown as well: iOS Safari sends no click for a tap on plain text
  for (const ev of ["pointerdown", "click"]) document.addEventListener(ev, (e) => closePicks(pickOf(e.target)));
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    const inside = pickOf(document.activeElement);
    if (inside) inside.querySelector("summary").focus(); // keep the keyboard where it was
    closePicks(null);
  });
  for (const d of document.querySelectorAll("details.pick")) { // tabbing out closes it
    d.addEventListener("focusout", (e) => {
      // only when focus lands on something else: Safari focuses nothing on a mouse click
      if (e.relatedTarget && !d.contains(e.relatedTarget)) d.open = false;
    });
  }
  for (const end of ["sssb-from", "sssb-to"]) {
    const s = $(end);
    s.replaceChildren();
    for (const src of ["collector", "own"]) {
      const ms = D.sssb.months.filter((m) => m.source === src);
      if (!ms.length) continue;
      const g = el("optgroup");
      g.label = src === "collector" ? "2026 collector" : "Our watch";
      for (const m of ms) {
        const o = el("option", "", monthName(m.month));
        o.value = m.month;
        g.append(o);
      }
      s.append(g);
    }
    if (D.sssb.default) restore(end, D.sssb.months.map((m) => m.month), end === "sssb-from" ? D.sssb.default.from : D.sssb.default.to);
  }
  for (const end of ["bf-from", "bf-to"]) {
    options($(end), D.bf.years);
    if (D.bf.default) restore(end, D.bf.years, end === "bf-from" ? D.bf.default.from : D.bf.default.to);
  }
  for (const end of ["fv-from", "fv-to"]) {
    options($(end), D.fv.years);
    if (D.fv.default) restore(end, D.fv.years, end === "fv-from" ? D.fv.default.from : D.fv.default.to);
  }
  $("show-fv").checked = store.get("show-fv") === "1";

  try { // drop anything oversized someone left under our prefix (store.get ignores it anyway)
    for (let i = localStorage.length - 1; i >= 0; i -= 1) {
      const k = localStorage.key(i);
      if (k && k.startsWith("hw.") && String(localStorage.getItem(k)).length > MAX_STORED) localStorage.removeItem(k);
    }
  } catch (e) {
    /* storage off */
  }
  for (const id of Object.keys(TYPED)) {
    const saved = store.get(id);
    if (saved !== null) {
      if (parseWhole(saved, TYPED[id]).value === null) store.set(id, "");
      else $(id).value = saved;
    }
    $(id).addEventListener("input", () => {
      const v = $(id).value.trim();
      store.set(id, parseWhole(v, TYPED[id]).value === null ? "" : v);
      renderAll();
    });
  }
  for (const id of ["sssb-from", "sssb-to", "bf-from", "bf-to", "fv-from", "fv-to"]) {
    $(id).addEventListener("change", () => {
      store.set(id, $(id).value);
      renderAll(id.endsWith("-from") ? "from" : "to");
    });
  }
  $("show-fv").addEventListener("change", () => {
    store.set("show-fv", $("show-fv").checked ? "1" : "");
    renderAll();
  });
  $("forget").addEventListener("click", () => {
    try {
      for (let i = localStorage.length - 1; i >= 0; i -= 1) {
        const k = localStorage.key(i);
        if (k && k.startsWith("hw.")) localStorage.removeItem(k);
      }
    } catch (e) {
      /* storage off: nothing was kept */
    }
    for (const id of Object.keys(TYPED)) $(id).value = "";
    for (const id of Object.keys(picks)) delete picks[id]; // ticks back to the defaults
    $("show-fv").checked = false;
    renderAll();
  });
  renderAll();
}
