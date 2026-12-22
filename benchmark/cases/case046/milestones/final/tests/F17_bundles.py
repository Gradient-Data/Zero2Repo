# feature: F17
from F01_helpers import check_javascript
from F14_helpers import check_diff_js
from F17_helpers import check_fragments, check_fragment_fresh_exchange, check_bundle_native


def test_selected_bundle_preserves_changes_dependencies_and_metadata():
    check_javascript(r'''
let d=A.from({base:7},{author:'112233'});
const actor=A.getActorId(d);
const base=A.clone(d), h0=A.getHeads(d)[0];
d=A.change(d,{message:'first edit',time:123},x=>{x.first=9007199254740993n});
const h1=A.getHeads(d)[0];
d=A.change(d,{message:'second edit',time:456},x=>{x.second={value:31}});
const h2=A.getHeads(d)[0];
d=A.change(d,x=>{x.excluded=43});
const chosen=[h1,h2], bundle=A.saveBundle(d,chosen);
const read=A.readBundle(bundle);
assert.deepEqual(read.changes.map(c=>c.hash).sort(),chosen.slice().sort());
assert.deepEqual(read.deps,[h0]);
for(const c of read.changes) {
 const source=A.inspectChange(d,c.hash);
 for(const key of ['actor','seq','time','message']) assert.deepEqual(c[key],source[key]);
 assert.deepEqual(c.deps.slice().sort(),source.deps.slice().sort());
}
assert.equal(read.changes.find(c=>c.hash===h1).message,'first edit');
assert.equal(read.changes.find(c=>c.hash===h1).time,123);
const firstEdits=read.changes.find(c=>c.hash===h1).ops.filter(o=>o.action==='set'&&o.key==='first');
assert.equal(firstEdits.length,1);
const firstValue=firstEdits[0].value;
assert.ok(typeof firstValue==='bigint'||(typeof firstValue==='number'&&Number.isInteger(firstValue)));
assert.equal(BigInt(firstValue),9007199254740993n);
assert.equal(read.changes.find(c=>c.hash===h2).message,'second edit');
assert.equal(read.changes.find(c=>c.hash===h2).time,456);
const loaded=A.loadIncremental(A.clone(base),bundle);
assert.deepEqual(A.toJS(loaded),{base:7,first:9007199254740993n,second:{value:31}});
assert.deepEqual(A.getHeads(loaded),[h2]);
assert.deepEqual(A.getAuthors(loaded),['112233']);
assert.equal(A.getAuthorForActor(loaded,actor),'112233');
assert.deepEqual(A.getAllChanges(loaded).map(c=>A.decodeChange(c).hash).sort(),[h0,h1,h2].sort());
assert.deepEqual(A.toJS(A.view(loaded,[h1])),{base:7,first:9007199254740993n});
const unavailable=A.getHeads(A.from({unrelated:47}))[0];
assert.throws(()=>A.saveBundle(d,[unavailable]),RangeError);
// Select separated changes; a bundle must not silently fill a history gap.
const h3=A.getHeads(d)[0];
const sparse=A.saveBundle(d,[h3,h1]),inspection=A.readBundle(sparse);
assert.deepEqual(new Set(inspection.changes.map(c=>c.hash)),new Set([h1,h3]));
assert.equal(inspection.changes.length,2);
// h2 is the missing prerequisite not supplied by any selected change. Its
// causal history also includes h0, so reporting h0 separately is redundant.
assert.ok(inspection.deps.includes(h2));
for(const dep of inspection.deps)assert.ok([h0,h2].includes(dep));
let pending=A.loadIncremental(A.init(),sparse);
assert.deepEqual(A.toJS(pending),{});
assert.deepEqual(A.getHeads(pending),[]);
pending=A.loadIncremental(pending,A.save(base));
assert.equal(pending.base,7);
// A bundle may wait for all its prerequisites or release ready changes early.
// Supply only the omitted change, without resending the bundle.
[pending]=A.applyChanges(pending,[A.getAllChanges(d).find(c=>A.decodeChange(c).hash===h2)]);
assert.deepEqual(A.toJS(pending),{base:7,first:9007199254740993n,second:{value:31},excluded:43});
assert.deepEqual(A.getHeads(pending),[h3]);
assert.deepEqual(new Set(A.getAllChanges(pending).map(c=>A.decodeChange(c).hash)),
 new Set([h0,h1,h2,h3]));
''')
    check_bundle_native('selected')


def test_fragment_coverage_lookup_order_and_level_filters():
    check_fragments(r'''
const {doc,hashes}=history(), all=A.getFragmentMetadata(doc);
const index=new Map(hashes.map((h,i)=>[h,i]));
assert.deepEqual(sorted(new Set(all.flatMap(f=>f.members))),sorted(hashes));
let previous=-1;
for(const f of all) {
 assert.ok(Number.isInteger(f.level) && f.level>=0);
 assert.ok(index.has(f.head));
 assert.ok(index.get(f.head)>previous); previous=index.get(f.head);
 assert.deepEqual(A.getFragmentMeta(doc,f.head),f);
}
const levels=[...new Set(all.map(f=>f.level))];
for(const level of levels) {
 assert.deepEqual(A.getFragmentMetadata(doc,level),all.filter(f=>f.level===level));
 const bounds={start:level,end:level+1};
 assert.deepEqual(A.getFragmentMetadata(doc,bounds),all.filter(f=>bounds.start<=f.level && f.level<bounds.end));
 assert.deepEqual(A.getFragmentMetadata(doc,{start:level,end:level}),[]);
 assert.deepEqual(A.getFragmentMetadata(doc,{end:level}),all.filter(f=>f.level<level));
 assert.deepEqual(A.getFragmentMetadata(doc,{start:level}),all.filter(f=>f.level>=level));
}
const unavailable=A.getHeads(A.from({unrelated:47}))[0];
assert.equal(A.getFragmentMeta(doc,unavailable),null);
''', timeout=600)


def test_fragment_metadata_separates_members_boundaries_and_checkpoints():
    check_fragments(r'''
const {doc,hashes}=history(), all=A.getFragmentMetadata(doc);
const position=new Map(hashes.map((h,i)=>[h,i]));
const exportedByLevel=new Map();
for(const f of all) {
 const members=new Set(f.members), boundary=new Set(f.boundary);
 assert.ok(members.has(f.head));
 for(const h of members) {
  assert.ok(position.has(h)); assert.ok(position.get(h)<=position.get(f.head));
 }
 for(const h of boundary) {
  assert.ok(position.has(h)); assert.ok(!members.has(h));
  assert.ok(position.get(h)<position.get(f.head));
 }
 for(const h of f.checkpoints) {
  assert.ok(members.has(h)); assert.notEqual(h,f.head); assert.ok(!boundary.has(h));
 }
 // In this linear history, outside parents must be supplied by a boundary
 // revision (which can itself include older ancestors), not by an invented id.
 const coveredThrough=Math.max(-1,...f.boundary.map(h=>position.get(h)));
 for(const h of members) {
  const i=position.get(h);
  if(i>0 && !members.has(hashes[i-1])) assert.ok(coveredThrough>=i-1);
 }
 // Read encoded members as a second public observation of the claimed role.
 if(!exportedByLevel.has(f.level)) exportedByLevel.set(f.level,A.getFragments(doc,f.level));
 const exported=exportedByLevel.get(f.level).find(x=>x.head===f.head);
 const base=A.clone(A.view(doc,f.boundary));
 const imported=A.addFragments(A.clone(base),[exported]);
 assert.deepEqual(sorted(A.getChanges(base,imported).map(c=>A.decodeChange(c).hash)),sorted(f.members));
 assert.deepEqual(A.getHeads(imported),[f.head]);
 assert.deepEqual(A.toJS(imported),{counter:position.get(f.head)});
}
// A linear history cannot distinguish causal prerequisites from the previous
// item in a traversal. Record a fork/join graph independently of metadata.
let seed=A.from({seed:7},{actor:'aa'});
const root=A.getHeads(seed)[0],parents=new Map([[root,[]]]);
let left=A.clone(seed,{actor:'bb'}),right=A.clone(seed,{actor:'cc'});
for(const [side,count] of [[0,3],[1,2]]) {
 let branch=side===0?left:right;
 for(let i=0;i<count;i++) {
  const deps=A.getHeads(branch);
  branch=A.change(branch,x=>{x[(side===0?'l':'r')+i]=10*side+i});
  parents.set(A.getHeads(branch)[0],deps);
 }
 if(side===0)left=branch;else right=branch;
}
let graph=A.merge(left,right);const joinedHeads=A.getHeads(graph);
graph=A.change(graph,x=>{x.joined=true});
parents.set(A.getHeads(graph)[0],joinedHeads);
function ancestors(heads) {
 const found=new Set(),todo=[...heads];
 while(todo.length) {
  const h=todo.pop();assert.ok(parents.has(h));
  if(found.has(h))continue;found.add(h);todo.push(...parents.get(h));
 }
 return found;
}
const metadata=A.getFragmentMetadata(graph);
assert.deepEqual(new Set(metadata.flatMap(f=>f.members)),new Set(parents.keys()));
for(const f of metadata) {
 const members=new Set(f.members),boundary=new Set(f.boundary);
 assert.ok(members.has(f.head));
 const required=new Set([...members].flatMap(h=>parents.get(h)).filter(h=>!members.has(h)));
 const available=ancestors(boundary),prerequisites=ancestors([...required]);
 for(const h of required)assert.ok(available.has(h),'missing external prerequisite');
 for(const h of boundary) {
  assert.ok(!members.has(h));assert.ok(prerequisites.has(h),'unrelated boundary');
 }
 for(const h of f.checkpoints) {
  assert.ok(members.has(h));assert.notEqual(h,f.head);assert.ok(!boundary.has(h));
 }
}
''', timeout=600)


def test_fragment_and_loose_commit_exports_reconstruct_in_fresh_process():
    check_fragment_fresh_exchange()


def test_commit_validation_and_encoded_fragment_import_notifications():
    check_diff_js(r'''
let base=A.from({base:11},{actor:'aa'});
const h0=A.getHeads(base)[0];
let next=A.change(A.clone(base),{time:7},x=>{x.extra=23});
const h1=A.getHeads(next)[0];
const commit={head:h1,parents:[h0],bytes:A.getLastLocalChange(next)};
// Use internally consistent metadata exported from an independent history.
const unrelated=A.from({unrelated:47});
const metadata=A.getFragmentMetadata(unrelated)[0];
assert.notEqual(metadata.head,h0);
const exported=A.getFragments(unrelated,metadata.level).find(f=>f.head===metadata.head);
const fragment={...exported,bytes:A.saveBundle(base,[h0])};
let events=[];
function capture(patches,info) {
 const before=plain(info.before),after=plain(info.after);
 assert.deepEqual(replay(before,patches),after);
 events.push({before,after,source:info.source});
}
let loaded=A.addFragments(A.init(),[fragment],{patchCallback:capture});
assert.deepEqual(plain(loaded),{base:11});
assert.deepEqual(A.getHeads(loaded),[h0]);
assert.deepEqual(events,[{before:{},after:{base:11},source:'addFragments'}]);
loaded=A.addCommits(loaded,[commit],{patchCallback:capture});
assert.deepEqual(plain(loaded),{base:11,extra:23});
assert.deepEqual(A.getHeads(loaded),[h1]);
assert.deepEqual(events[1],{before:{base:11},after:{base:11,extra:23},source:'addCommits'});
assert.equal(events.length,2);
for(const invalid of [{...commit,head:h0},{...commit,parents:[]},
 {...commit,parents:[h0,metadata.head]}])
 assert.throws(()=>A.addCommits(A.clone(base),[invalid]),RangeError);
''')


def test_malformed_bundle_read_is_refused_with_valid_baseline():
    check_javascript(r'''
let d=A.from({value:17});d=A.change(d,x=>{x.value=29});
const hashes=A.getAllChanges(d).map(c=>A.decodeChange(c).hash);
const bytes=A.saveBundle(d,hashes), read=A.readBundle(bytes);
assert.deepEqual(read.changes.map(c=>c.hash).sort(),hashes.slice().sort());
for(const bad of [new Uint8Array(),new Uint8Array([1,2,3,4]),bytes.slice(0,Math.floor(bytes.length/2))])
 assert.throws(()=>A.readBundle(bad),RangeError);
''')
    check_bundle_native('malformed')
