const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {scoreShortlist,recommendPlans,allocateHours,information} = require('../site/engine.js');
const demo = () => {
  const d=JSON.parse(fs.readFileSync(require.resolve('../site/demo_screen.json')));
  d.opportunities.forEach((x,i)=>{x.id=String(i);});
  return d;
};
const numericScenario=(n,x,p,lo=p,hi=p)=>({name:n,probability:p,low:lo,high:hi,
  outcome:{immediate:{learning:x},future:{}}});
const bet=(id,x,base=x,hi=x,range=false)=>({id, action:{name:'bet '+id,hours:1,dollars:0,
  scenarios:[numericScenario('a',base,.25,range?.1:.25,range?.8:.25),
    numericScenario('b',x,.5,range?.1:.5,range?.7:.5),
    numericScenario('c',hi,.25,range?.05:.25,range?.6:.25)]},
  upside:'c',constraint_review:'pass'});
const plan=(hours,extras={})=>({hours,reserve:[],exclude:[],activities:[],...extras});

test('the shipped fixture is fictional and every bet can be scored',()=>{
  const d=demo(), ranked=scoreShortlist(d);
  assert.equal(d.fictional,true);
  assert.equal(ranked.opportunities.length,3);
  assert.ok(ranked.opportunities.every(r=>Number.isFinite(r.expected_delta)));
});
test('review and selection constraints interact without making a blocked plan eligible',()=>{
  const d=demo();
  d.opportunities=[bet('p',3),bet('same',9),bet('active',2),bet('excluded',99),bet('blocked',101)];
  d.opportunities[0].exclusiveGroup=d.opportunities[1].exclusiveGroup='x';
  d.opportunities[4].constraint_review='fail';
  const ranked=scoreShortlist(d);
  const out=recommendPlans(d,ranked,plan(2,{reserve:['p'],exclude:['excluded']}));
  assert.deepEqual(new Set(out.best[0].ids),new Set(['p','active']));
  assert.throws(()=>recommendPlans(d,ranked,plan(2,{reserve:['p','same']})),/Pin only one/);
});
test('central and downside choose the expected different options',()=>{
  const d=demo();
  d.opportunities=[bet('large',6,-8,40,true),bet('steady',2)];
  const ranked=scoreShortlist(d);
  assert.deepEqual(recommendPlans(d,ranked,plan(1)).best[0].ids,['large']);
  assert.deepEqual(recommendPlans(d,ranked,plan(1,{objective:'downside'})).best[0].ids,['steady']);
});
test('convex allocator matches marginal values for uncapped activities',()=>{
  const a=allocateHours([{name:'a',scale:4,rate:.5,cap:10},{name:'b',scale:2,rate:1,cap:10}],4);
  assert.ok(Math.abs(a[0].hours+a[1].hours-4)<1e-9);
  const m=x=>x.scale*x.rate/(1+x.rate*x.hours);
  assert.ok(Math.abs(m(a[0])-m(a[1]))<1e-9);
  assert.deepEqual(allocateHours(a,50).map(x=>x.hours),[10,10]);
});
test('loss of flexible time is priced once even if screening time charge is large',()=>{
  const d=demo(); d.preferences={time_cost_per_hour:100};
  d.opportunities=[bet('small',.5)];
  const ranked=scoreShortlist(d);
  const make=(scale)=>plan(1,{activities:[{name:'flex',domain:'learning',scale,rate:1,cap:2}]});
  assert.ok(ranked.opportunities[0].expected_delta<0);
  assert.deepEqual(recommendPlans(d,ranked,make(.1)).best[0].ids,['small']);
  assert.deepEqual(recommendPlans(d,ranked,make(5)).best[0].ids,[]);
});
test('enumerates all 65,536 subsets of 16 feasible bets and enforces bound',()=>{
  const d=demo();d.opportunities=Array.from({length:16},(_,i)=>bet(String(i),i+1));
  const out=recommendPlans(d,scoreShortlist(d),plan(16));
  assert.equal(out.combinations,65_536);
  assert.equal(out.best[0].ids.length,16);
  d.opportunities.push(bet('overflow',17));
  assert.throws(()=>recommendPlans(d,scoreShortlist(d),plan(17)),/up to 16/);
});
test('value of information rejects malformed input and detects upside',()=>{
  const rows=[{probability:.5,delta_vs_alternative_central:-2},{probability:.5,delta_vs_alternative_central:2}];
  assert.equal(information(rows,{cost:.2,positive_likelihoods:[0,1]}).net_information_value,.8);
  assert.throws(()=>information(rows,{cost:0,positive_likelihoods:[1]}),/signal probabilities/);
});

test('published watering-tool example evaluates the supplied binary test',()=>{
  const result=scoreShortlist(demo()).opportunities.find(row=>row.name.includes('watering'));
  const close=(actual,expected)=>assert.ok(Math.abs(actual-expected)<1e-10);
  // The three net payoffs are -2, .5 and 4 with probabilities .45, .4 and .15.
  close(result.expected_delta,-.1);
  close(result.break_even_probability,7/41);
  // Positive-signal joint payoff is -.09 + .044 + .48. The negative branch uses the fallback.
  close(result.information.branches.positive.probability,.253);
  assert.equal(result.information.branches.negative.choice,'fallback');
  close(result.information.break_even_test_cost,.434);
  close(result.information.net_information_value,.254);
});
