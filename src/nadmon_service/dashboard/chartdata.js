/*
 * Chart data for the dashboard (DASHBOARD_DESIGN_SPEC.md, DS4 and DS8).
 *
 * Pure functions: they turn the API's /cohorts list into what the chart draws, and
 * contain no browser code, so they can be tested with Node (tests/js/chartdata.test.cjs).
 *
 * Rules (thesis Table 9.1, "silence is not health"):
 *   - a judged cohort becomes a point at the window of its last traffic, coloured by
 *     its outcome (healthy or degraded);
 *   - an insufficient-evidence cohort becomes a grey gap from its first to its last
 *     window, never a point and never a line through it;
 *   - the line connects only neighbouring judged cohorts with no gap between them;
 *   - a cohort that raised an alarm gets an alarm marker.
 */
(function (root) {
  "use strict";

  function toSeries(cohorts) {
    const points = [];
    const gaps = [];
    const segments = [];
    let current = [];
    for (const c of cohorts) {
      if (c.outcome === "insufficient_evidence" || c.value === null) {
        gaps.push({ from: c.first, to: c.last, reason: c.reason });
        if (current.length) segments.push(current);
        current = [];
        continue;
      }
      const point = {
        x: c.last,
        y: c.value,
        first: c.first,
        last: c.last,
        judgedAt: c.judged_at,
        outcome: c.outcome,
        alarm: c.alarm,
      };
      points.push(point);
      current.push(point);
    }
    if (current.length) segments.push(current);
    return { points, gaps, segments };
  }

  // y range: always shows the reference and the threshold, and every point, with margin
  function yDomain(points, reference, threshold) {
    const values = points.map((p) => p.y).concat([reference, threshold]);
    let lo = Math.min(...values);
    let hi = Math.max(...values);
    const margin = Math.max(0.01, (hi - lo) * 0.1);
    lo = Math.max(0, lo - margin);
    hi = Math.min(1, hi + margin);
    return [lo, hi];
  }

  // x range: window 1 (or the first cohort) to the last window received
  function xDomain(cohorts, lastWindow) {
    const firsts = cohorts.map((c) => c.first);
    const lo = firsts.length ? Math.min(...firsts) : 1;
    const hi = Math.max(lastWindow || lo, lo + 1);
    return [lo, hi];
  }

  function scale(domain, range) {
    const [d0, d1] = domain;
    const [r0, r1] = range;
    return (v) => r0 + ((v - d0) / (d1 - d0)) * (r1 - r0);
  }

  // A few round tick values inside a domain
  function ticks(domain, count) {
    const [lo, hi] = domain;
    const raw = (hi - lo) / Math.max(1, count);
    const power = Math.pow(10, Math.floor(Math.log10(raw)));
    // the round step (1, 2 or 5 times a power of ten) nearest to the raw step
    const step = [1, 2, 5, 10]
      .map((m) => m * power)
      .reduce((best, s) => (Math.abs(s - raw) < Math.abs(best - raw) ? s : best));
    // round to the step's decimals, so 0.9 + 0.05 shows as 0.95, not 0.9500000000000001
    const decimals = Math.max(0, -Math.floor(Math.log10(step)));
    const out = [];
    for (let k = Math.ceil(lo / step - 1e-9); k * step <= hi + 1e-9; k += 1) {
      out.push(Number((k * step).toFixed(decimals)));
    }
    return out;
  }

  const api = { toSeries, yDomain, xDomain, scale, ticks };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.ChartData = api;
})(this);
