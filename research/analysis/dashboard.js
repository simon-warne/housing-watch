// M8 history dashboard. Pure functions first (node-tested), then the page code.
// What a visitor types stays in this browser (localStorage) and is never sent anywhere.
"use strict";

const DAYS_PER_YEAR = 365.2425; // Bostadsförmedlingen's own queue-years figures use this
const MIN_CELL = 5; // fewer winners or contracts than this: only the count is shown
const LIMITS = { days: 36500, rent: 100000, points: 100000 };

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

if (typeof module !== "undefined") {
  module.exports = { verdict, fvVerdict, daysToYears, parseWhole, clampRange, fvRange };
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
        return typeof v === "string" && v.length <= 200 ? v : null;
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

  function niceMax(x) {
    if (!(x > 0) || !Number.isFinite(x)) return 1;
    const step = Math.pow(10, Math.floor(Math.log10(x)));
    for (const k of [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (k * step >= x) return k * step;
    return 10 * step;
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
  const byMedian = (a, b) => (a.median - b.median) || (b.n - a.n) || String(a.label).localeCompare(String(b.label));
  const money = (v) => (typeof v === "number" ? `${fmt.format(v)} kr` : "–");
  const spread = (r, unit) => `${fmt.format(r.median)} ${unit} (${fmt.format(r.p25)}–${fmt.format(r.p75)}) · n ${r.n}`;

  // One row per cell: label · range bar (middle half, median tick, your marker) · numbers · rent · verdict
  function rangeTable(rows, o) {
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
    for (const r of rows) {
      const tr = el("tr");
      const th = el("th", "label", r.label);
      th.title = r.label;
      tr.append(th);
      const bar = el("td", "bar");
      const track = el("div", "track");
      if (typeof r.p25 === "number" && typeof r.p75 === "number") {
        const band = el("div", "band");
        band.style.left = pos(r.p25);
        band.style.width = `calc(${pos(r.p75)} - ${pos(r.p25)})`;
        track.append(band);
      }
      const med = el("div", "median");
      med.style.left = pos(r.median);
      track.append(med);
      if (o.mine !== null) {
        const m = el("div", "mine");
        m.style.left = pos(o.mine);
        track.append(m);
      }
      bar.append(track);
      tr.append(bar, el("td", "nums", o.numbers(r)), el("td", "rent", o.rent ? money(r.rent) : ""));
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
  function cellsBlock(target, rows, o) {
    target.replaceChildren();
    const big = rows.filter(shown);
    const over = big.filter((r) => o.maxRent !== null && typeof r.rent === "number" && r.rent > o.maxRent);
    const main = big.filter((r) => !over.includes(r)).sort(byMedian);
    const small = rows.filter((r) => !shown(r));
    const max = niceMax(Math.max(0, ...big.map((r) => (typeof r.p75 === "number" ? r.p75 : r.median))));
    if (main.length) target.append(rangeTable(main, { ...o, max }));
    else if (big.length) target.append(el("p", "muted", "Every row is over your max rent: see below."));
    else target.append(el("p", "muted", o.empty));
    if (over.length) {
      const d = el("details", "fold");
      d.append(el("summary", "", `Over your max rent (${over.length})`), rangeTable(over.sort(byMedian), { ...o, max }));
      target.append(d);
    }
    if (small.length) {
      const d = el("details", "fold");
      d.append(el("summary", "", `Not shown (${small.length})`));
      const names = small.sort((x, y) => String(x.label).localeCompare(String(y.label))).map((r) => `${r.label} (n ${r.n})`);
      d.append(el("p", "muted", names.join(" · ")));
      target.append(d);
    }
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
    const type = $("sssb-type").value;
    const range = pickRange("sssb", months, D.sssb.default, (f, t) => clampRange(months, f, t, changed));
    const src = (months.find((m) => m.month === range.from) || {}).source;
    $("sssb-note").textContent = (range.snapped
      ? "A range can't cross from November to December 2026 (two different sources), so it was shortened. "
      : "") + `These months come from ${SOURCE[src] || "–"}` + (src === "own" && D.sssb.own_range
      ? `, which has looked since ${dayName(D.sssb.own_range.from)} (last ${dayName(D.sssb.own_range.to)}).`
      : ".");
    const mine = typed("sssb-days");
    const cells = (D.sssb.cells[`${range.from}..${range.to}`] || []).filter((c) => c.type === type);
    cellsBlock($("sssb-table"), cells.map((c) => ({ ...c, label: c.area })), {
      mine, maxRent: typed("max-rent"), unit: "days", rent: true, head: "Area",
      numsHead: "Winner's days: median (middle half)",
      numbers: (r) => spread(r, "days"),
      verdict: (r) => verdict(mine, r),
      empty: "No closed listings of this type in these months.",
    });
    const inRange = D.sssb.by_month.filter((r) => r.type === type && r.month >= range.from && r.month <= range.to);
    cellsBlock($("sssb-month"), inRange.map((r) => ({ ...r, label: monthName(r.month) })), {
      mine, maxRent: null, unit: "days", rent: false, head: "Month", numsHead: "Winner's days",
      numbers: (r) => spread(r, "days"),
      verdict: (r) => verdict(mine, r),
      empty: "No closed listings of this type in these months.",
    });
  }

  const bfCells = (key) => (D.bf.cells[key] || []).map((row) => Object.fromEntries(D.bf.cols.map((c, i) => [c, row[i]])));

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
    const types = [...new Set(all.map((c) => c.type))].sort();
    const keepType = store.get("bf-type") || $("bf-type").value; // the visitor's pick, if this range has it
    options($("bf-type"), types);
    $("bf-type").value = types.includes(keepType) ? keepType : types.includes("Studentlägenhet") ? "Studentlägenhet" : types[0] || "";
    const type = $("bf-type").value;
    const rooms = [...new Set(all.filter((c) => c.type === type).map((c) => c.rooms))].sort((a, b) => Number(a) - Number(b));
    const keepRooms = store.get("bf-rooms") || $("bf-rooms").value;
    options($("bf-rooms"), rooms, (v) => `${v} room${v === "1" ? "" : "s"}`);
    $("bf-rooms").value = rooms.includes(keepRooms) ? keepRooms : rooms.includes("1") ? "1" : rooms[0] || "";
    const days = typed("bf-days");
    const mine = daysToYears(days);
    $("bf-mine").textContent = mine === null ? "" : `Your ${fmt.format(days)} days are ${fmt.format(mine)} queue years.`;
    const rows = all.filter((c) => c.type === type && c.rooms === $("bf-rooms").value).map((c) => ({ ...c, label: c.kommun }));
    cellsBlock($("bf-table"), rows, {
      mine, maxRent: typed("max-rent"), unit: "years", rent: true, head: "Municipality",
      numsHead: "Tenant's queue years: median (middle half)",
      numbers: (r) => spread(r, "yrs"),
      verdict: (r) => verdict(mine, r),
      empty: "No municipality had 10 or more lettings of this type and size in these years.",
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
    const keep = store.get("fv-rooms") || $("fv-rooms").value;
    options($("fv-rooms"), rooms, (v) => `${v} room${v === "1" ? "" : "s"}`);
    $("fv-rooms").value = rooms.includes(keep) ? keep : rooms.includes("1") ? "1" : rooms[0] || "";
    const mine = typed("fv-points");
    const rows = cells.filter((c) => c.rooms === $("fv-rooms").value).map((c) => ({
      label: c.area, n: c.contracts, median: c.avg, p25: null, p75: null, rent: null,
    }));
    cellsBlock($("fv-table"), rows, {
      mine, maxRent: null, unit: "points", rent: false, head: "Area", numsHead: "Average points",
      numbers: (r) => `${fmt.format(r.median)} · ${r.n} contracts`,
      verdict: (r) => fvVerdict(mine, r.median),
      empty: "No contracts of this size in these years.",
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
  options($("sssb-type"), D.sssb.types);
  restore("sssb-type", D.sssb.types);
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
      if (k && k.startsWith("hw.") && String(localStorage.getItem(k)).length > 200) localStorage.removeItem(k);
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
  for (const id of ["sssb-type", "sssb-from", "sssb-to", "bf-type", "bf-rooms", "bf-from", "bf-to", "fv-rooms", "fv-from", "fv-to"]) {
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
    $("show-fv").checked = false;
    renderAll();
  });
  renderAll();
}
