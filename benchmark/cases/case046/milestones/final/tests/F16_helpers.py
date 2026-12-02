# feature: F16
from F15_helpers import check_sync

VISIBILITY_PROBE = r'''
const alice='a1'.repeat(32), bob='b2'.repeat(32);
function authored(value,author=alice) {return A.from(value,{author});}
function pendingCase() {
 let a=authored({x:11}); const h1=A.getHeads(a);
 let b=A.clone(a,{author:alice});
 b=A.change(b,d=>{d.y=22}); const yHeads=A.getHeads(b);
 const original=A.getAllChanges(b);
 a=A.change(a,d=>{d.xLater=33});
 b=A.clone(b,{author:bob}); b=A.change(b,d=>{d.ack=44});
 const h2=A.getHeads(b), boundary=A.getLastLocalChange(b);
 let future=A.clone(b,{author:alice}); future=A.change(future,d=>{d.yLater=55});
 let obs=A.clone(a,{author:bob}); [obs]=A.applyChanges(obs,original);
 [obs]=A.applyChanges(obs,[A.getLastLocalChange(future)]); // queued until boundary arrives
 return {obs,boundary,heads:[...h1,...h2],yHeads};
}
'''


def check_visibility(body):
    check_sync(VISIBILITY_PROBE + body)
