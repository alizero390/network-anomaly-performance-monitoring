/*
 * Dashboard (DASHBOARD_DESIGN_SPEC.md). Read-only (DS2): it only sends GET requests to
 * the service it is served by, and refreshes every 10 seconds (DS5).
 *
 * Safety: every text that comes from the API is written with textContent, never as
 * HTML, so a category name or message can never inject code into the page.
 */
(function () {
  "use strict";

  const REFRESH_MS = 10000;
  const CD = window.ChartData;
  const $ = (id) => document.getElementById(id);
  const SVG = "http://www.w3.org/2000/svg";
  let detector = null;

  // --- small helpers -------------------------------------------------------------
  const fmt = (v, digits = 3) => (v === null || v === undefined || Number.isNaN(v) ? "–" : Number(v).toFixed(digits));
  const pct = (v, digits = 1) => (v === null || v === undefined ? "–" : (100 * v).toFixed(digits) + "%");

  function el(tag, attrs = {}, text) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function svg(tag, attrs = {}, text) {
    const node = document.createElementNS(SVG, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (text !== undefined) node.textContent = text;
    return node;
  }

  async function get(path) {
    const r = await fetch(path, { headers: { Accept: "application/json" } });
    if (!r.ok) throw new Error(`${path}: ${r.status}`);
    return r.json();
  }

  // --- data ----------------------------------------------------------------------
  async function loadDetectors() {
    const ids = await get("/detectors");
    const select = $("detector");
    const wanted = decodeURIComponent(location.hash.slice(1)) || detector || ids[0];
    select.replaceChildren(...ids.map((id) => el("option", { value: id }, id)));
    detector = ids.includes(wanted) ? wanted : ids[0] || null;
    if (detector) select.value = detector;
    return ids;
  }

  async function refresh() {
    try {
      const ids = await loadDetectors();
      $("offline").hidden = true;
      if (!detector) {
        setBadge("unknown", "No detector registered");
        return;
      }
      const base = `/detectors/${encodeURIComponent(detector)}`;
      const [config, status, cohorts, alarms] = await Promise.all([
        get(`${base}/config`), get(`${base}/status`), get(`${base}/cohorts`), get(`${base}/alarms`),
      ]);
      render(config, status, cohorts, alarms);
      $("updated").textContent = `Updated ${new Date().toLocaleTimeString()} · ${ids.length} detector(s)`;
    } catch (err) {
      $("offline").hidden = false;
      console.warn(err);
    }
  }

  // --- rendering -----------------------------------------------------------------
  function setBadge(kind, text) {
    const badge = $("badge");
    badge.className = `badge ${kind}`;
    badge.textContent = text;
  }

  const span = (first, last) => (first === last ? `window ${first}` : `windows ${first}–${last}`);

  function render(config, status, cohorts, alarms) {
    // status badge: words carry the meaning, colour only repeats it (DS6)
    const last = status.last_judged_cohort;
    const previous = alarms.length ? ` · last alarm at window ${alarms[alarms.length - 1].raised_at}` : "";
    const silent = status.insufficient_evidence_since_window;
    if (status.in_alarm) setBadge("alarm", `▲ Alarm since window ${status.alarm_since_window}`);
    else if (silent !== null) setBadge("unknown", `? No verdict: insufficient evidence since window ${silent}`);
    else if (!last) setBadge("unknown", "Not judged yet");
    else setBadge("ok", `✓ Healthy${previous}`);

    $("last").textContent = last ? fmt(last.value) : "–";
    $("last-note").textContent = last
      ? `${span(last.first, last.last)}, ${last.outcome.replace("_", " ")}${silent !== null ? " · older verdict" : ""}`
      : `${status.windows_received} window(s) received`;
    $("reference").textContent = fmt(config.reference_f1_calibrated);
    $("threshold").textContent = fmt(config.threshold);
    $("threshold-note").textContent = `alarm after ${config.consecutive} cohorts at or below`;

    const lab = status.labelling;
    const obs = lab.observed;
    $("labelling").textContent = obs.p_alert === null ? "no labels yet" : `alerts ${pct(obs.p_alert, 0)}, other ${pct(obs.p_normal)}`;
    $("labelling-note").textContent = lab.policy === "alert_first"
      ? `declared ${pct(lab.declared.p_alert, 0)} / ${pct(lab.declared.p_normal)} · weighted`
      : "policy: random labels";

    renderWarnings(lab.warnings);
    renderChart(config, status, cohorts);
    renderAlarms(alarms);
    renderCohorts(cohorts);
  }

  function renderWarnings(warnings) {
    const box = $("warnings");
    box.replaceChildren(...warnings.map((w) => {
      const p = el("p", { class: `banner ${w.level === "warning" ? "warning" : "info"}` });
      p.append(el("strong", {}, w.level === "warning" ? "Labelling warning: " : "Note: "), document.createTextNode(w.message));
      return p;
    }));
  }

  function renderChart(config, status, cohorts) {
    const W = 900, H = 300, m = { l: 48, r: 16, t: 12, b: 32 };
    const series = CD.toSeries(cohorts);
    const xd = CD.xDomain(cohorts, status.last_window);
    const yd = CD.yDomain(series.points, config.reference_f1_calibrated, config.threshold);
    const x = CD.scale(xd, [m.l, W - m.r]);
    const y = CD.scale(yd, [H - m.b, m.t]);
    const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Calibrated F1 per cohort over the window number" });

    for (const t of CD.ticks(yd, 5)) {
      root.append(svg("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), stroke: "var(--border)", "stroke-width": 1 }));
      root.append(svg("text", { x: m.l - 6, y: y(t) + 4, "text-anchor": "end" }, t.toFixed(2)));
    }
    for (const t of CD.ticks(xd, 10)) {
      root.append(svg("text", { x: x(t), y: H - m.b + 18, "text-anchor": "middle" }, t));
    }
    root.append(svg("text", { x: W - m.r, y: H - 4, "text-anchor": "end" }, "window"));

    // insufficient evidence: grey bands, drawn first so they sit behind everything
    for (const g of series.gaps) {
      const band = svg("rect", { x: x(g.from - 0.5), y: m.t, width: Math.max(2, x(g.to + 0.5) - x(g.from - 0.5)), height: H - m.t - m.b, fill: "var(--gap)", opacity: 0.6 });
      band.append(svg("title", {}, `Windows ${g.from}–${g.to}: insufficient evidence. ${g.reason}`));
      root.append(band);
    }
    root.append(svg("line", { x1: m.l, x2: W - m.r, y1: y(config.reference_f1_calibrated), y2: y(config.reference_f1_calibrated), stroke: "var(--ref)", "stroke-width": 1.5 }));
    root.append(svg("line", { x1: m.l, x2: W - m.r, y1: y(config.threshold), y2: y(config.threshold), stroke: "var(--degraded)", "stroke-width": 1.5, "stroke-dasharray": "6 4" }));

    for (const seg of series.segments) {
      if (seg.length < 2) continue;
      root.append(svg("polyline", { points: seg.map((p) => `${x(p.x)},${y(p.y)}`).join(" "), fill: "none", stroke: "var(--muted)", "stroke-width": 1.5 }));
    }
    for (const p of series.points) {
      const dot = svg("circle", { cx: x(p.x), cy: y(p.y), r: p.outcome === "degraded" ? 5 : 3.5, fill: p.outcome === "degraded" ? "var(--degraded)" : "var(--healthy)" });
      dot.append(svg("title", {}, `Windows ${p.first}–${p.last}: ${p.y.toFixed(3)} (${p.outcome}), judged at window ${p.judgedAt}${p.alarm ? " · ALARM" : ""}`));
      root.append(dot);
      if (p.alarm) {
        const cx = x(p.x), cy = y(p.y) - 12;
        root.append(svg("path", { d: `M${cx},${cy - 6} L${cx + 6},${cy + 4} L${cx - 6},${cy + 4} Z`, fill: "var(--degraded)" }));
      }
    }
    if (!series.points.length && !series.gaps.length) {
      root.append(svg("text", { x: W / 2, y: H / 2, "text-anchor": "middle" }, "No cohort judged yet"));
    }
    $("chart").replaceChildren(root);
  }

  function renderAlarms(alarms) {
    const box = $("alarms");
    if (!alarms.length) {
      box.replaceChildren(el("p", { class: "muted" }, "No alarms."));
      return;
    }
    box.replaceChildren(...alarms.slice().reverse().map((a) => {
      const item = el("div", { class: "alarm-item" });
      const head = el("div", { class: "alarm-head" });
      head.append(
        document.createTextNode(`▲ Window ${a.raised_at} · cohorts ${a.cohorts.map((c) => (c[0] === c[1] ? c[0] : `${c[0]}–${c[1]}`)).join(", ")} · `),
        el("span", { class: "cause" }, a.cause.replaceAll("_", " ")),
      );
      item.append(head, el("p", {}, a.summary));
      if (a.categories.length) {
        const table = el("table");
        const thead = el("thead");
        const hr = el("tr");
        for (const [h, cls] of [["Attack category", ""], ["Share", "num"], ["Validation", "num"], ["Recall", "num"], ["Validation", "num"], ["Missed", "num"]]) hr.append(el("th", { class: cls }, h));
        thead.append(hr);
        const tbody = el("tbody");
        for (const c of a.categories.slice(0, 6)) {
          const tr = el("tr");
          tr.append(
            el("td", {}, c.category),
            el("td", { class: "num" }, pct(c.share, 0)),
            el("td", { class: "num" }, c.reference_share === null ? "–" : pct(c.reference_share, 0)),
            el("td", { class: "num" }, fmt(c.recall, 2)),
            el("td", { class: "num" }, fmt(c.reference_recall, 2)),
            el("td", { class: "num" }, Math.round(c.missed)),
          );
          tbody.append(tr);
        }
        table.append(thead, tbody);
        item.append(table);
      }
      return item;
    }));
  }

  function renderCohorts(cohorts) {
    const rows = cohorts.slice().reverse().map((c) => {
      const tr = el("tr");
      tr.append(
        el("td", {}, c.first === c.last ? `${c.first}` : `${c.first}–${c.last}`),
        el("td", { class: "num" }, c.judged_at),
        el("td", { class: "num" }, fmt(c.value)),
        el("td", { class: `outcome-${c.outcome}` }, c.outcome.replace("_", " ") + (c.alarm ? " ▲ alarm" : "")),
        el("td", { class: "num" }, Math.round(c.attacks)),
        el("td", { class: "num" }, Math.round(c.normals)),
        el("td", { class: "muted" }, c.reason),
      );
      return tr;
    });
    $("cohorts").querySelector("tbody").replaceChildren(...rows);
  }

  // --- start ---------------------------------------------------------------------
  $("detector").addEventListener("change", (e) => {
    detector = e.target.value;
    location.hash = encodeURIComponent(detector);
    refresh();
  });
  $("refresh").addEventListener("click", refresh);
  refresh();
  setInterval(refresh, REFRESH_MS);
})();
