// Tests of the dashboard's chart data (DS8). Run: node --test tests/js/chartdata.test.cjs
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const cd = require("../../src/nadmon_service/dashboard/chartdata.js");

const cohort = (first, last, value, outcome, alarm = false) => ({
  first, last, value, outcome, alarm, judged_at: last + 5, reason: "",
});

test("insufficient evidence is a gap, never a point, and breaks the line", () => {
  const s = cd.toSeries([
    cohort(1, 1, 0.97, "healthy"),
    cohort(2, 2, 0.96, "healthy"),
    cohort(3, 7, null, "insufficient_evidence"),
    cohort(8, 8, 0.86, "degraded"),
    cohort(9, 9, 0.85, "degraded", true),
  ]);
  assert.deepEqual(s.points.map((p) => p.x), [1, 2, 8, 9]);
  assert.deepEqual(s.gaps, [{ from: 3, to: 7, reason: "" }]);
  assert.deepEqual(s.segments.map((seg) => seg.map((p) => p.x)), [[1, 2], [8, 9]]);
  assert.equal(s.points[3].alarm, true);
  assert.equal(s.points[3].judgedAt, 14);
});

test("a cohort with no value is treated as a gap even if mislabelled", () => {
  const s = cd.toSeries([cohort(1, 1, null, "healthy")]);
  assert.equal(s.points.length, 0);
  assert.equal(s.gaps.length, 1);
});

test("y domain always shows reference and threshold", () => {
  const [lo, hi] = cd.yDomain([{ y: 0.96 }], 0.973, 0.923);
  assert.ok(lo < 0.923 && hi > 0.973 && hi <= 1);
  const [lo2] = cd.yDomain([{ y: 0.5 }], 0.973, 0.923);
  assert.ok(lo2 < 0.5 && lo2 >= 0);
});

test("x domain and scale", () => {
  assert.deepEqual(cd.xDomain([cohort(1, 1, 0.9, "healthy")], 87), [1, 87]);
  assert.deepEqual(cd.xDomain([], null), [1, 2]);
  const x = cd.scale([1, 87], [0, 860]);
  assert.equal(x(1), 0);
  assert.equal(x(87), 860);
});

test("ticks are round numbers inside the domain", () => {
  assert.deepEqual(cd.ticks([1, 87], 8), [10, 20, 30, 40, 50, 60, 70, 80]);
  assert.deepEqual(cd.ticks([0.9, 1.0], 4), [0.9, 0.92, 0.94, 0.96, 0.98, 1]);
  assert.deepEqual(cd.ticks([0.88, 0.99], 5), [0.88, 0.9, 0.92, 0.94, 0.96, 0.98]);
});
