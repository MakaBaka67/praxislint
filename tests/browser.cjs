// Run with node tests/browser.cjs after building catalog.html. No browser required.
const {readFileSync} = require('node:fs');
const {execFileSync} = require('node:child_process');
const {join} = require('node:path');
const {Script} = require('node:vm');
const assert = require('node:assert/strict');

const cwd = join(__dirname, '..');
const html = readFileSync(join(cwd, 'catalog.html'), 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];

// Minimal controls for driving the actual change handlers. Layout needs a real browser.
class Element {
  value = '';
  rows = [];
  cells = [];
  children = [];
  options = [];
  add(option) {
    this.options.push(option);
    if (this.options.length === 1) this.value = option.value;
  }
  get selectedOptions() { return this.options.filter(o => o.value === this.value); }
  replaceChildren() { this.rows = []; }
  insertRow() { const row = new Element(); this.rows.push(row); return row; }
  insertCell() { const cell = new Element(); this.cells.push(cell); return cell; }
  append(...nodes) { this.children.push(...nodes); }
  set textContent(value) { this.children = [value]; }
  get textContent() { return this.children.map(n => n.textContent ?? n).join(''); }
  setAttribute() {}
}
const elements = Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(m => [m[1], new Element()]));
const document = {getElementById: id => elements[id], createElement: () => new Element()};
let confirmed = false, prompts = 0;
const api = new Script(script + `
  ({snapshot, evaluate, evaluateBound, inScope, matches, rules, events, kinds, guidance, controls, buttons,
    profiles:[{}, {boundary:true}, ...Object.keys(examples).map(n=>profile(n))]})
`).runInNewContext({
  document,
  Option: class { constructor(text,value) { this.text = text; this.value = value; } },
  confirm() { prompts++; return confirmed; }
});
const {profiles, rules, events, kinds} = api;
const ids = rows => Array.from(rows, r => r.id);
const plain = value => JSON.parse(JSON.stringify(value));
assert.deepEqual(ids(rules.filter(r => api.matches(r,'fact:http'))), ['TST-004','API-003','API-004','API-009']);
const expected = JSON.parse(execFileSync('python3', ['-c', `
import json, sys
from praxislint import evaluate, select, mapping, KINDS
profiles, rules = json.load(sys.stdin)
print(json.dumps({
    'results': [[evaluate(r, p) for r in rules] for p in profiles],
    'bound': [[evaluate(r, p, bound=True) for r in rules] for p in profiles],
    'scopes': {event: {kind: [r['id'] for r in select({}, kind=kind or None,
                    events=[event] if event else None)] for kind in ('', *KINDS)}
               for event in ('', *mapping('events.tsv'))}
}))
`], {cwd, input: JSON.stringify([profiles, rules]), maxBuffer: 16 * 1024 * 1024}));
const guide = JSON.parse(execFileSync('python3',['-c',
  'from praxislint import load,guidance;import json;print(json.dumps(guidance(load()[2]),ensure_ascii=False))'
],{cwd,maxBuffer:4*1024*1024}));
assert.deepEqual(plain(api.guidance),guide);
for(const rule of rules)assert.ok(api.matches(rule,guide[rule.id].alternative.toLowerCase()));
assert.deepEqual(plain(profiles.map(p => rules.map(r => api.evaluate(r,p)))), expected.results);
assert.deepEqual(plain(profiles.map(p => rules.map(r => api.evaluateBound(r,p)))), expected.bound);
assert.deepEqual(['', ...Object.keys(events)], Object.keys(expected.scopes));
for (const [event, scopes] of Object.entries(expected.scopes)) {
  for (const kind of ['', ...Object.keys(kinds), 'auto']) {
    for (const scenario of ['Весь каталог', 'Локальный агент']) {
      const active = kind !== 'auto' ? kind : (!event && scenario === 'Локальный агент' ? 'product' : '');
      const actual = ids(rules.filter(r => api.inScope(r,kind,event,scenario)));
      assert.deepEqual(actual, scopes[active], JSON.stringify({event,kind,scenario}));
    }
  }
}

// Also cover partial profiles not present in the named scenarios.
const cases = JSON.parse(execFileSync('python3',['-c',`
import json, re, itertools
from praxislint import load, LEVELS, evaluate
def generate(rule):
    keys=sorted(set(re.findall('[a-z0-9]+',' '.join(rule[k] for k in LEVELS))))
    for bits in itertools.product([True,False,None],repeat=len(keys)):
        p=dict(zip(keys,bits))
        yield p,evaluate(rule,p),evaluate(rule,p,bound=True)
print(json.dumps({r['id']:list(generate(r)) for r in load()[2]}))
`],{cwd,maxBuffer:32*1024*1024}));
let combinations = 0;
for(const r of rules)for(const [profile,outcome,bound] of cases[r.id]){
  combinations++;
  assert.deepEqual(plain(api.evaluate(r,profile)),outcome, r.id+' '+JSON.stringify(profile));
  assert.deepEqual(plain(api.evaluateBound(r,profile)),bound, 'bound '+r.id+' '+JSON.stringify(profile));
}

function change(id, value) {
  const target = elements[id];
  assert.ok(target.options.some(o => o.value === value), value);
  target.value = value;
  target.onchange({target});
}
for (const [scenario,event,id] of [['Локальный агент','agent.init','AGT-002'], ['API · GitOps','api.breaking','API-002']]) {
  const steps = [['profiles',scenario],['event',event]];
  for (const order of [steps, steps.slice().reverse()]) {
    change('profiles','Весь каталог');
    elements.reset.onclick();
    for (const step of order) change(...step);
    assert.equal(elements.kind.value,'auto');
    const shown = ids(elements.rows.rows).map(s => s.slice(5));
    assert.ok(shown.includes(id));
    assert.deepEqual(shown,expected.scopes[event]['']);
  }
}

const snapshot = () => plain(api.snapshot());
const upload = text => elements.import.onchange({target:{files:[{text:async () => text}]}});
async function testImports() {
  const original = snapshot();
  const annotation = {choice:'Без решения',text:'{"x": 1, "x": 2} \\ } "ключ": {}'};
  const annotated = {...original,scenario:'custom',custom:original.facts,decisions:{'ARC-001':annotation}};
  await upload(JSON.stringify(annotated));
  assert.deepEqual(snapshot(),annotated);
  const raw = JSON.stringify(original);
  const note = JSON.stringify(annotation);
  const first = Object.keys(original.history)[0];
  const emptyNote = text => JSON.stringify({...original,decisions:{'ARC-001':{choice:'Без решения',text}}});
  confirmed = true;
  for (const bad of [
    '{',
    raw.replace('"digest":','"digest":null,"digest":'),
    raw.replace('"critical":','"crit\\u0069cal":false,"critical":'),
    raw.replace('"decisions":{}','"decisions":{"ARC-001":'+note+',"ARC-001":'+note+'}'),
    raw.replace('"decisions":{}','"decisions":{"ARC-001":{"choice":"Принять","text":"x","te\\u0078t":"y"}}'),
    JSON.stringify({...original,history:undefined}),
    JSON.stringify({...original,history:{...original.history,[first]:['UNKNOWN']}}),
    JSON.stringify({...original,history:{...original.history,extra:[]}}),
    emptyNote(''), emptyNote('  '),
  ]) {
    await upload(bad);
    assert.equal(elements.message.className,'error');
    assert.equal(prompts,0);
    assert.deepEqual(snapshot(),annotated);
  }
  confirmed = false;
  await upload(raw);
  assert.equal(prompts,1);
  assert.deepEqual(snapshot(),annotated);
  confirmed = true;
  await upload(JSON.stringify({...original,history:Object.fromEntries(Object.entries(original.history).reverse())}));
  assert.equal(prompts,2);
  assert.deepEqual(snapshot(),original);
}
function testHints() {
  function hint(row) {
    const panel = row.cells[3].children.find(n => n.className === 'cases');
    assert.equal(panel.children[0].textContent,'Примеры и границы');
    return panel.children.find(n => n.className === 'bound').textContent;
  }
  elements.reset.onclick();
  change('profiles','Весь каталог');
  assert.equal(elements.rows.rows.length,rules.length);
  for (const row of elements.rows.rows) {
    const text = hint(row);
    assert.ok(text.includes(row.id.slice(5)));
    assert.match(text,/Выберите сценарий/);
    assert.doesNotMatch(text,/При обязательстве проекта —/);
  }
  change('profiles','Нет данных');
  const arc = () => elements.rows.rows.find(row => row.id === 'rule-ARC-001');
  assert.match(hint(arc()),/При обязательстве проекта — UNKNOWN.*Уточните boundary\./);
  assert.doesNotMatch(hint(arc()),/critical/);
  const boundary = api.controls.boundary;
  boundary.value = 'true';
  boundary.onchange();
  api.buttons.should.onclick();
  assert.match(arc().cells[0].textContent,/SHOULD.*critical/);
  assert.match(hint(arc()),/При обязательстве проекта — MUST/);
  assert.doesNotMatch(hint(arc()),/Уточните/);
  boundary.value = 'false';
  boundary.onchange();
  assert.match(hint(arc()),/При обязательстве проекта — Н\/П/);
  change('event','agent.init');
  assert.equal(arc(),undefined);
}
testImports().then(testHints).then(() => console.log('OK: browser selector, auto order, imports and obligation hints —',
  profiles.length, 'profiles,', rules.length, 'rules,', Object.keys(events).length, 'events,',
  combinations, 'local combinations in both modes'))
  .catch(err => { console.error(err); process.exitCode = 1; });
