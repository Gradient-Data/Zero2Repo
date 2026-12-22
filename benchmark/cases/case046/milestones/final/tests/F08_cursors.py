# feature: F08
from F01_helpers import check_javascript
from F08_helpers import check_cursor_native


def test_cursor_tracks_survivor_across_revisions_and_replica():
    check_javascript('''
let d=A.from({text:'A🙂CDE'},{actor:'aa'});
const original=A.getHeads(d), cursor=A.getCursor(d,['text'],3);
let peer=A.clone(d,{actor:'bb'});
assert.equal(A.getCursorPosition(d,['text'],cursor),3);
d=A.change(d,x=>A.splice(x,['text'],0,0,'pq'));
const inserted=A.getHeads(d);
assert.equal(d.text,'pqA🙂CDE');
assert.equal(A.getCursorPosition(d,['text'],cursor),5);
d=A.change(d,x=>A.splice(x,['text'],2,1,''));
assert.equal(d.text,'pq🙂CDE');
assert.equal(A.getCursorPosition(d,['text'],cursor),4);
peer=A.change(peer,x=>A.splice(x,['text'],3,0,'!'));
assert.equal(peer.text,'A🙂!CDE');
assert.equal(A.getCursorPosition(peer,['text'],cursor),4);
d=A.merge(d,peer);
assert.equal(d.text,'pq🙂!CDE');
assert.equal(A.getCursorPosition(d,['text'],cursor),5);
assert.equal(A.getCursorPosition(A.view(d,original),['text'],cursor),3);
assert.equal(A.getCursorPosition(A.view(d,inserted),['text'],cursor),5);
const historical=A.getCursor(A.view(d,original),['text'],3);
assert.equal(A.getCursorPosition(d,['text'],historical),5);
''')
    check_cursor_native('stable')


def test_cursor_serialization_preserves_reference_and_movement():
    check_cursor_native('serialization')


def test_deleted_cursor_uses_original_survivors_and_direction():
    check_javascript('''
let d=A.from({text:'abcdef'});
const forward=A.getCursor(d,['text'],2,'after');
const backward=A.getCursor(d,['text'],2,'before');
const omitted=A.getCursor(d,['text'],2);
d=A.change(d,x=>A.splice(x,['text'],1,3,''));
assert.equal(d.text,'aef');
d=A.change(d,x=>A.splice(x,['text'],1,0,'XY'));
assert.equal(d.text,'aXYef');
for (const c of [forward,omitted]) assert.equal(A.getCursorPosition(d,['text'],c),3);
assert.equal(A.getCursorPosition(d,['text'],backward),0);
// A later prefix moves the backward survivor away from the start boundary.
d=A.change(d,x=>A.splice(x,['text'],0,0,'P'));
assert.equal(d.text,'PaXYef');
for (const c of [forward,omitted]) assert.equal(A.getCursorPosition(d,['text'],c),4);
assert.equal(A.getCursorPosition(d,['text'],backward),1);
// The next creation-time survivor is deleted too; the later insertions remain.
d=A.change(d,x=>A.splice(x,['text'],4,1,''));
assert.equal(d.text,'PaXYf');
for (const c of [forward,omitted]) assert.equal(A.getCursorPosition(d,['text'],c),4);
assert.equal(A.getCursorPosition(d,['text'],backward),1);
d=A.change(d,x=>{A.splice(x,['text'],4,1,''); A.splice(x,['text'],1,1,'')});
assert.equal(d.text,'PXY');
for (const c of [forward,omitted]) assert.equal(A.getCursorPosition(d,['text'],c),3);
assert.equal(A.getCursorPosition(d,['text'],backward),0);
''')


def test_endpoints_follow_start_and_current_length():
    check_javascript('''
let d=A.from({text:'seed'});
const starts=['start',-1,-20].map(p=>A.getCursor(d,['text'],p));
const ends=['end',4,40].map(p=>A.getCursor(d,['text'],p));
for (const [pos,del,text,expected] of [[0,0,'pre','preseed'],[7,0,'tail','preseedtail'],
                                        [1,8,'!','p!il'],[0,4,'',''],[0,0,'new','new']]) {
 d=A.change(d,x=>A.splice(x,['text'],pos,del,text));
 assert.equal(d.text,expected);
 for (const c of starts) assert.equal(A.getCursorPosition(d,['text'],c),0);
 for (const c of ends) assert.equal(A.getCursorPosition(d,['text'],c),expected.length);
}
''')
    check_cursor_native('endpoints')


def test_cursor_text_insertion_deletion_and_replacement():
    check_javascript('''
let d=A.from({text:'left|right'});
const c=A.getCursor(d,['text'],4);
d=A.change(d,x=>A.splice(x,['text'],0,0,'!'));
assert.equal(A.getCursorPosition(d,['text'],c),5);
for (const [s,expected,pos] of [['A','!leftA|right',6],['🙂','!leftA🙂|right',8],['B','!leftA🙂B|right',9]]) {
 d=A.change(d,x=>A.splice(x,['text'],c,0,s));
 assert.equal(d.text,expected); assert.equal(A.getCursorPosition(d,['text'],c),pos);
}
// Signed deletion before the surviving reference, followed by replacement.
d=A.change(d,x=>A.splice(x,['text'],c,-1,''));
assert.equal(d.text,'!leftA🙂|right'); assert.equal(A.getCursorPosition(d,['text'],c),8);
d=A.change(d,x=>A.splice(x,['text'],c,-3,'OK'));
assert.equal(d.text,'!leftOK|right'); assert.equal(A.getCursorPosition(d,['text'],c),7);
d=A.change(d,x=>A.splice(x,['text'],c,2,''));
assert.equal(d.text,'!leftOKight');
const next=A.getCursor(d,['text'],7);
d=A.change(d,x=>A.splice(x,['text'],next,2,'XY'));
assert.equal(d.text,'!leftOKXYht');
''')


def test_malformed_and_foreign_sequence_cursors_are_refused():
    check_javascript(r'''
const d=A.from({first:'alpha',second:'beta',rows:['gamma']});
const c=A.getCursor(d,['first'],2);
assert.equal(A.getCursorPosition(d,['first'],c),2);
for (const path of [['second'],['rows',0]]) {
 const own=A.getCursor(d,path,1);
 assert.equal(A.getCursorPosition(d,path,own),1);
 assert.throws(()=>A.getCursorPosition(d,path,c),RangeError);
}
for (const invalid of [' ', '\t \n', '\r\v\f'])
 assert.throws(()=>A.getCursorPosition(d,['first'],invalid),RangeError);
assert.equal(A.getCursorPosition(d,['first'],c),2);
''')
    check_cursor_native('invalid')
