// Run the same TypeScript state owners without a DOM or an HTTP server.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const root = path.resolve(__dirname, '../frontend');
const source = fs.readFileSync(path.join(root, 'session.ts'), 'utf8');
const js = ts.transpile(source, {target:ts.ScriptTarget.ES2020});

test('replacing a document retires all work and ownership from the old model', () => {
  const Session = Function(js + '\nreturn WorkbenchSession')();
  const s = new Session();
  const a = {case_name:'A'}, b = {case_name:'B', grid:[1]};
  s.replaceModel(a,{name:'A',binding:'A'});
  s.invalidate(true);
  const edit = s.editVersion, nav = s.navigationId, id = s.beginCalculation();
  s.acceptCalculation(id,a,{results:{}});
  s.axleCountPending = true;
  s.replaceModel(b);
  assert.equal(s.result, null);
  assert.equal(s.resultModel, null);
  assert.equal(s.changed, false);
  assert.equal(s.axleCountPending, false);
  assert.equal(s.projectLocation, null);
  assert.ok(s.navigationId > nav && s.editVersion > edit);
  assert.equal(s.acceptCalculation(id,a,{results:{}}), false);
  s.saved({name:'A',binding:'A'},edit,3);
  assert.equal(s.projectLocation, null);
  b.grid[0]=2;
  assert.equal(s.model.grid[0],1);
  assert.equal(Reflect.set(s.model, 'case_name', 'bad'),false);
  assert.equal(Reflect.set(s.model.grid, '0', 5),false);
});

test('independent editors ignore stale calculations and late saves', () => {
  const Session = Function(js + '\nreturn WorkbenchSession')();
  const a = new Session(), b = new Session();
  a.replaceModel({case_name:'A', k1:2});
  const version = a.editVersion;
  const id = a.beginCalculation();
  a.invalidate(true);
  assert.equal(a.acceptCalculation(id, {}, {}), false);
  a.saved({name:'A'}, version, 3);
  assert.equal(a.changed, true);
  assert.equal(a.model.k1,2);
  assert.equal(a.result, null);
  assert.equal(b.changed, false);
  assert.deepEqual(b.model, {});
  assert.equal(b.projectLocation, null);
  const current = a.beginCalculation();
  assert.equal(a.acceptCalculation(current, {case_name:'A'}, {results:{}}), true);
  assert.equal(a.resultModel.case_name, 'A');
  a.saved({name:'B'}, a.editVersion, 3);
  assert.equal(a.changed, false);
  assert.equal(a.model.k1,3);
  assert.equal(a.projectLocation.name,'B');
  assert.equal(a.nextNavigation(),1);
  assert.equal(b.navigationId,0);
});

test('late drawing cannot reuse or clear a new request with the same key', async () => {
  const Cache = Function(js + '\nreturn DrawingCache')();
  const revoked = [];
  const c = new Cache({createObjectURL: blob=>blob, revokeObjectURL:url=>revoked.push(url)});
  let finish;
  const old = c.load('A',c.token,()=>new Promise(resolve=>{finish=resolve}));
  c.clear();
  let complete;
  const current = c.load('A',c.token,()=>new Promise(resolve=>{complete=resolve}));
  finish('stale');
  assert.equal(await old, undefined);
  assert.equal(c.pendingCount, 1);
  complete('current');
  assert.equal(await current, 'current');
  assert.equal(await c.load('A',c.token,()=>{throw Error('cache miss')}),'current');
  c.clear();
  assert.deepEqual(revoked,['current']);
});

test('no loose state variables shared between outFile scripts', () => {
  const forbidden = new Set(['model','result','resultModel','revision','editVersion','navigationId',
    'changed','projectLocation','projectBusy','drawingToken','drawingUrls','displayedDrawings']);
  const leaked = [];
  for (const f of require('../frontend/tsconfig.json').files) {
    const file = ts.createSourceFile(f, fs.readFileSync(path.join(root, f),'utf8'), ts.ScriptTarget.ES2020);
    for (const statement of file.statements) {
      if (ts.isVariableStatement(statement)) for (const d of statement.declarationList.declarations) {
        if (forbidden.has(d.name.text)) leaked.push(f+'.'+d.name.text);
      }
    }
  }
  assert.deepEqual(leaked, []);
});
