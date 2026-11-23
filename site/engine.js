"use strict";

const defaultProfile = {
  version: "working-defaults-v1",
  weights: {learning: 1, ownership: 1.25, connection: 1.25, enjoyment: 1},
  time_cost_per_hour: .25, money_cost_per_dollar: .01, future_multiplier: .8,
};
const sum = items => items.reduce((a, b) => a + b, 0);
const expected = (values, probabilities) => sum(values.map((v,i) => v * probabilities[i]));
const tolerance = 1e-10;

function nonnegative(value) {
  return Number.isFinite(value) && value >= 0;
}

function validateChoice(choice, profile) {
  if (!choice.name?.trim() || !choice.scenarios?.length) throw Error("Name the choice and its outcomes.");
  if (![choice.hours, choice.dollars].every(nonnegative)) throw Error("Time and cash must be finite and nonnegative.");
  const scenarios = choice.scenarios;
  if (new Set(scenarios.map(s => s.name)).size !== scenarios.length) throw Error("Give each outcome a distinct name.");
  if (scenarios.some(s => !s.name?.trim() || ![s.low,s.probability,s.high].every(nonnegative)
    || s.low > s.probability || s.probability > s.high || s.high > 1)) throw Error("Each outcome needs ordered odds between 0% and 100%.");
  if (Math.abs(sum(scenarios.map(s => s.probability)) - 1) > tolerance) throw Error("Central probabilities must total 100%.");
  for (const s of scenarios) {
    for (const effects of [s.outcome.immediate, s.outcome.future]) {
      if (Object.entries(effects).some(([k,v]) => !Object.hasOwn(profile.weights,k) || !Number.isFinite(v))) {
        throw Error("Outcome effects must be finite and use a domain in the preference profile.");
      }
    }
  }
}

function payoff(scenario, profile) {
  const {immediate, future} = scenario.outcome;
  return sum(Object.entries(profile.weights).map(([domain,weight]) =>
    weight * ((immediate[domain] ?? 0) + profile.future_multiplier * (future[domain] ?? 0))));
}

function extreme(values, scenarios, sign) {
  const p = scenarios.map(s => s.low);
  let left = Math.max(0,1 - sum(p));
  const order = values.map((_,i) => i).sort((a,b) => sign * (values[b]-values[a]));
  for (const i of order) {
    const assigned = Math.min(left,scenarios[i].high-p[i]);
    p[i] += assigned;
    left -= assigned;
  }
  return expected(values,p);
}

function decision(action, fallback, profile, upside) {
  const scenarios = action.scenarios;
  const a = scenarios.map(s => payoff(s,profile));
  const b = fallback.scenarios.map(s => payoff(s,profile));
  const p = scenarios.map(s => s.probability);
  const q = fallback.scenarios.map(s => s.probability);
  const cost = (action.hours-fallback.hours)*profile.time_cost_per_hour + (action.dollars-fallback.dollars)*profile.money_cost_per_dollar;
  const reference = expected(b,q) + cost;
  const deltas = a.map(value => value-reference);
  const low = extreme(a,scenarios,-1)-extreme(b,fallback.scenarios,1)-cost;
  const high = extreme(a,scenarios,1)-extreme(b,fallback.scenarios,-1)-cost;
  const i = scenarios.findIndex(s => s.name === upside);
  if (i < 0) throw Error("Select a designated upside outcome.");
  const mass = sum(p.filter((_,j) => i !== j));
  let threshold = null;
  if (mass > 0) {
    const other = sum(a.map((v,j) => i === j ? 0 : p[j]*v))/mass;
    const candidate = (reference-other)/(a[i]-other);
    if (candidate >= scenarios[i].low && candidate <= scenarios[i].high && scenarios.every((s,j) => {
      const adjusted = p[j]*(1-candidate)/mass;
      return i === j || (adjusted >= s.low-tolerance && adjusted <= s.high+tolerance);
    })) threshold = candidate;
  }
  return {expected_delta:expected(deltas,p), range:[low,high], break_even_probability:threshold,
    break_even_scenario:upside, scenario_values:scenarios.map((s,j) => {
      const others = scenarios.filter((_,k) => j !== k);
      return {name:s.name, probability:s.probability, delta_vs_alternative_central:deltas[j],
        feasible_probability:[Math.min(s.probability,Math.max(s.low,1-sum(others.map(o => o.high)))),
          Math.max(s.probability,Math.min(s.high,1-sum(others.map(o => o.low))))]};
    })};
}

function information(scenarios, test) {
  const odds = test.positive_likelihoods;
  if (!Array.isArray(odds) || odds.length !== scenarios.length ||
      !odds.every(p => nonnegative(p) && p <= 1) || !nonnegative(test.cost)) throw Error("Check the test cost and signal probabilities.");
  const p = scenarios.map(s => s.probability);
  const v = scenarios.map(s => s.delta_vs_alternative_central);
  const commit = expected(v,p);
  const branches = Object.fromEntries([["positive",odds],["negative",odds.map(p => 1-p)]].map(([key,likelihoods]) => {
    const joint = p.map((p,i) => p*likelihoods[i]);
    const probability = sum(joint);
    const net = expected(v,joint);
    return [key,{probability,commit_ev:probability ? net/probability : null,
      choice:probability ? (net > 0 ? "commit" : "fallback") : null, contribution:Math.max(0,net)}];
  }));
  const withInfo = sum(Object.values(branches).map(b => b.contribution));
  const maxCost = Math.max(0,withInfo-Math.max(0,commit));
  return {commit_ev:commit,fallback_ev:0,test_first_ev:withInfo-test.cost,
    break_even_test_cost:maxCost,net_information_value:maxCost-test.cost,branches};
}

function scoreShortlist(data) {
  const profiles = [{...defaultProfile,...data.preferences,
    weights:{...defaultProfile.weights,...data.preferences?.weights}}];
  const base = profiles[0];
  if (![...Object.values(base.weights),base.time_cost_per_hour,base.money_cost_per_dollar,base.future_multiplier].every(nonnegative)) {
    throw Error("Preference weights and resource costs must be finite and nonnegative.");
  }
  for (const domains of [["learning","ownership"],["connection","enjoyment"]]) profiles.push({...base,
    weights:Object.fromEntries(Object.entries(base.weights).map(([k,v]) => [k,v*(domains.includes(k)?1.25:1)]))});
  profiles.push({...base,time_cost_per_hour:base.time_cost_per_hour*1.5,money_cost_per_dollar:base.money_cost_per_dollar*1.5});
  const limits = data.limits;
  if (![limits.max_hours,limits.max_dollars].every(nonnegative) || !Array.isArray(limits.hard_constraints)) throw Error("Check the time, money, and constraint limits.");
  function violations(choice, review) {
    const issues = [];
    if (choice.hours > limits.max_hours) issues.push("Time exceeds per-bet limit");
    if (choice.dollars > limits.max_dollars) issues.push("Cost exceeds per-bet limit");
    if (review === "fail") issues.push("Hard constraint review failed");
    else if (limits.hard_constraints.length && review !== "pass") issues.push("Hard constraints are unverified");
    return issues;
  }
  validateChoice(data.alternative,base);
  const alternative_violations = violations(data.alternative,data.alternative_review);
  const names = new Set([data.alternative.name.trim().toLowerCase()]);
  const opportunities = data.opportunities.map(entry => {
    const a = entry.action;
    validateChoice(a,base);
    const key = a.name.trim().toLowerCase();
    if (names.has(key)) throw Error("Give each choice a distinct name.");
    names.add(key);
    if (a.scenarios.length < 3) throw Error("Enter at least three outcomes per opportunity.");
    const constraint_violations = violations(a,entry.constraint_review);
    const basics = {name:a.name,hours:a.hours,dollars:a.dollars,constraint_violations};
    if (constraint_violations.length || alternative_violations.length) return {...basics,status:"blocked",rank:3};
    const scenarios = profiles.map(profile => decision(a,data.alternative,profile,entry.upside));
    const low = Math.min(...scenarios.map(s => s.range[0]));
    const high = Math.max(...scenarios.map(s => s.range[1]));
    const rank = low > tolerance ? 0 : high < -tolerance ? 2 : 1;
    const result = {...basics,...scenarios[0],rank,tested_range:[low,high],
      status:["Positive across tested assumptions","Sensitive or near tie","Negative across tested assumptions"][rank]};
    if (entry.test) result.information = information(result.scenario_values,entry.test);
    return result;
  });
  opportunities.sort((a,b) => a.rank-b.rank || (b.expected_delta ?? 0)-(a.expected_delta ?? 0));
  return {profiles,opportunities,alternative_violations};
}

// Continuous optimum for concave logarithmic returns. Find the common marginal value.
function allocateHours(activities,hours) {
  const active = activities.filter(a => a.scale > 0 && a.rate > 0 && a.cap > 0);
  const atPrice = (a,price) => Math.max(0,Math.min(a.cap,a.scale/price-1/a.rate));
  const cap = sum(active.map(a => a.cap));
  if (!hours || !cap) return activities.map(a => ({...a,hours:0}));
  if (hours >= cap) return activities.map(a => ({...a,hours:active.includes(a)?a.cap:0}));
  let low = 0;
  let high = Math.max(...active.map(a => a.scale*a.rate));
  for (let step=0; step<80; step++) {
    const middle = (high+low)/2;
    if (sum(active.map(a => atPrice(a,middle))) > hours) low = middle;
    else high = middle;
  }
  return activities.map(a => ({...a,hours:active.includes(a)?atPrice(a,high):0}));
}

// Reserve whole bets, then solve the continuous problem on the remaining hours.
function recommendPlans(data, scoring, plan) {
  const {profiles, opportunities, alternative_violations} = scoring;
  const fallback = data.alternative;
  if (alternative_violations.length || fallback.hours || fallback.dollars || fallback.scenarios.some(s =>
    Object.values(s.outcome.immediate).some(Boolean) || Object.values(s.outcome.future).some(Boolean))) {
    throw Error("Plan recommendations need a feasible zero-score fallback. Use a fresh shortlist for plans with a different baseline.");
  }
  const entries = new Map(data.opportunities.map(entry => [entry.action.name, entry]));
  const pinned = new Set(plan.reserve);
  const feasible = opportunities.filter(row => row.status !== "blocked").map(row => entries.get(row.name));
  const fixed = feasible.filter(entry => pinned.has(entry.id));
  const excluded = new Set(plan.exclude || []);
  const candidates = feasible.filter(entry => !pinned.has(entry.id) && !excluded.has(entry.id) && entry.action.hours <= plan.hours);
  if (candidates.length > 16) throw Error("Exclude some bets to compare up to 16 unpinned candidates exactly.");
  const group = entry => entry.exclusiveGroup || entry.id;
  const used = new Set(fixed.map(group));
  if (used.size !== fixed.length) throw Error("Pin only one version of each bet.");
  const work = profiles.map(profile => {
    const activities = plan.activities.map(a => ({...a,scale:a.scale * profile.weights[a.domain]}));
    const benefits = new Map([...fixed,...candidates].map(entry => {
      const {scenarios,dollars} = entry.action;
      const values = scenarios.map(s => payoff(s,profile)-dollars*profile.money_cost_per_dollar);
      return [entry.id, [expected(values,scenarios.map(s => s.probability)),extreme(values,scenarios,-1)]];
    }));
    const cache = new Map();
    function flex(hours) {
      if (!cache.has(hours)) {
        const allocation = allocateHours(activities,hours);
        cache.set(hours,{allocation,utility:sum(allocation.map(a => a.scale*Math.log1p(a.rate*a.hours)))});
      }
      return cache.get(hours);
    }
    return {benefits,flex,baseline:flex(plan.hours).utility};
  });

  const chosen = [...fixed];
  const best = [];
  const winners = Array(work.length * 2).fill(null);
  let combinations = 0;
  const robust = plan.objective === "downside";
  function better(a,b,metric) {
    return !b || a[metric] > b[metric]+tolerance || (Math.abs(a[metric]-b[metric]) <= tolerance && a.hours < b.hours-tolerance);
  }
  function visit(index,hours) {
    if (hours > plan.hours+tolerance) return;
    if (index < candidates.length) {
      visit(index+1,hours);
      const entry = candidates[index];
      const key = group(entry);
      if (used.has(key)) return;
      used.add(key);
      chosen.push(entry);
      visit(index+1,hours+entry.action.hours);
      chosen.pop();
      used.delete(key);
      return;
    }
    combinations++;
    const remaining = Math.max(0,plan.hours-hours);
    const scores = work.flatMap(({benefits,flex,baseline}) => {
      const flexible = flex(remaining).utility-baseline;
      return [0,1].map(i => flexible+sum(chosen.map(entry => benefits.get(entry.id)[i])));
    });
    const option = {ids:chosen.map(entry => entry.id),hours,remaining,scores,central:scores[0],worst:Math.min(...scores)};
    const metric = robust ? "worst" : "central";
    const position = best.findIndex(other => better(option,other,metric));
    if (position >= 0) best.splice(position,0,option);
    else if (best.length < 3) best.push(option);
    if (best.length > 3) best.pop();
    scores.forEach((score,i) => {
      if (!winners[i] || score > winners[i].scores[i]+tolerance) winners[i] = option;
    });
  }
  visit(0,sum(fixed.map(entry => entry.action.hours)));
  return {combinations,winners,best:best.map(option => ({...option,allocation:work[0].flex(option.remaining).allocation}))};
}

if (typeof module !== "undefined") module.exports = {scoreShortlist,information,allocateHours,defaultProfile,recommendPlans};
