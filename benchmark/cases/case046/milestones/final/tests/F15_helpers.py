# feature: F15
from F14_helpers import check_diff_js

# FP-15.01 bounds each reliable, ordered bidirectional exchange.
# FP-15.02 separately bounds outgoing requests with responses withheld.
# Original probe: exchanges used 1-4 rounds, including 100 changes per peer;
# the withheld-response case needed one request. See sync_measurements.log in
# the Stage B round 1 batch 1 report. These counts are evidence, not assertions.
SYNC_PROBE = r'''
const syncRoundLimit=1000;
function endpoint(d,s=A.initSyncState()) {return {d,s};}
function history(d) {return A.getAllChanges(d).map(c=>A.decodeChange(c).hash).sort();}
function union(...docs) {return [...new Set(docs.flatMap(history))].sort();}
function expectPeer(p,value,ids) {
 assert.deepEqual(plain(p.d),value); assert.deepEqual(history(p.d),ids);
}
function send(p) {let m;[p.s,m]=A.generateSyncMessage(p.d,p.s);return m;}
function receive(p,m,opts) {[p.d,p.s]=A.receiveSyncMessage(p.d,p.s,m,opts);}
function exchange(p,q,observe=()=>{}) {
 for(let i=0;i<syncRoundLimit;i++) {
  const pm=send(p),qm=send(q);
  if(pm!==null){observe(pm,p,q);receive(q,pm);}
  if(qm!==null){observe(qm,q,p);receive(p,qm);}
  if(pm===null&&qm===null)return;
 }
 // The final delivery may establish quiescence. These requests observe the
 // resulting state; no message is delivered in an additional round.
 assert.equal(send(p),null,'Outgoing message remains after 1000 rounds');
 assert.equal(send(q),null,'Outgoing message remains after 1000 rounds');
}
'''


def check_sync(body):
    check_diff_js(SYNC_PROBE + body)
