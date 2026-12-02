# feature: F15
from F15_helpers import check_sync
from _helpers import run_javascript, run_cli, isolated_workspace
import json


def test_convergence_empty_shared_and_concurrent():
    check_sync(r'''
const base=A.from({seed:7},{actor:'aa'});
const left=A.change(A.clone(base,{actor:'bb'}),x=>{x.left={n:17};});
const right=A.change(A.clone(base,{actor:'cc'}),x=>{x.right=[29,31];});
for(const [a,b,want] of [
 [A.init(),A.init(),{}], [A.clone(base),A.clone(base),{seed:7}],
 [A.init(),A.clone(left),{seed:7,left:{n:17}}],
 [A.clone(left),A.clone(right),{seed:7,left:{n:17},right:[29,31]}]]) {
 const ids=union(a,b),p=endpoint(a),q=endpoint(b);exchange(p,q);
 expectPeer(p,want,ids);expectPeer(q,want,ids);
}
// Exercise the progress guarantee at its stated history-size boundary in this
// existing convergence test; the expected visible values are caller-authored.
let a=A.init({actor:'dd'}),b=A.init({actor:'ee'}); const want={};
for(let i=0;i<100;i++) {
 a=A.change(a,x=>{x['left'+i]=3*i+1}); want['left'+i]=3*i+1;
 b=A.change(b,x=>{x['right'+i]=5*i+2}); want['right'+i]=5*i+2;
}
const ids=union(a,b),p=endpoint(a),q=endpoint(b);exchange(p,q);
expectPeer(p,want,ids);expectPeer(q,want,ids);
''')


def test_reused_independent_connections_and_no_message():
    check_sync(r'''
let hub=A.from({seed:3},{actor:'aa'});
let fast=endpoint(A.init()),slow=endpoint(A.init());
let hf=endpoint(hub);exchange(hf,fast);hub=hf.d;
let hs=endpoint(hub);exchange(hs,slow);hub=hs.d;
hub=A.change(hub,x=>{x.first=11});hf.d=hub;
exchange(hf,fast);hub=hf.d;
slow.d=A.change(slow.d,x=>{x.slow=23});
hub=A.change(hub,x=>{x.second=37});
const ids=union(hub,slow.d),want={seed:3,first:11,second:37,slow:23};
hf.d=hub;hs.d=hub;
// Generate and withhold a live outbound message. A further generation can
// report null while awaiting a response; it does not establish convergence.
const held=[send(hs)];assert.notEqual(held[0],null);
let waiting=false;
for(let i=1;i<syncRoundLimit;i++) {
 const m=send(hs);if(m===null){waiting=true;break;}held.push(m);
}
assert.equal(waiting,true);
for(const m of held)receive(slow,m);
for(let i=0;i<3;i++) {
 hs.d=hub;exchange(hs,slow);hub=hs.d;
 hf.d=hub;exchange(hf,fast);hub=hf.d;
}
expectPeer(hs,want,ids);expectPeer(hf,want,ids);
expectPeer(fast,want,ids);expectPeer(slow,want,ids);
assert.equal(send(hf),null);assert.equal(send(fast),null);
''')


def test_restored_state_and_document_loss_recovery():
    with isolated_workspace() as directory:
        setup = "import fs from 'node:fs';\nconst directory=" + json.dumps(str(directory)) + ";\n"
        check_sync(setup + r'''

const p=endpoint(A.from({seed:5},{actor:'aa'})),q=endpoint(A.init());
exchange(p,q);
assert.equal(A.hasOurChanges(p.d,p.s),true);
assert.equal(A.hasOurChanges(q.d,q.s),true);
// Restoration must retain acknowledged history, rather than silently start a
// fresh connection which happens to converge again after retransmitting it.
const savedP=A.encodeSyncState(p.s),savedQ=A.encodeSyncState(q.s);
assert.equal(A.hasOurChanges(p.d,A.decodeSyncState(savedP)),true);
assert.equal(A.hasOurChanges(q.d,A.decodeSyncState(savedQ)),true);
const older=A.save(q.d),oldState=A.encodeSyncState(q.s);
p.d=A.change(p.d,x=>{x.later=13});exchange(p,q);
p.s=A.decodeSyncState(A.encodeSyncState(p.s));
q.s=A.decodeSyncState(A.encodeSyncState(q.s));
assert.equal(A.hasOurChanges(p.d,p.s),true);
assert.equal(A.hasOurChanges(q.d,q.s),true);
assert.equal(A.hasOurChanges(p.d,A.decodeSyncState(savedP)),false);

const write=(name,data)=>fs.writeFileSync(directory+'/'+name,data);
write('p',A.save(p.d));write('q',A.save(q.d));
write('p-state',A.encodeSyncState(p.s));write('q-state',A.encodeSyncState(q.s));
write('older',older);write('old-state',oldState);
write('saved-p',savedP);write('saved-q',savedQ);
write('receipt',JSON.stringify({ids:history(p.d)}));
''')
        check_sync(setup + r'''
const read=name=>new Uint8Array(fs.readFileSync(directory+'/'+name));
const older=read('older'),oldState=read('old-state'),savedP=read('saved-p'),savedQ=read('saved-q');
const p=endpoint(A.load(read('p')),A.decodeSyncState(read('p-state')));
const q=endpoint(A.load(read('q')),A.decodeSyncState(read('q-state')));
const receipt=JSON.parse(fs.readFileSync(directory+'/receipt','utf8'));
// These checks precede every fresh-process message exchange.
expectPeer(p,{seed:5,later:13},receipt.ids);expectPeer(q,{seed:5,later:13},receipt.ids);
assert.equal(A.hasOurChanges(p.d,p.s),true);assert.equal(A.hasOurChanges(q.d,q.s),true);
assert.equal(A.hasOurChanges(A.load(older),A.decodeSyncState(savedP)),true);
assert.equal(A.hasOurChanges(A.load(older),A.decodeSyncState(savedQ)),true);
assert.equal(A.hasOurChanges(p.d,A.decodeSyncState(savedP)),false);
q.d=A.change(q.d,x=>{x.remote=19});
let ids=union(p.d,q.d);exchange(p,q);
expectPeer(p,{seed:5,later:13,remote:19},ids);
expectPeer(q,{seed:5,later:13,remote:19},ids);
// A restart with an older document and its corresponding persisted state.
p.s=A.decodeSyncState(A.encodeSyncState(p.s));
q.d=A.load(older);q.s=A.decodeSyncState(oldState);
exchange(p,q);expectPeer(q,{seed:5,later:13,remote:19},ids);
// Total document loss with a fresh connection state.
p.s=A.decodeSyncState(A.encodeSyncState(p.s));q.d=A.init();q.s=A.initSyncState();
exchange(p,q);expectPeer(q,{seed:5,later:13,remote:19},ids);
''')

def test_acknowledgement_requires_return_exchange():
    check_sync(r'''
const p=endpoint(A.from({n:1},{actor:'aa'})),q=endpoint(A.init());exchange(p,q);
assert.equal(A.hasOurChanges(p.d,p.s),true);
p.d=A.change(p.d,x=>{x.n=2});
assert.equal(A.hasOurChanges(p.d,p.s),false);
const m=send(p);assert.notEqual(m,null);
assert.equal(A.hasOurChanges(p.d,p.s),false);
receive(q,m);exchange(p,q);
assert.deepEqual(plain(q.d),{n:2});
assert.equal(A.hasOurChanges(p.d,p.s),true);
assert.equal(A.hasOurChanges(q.d,q.s),true);
''')


def test_read_only_sends_advertises_and_can_be_disabled():
    check_sync(r'''
const p=endpoint(A.from({local:41},{actor:'aa'}),A.initSyncState({readOnly:true}));
const q=endpoint(A.from({remote:53},{actor:'bb'}));
const ids=union(p.d,q.d),localIds=history(p.d);
exchange(p,q);
expectPeer(q,{local:41,remote:53},ids);
expectPeer(p,{local:41},localIds);
assert.equal(q.s.peerReadOnly,true);
p.s.readOnly=false;exchange(p,q);
expectPeer(p,{local:41,remote:53},ids);
assert.equal(q.s.peerReadOnly,false);
''')


def test_sync_notifications_and_invalid_data():
    check_sync(r'''
let events=[];
const p=endpoint(A.clone(A.from({n:1,items:[2]}),{patchCallback:(patches,meta)=>{
 assert.equal(meta.source,'receiveSyncMessage');
 assert.deepEqual(replay(plain(meta.before),patches),plain(meta.after));
 events.push({before:plain(meta.before),after:plain(meta.after)});
}}));
const q=endpoint(A.clone(p.d,{patchCallback:()=>{}}));
q.d=A.change(q.d,x=>{x.n=7;x.items.push(8);x.child={ok:true}});
const ids=union(p.d,q.d);exchange(p,q);
expectPeer(p,{n:7,items:[2,8],child:{ok:true}},ids);
assert.ok(events.length>0);
assert.deepEqual(events[0].before,{n:1,items:[2]});
assert.deepEqual(events.at(-1).after,{n:7,items:[2,8],child:{ok:true}});
for(const data of [new Uint8Array(),new Uint8Array([255,0,42])]) {
 assert.throws(()=>A.decodeSyncMessage(data));
 assert.throws(()=>A.decodeSyncState(data));
 assert.throws(()=>A.receiveSyncMessage(p.d,p.s,data));
}
''')


def test_message_inspection_and_cli_examine_sync():
    # Caller-authored public message with actual encoded changes, nonempty
    # advertised revision and prerequisite request: no private binary parsing.
    source=r'''
import * as A from './javascript/dist/mjs/entrypoints/fullfat_node.js';
const d=A.from({inspected:67},{actor:'aa'});
const h=A.getHeads(d);
const message=A.encodeSyncMessage({heads:h,need:h,have:[],changes:A.getAllChanges(d)});
console.log(JSON.stringify({message:Array.from(message),heads:h}));
'''
    result=run_javascript(['node'],source)
    assert result.returncode == 0, result.text('stderr')
    fixture=result.json()
    with isolated_workspace() as directory:
        fixture_path = directory / 'fixture.json'
        decoded_path = directory / 'decoded.json'
        fixture_path.write_text(json.dumps(fixture))
        check_sync("import fs from 'node:fs';\nconst fixture=JSON.parse(fs.readFileSync(" + json.dumps(str(fixture_path)) + ",'utf8'));\n" + r'''
let receiver=A.from({retained:71});
const before=plain(receiver),beforeHeads=A.getHeads(receiver),beforeHistory=history(receiver);
const data=new Uint8Array(fixture.message),decoded=A.decodeSyncMessage(data);
assert.deepEqual(decoded.heads,fixture.heads);
assert.deepEqual(decoded.need,fixture.heads);
assert.deepEqual(plain(receiver),before);
assert.deepEqual(A.getHeads(receiver),beforeHeads);
assert.deepEqual(history(receiver),beforeHistory);
assert.ok(decoded.changes.length>0);
for(const change of decoded.changes) receiver=A.loadIncremental(receiver,change);
assert.deepEqual(plain(receiver),{retained:71,inspected:67});
assert.deepEqual(new Set(A.getHeads(receiver)),new Set([...beforeHeads,...fixture.heads]));
''')
        result=run_cli(['rust/target/debug/quorvella','examine-sync'],input=bytes(fixture['message']))
        assert result.returncode == 0, result.text('stderr')
        decoded=result.json()
        assert decoded['heads'] == fixture['heads']
        assert decoded['need'] == fixture['heads']
        assert decoded['changes']
        decoded_path.write_text(json.dumps(decoded))
        check_sync("import fs from 'node:fs';\nconst inspected=JSON.parse(fs.readFileSync(" + json.dumps(str(decoded_path)) + ",'utf8'));\n" + r'''
let d=A.init();
// CLI changes are JSON arrays of encoded bytes, read directly as that form.
for(const chunk of inspected.changes) d=A.loadIncremental(d,new Uint8Array(chunk));
assert.deepEqual(plain(d),{inspected:67});
assert.deepEqual(A.getHeads(d),inspected.heads);
''')
