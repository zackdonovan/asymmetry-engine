"use strict";

const fs = require("node:fs");
const vm = require("node:vm");
const readline = require("node:readline");

// Expose the internal simplex routine without editing the audited implementation.
const source = fs.readFileSync(require.resolve("../site/engine.js"), "utf8");
const {extreme, allocateHours, recommendPlans} = vm.runInNewContext(
  source + "\n;({extreme, allocateHours, recommendPlans})"
);
const sum = values => values.reduce((total, value) => total + value, 0);

function solve({values, scenarios, activities, data, scoring, plan}) {
  if (!data) {
    return {
      bounds: [-1, 1].map(sign => extreme(values, scenarios, sign)),
      allocation: allocateHours(activities, plan.hours).map(activity => activity.hours),
    };
  }
  const result = recommendPlans(data, scoring, plan);
  return {
    ...result,
    hours: result.best.map(row => sum(row.allocation.map(activity => activity.hours))),
  };
}

const input = readline.createInterface({input: process.stdin});
input.on("line", line => {
  try {
    console.log(JSON.stringify(solve(JSON.parse(line))));
  } catch (error) {
    console.log(JSON.stringify({error: error.message}));
  }
});
