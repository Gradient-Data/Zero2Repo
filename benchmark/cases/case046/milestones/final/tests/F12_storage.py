# feature: F12
import json
from _helpers import isolated_workspace
from F01_helpers import check_javascript
from F11_helpers import EXCHANGE_CHAIN
from F12_helpers import check_storage_native


def test_full_save_load_in_fresh_consumer():
    check_storage_native('full')
    with isolated_workspace() as directory:
        data_path = json.dumps(str(directory / 'document'))
        heads_path = json.dumps(str(directory / 'heads'))
        check_javascript('''
import fs from 'node:fs';
const values={positive:9007199254740993n,negative:-9007199254740993n,
 unsigned:9223372036854775907n,rows:[9223372036854775807n,-9223372036854775808n],
 floating:[NaN,Infinity,-Infinity,0.125],
 signed:new A.Int(12),chosenUnsigned:new A.Uint(12),wholeFloat:new A.Float64(12)};
const doc=A.from(values);
for(const key of ['positive','negative','unsigned']) assertNumeric(doc[key],values[key]);
for(let i=0;i<values.rows.length;i++) assertNumeric(doc.rows[i],values.rows[i]);
for(const [key,type] of [['signed','int'],['chosenUnsigned','uint'],['wholeFloat','f64']]) {
 const value=A.getBackend(doc).getWithType('_root',key);
 assert.equal(value[0],type);
 if(type==='f64') {assert.equal(typeof value[1],'number');assert.equal(value[1],12);}
 else assertNumeric(value[1],12);
}

''' + f"""
fs.writeFileSync({data_path},A.save(doc));
fs.writeFileSync({heads_path},JSON.stringify(A.getHeads(doc)));
""")
        check_javascript('''
import fs from 'node:fs';
''' + f"""
let doc=A.load(new Uint8Array(fs.readFileSync({data_path})));
const heads=JSON.parse(fs.readFileSync({heads_path},'utf8'));
""" + '''
assert.deepEqual(Object.keys(doc).sort(),['chosenUnsigned','floating','negative','positive','rows','signed','unsigned','wholeFloat']);

for(const [key,type] of [['signed','int'],['chosenUnsigned','uint'],['wholeFloat','f64']]) {
 const value=A.getBackend(doc).getWithType('_root',key);
 assert.equal(value[0],type);
 if(type==='f64') {assert.equal(typeof value[1],'number');assert.equal(value[1],12);}
 else assertNumeric(value[1],12);
}
assert.equal(doc.rows.length,2); assert.equal(doc.floating.length,4);
assertNumeric(doc.positive,9007199254740993n);
assertNumeric(doc.negative,-9007199254740993n);
assertNumeric(doc.unsigned,9223372036854775907n);
for(const [i,value] of [9223372036854775807n,-9223372036854775808n].entries())
 assertNumeric(doc.rows[i],value);
for(const [i,value] of [NaN,Infinity,-Infinity,0.125].entries())
 assertNumeric(doc.floating[i],value);
assert.deepEqual(new Set(A.getHeads(doc)),new Set(heads));
doc=A.change(doc,x=>{x.rows[0]=9007199254740995n});
assertNumeric(doc.rows[0],9007199254740995n);
''')


def test_save_after_inconsistent_merge_refusal():
    check_storage_native('refused')


def test_incremental_and_revision_relative_saves():
    check_javascript('''
const concat=(a,b)=>new Uint8Array([...a,...b]);
let doc=A.from({items:[7],count:new A.Counter(1)},{actor:"aa"});
let artifact=A.save(doc);
const initialSaved=artifact, initialHeads=A.getHeads(doc);
let receiver=A.load(artifact);
assert.deepEqual(A.toJS(receiver),{items:[7],count:new A.Counter(1)});
assert.deepEqual(A.getAllChanges(A.load(A.saveIncremental(doc))),[]);
for (const [item,increment] of [[13,3],[29,5],[41,7]]) {
  const before=A.getHeads(doc);
  doc=A.change(doc,x=>{x.items.push(item); x.count.increment(increment)});
  const hash=A.getHeads(doc)[0];
  const delta=A.saveIncremental(doc);
  const relative=A.saveSince(doc,before);
  // Observe selected history through loading, accepting different encodings.
  for (const bytes of [delta,relative]) {
    const pending=A.load(bytes,{allowMissingChanges:true});
    assert.deepEqual(A.getAllChanges(pending),[]);
    assert.deepEqual(A.getHeads(pending),[]);
    assert.deepEqual(new Set(A.getMissingDeps(pending,[])),new Set(before));
    const restored=A.loadIncremental(pending,artifact);
    assert.deepEqual(A.toJS(restored),A.toJS(doc));
    assert.deepEqual(A.getHeads(restored),[hash]);
    assert.deepEqual(new Set(A.getAllChanges(restored).map(c=>A.decodeChange(c).hash)),
                     new Set(A.getAllChanges(doc).map(c=>A.decodeChange(c).hash)));
  }
  artifact=concat(artifact,delta);
  const appended=A.load(artifact);
  receiver=A.loadIncremental(receiver,relative);
  for (const loaded of [appended,receiver]) {
    assert.deepEqual(A.toJS(loaded),A.toJS(doc));
    assert.deepEqual(new Set(A.getAllChanges(loaded).map(c=>A.decodeChange(c).hash)),
                     new Set(A.getAllChanges(doc).map(c=>A.decodeChange(c).hash)));
    assert.deepEqual(A.getHeads(loaded),[hash]);
  }
  assert.deepEqual(A.getAllChanges(A.load(A.saveIncremental(doc))),[]);
  assert.deepEqual(A.getAllChanges(A.load(A.saveSince(doc,A.getHeads(doc)))),[]);
}
assert.deepEqual(A.toJS(receiver),{items:[7,13,29,41],count:new A.Counter(16)});
let pending=A.load(A.saveSince(doc,initialHeads),{allowMissingChanges:true});
assert.deepEqual(A.getHeads(pending),[]);
assert.deepEqual(A.getAllChanges(pending),[]);
assert.deepEqual(new Set(A.getMissingDeps(pending,[])),new Set(initialHeads));
pending=A.loadIncremental(pending,initialSaved);
assert.deepEqual(A.toJS(pending),{items:[7,13,29,41],count:new A.Counter(16)});
assert.deepEqual(new Set(A.getAllChanges(pending).map(c=>A.decodeChange(c).hash)),
                 new Set(A.getAllChanges(doc).map(c=>A.decodeChange(c).hash)));
''')


def test_incremental_import_combines_history_and_pending_changes():
    check_javascript(EXCHANGE_CHAIN + '''
const {changes,hashes}=exchangeChain();
let local=A.from({local:61},{actor:"bb"});
const localHash=A.getHeads(local)[0];
local=A.loadIncremental(local,changes[2]);
assert.deepEqual(A.toJS(local),{local:61});
assert.deepEqual(new Set(A.getMissingDeps(local,[])),new Set([hashes[1]]));
// Full document import must combine, rather than replace, existing history.
let first=A.load(changes[0]);
local=A.loadIncremental(local,A.save(first));
assert.deepEqual(A.toJS(local),{local:61,items:[10],count:new A.Counter(0)});
assert.deepEqual(new Set(A.getAllChanges(local).map(c=>A.decodeChange(c).hash)),new Set([localHash,hashes[0]]));
local=A.loadIncremental(local,changes[1]);
assert.deepEqual(A.toJS(local),{local:61,items:[10,20,30],count:new A.Counter(7)});
assert.deepEqual(A.getMissingDeps(local,[]),[]);
assert.deepEqual(new Set(A.getAllChanges(local).map(c=>A.decodeChange(c).hash)),new Set([localHash,...hashes]));
assert.deepEqual(new Set(A.getHeads(local)),new Set([localHash,hashes[2]]));
local=A.loadIncremental(local,changes[2]);
assert.deepEqual(A.toJS(local),{local:61,items:[10,20,30],count:new A.Counter(7)});
''')


def test_saved_data_validation_and_explicit_incomplete_loading():
    check_javascript(EXCHANGE_CHAIN + '''
const {changes,hashes}=exchangeChain();
const [doc]=A.applyChanges(A.init(),changes);
const saved=A.save(doc);
assert.deepEqual(A.toJS(A.load(saved)),{items:[10,20,30],count:new A.Counter(7)});
// The saved-document checksum field is bytes 4..8 of the first chunk.
// Alter only that field: framing, length and document payload remain intact.
const badChecksum=saved.slice(); badChecksum[4]^=1;
for (const invalid of [new Uint8Array([1,2,3,4]),saved.slice(0,saved.length-1),badChecksum]) {
  assert.throws(()=>A.load(invalid),RangeError);
}
// Also corrupt complete standalone history, where a constant check field
// could otherwise masquerade as integrity validation. No payload layout or
// checksum algorithm is assumed. Changes to irrelevant encoding details may
// be accepted, but accepted bytes must retain the original data and history.
const sealed=changes[0],pristine=A.load(sealed);
const expected=A.toJS(pristine),identities=A.getAllChanges(pristine).map(c=>A.decodeChange(c).hash).sort();
const positions=new Set(Array.from({length:256},(_,i)=>Math.floor(i*sealed.length/256)));
for(const i of [...positions].reverse()) {
 const damaged=sealed.slice();damaged[i]^=1;
 let visible,history;
 try {
  const loaded=A.load(damaged);
  visible=A.toJS(loaded);history=A.getAllChanges(loaded).map(c=>A.decodeChange(c).hash).sort();
 }catch(e) {assert.ok(e instanceof RangeError,`corruption at ${i}: ${e}`);continue;}
 assert.deepEqual(visible,expected,'accepted altered content');
 assert.deepEqual(history,identities,'accepted altered history');
}
assert.throws(()=>A.load(changes[2]),RangeError);
assert.throws(()=>A.load(changes[2],{allowMissingChanges:false}),RangeError);
let incomplete=A.load(changes[2],{allowMissingChanges:true});
assert.deepEqual(A.toJS(incomplete),{});
assert.deepEqual(new Set(A.getMissingDeps(incomplete,[])),new Set([hashes[1]]));
incomplete=A.loadIncremental(incomplete,changes[0]);
assert.deepEqual(A.toJS(incomplete),{items:[10],count:new A.Counter(0)});
incomplete=A.loadIncremental(incomplete,changes[1]);
assert.deepEqual(A.toJS(incomplete),{items:[10,20,30],count:new A.Counter(7)});
assert.deepEqual(A.getHeads(incomplete),[hashes[2]]);
assert.deepEqual(new Set(A.getAllChanges(incomplete).map(c=>A.decodeChange(c).hash)),new Set(hashes));
incomplete=A.change(incomplete,x=>{x.count.increment(2)});
assert.equal(+incomplete.count,9);
''')


def test_native_immutable_string_migration():
    check_storage_native('migration')
