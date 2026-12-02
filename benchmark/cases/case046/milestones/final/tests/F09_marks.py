# feature: F09
from F09_helpers import check_marks_javascript, check_historical_marks_native


def test_named_scalar_marks_and_half_open_overlaps():
    check_marks_javascript('''
let d=A.from({text:'abcdefghij'});
const entries=[['bold',true,1,6],['color','plum',3,8],['weight',2.5,4,7],
               ['enabled',false,2,5],['stamp',new Date(1234000),5,9],
               ['payload',new Uint8Array([4,0,255]),6,9]];
d=A.change(d,x=>{for(const [name,value,start,end] of entries)
 A.mark(x,['text'],{start,end},name,value)});
const expected=Array.from({length:10},()=>({}));
for(const [name,value,start,end] of entries)
 for(let i=start;i<end;i++) expected[i][name]=value;
checkFormatting(d,['text'],expected);
// Mark boundaries use the same UTF-16 text positions as editing. A whole
// supplementary character is marked; no boundary splits a surrogate pair.
let unicode=A.from({rows:[{body:'a🙂é中Z'}],other:'unmarked'});
unicode=A.change(unicode,x=>{
 A.mark(x,['rows',0,'body'],{start:1,end:3,expand:'none'},'emoji',true);
 A.mark(x,['rows',0,'body'],{start:3,end:5,expand:'none'},'accent','yes');
});
checkFormatting(unicode,['rows',0,'body'],[{}, {emoji:true},{emoji:true},
 {accent:'yes'},{accent:'yes'},{}]);
checkFormatting(unicode,['other'],Array.from({length:8},()=>({})));
''')


def test_partial_unmark_and_null_assignment_preserve_outside():
    check_marks_javascript('''
let d=A.from({text:'abcdefghij'});
d=A.change(d,x=>{A.mark(x,['text'],{start:1,end:9},'color','red');
 A.mark(x,['text'],{start:0,end:10},'bold',true)});
checkFormatting(d,['text'],Array.from({length:10},(_,i)=>
 i>=1&&i<9?{color:'red',bold:true}:{bold:true}));
d=A.change(d,x=>A.unmark(x,['text'],{start:3,end:5},'color'));
checkFormatting(d,['text'],Array.from({length:10},(_,i)=>
 i>=1&&i<9&&!(i>=3&&i<5)?{color:'red',bold:true}:{bold:true}));
d=A.change(d,x=>A.mark(x,['text'],{start:6,end:8},'color',null));
checkFormatting(d,['text'],Array.from({length:10},(_,i)=>
 [1,2,5,8].includes(i)?{color:'red',bold:true}:{bold:true}));
''')


def test_boundary_expansion_modes_and_default():
    check_marks_javascript('''
for(const [expand,begin,end] of [['before',true,false],['after',false,true],
 ['both',true,true],['none',false,false],[undefined,false,true]]) {
 // Each location starts from the identical marked text; only insertion position varies.
 for(const [pos,inherits] of [[2,begin],[4,true],[6,end]]) {
  let d=A.from({text:'abcdefgh'});
  const range={start:2,end:6}; if(expand!==undefined) range.expand=expand;
  d=A.change(d,x=>A.mark(x,['text'],range,'bold',true));
  checkFormatting(d,['text'],Array.from({length:8},(_,i)=>i>=2&&i<6?{bold:true}:{}));
  d=A.change(d,x=>A.splice(x,['text'],pos,0,'XY'));
  assert.equal(d.text,'abcdefgh'.slice(0,pos)+'XY'+'abcdefgh'.slice(pos));
  const expected=Array.from({length:8},(_,i)=>i>=2&&i<6?{bold:true}:{});
  expected.splice(pos,0,...Array.from({length:2},()=>inherits?{bold:true}:{}));
  checkFormatting(d,['text'],expected);
 }
}
''')


def test_marks_follow_edits_and_concurrent_values_converge():
    check_marks_javascript('''
let d=A.from({text:'abcdefgh'},{actor:'aa'});
d=A.change(d,x=>A.mark(x,['text'],{start:2,end:6,expand:'none'},'color','red'));
d=A.change(d,x=>A.splice(x,['text'],0,0,'XYZ'));
checkFormatting(d,['text'],Array.from({length:11},(_,i)=>i>=5&&i<9?{color:'red'}:{}));
d=A.change(d,x=>A.splice(x,['text'],1,2,''));
assert.equal(d.text,'Xabcdefgh');
checkFormatting(d,['text'],Array.from({length:9},(_,i)=>i>=3&&i<7?{color:'red'}:{}));
let base=A.from({text:'abcdefgh'},{actor:'11'});
let left=A.clone(base,{actor:'22'}),right=A.clone(base,{actor:'33'});
left=A.change(left,x=>A.mark(x,['text'],{start:1,end:5},'color','red'));
right=A.change(right,x=>A.mark(x,['text'],{start:3,end:7},'color','blue'));
const lr=A.merge(left,right),rl=A.merge(right,left);
const expected=[{}, {color:'red'},{color:'red'},null,null,{color:'blue'},{color:'blue'},{}];
for(const i of [3,4]) {
 const actual=A.marksAt(lr,['text'],i);
 assert.ok(['red','blue'].includes(actual.color));
 expected[i]={color:actual.color};
}
checkFormatting(lr,['text'],expected); checkFormatting(rl,['text'],expected);
''')


def test_historical_marks_and_invalid_mark_requests():
    check_historical_marks_native()
    check_marks_javascript('''
let d=A.from({text:'abcdef',map:{},list:[1,2],number:7});
d=A.change(d,x=>A.mark(x,['text'],{start:1,end:5},'bold',true));
checkFormatting(d,['text'],[{}, {bold:true},{bold:true},{bold:true},{bold:true},{}]);
for(const path of [['map'],['list'],['number']]) {
 assert.throws(()=>A.change(d,x=>A.mark(x,path,{start:0,end:1},'bold',true)),RangeError);
 assert.throws(()=>A.change(d,x=>A.unmark(x,path,{start:0,end:1},'bold')),RangeError);
}
for(const op of ['mark','unmark']) assert.throws(()=>A.change(d,x=>{
 if(op==='mark') A.mark(x,['text'],{start:1,end:3,expand:'sideways'},'bold',true);
 else A.unmark(x,['text'],{start:1,end:3,expand:'sideways'},'bold');
}),RangeError);
''')


def test_observed_same_name_reassignment_replaces_only_subrange():
    check_marks_javascript('''
let d=A.from({text:'abcdefghij'});
d=A.change(d,x=>A.mark(x,['text'],{start:1,end:9},'color','red'));
checkFormatting(d,['text'],Array.from({length:10},(_,i)=>i>=1&&i<9?{color:'red'}:{}));
d=A.change(d,x=>A.mark(x,['text'],{start:3,end:7},'color','blue'));
checkFormatting(d,['text'],Array.from({length:10},(_,i)=>
 i>=3&&i<7?{color:'blue'}:i>=1&&i<9?{color:'red'}:{}));
d=A.change(d,x=>A.mark(x,['text'],{start:5,end:8},'color','green'));
checkFormatting(d,['text'],[{}, {color:'red'},{color:'red'},{color:'blue'},
 {color:'blue'},{color:'green'},{color:'green'},{color:'green'},{color:'red'},{}]);
''')
