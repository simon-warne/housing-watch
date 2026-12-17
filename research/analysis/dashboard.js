// M8 history dashboard. Pure functions first (node-tested), then the page code.
// What a visitor types stays in this browser (localStorage) and is never sent anywhere.
"use strict";

const DAYS_PER_YEAR = 365.2425; // Bostadsförmedlingen's own queue-years figures use this

// Where `mine` falls among the past winners of a cell: its quartiles say how often it
// would have been enough. Too-small cells (no quartiles) get no verdict.
function verdict(mine, cell) {
  if (mine === null || mine === undefined || Number.isNaN(mine)) return null;
  if (!cell || cell.median === null || cell.median === undefined) return null;
  if (mine >= cell.p75) return { level: 3, text: "won ≥ 3 in 4" };
  if (mine >= cell.median) return { level: 2, text: "won ≥ 1 in 2" };
  if (mine >= cell.p25) return { level: 1, text: "won ≥ 1 in 4" };
  return { level: 0, text: "won < 1 in 4" };
}

// Förvaltaren publishes only the average points of those who got a contract.
function fvVerdict(points, avg) {
  if (points === null || points === undefined || Number.isNaN(points)) return null;
  if (avg === null || avg === undefined) return null;
  return points >= avg
    ? { level: 2, text: "at or above the average" }
    : { level: 0, text: "below the average" };
}

function _utcDay(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || "");
  if (!m) return null;
  const t = Date.UTC(+m[1], +m[2] - 1, +m[3]);
  const d = new Date(t);
  return d.getUTCDate() === +m[3] && d.getUTCMonth() === +m[2] - 1 ? t : null;
}

// Queue years from a BF queue start date to `todayIso`, as BF counts them.
function bfYears(startIso, todayIso) {
  const a = _utcDay(startIso);
  const b = _utcDay(todayIso);
  if (a === null || b === null || b < a) return null;
  return (b - a) / 86400000 / DAYS_PER_YEAR;
}

if (typeof module !== "undefined") module.exports = { verdict, fvVerdict, bfYears };

if (typeof document !== "undefined") {
  const D = JSON.parse(document.getElementById("data").textContent);
  const $ = (id) => document.getElementById(id);
  const ICONS = ["✕", "◔", "◑", "✓"]; // with the text, never color alone
  const fmt = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 1 });
  const MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
  const monthName = (ym) => `${MONTHS[+ym.slice(5, 7) - 1]} ${ym.slice(0, 4)}`;

  const store = {
    get(k) {
      try {
        return localStorage.getItem("hw." + k);
      } catch (e) {
        return null; // storage off: the page still works, it just forgets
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

  function numberInput(id) {
    const v = $(id).value.trim();
    return v === "" ? null : Number(v);
  }

  function niceMax(x) {
    if (!(x > 0)) return 1;
    const step = Math.pow(10, Math.floor(Math.log10(x)));
    for (const k of [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (k * step >= x) return k * step;
    return 10 * step;
  }

  function fillSelect(id, values, label) {
    const s = $(id);
    const saved = store.get(id);
    s.replaceChildren(...values.map((v) => {
      const o = el("option", "", label ? label(v) : v);
      o.value = v;
      return o;
    }));
    if (saved !== null && values.includes(saved)) s.value = saved;
  }

  // One row per cell: label · range bar (middle half, median tick, your marker) · numbers · verdict
  function rangeTable(rows, opts) {
    const t = el("table", "range");
    const body = el("tbody");
    for (const r of rows) {
      const tr = el("tr");
      tr.append(el("th", "label", opts.label(r)));
      const bar = el("td", "bar");
      const track = el("div", "track");
      const pos = (v) => `${Math.max(0, Math.min(100, (v / opts.max) * 100))}%`;
      if (r.median !== null && r.p25 !== null) {
        const band = el("div", "band");
        band.style.left = pos(r.p25);
        band.style.width = `calc(${pos(r.p75)} - ${pos(r.p25)})`;
        track.append(band);
      }
      if (r.median !== null) {
        const med = el("div", "median");
        med.style.left = pos(r.median);
        track.append(med);
      }
      if (opts.mine !== null && r.median !== null) {
        const m = el("div", "mine");
        m.style.left = pos(opts.mine);
        track.append(m);
      }
      bar.append(track);
      tr.append(bar);
      tr.append(el("td", "nums", opts.numbers(r)));
      const v = opts.verdict(r);
      const vc = el("td", "verdict");
      if (v) {
        vc.append(el("span", `icon l${v.level}`, ICONS[v.level]), el("span", "", " " + v.text));
      }
      tr.append(vc);
      body.append(tr);
    }
    const foot = el("tr", "axisrow");
    const a = el("div", "axis");
    a.append(el("span", "", "0"), el("span", "", fmt.format(opts.max / 2)), el("span", "", `${fmt.format(opts.max)} ${opts.unit}`));
    const cell = el("td", "bar");
    cell.append(a);
    foot.append(el("th", "label"), cell, el("td", "nums"), el("td", "verdict"));
    body.append(foot);
    t.append(body);
    return t;
  }

  const shown = (r) => r.median !== null;
  const byMedian = (a, b) => (shown(b) - shown(a)) || (a.median - b.median) || (b.n - a.n) || a.key.localeCompare(b.key);
  const byKey = (a, b) => a.key.localeCompare(b.key);

  function sssbBlock(target, parts, kind) {
    target.replaceChildren();
    const type = $("sssb-type").value;
    const mine = numberInput("sssb-days");
    const sets = parts.map((p) => ({ ...p, rows: p.rows.filter((r) => r.type === type) }));
    const tops = sets.flatMap((s) => s.rows.filter(shown).map((r) => r.p75));
    const max = niceMax(Math.max(0, ...tops)); // your marker stops at the right edge
    for (const s of sets) {
      const box = el("div", "half");
      box.append(el("h4", "", s.title));
      if (!s.rows.length) {
        box.append(el("p", "muted", "No closed listings of this type yet."));
      } else {
        box.append(rangeTable([...s.rows].sort(kind === "area" ? byMedian : byKey), {
          max,
          mine,
          label: (r) => (kind === "month" ? monthName(r.key) : r.key),
          numbers: (r) => shown(r) ? `${fmt.format(r.median)} (${fmt.format(r.p25)}–${fmt.format(r.p75)}) · n ${r.n}` : `n ${r.n}: too few to show`,
          verdict: (r) => verdict(mine, r),
          unit: "days",
        }));
      }
      target.append(box);
    }
  }

  function renderSssb() {
    const s = D.sssb;
    const m = s.stats_months;
    const statsTitle = m.length ? `sssb-stats, ${monthName(m[0])} – ${monthName(m[m.length - 1])}` : "sssb-stats";
    const ownTitle = s.own_range ? `Our watch, ${s.own_range.from} to ${s.own_range.to} (live)` : "Our watch (live)";
    sssbBlock($("sssb-area"), [
      { title: statsTitle, rows: s.area.stats },
      { title: ownTitle, rows: s.area.own },
    ], "area");
    sssbBlock($("sssb-month"), [
      { title: statsTitle, rows: s.month.stats },
      { title: ownTitle, rows: s.month.own },
    ], "month");
  }

  function renderBf() {
    const type = $("bf-type").value;
    const rooms = $("bf-rooms").value;
    const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Stockholm" }).format(new Date());
    const mine = bfYears($("bf-since").value, today); // BF counts Stockholm days
    $("bf-mine").textContent = mine === null ? "" : `That is ${fmt.format(mine)} queue years today.`;
    const rows = D.bf.rows.filter((r) => r.type === type && r.rooms === rooms).map((r) => ({ ...r, key: r.kommun }));
    const tops = rows.filter(shown).map((r) => r.p75);
    const max = niceMax(Math.max(0, ...tops));
    const box = $("bf-table");
    box.replaceChildren();
    if (!rows.length) {
      box.append(el("p", "muted", "No lettings of this type and size."));
      return;
    }
    box.append(rangeTable(rows.sort(byMedian), {
      max,
      mine,
      label: (r) => r.kommun,
      numbers: (r) => shown(r) ? `${fmt.format(r.median)} (${fmt.format(r.p25)}–${fmt.format(r.p75)}) · n ${r.n}` : `n ${r.n}: too few to show`,
      verdict: (r) => verdict(mine, r),
      unit: "years",
    }));
  }

  function renderFv() {
    const rooms = $("fv-rooms").value;
    const mine = numberInput("fv-points");
    const rows = D.fv.rows.filter((r) => r.rooms === rooms).map((r) => ({
      key: r.area, n: r.contracts, median: r.avg, p25: null, p75: null,
    }));
    const max = niceMax(Math.max(0, ...rows.filter(shown).map((r) => r.median)));
    const box = $("fv-table");
    box.replaceChildren();
    box.append(rangeTable(rows.sort(byMedian), {
      max,
      mine,
      label: (r) => r.key,
      numbers: (r) => shown(r) ? `${fmt.format(r.median)} · ${r.n} contracts` : `${r.n} contracts: too few to show`,
      verdict: (r) => fvVerdict(mine, r.median),
      unit: "points",
    }));
  }

  function renderAll() {
    renderSssb();
    renderBf();
    renderFv();
  }

  const uniq = (xs) => [...new Set(xs)];
  const roomSort = (a, b) => Number(a) - Number(b);
  fillSelect("sssb-type", D.sssb.types);
  fillSelect("bf-type", uniq(D.bf.rows.map((r) => r.type)).sort());
  if (store.get("bf-type") === null && [...$("bf-type").options].some((o) => o.value === "Studentlägenhet")) {
    $("bf-type").value = "Studentlägenhet";
  }
  const bfRooms = () => fillSelect("bf-rooms", uniq(D.bf.rows.filter((r) => r.type === $("bf-type").value).map((r) => r.rooms)).sort(roomSort), (v) => `${v} room${v === "1" ? "" : "s"}`);
  bfRooms();
  fillSelect("fv-rooms", uniq(D.fv.rows.map((r) => r.rooms)).sort(roomSort), (v) => `${v} room${v === "1" ? "" : "s"}`);
  $("fv-year").textContent = String(D.fv.year);

  for (const id of ["sssb-days", "bf-since", "fv-points"]) {
    const saved = store.get(id);
    if (saved !== null) $(id).value = saved;
    $(id).addEventListener("input", () => {
      store.set(id, $(id).value.trim());
      renderAll();
    });
  }
  for (const id of ["sssb-type", "bf-type", "bf-rooms", "fv-rooms"]) {
    $(id).addEventListener("change", () => {
      store.set(id, $(id).value);
      if (id === "bf-type") bfRooms();
      renderAll();
    });
  }
  $("forget").addEventListener("click", () => {
    for (const id of ["sssb-days", "bf-since", "fv-points"]) {
      $(id).value = "";
      store.set(id, "");
    }
    renderAll();
  });
  renderAll();
}
