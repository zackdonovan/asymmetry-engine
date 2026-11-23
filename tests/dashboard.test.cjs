const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const crypto=require('node:crypto');

class Dom {
  constructor(tag){this.tag=tag;this.children=[];this.events={};this.textContent='';this._value='';this.hidden=false;}
  set value(v){this._value=String(v);}
  get value(){return this._value;}
  get valueAsNumber(){return this.value===''?NaN:Number(this.value);}
  append(...xs){this.children.push(...xs);}
  replaceChildren(...xs){this.children=xs;}
  addEventListener(name,listener){this.events[name]=listener;}
  async fire(name){await (this.events[name]||this['on'+name])?.({preventDefault(){},target:this});}
  checkValidity(){return true;}
  scrollIntoView(){}
  focus(){}
}
const walk=n=>[n,...n.children.flatMap(walk)];
const flush=()=>new Promise(r=>setImmediate(r));
const site=file=>fs.readFileSync(require.resolve('../site/'+file),'utf8');
async function boot(initialStorage=new Map()){
  const ids=new Map([...site('index.html').matchAll(/id="([^"]+)"/g)].map(m=>[m[1],new Dom(m[1])]));
  const gets=[];
  const context=vm.createContext({
    document:{createElement:t=>new Dom(t),getElementById:id=>ids.get(id)},
    localStorage:{getItem:k=>initialStorage.get(k),setItem:(k,v)=>initialStorage.set(k,v)},
    crypto,structuredClone,
    fetch:async (...request)=>{
      gets.push(request);
      assert.deepEqual(request,['demo_screen.json']);
      return {ok:true,json:async()=>JSON.parse(site('demo_screen.json'))};
    }
  });
  vm.runInContext(site('engine.js'),context);
  await vm.runInContext(site('app.js'),context);
  return {ids,gets,db:initialStorage,context};
}
test('discovery, publishable example, local save/reopen, and rendering user input as text',async()=>{
  const marker='Build plant tracker <b>do-not-send</b>';
  const {ids,gets,db}=await boot();
  await ids.get('demo').fire('click'); await flush();
  assert.match(ids.get('context').textContent,/Fictional/);
  assert.equal(ids.get('cards').children.length,3);
  const planner=ids.get('planner');
  assert.ok(walk(planner).some(n=>n.textContent==='Recommended plan'));
  const priority=walk(planner).find(n=>n.tag==='select'&&n.children.some(x=>x.value==='downside'));
  priority.value='downside'; await priority.fire('change');
  assert.ok(walk(planner).some(n=>n.textContent==='Recommended plan'));
  ids.get('discovery-seed').value=marker;
  await ids.get('discover-form').fire('submit');
  const ideas=walk(ids.get('discovery-results'));
  assert.equal(ideas.filter(n=>n.tag==='article').length,3);
  assert.ok(ideas.some(n=>n.textContent.includes(marker)));
  assert.ok(!ideas.some(n=>n.tag==='b'));
  await ideas.find(n=>n.tag==='button'&&n.textContent==='Draft this bet').fire('click');
  const editor=ids.get('editor');
  assert.equal(editor.hidden,false);
  const controls=walk(editor);
  controls.find(n=>n.tag==='select'&&n.children.some(x=>x.value==='pass')).value='pass';
  await controls.find(n=>n.tag==='form').fire('submit');
  assert.equal(editor.hidden,true);
  await ids.get('save').fire('click');
  const stored=JSON.parse(db.get('asymmetry-shortlists-v1'));
  assert.equal(stored.length,1);
  assert.equal(stored[0].data.opportunities.length,4);
  assert.match(stored[0].data.opportunities[3].situation,/do-not-send/);
  const restarted=await boot(db);
  await walk(restarted.ids.get('saved')).find(n=>n.tag==='button').fire('click');
  await flush();
  assert.equal(restarted.ids.get('cards').children.length,4);
  assert.deepEqual(gets,[['demo_screen.json']]);
  assert.deepEqual(restarted.gets,[['demo_screen.json']]);
});
test('a malformed imported file neither transmits nor replaces the active shortlist',async()=>{
  const {ids,gets,db}=await boot();
  const file=ids.get('import-file');
  file.files=[{name:'do-not-send.json',text:async()=>'{not valid json'}];
  await file.fire('change');
  assert.match(ids.get('error').textContent,/Could not import bets/);
  assert.equal(ids.get('title').value,'My shortlist');
  assert.equal(db.size,0);
  assert.deepEqual(gets,[['demo_screen.json']]);
});
