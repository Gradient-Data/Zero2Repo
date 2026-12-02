# feature: F07
from F01_helpers import check_javascript
from F07_helpers import (check_text_native, check_text_c, unicode_units,
                         GRAPHEME_VECTORS)


def test_unicode_text_creation_and_signed_splices():
    check_javascript('''
let d=A.from({text:'',rows:['']});
for (const path of [['text'],['rows',0]]) {
  const read=x=>path.length===1 ? x.text : x.rows[0];
  for (const [pos,del,insert,expected] of [
    [0,0,'Aé🙂中Z','Aé🙂中Z'], [2,2,'Ω!','AéΩ!中Z'],
    [4,-2,'','Aé中Z'], [1,1,'','A中Z'], [3,0,'終','A中Z終']]) {
    d=A.change(d,x=>A.splice(x,path,pos,del,insert));
    assert.equal(read(d),expected);
  }
}
''')
    check_text_native('local')
    check_text_c('codepoint', 'local')


def test_default_and_configured_unicode_index_units():
    text = 'aé🙂中e\u0301Z'
    prefix = 'aé🙂'
    removed = '中e\u0301'
    expected = 'aé🙂QZ'
    for mode in ['default', 'codepoint', 'utf8', 'utf16']:
        check_text_native('units', mode, text, unicode_units(text, mode),
                          unicode_units(prefix, mode), unicode_units(removed, mode),
                          expected, unicode_units(expected, mode))
    check_javascript('''
let d=A.from({text:'aé🙂中e\\u0301Z'});
assert.equal(d.text.length,8);
d=A.change(d,x=>A.splice(x,['text'],4,3,'Q'));
assert.equal(d.text,'aé🙂QZ'); assert.equal(d.text.length,6);
''')
    # Both supported C build configurations must edit and measure in their units.
    check_text_c('utf8', 'units')
    check_text_c('codepoint', 'units')


def test_concurrent_text_runs_and_observed_deletion():
    check_javascript('''
const base=A.from({text:'Lé🙂R'},{actor:'aa'});
let a=A.clone(base,{actor:'bb'}), b=A.clone(base,{actor:'cc'});
a=A.change(a,x=>A.splice(x,['text'],1,0,'abc'));
b=A.change(b,x=>A.splice(x,['text'],1,0,'XYZ'));
assert.equal(a.text,'Labcé🙂R'); assert.equal(b.text,'LXYZé🙂R');
const forward=A.merge(A.clone(a),b), backward=A.merge(A.clone(b),a);
assert.ok(['LabcXYZé🙂R','LXYZabcé🙂R'].includes(forward.text));
assert.equal(backward.text,forward.text);
// Delete all observed interior text; concurrent interior insertions survive.
a=A.change(A.clone(base),x=>A.splice(x,['text'],1,3,''));
b=A.change(A.clone(base),x=>A.splice(x,['text'],2,0,'新!'));
assert.equal(a.text,'LR'); assert.equal(b.text,'Lé新!🙂R');
for (const d of [A.merge(A.clone(a),b),A.merge(A.clone(b),a)])
  assert.equal(d.text,'L新!R');
''')


def test_whole_text_update_preserves_object_identity():
    check_javascript('''
let d=A.from({text:'old 🙂 words',rows:['start']});
const id=A.getObjectId(d,'text');
assert.ok(id);
for (const desired of ['new 🙂 sentence é','','再次 hello']) {
  d=A.change(d,x=>A.updateText(x,['text'],desired));
  assert.equal(d.text,desired); assert.equal(A.getObjectId(d,'text'),id);
}
// Observe identity on a text contained in a list too (index one is truthy).
d=A.change(d,x=>{x.rows.push('second')});
const listId=A.getObjectId(d.rows,1);
assert.ok(listId);
d=A.change(d,x=>A.updateText(x,['rows',1],'replacement 🙂'));
assert.equal(d.rows[1],'replacement 🙂');
assert.equal(A.getObjectId(d.rows,1),listId);
''')
    check_text_native('update')


def test_invalid_text_targets_and_outside_change_are_refused():
    check_javascript('''
let d=A.from({text:'valid',number:7,map:{},rows:[false],raw:new A.ImmutableString('opaque')});
d=A.change(d,x=>A.splice(x,['text'],5,0,'!'));
assert.equal(d.text,'valid!');
for (const path of [['absent'],['number'],['map'],['rows',0],['raw']]) {
  for (const edit of [x=>A.splice(x,path,0,0,'x'),x=>A.updateText(x,path,'x')])
    assert.throws(()=>A.change(A.clone(d),edit),RangeError);
}
assert.throws(()=>A.splice(d,['text'],0,0,'x'),RangeError);
assert.throws(()=>A.updateText(d,['text'],'x'),RangeError);
assert.equal(d.text,'valid!');
assert.equal(d.number,7); assert.deepEqual({...d.map},{});
assert.equal(d.rows[0],false); assert.equal(d.raw.toString(),'opaque');
assert.equal(Object.hasOwn(d,'absent'),false);
''')


def test_grapheme_cluster_lengths_and_cluster_preserving_edits():
    for clusters in GRAPHEME_VECTORS:
        # UAX-29 boundaries supplied independently, never from product segmentation.
        original = ''.join(clusters)
        inserted = clusters[0] + '!' + ''.join(clusters[1:])
        deleted = '!' + ''.join(clusters[1:])
        check_text_native('graphemes', original, len(clusters), inserted, deleted)
