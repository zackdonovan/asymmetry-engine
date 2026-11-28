"use strict";

const { createHash } = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const { performance } = require("node:perf_hooks");
const { scoreShortlist, recommendPlans, allocateHours } = require("../site/engine.js");

const fixture = fs.readFileSync(require.resolve("../site/demo_screen.json"));
const demo = JSON.parse(fixture);
demo.opportunities.forEach((entry, index) => { entry.id = String(index); });

// Snapshot of the browser defaults at the audit revision.
const activities = [
  {name:"Build a project", domain:"ownership", scale:4.5, rate:.4, cap:10},
  {name:"Practice a skill", domain:"learning", scale:3.2, rate:.65, cap:7},
  {name:"Outreach and follow-up", domain:"connection", scale:1.75, rate:1.5, cap:3},
  {name:"Spend time with people", domain:"connection", scale:3.4, rate:.55, cap:8},
];

const samples = Number(process.argv[2] ?? 5);
if (!Number.isSafeInteger(samples) || samples < 1) {
  throw Error("Pass a positive integer sample count.");
}

function run(data, hours, objective = "central") {
  return recommendPlans(data, scoreShortlist(data), {hours, objective, activities, reserve:[], exclude:[]});
}

function planSummary({combinations, best}) {
  const {ids, hours, central, worst, allocation} = best[0];
  return {
    combinations, ids, hours, central, worst,
    allocation: allocation.map(({name, hours}) => ({name, hours})),
  };
}

function stress(distinctHours) {
  const data = structuredClone(demo);
  data.opportunities = Array.from({length:16}, (_, index) => {
    const entry = structuredClone(demo.opportunities[index % demo.opportunities.length]);
    entry.id = String(index);
    entry.action.name += " #" + index;
    entry.action.hours = distinctHours ? (2 ** index) / 8192 : 1;
    return entry;
  });
  return data;
}

function measure(data, hours) {
  const summary = planSummary(run(data, hours));
  const ms = Array.from({length:samples}, () => {
    const start = performance.now();
    run(data, hours);
    return performance.now() - start;
  }).sort((a,b) => a-b);
  const middle = Math.floor(ms.length / 2);
  const median = ms.length % 2 ? ms[middle] : (ms[middle - 1] + ms[middle]) / 2;
  return {...summary, timingMs:{min:ms[0], median, max:ms.at(-1)}};
}

const rounded = (key, value) => typeof value === "number" && Number.isFinite(value)
  ? Number(value.toFixed(9)) : value;
const scoring = scoreShortlist(demo);
const central = run(demo, 6);
const downside = run(demo, 6, "downside");
const selected = central.best[0];
const fixedBaseline = downside.best[0];
const flexValue = (allocation, profile) => allocation.reduce((total, activity, index) => {
  const {domain, scale, rate} = activities[index];
  return total + profile.weights[domain] * scale * Math.log1p(rate * activity.hours);
}, 0);
const fixedPlanScores = scoring.profiles.map(profile => {
  // The selected repair-cafe bet has no cash cost. Its worst feasible odds
  // put .55 on zero payoff, .40 on learning, and .05 on learning plus ownership.
  const bet = .45 * profile.weights.learning + .05 * 4 * profile.future_multiplier * profile.weights.ownership;
  const adaptiveFallback = allocateHours(activities.map(activity => ({
    ...activity, scale:activity.scale * profile.weights[activity.domain],
  })), 6);
  return {
    fixed:bet + flexValue(selected.allocation, profile) - flexValue(fixedBaseline.allocation, profile),
    adaptiveFallback:bet + flexValue(selected.allocation, profile) - flexValue(adaptiveFallback, profile),
  };
});

console.log(JSON.stringify({
  environment:{node:process.version, platform:process.platform, arch:process.arch, cpu:os.cpus()[0]?.model},
  fixtureSha256:createHash("sha256").update(fixture).digest("hex"),
  samples,
  demo:{
    screening:scoring.opportunities.map(({name, expected_delta, range, tested_range, status, break_even_probability, information}) =>
      ({name, expected_delta, range, tested_range, status, break_even_probability, information})),
    central:planSummary(central),
    downside:planSummary(downside),
    centralPlanWorstAgainstDisplayedFallback:Math.min(...fixedPlanScores.map(scores => scores.fixed)),
    centralPlanWorstAgainstAdaptiveFallback:Math.min(...fixedPlanScores.map(scores => scores.adaptiveFallback)),
  },
  stress:{
    repeatedHours:measure(stress(false), 16),
    distinctSubsetHours:measure(stress(true), 16),
  },
}, rounded, 2));
