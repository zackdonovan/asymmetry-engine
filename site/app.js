"use strict";

const $ = id => document.getElementById(id);
const storageKey = "asymmetry-shortlists-v1";
const domainLabels = { learning: "Learning", ownership: "Ownership", connection: "Connection", enjoyment: "Enjoyment" };
let active;
let defaults;
let sample;
let revision = 0;

function node(tag, text, className) {
  const out = document.createElement(tag);
  if (text !== undefined) out.textContent = text;
  if (className) out.className = className;
  return out;
}

function button(text, action, className) {
  const out = node("button", text, className);
  out.type = "button";
  out.addEventListener("click", action);
  return out;
}

function field(text, value, options = {}) {
  const label = node("label", text);
  const input = node(options.multiline ? "textarea" : "input");
  if (options.number) {
    input.type = "number";
    input.required = true;
    input.step = "any";
    if (options.min !== undefined) input.min = options.min;
    if (options.max !== undefined) input.max = options.max;
  }
  input.value = value;
  label.append(input);
  return {label, input};
}

function showError(message = "") {
  $("error").hidden = !message;
  $("error").textContent = message;
}

async function request(path, data) {
  if (path === "/api/screen") return scoreShortlist(data);
  const response = await fetch("demo_screen.json");
  const result = await response.json();
  if (!response.ok) throw Error(result.error || "Could not run the calculation.");
  return result;
}

function blank() {
  return {
    fictional: false,
    limits: {max_hours: 24, max_dollars: 1000, hard_constraints: []},
    alternative: {name: "Keep the time and money for my usual plans", hours: 0, dollars: 0,
      scenarios: [{name: "Usual plans", probability: 1, low: 1, high: 1,
        outcome: {immediate: {}, future: {}}}]},
    alternative_review: "pass", opportunities: [],
  };
}

function newScenarios() {
  return [
    ["Downside", .20, .40, .65],
    ["Typical outcome", .20, .40, .65],
    ["Upside", .05, .20, .45],
  ].map(([name, low, probability, high]) => ({
    name, low, probability, high, outcome: {immediate: {}, future: {}},
  }));
}

function readSaved() {
  return JSON.parse(localStorage.getItem(storageKey) || "[]");
}

function saveSnapshot() {
  try {
    const snapshots = readSaved();
    const saved = structuredClone(active);
    saved.title = $("title").value.trim() || "Untitled shortlist";
    saved.savedAt = new Date().toISOString();
    const existing = snapshots.findIndex(item => item.id === saved.id);
    if (existing >= 0) snapshots[existing] = saved;
    else snapshots.unshift(saved);
    localStorage.setItem(storageKey, JSON.stringify(snapshots));
    active.title = saved.title;
    renderSaved();
    $("storage").textContent = "Shortlist saved in this browser.";
    return true;
  } catch {
    showError("The browser could not save this shortlist.");
    return false;
  }
}

function renderSaved() {
  const list = $("saved");
  list.replaceChildren();
  try {
    const snapshots = readSaved();
    if (!snapshots.length) list.append(node("p", "No saved shortlists yet.", "muted"));
    for (const item of snapshots) {
      const row = node("div", undefined, "saved-row");
      row.append(button(item.title + " · " + new Date(item.savedAt).toLocaleDateString(), () => {
        openShortlist(item);
      }));
      list.append(row);
    }
  } catch {
    list.append(node("p", "Browser storage is unavailable.", "muted"));
  }
}

function openShortlist(saved) {
  active = structuredClone(saved);
  $("title").value = active.title;
  $("alternative").value = active.data.alternative.name;
  $("editor").hidden = true;
  $("discovery-results").replaceChildren();
  $("discovery-seed").value = "";
  renderWeights();
  refresh();
}

function start(data, title) {
  openShortlist({id: crypto.randomUUID(), title, data, logs: {}});
}

function renderWeights() {
  const wrap = $("weights");
  wrap.replaceChildren();
  const form = node("form");
  const grid = node("div", undefined, "weight-grid");
  const prefs = active.data.preferences || {};
  const weights = {...defaults.weights, ...prefs.weights};
  const weightFields = Object.entries(domainLabels).map(([key, label]) => {
    const control = field(label, weights[key], {number: true, min: 0});
    grid.append(control.label);
    return [key, control.input];
  });
  const prices = [
    ["time_cost_per_hour", "Cost per hour"],
    ["money_cost_per_dollar", "Cost per dollar"],
    ["future_multiplier", "Future payoff multiplier"],
  ].map(([key, label]) => {
    const control = field(label, prefs[key] ?? defaults[key], {number: true, min: 0});
    grid.append(control.label);
    return [key, control.input];
  });
  const caps = [["max_hours", "Hours per bet"], ["max_dollars", "Dollars per bet"]].map(([key, label]) => {
    const control = field(label, active.data.limits[key], {number: true, min: 0});
    grid.append(control.label);
    return [key, control.input];
  });
  const hard = field("Hard constraints (one per line)", active.data.limits.hard_constraints.join("\n"), {multiline:true});
  const apply = node("button", "Apply assumptions");
  form.append(grid, hard.label, apply);
  form.addEventListener("submit", event => {
    event.preventDefault();
    active.data.preferences = {
      ...prefs,
      ...Object.fromEntries(prices.map(([key, input]) => [key, input.valueAsNumber])),
      weights: {...weights, ...Object.fromEntries(weightFields.map(([key, input]) => [key, input.valueAsNumber]))},
    };
    const rules = hard.input.value.split("\n").map(value => value.trim()).filter(Boolean);
    if (JSON.stringify(rules) !== JSON.stringify(active.data.limits.hard_constraints)) {
      for (const entry of active.data.opportunities) entry.constraint_review = "unknown";
      active.data.alternative_review = rules.length ? "unknown" : "pass";
    }
    active.data.limits = {
      ...Object.fromEntries(caps.map(([key, input]) => [key, input.valueAsNumber])),
      hard_constraints: rules,
    };
    renderWeights();
    refresh();
  });
  wrap.append(form);
  if (active.data.limits.hard_constraints.length && active.data.alternative_review !== "pass") {
    wrap.append(button("Confirm alternative meets constraints", () => {
      active.data.alternative_review = "pass";
      renderWeights();
      refresh();
    }));
  }
}

const points = number => (number > 0 ? "+" : "") + number.toFixed(2);
const pct = number => (100 * number).toFixed(0) + "%";

function renderInformation(info) {
  const wrap = node("div", undefined, "info");
  wrap.append(node("strong", "Test first"), node("p",
    "Commit now " + points(info.commit_ev) + " · Keep alternative " + points(info.fallback_ev) +
    " · Test first, after cost " + points(info.test_first_ev)));
  wrap.append(node("p", "Max worth paying for the test " + info.break_even_test_cost.toFixed(2) +
    " points · Net gain over the best immediate choice " + points(info.net_information_value)));
  for (const [label, branch] of Object.entries(info.branches)) {
    if (branch.choice) wrap.append(node("p",
      (label === "positive" ? "Positive signal" : "Negative signal") + " (" + pct(branch.probability) +
      ") → " + branch.choice + " · Commit EV " + points(branch.commit_ev), "muted"));
  }
  return wrap;
}

function renderCards(result) {
  const cards = $("cards");
  cards.replaceChildren();
  for (const row of result.opportunities) {
    const entry = active.data.opportunities.find(item => item.action.name === row.name);
    const card = node("article", undefined, "card");
    const heading = node("div", undefined, "card-head");
    heading.append(node("h3", row.name), button("Edit bet", () => edit(entry)));
    card.append(heading);
    card.append(node("p", row.hours + " h · $" + row.dollars, "muted"));
    if (row.status === "blocked") {
      const issues = [...row.constraint_violations, ...result.alternative_violations];
      card.append(node("p", "Review needed · " + issues.join(" · "), "status"));
    } else {
      const metrics = node("div", undefined, "metrics");
      metrics.append(node("span", "EV " + points(row.expected_delta), "status"),
        node("span", "Tested range " + row.tested_range.map(points).join(" to ")));
      card.append(metrics, node("p", row.status, "muted"));
      const detail = node("details", undefined, "scenario");
      detail.append(node("summary", "Show outcomes and EV assumptions"),
        node("p", "EV averages these net payoffs using their central chances.", "muted"));
      for (const s of row.scenario_values) {
        detail.append(node("p", s.name + " · " + pct(s.probability) + " (" +
          s.feasible_probability.map(pct).join("–") + ") · " +
          points(s.delta_vs_alternative_central) + " points vs alternative"));
      }
      if (row.break_even_probability !== null) {
        detail.append(node("p", "Break-even " + pct(row.break_even_probability) + " for " + row.break_even_scenario));
      }
      card.append(detail);
      if (row.information) card.append(renderInformation(row.information));
    }
    if (entry.assumption_notes) card.append(node("p", entry.assumption_notes, "muted"));
    const log = active.logs[entry.id];
    if (log) card.append(node("p", log.status + (log.note ? " · " + log.note : ""), "outcome"));
    card.append(button(log ? "Edit outcome" : "Log outcome", () => logOutcome(card, entry), "log"));
    cards.append(card);
  }
}

async function refresh() {
  const job = ++revision;
  showError();
  $("context").textContent = active.data.fictional
    ? "Fictional examples. Odds and payoffs are illustrative."
    : "Ranges vary the entered odds and working weights.";
  $("cards").replaceChildren();
  if (!active.data.opportunities.length) {
    $("cards").append(node("p", "Describe a situation or load the example to get started.", "panel"));
    renderPlanner(scoreShortlist(active.data));
    return true;
  }
  try {
    const result = await request("/api/screen", active.data);
    if (job !== revision) return false;
    renderCards(result);
    renderPlanner(result);
    return true;
  } catch (error) {
    if (job === revision) showError(error.message);
    return false;
  }
}

function logOutcome(card, entry) {
  if (card.querySelector("form")) return;
  const form = node("form", undefined, "info");
  const saved = active.logs[entry.id] || {};
  const choiceLabel = node("label", "What happened?");
  const select = node("select");
  for (const value of ["Planning", "Tried", "Done", "Skipped"]) select.append(node("option", value));
  select.value = saved.status || "Tried";
  choiceLabel.append(select);
  const note = field("Outcome or what you learned", saved.note || "", {multiline:true});
  form.append(choiceLabel, note.label, node("button", "Log and save"));
  form.addEventListener("submit", event => {
    event.preventDefault();
    active.logs[entry.id] = {status: select.value, note:note.input.value.trim()};
    if (saveSnapshot()) refresh();
  });
  card.append(form);
  select.focus();
}

function edit(entry, draft) {
  const editor = $("editor");
  editor.replaceChildren();
  editor.hidden = false;
  const initial = entry || draft || {id:crypto.randomUUID(), action:{name:"", hours:1, dollars:0, scenarios:newScenarios()}};
  const initialScenarios = initial.action.scenarios;
  const form = node("form");
  const heading = node("h2", entry ? "Edit opportunity" : "Add opportunity");
  heading.id = "editor-title";
  const name = field("Opportunity", initial.action.name);
  name.input.required = true;
  const hours = field("Hours", initial.action.hours, {number:true, min:0});
  const dollars = field("Dollars", initial.action.dollars, {number:true, min:0});
  const note = field("Why these estimates?", initial.assumption_notes || "", {multiline:true});
  const grid = node("div", undefined, "field-grid");
  grid.append(hours.label,dollars.label);
  form.append(heading, name.label, grid, note.label);
  if (initial.situation) form.append(node("p", initial.situation, "muted outcome"));
  const choice = node("label", "Outcome used for break-even");
  const upside = node("select");
  initialScenarios.forEach((s, i) => {
    const option = node("option", s.name);
    option.value = i;
    upside.append(option);
  });
  upside.value = Math.max(0, initial.upside ? initialScenarios.findIndex(s => s.name === initial.upside) : initialScenarios.length - 1);
  choice.append(upside);

  const domains = Object.keys(domainLabels);
  const inputs = initialScenarios.map((s, i) => {
    const scenario = node("details", undefined, "scenario");
    scenario.open = i === 0;
    const label = node("summary", s.name);
    const scenarioName = field("Outcome name", s.name);
    scenarioName.input.required = true;
    scenarioName.input.addEventListener("input", () => {
      label.textContent = scenarioName.input.value;
      upside.options[i].textContent = scenarioName.input.value;
    });
    const odds = node("div", undefined, "field-grid");
    const numbers = ["low","probability","high"].map((key, index) => {
      const control = field(["Low %","Central %","High %"][index], Math.round(s[key]*1e8)/1e6,
        {number:true,min:0,max:100});
      odds.append(control.label);
      return [key, control.input];
    });
    scenario.append(label, scenarioName.label, odds);
    const effects = {};
    for (const period of ["immediate","future"]) {
      const values = node("div", undefined, "weight-grid");
      const periodName = period === "immediate" ? "Immediate effects" : "Future effects";
      scenario.append(node("strong", periodName));
      effects[period] = domains.map(key => {
        const effect = field(domainLabels[key], s.outcome[period][key] ?? 0, {number:true});
        values.append(effect.label);
        return [key, effect.input];
      });
      scenario.append(values);
    }
    form.append(scenario);
    return {scenarioName:scenarioName.input, numbers, effects, original:s.outcome};
  });
  form.append(choice, node("p", "Central probabilities must total 100%. Effects are utility points before weighting.", "muted"));
  const reviewLabel = node("label", "Hard constraints review");
  const review = node("select");
  for (const [key, label] of [["unknown","Unreviewed"],["pass","Meets constraints"],["fail","Fails constraints"]]) {
    const option = node("option", label);
    option.value = key;
    review.append(option);
  }
  review.value = initial.constraint_review || "unknown";
  reviewLabel.append(review);
  form.append(reviewLabel);

  const test = node("details", undefined, "scenario");
  const testTitle = node("summary", "Value of information · compare a test before committing");
  const include = node("input");
  include.type = "checkbox";
  include.checked = !!initial.test;
  test.open = include.checked;
  const includeLabel = node("label", "Include a test in the comparison");
  includeLabel.append(include);
  const testInput = field("Test cost in utility points", initial.test?.cost ?? .25, {number:true,min:0});
  const likelihoods = inputs.map((_, i) => field("Chance of a positive signal in outcome " + (i+1) + " (%)",
    initial.test ? 100 * initial.test.positive_likelihoods[i] : (i === inputs.length-1 ? 80 : 20),
    {number:true,min:0,max:100}));
  test.append(testTitle, includeLabel, testInput.label, ...likelihoods.map(item => item.label),
    node("p", "Use a test that changes only what you know. The fallback value stays fixed.", "muted"));
  form.append(test);
  const actions = node("div", undefined, "actions");
  actions.append(node("button", "Apply to shortlist", "primary"), button("Close", () => {editor.hidden = true;}));
  if (entry) actions.append(button("Remove from draft", () => {
    active.data.opportunities = active.data.opportunities.filter(item => item.id !== entry.id);
    editor.hidden = true;
    refresh();
  }));
  form.append(actions);
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const scenarios = inputs.map(({scenarioName, numbers, effects, original}) => ({
      name:scenarioName.value.trim(),
      ...Object.fromEntries(numbers.map(([key, control]) => [key, control.valueAsNumber / 100])),
      outcome:Object.fromEntries(Object.entries(effects).map(([period, fields]) => [period,
        {...original[period], ...Object.fromEntries(fields.map(([key, input]) => [key, input.valueAsNumber]))}])),
    }));
    const next = {id:initial.id, exclusiveGroup:initial.exclusiveGroup, situation:initial.situation, action:{...initial.action, name:name.input.value.trim(), hours:hours.input.valueAsNumber,
      dollars:dollars.input.valueAsNumber, scenarios}, upside:scenarios[Number(upside.value)].name,
      assumption_notes:note.input.value.trim(), constraint_review:review.value};
    if (include.checked) next.test = {cost:testInput.input.valueAsNumber,
      positive_likelihoods:likelihoods.map(control => control.input.valueAsNumber / 100)};
    const current = active;
    const prior = current.data.opportunities;
    current.data.opportunities = entry ? prior.map(item => item.id === initial.id ? next : item) : [...prior,next];
    if (await refresh()) editor.hidden = true;
    else if (current === active) {
      current.data.opportunities = prior;
      const message = $("error").textContent;
      await refresh();
      showError(message);
      editor.scrollIntoView({block:"start"});
    }
  });
  editor.append(form);
  editor.scrollIntoView({block:"start"});
  name.input.focus({preventScroll:true});
}

function draftFrom(situation, focus, time) {
  const signals = [
    ["connection", /\b(ask out|date|friend|coffee|reach out|outreach|meet|call|chat|introduc\w*|mentor)\b/i],
    ["ownership", /\b(build|ship|launch|publish|own|prototype|demo|start)\b/i],
    ["learning", /\b(learn|practice|course|study|test|research|experiment)\b/i],
  ];
  const inferred = signals.find(([,pattern]) => pattern.test(situation))?.[0] || "enjoyment";
  const domain = focus === "auto" ? inferred : focus;
  const outcomes = {
    learning: ["Little usable learning", "Learn one useful thing", "Gain a skill or result you can reuse"],
    ownership: ["Get stuck or abandon it", "Finish a small usable piece", "Ship something that opens a follow-up"],
    connection: ["No useful response", "Have a worthwhile exchange", "Start a connection worth following up"],
    enjoyment: ["The experience disappoints", "Have a pleasant experience", "Find something you want to repeat"],
  };
  const scenarios = newScenarios().map((item,i) => ({...item,name:outcomes[domain][i],
    outcome:{immediate:i ? {[domain]:i === 1 ? 1 : 2} : {enjoyment:-.4},
      future:i === 2 ? {[domain]:2} : {}}}));
  const firstLine = situation.split(/\n/)[0];
  return {id:crypto.randomUUID(), situation, action:{name:firstLine.length > 88 ? firstLine.slice(0,85)+"…" : firstLine,
    hours:Number.isFinite(time) ? time : 1, dollars:0, scenarios}, upside:scenarios[2].name,
    assumption_notes:"Starter assumptions based on the "+domainLabels[domain].toLowerCase()+
      " template. Check the time, cash, odds, and payoff against your situation."};
}

function discoverIdeas(seed) {
  if (/\b(date|dating|romantic|ask out|crush|attracted)\b/i.test(seed)) return [
    {title:"Make a low-pressure invitation", domain:"connection", hours:.25,
      move:"If there's mutual warmth and an easy way to decline, suggest one specific, casual plan.",
      upside:"A first date or clarity about mutual interest.",
      check:"Is there genuine interest and room for an uncomplicated no?"},
    {title:"Try a recurring social setting you’d enjoy", domain:"enjoyment", hours:2,
      move:"Pick one recurring group activity you’d enjoy for its own sake and try it once.",
      upside:"Meet people naturally and find a setting worth returning to.",
      check:"Would you still want to go if you didn’t meet anyone you wanted to date?"},
  ];
  if (/\b(friend|friends|social|party|roommate|community)\b/i.test(seed)) return [
    {title:"Start a small recurring plan", domain:"connection", hours:.5,
      move:"Ask two people you’d like to see to try one specific plan next week. If it works, suggest doing it again.",
      upside:"A repeatable way to deepen friendships with little ongoing coordination.",
      check:"Would both people actually enjoy the same activity?"},
    {title:"Ask someone to bring a friend", domain:"connection", hours:1.5,
      move:"Suggest a low-effort outing and tell the person they’re welcome to bring one friend.",
      upside:"A good outing now and a chance to meet someone new through a trusted connection.",
      check:"Does the setting make it easy for everyone to participate?"},
  ];
  if (/\b(build|demo|code|prototype|project|research|dataset|ml|experiment|paper|publish)\b/i.test(seed)) return [
    {title:"Build one artifact that can earn a second conversation", domain:"ownership", hours:2,
      move:"Choose one result you can show in a plot, demo, or tiny repo. Ask one relevant person a concrete question about it.",
      upside:"Reusable work, better technical direction, and a possible collaborator or introduction.",
      check:"Would the artifact still be useful if nobody replies?"},
    {title:"Ask someone to define a real pilot", domain:"connection", hours:.5,
      move:"Ask one potential user or collaborator what result would make this worth trying. Offer a small pilot only if they name a real use.",
      upside:"A concrete target, an early user, or a project you can own with real demand.",
      check:"Can you reach someone who would actually use the result?"},
    {title:"Test the assumption that could kill the project", domain:"learning", hours:1,
      move:"Write the strongest reason the idea might fail and run one check with a clear stop or continue condition.",
      upside:"Avoid spending several evenings on a dead end, or earn a reason to commit to a much larger project.",
      check:"Would either result change what you do next?"},
  ];
  return [
    {title:"Turn the warmest path into a specific ask", domain:"connection", hours:.5,
      move:"Identify one person with firsthand knowledge and ask a question they could answer in a short conversation.",
      upside:"Specific advice, an introduction, or access to work you could help own.",
      check:"Can you name which decision their answer would change?"},
    {title:"Show a small piece of work to the right person", domain:"ownership", hours:2,
      move:"Make one concrete artifact that demonstrates you can help and show it to someone who can use it.",
      upside:"Evidence of ability that can lead to feedback, a trial, or substantially more ownership.",
      check:"Can you make something useful enough to look at within two hours?"},
    {title:"Try the smallest reversible version", domain:"learning", hours:1,
      move:"Name the uncertainty that matters most and do the smallest thing that could resolve it.",
      upside:"A better decision about a larger commitment, with a bounded cost if it fails.",
      check:"What result would make you stop, change direction, or double down?"},
  ];
}

function renderDiscovery() {
  const output = $("discovery-results");
  output.replaceChildren();
  const entered = $("discovery-seed").value.trim();
  let origin = active.data.opportunities.find(e => e.action.name.toLowerCase() === entered.toLowerCase());
  if (!entered && active.data.opportunities.length) {
    try {
      const rows = scoreShortlist(active.data).opportunities.filter(row => row.scenario_values);
      const ceiling = row => Math.max(...row.scenario_values.filter(s => s.feasible_probability[1] > 0)
        .map(s => s.delta_vs_alternative_central));
      rows.sort((a,b) => ceiling(b)-ceiling(a));
      origin = active.data.opportunities.find(e => e.action.name === rows[0]?.name);
    } catch {
      output.append(node("p","Enter a starting point to explore while you fix the shortlist assumptions.","muted"));
    }
  }
  const seed = entered || origin?.action.name;
  if (!seed) {
    output.append(node("p","Enter a goal, project, or connection to start.","muted"));
    return;
  }
  output.append(node("p","Ideas for "+seed+". Check the assumptions before treating any candidate as positive EV.","muted discovery-context"));
  for (const idea of discoverIdeas(seed)) {
    const card = node("article",undefined,"idea");
    card.append(node("h3",idea.title),node("p",idea.move),
      node("p","Potential upside · "+idea.upside),
      node("p","What to check · "+idea.check,"muted"),
      button("Draft this bet", () => {
        const draft = draftFrom(idea.title,idea.domain,idea.hours);
        draft.situation = seed+" · "+idea.move;
        draft.exclusiveGroup = origin ? origin.exclusiveGroup || origin.id : "discovery:"+seed.toLowerCase();
        draft.action.scenarios[2].name = idea.upside;
        draft.upside = idea.upside;
        draft.assumption_notes = idea.check+" Hours and probabilities are starting assumptions.";
        edit(null,draft);
      }));
    output.append(card);
  }
}

const flexibleDefaults = [
  {name:"Build a project",domain:"ownership",scale:4.5,rate:.4,cap:10},
  {name:"Practice a skill",domain:"learning",scale:3.2,rate:.65,cap:7},
  {name:"Outreach and follow-up",domain:"connection",scale:1.75,rate:1.5,cap:3},
  {name:"Spend time with people",domain:"connection",scale:3.4,rate:.55,cap:8},
];

function renderPlanner(scoring) {
  const rows = scoring.opportunities;
  const container = $("planner");
  container.replaceChildren();
  const plan = active.plan ||= {hours:12,reserve:[],activities:structuredClone(flexibleDefaults)};
  plan.reserve = plan.reserve.filter(id => rows.some(row => row.status !== "blocked" &&
    active.data.opportunities.some(e => e.id === id && e.action.name === row.name)));
  const budget = field("Discretionary hours",plan.hours,{number:true,min:0});
  plan.exclude ||= [];
  const objectiveField = node("label","Prioritize");
  const objective = node("select");
  for (const [key,label] of [["central","Highest central value"],["downside","Best under pessimistic assumptions"]]) {
    const option = node("option",label);
    option.value = key;
    objective.append(option);
  }
  objective.value = plan.objective || "central";
  objectiveField.append(objective);
  objective.addEventListener("change", () => {
    plan.objective = objective.value;
    update();
  });
  const form = node("form");
  form.append(budget.label,objectiveField);
  for (const row of rows.filter(row => row.status !== "blocked")) {
    const id = active.data.opportunities.find(e => e.action.name === row.name).id;
    const choice = node("label",row.name+" · "+row.hours+" h");
    const picker = node("select");
    for (const [key,label] of [["include","Consider"],["pin","Pin in every plan"],["exclude","Exclude"]]) {
      const option = node("option",label);
      option.value = key;
      picker.append(option);
    }
    picker.value = plan.reserve.includes(id) ? "pin" : plan.exclude.includes(id) ? "exclude" : "include";
    picker.addEventListener("change", () => {
      plan.reserve = plan.reserve.filter(item => item !== id);
      plan.exclude = plan.exclude.filter(item => item !== id);
      if (picker.value === "pin") plan.reserve.push(id);
      if (picker.value === "exclude") plan.exclude.push(id);
      update();
    });
    choice.append(picker);
    form.append(choice);
  }
  const advanced = node("details",undefined,"scenario");
  advanced.append(node("summary","Flexible activity settings"),node("p","Scale sets how much the activity can pay off. Rate sets how quickly returns taper. Use zero maximum hours to exclude an activity.","muted"));
  for (const a of plan.activities) {
    advanced.append(node("strong",a.name));
    const controls = node("div",undefined,"field-grid");
    for (const [key,label] of [["scale","Scale"],["rate","Rate"],["cap","Maximum hours"]]) {
      const control = field(label,a[key],{number:true,min:0});
      control.input.addEventListener("change", () => {
        if (control.input.checkValidity()) {
          a[key] = control.input.valueAsNumber;
          update();
        }
      });
      controls.append(control.label);
    }
    advanced.append(controls);
  }
  form.append(advanced);
  const result = node("div",undefined,"plan-result");
  budget.input.addEventListener("change", () => {
    if (budget.input.checkValidity()) {
      plan.hours = budget.input.valueAsNumber;
      update();
    }
  });
  form.addEventListener("submit", event => event.preventDefault());
  container.append(form,result);
  function update() {
    result.replaceChildren();
    try {
      const recommendations = recommendPlans(active.data,scoring,plan);
      if (!recommendations.best.length) throw Error("Pinned commitments exceed the time budget.");
      result.append(node("p",recommendations.combinations.toLocaleString()+" feasible "+(recommendations.combinations === 1 ? "plan" : "plans")+" compared","muted"));
      const winners = new Set(recommendations.winners.filter(Boolean).map(option => option.ids.join("|")));
      if (winners.size > 1) result.append(node("p","The winning mix changes when assumptions change.","status"));
      const names = new Map(active.data.opportunities.map(e => [e.id,e.action.name]));
      for (const [i,option] of recommendations.best.entries()) {
        const detail = node("details",undefined,"scenario");
        detail.open = i === 0;
        detail.append(node("summary",i === 0 ? "Recommended plan" : "Alternative "+i),
          node("p","Central "+points(option.central)+" · Pessimistic "+points(option.worst)+" vs all-flexible plan"));
        if (option.ids.length) {
          const list = node("ul");
          for (const id of option.ids) list.append(node("li",names.get(id)));
          detail.append(list);
        } else detail.append(node("p","Keep the budget flexible."));
        detail.append(node("p",option.hours.toFixed(1)+" h committed · Flexible split under central assumptions","muted"));
        for (const a of option.allocation) if (a.hours >= .05) detail.append(node("p",a.name+" · "+a.hours.toFixed(1)+" h"));
        const unused = option.remaining-sum(option.allocation.map(a => a.hours));
        if (unused > .05) detail.append(node("p",unused.toFixed(1)+" h unallocated","muted"));
        result.append(detail);
      }
      const notes = node("details",undefined,"scenario");
      notes.append(node("summary","How plans are scored"),node("p",
        "The allocator prices displaced hours, so the per-hour charge is omitted here. Time, cash and payoffs are assumed additive across selected bets. Exclude overlapping work from the flexible settings. Central and pessimistic scores use your entered scenarios and preference profiles."));
      result.append(notes);
    } catch (error) {
      result.append(node("p",error.message,"status"));
    }
  }
  update();
}

async function setup() {
  try {
    sample = await request("/api/demo");
    defaults = (await request("/api/screen", sample)).profiles[0];
    sample.opportunities.forEach(entry => {entry.id = crypto.randomUUID();});
    sample.opportunities[2].test = {cost:.18, positive_likelihoods:[.10,.22,.80]};
    start(blank(), "My shortlist");
    renderSaved();
    $("add").onclick = () => edit();
    $("capture-form").addEventListener("submit", event => {
      event.preventDefault();
      const situation = $("situation").value.trim();
      if (!situation) return;
      edit(null, draftFrom(situation, $("focus").value, $("capture-hours").valueAsNumber));
    });
    $("discover-form").addEventListener("submit", event => {
      event.preventDefault();
      renderDiscovery();
    });
    $("save").onclick = saveSnapshot;
    $("new").onclick = () => start(blank(), "Untitled shortlist");
    $("demo").onclick = () => start(sample, "Example shortlist");
    $("import").onclick = () => $("import-file").click();
    $("import-file").addEventListener("change", async event => {
      const file = event.target.files[0];
      if (!file) return;
      try {
        const data = JSON.parse(await file.text());
        await request("/api/screen", data);
        data.opportunities.forEach(entry => {entry.id = crypto.randomUUID();});
        start(data, file.name.replace(/\.json$/i, ""));
      } catch (error) {
        showError("Could not import bets. " + error.message);
      } finally {
        event.target.value = "";
      }
    });
    $("alternative").addEventListener("change", () => {
      active.data.alternative.name = $("alternative").value.trim() || active.data.alternative.name;
      $("alternative").value = active.data.alternative.name;
      refresh();
    });
  } catch (error) {
    showError(error.message);
  }
}

setup();
