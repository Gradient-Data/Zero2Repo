# feature: F10
from F10_helpers import check_rich_javascript


def test_block_insert_replace_remove_and_plain_projection():
    check_rich_javascript(r'''
let d=A.from({text:'left\uFFFCright'});
const first={type:'paragraph',parents:['section'],attrs:{level:2,checked:false}};
const second={type:'heading',attrs:{level:3},extra:[1,true]};
d=A.change(d,x=>{A.splitBlock(x,['text'],4,first);A.splitBlock(x,['text'],0,{kind:'start'})});
assert.equal(d.text,'\uFFFCleft\uFFFC\uFFFCright');
assert.deepEqual(A.block(d,['text'],5),first);
checkRich(d,['text'],[{type:'block',value:{kind:'start'}},{type:'text',value:'left'},
 {type:'block',value:first},{type:'text',value:'\uFFFCright'}]);
d=A.change(d,x=>A.updateBlock(x,['text'],5,second));
assert.deepEqual(A.block(d,['text'],5),second);
assert.equal(d.text,'\uFFFCleft\uFFFC\uFFFCright');
checkRich(d,['text'],[{type:'block',value:{kind:'start'}},{type:'text',value:'left'},
 {type:'block',value:second},{type:'text',value:'\uFFFCright'}]);
d=A.change(d,x=>{A.joinBlock(x,['text'],5);A.joinBlock(x,['text'],0)});
assert.equal(d.text,'left\uFFFCright');
checkRich(d,['text'],[{type:'text',value:'left\uFFFCright'}]);
''')


def test_current_and_historical_spans_include_blocks_and_marks():
    check_rich_javascript('''
let d=A.from({text:'abcd'});
const bare=A.getHeads(d), oldBlock={type:'note',attrs:{id:17}};
d=A.change(d,x=>{A.splitBlock(x,['text'],2,oldBlock);
 A.mark(x,['text'],{start:0,end:2,expand:'none'},'bold',true);
 A.mark(x,['text'],{start:3,end:5},'color','teal')});
const marked=A.getHeads(d);
d=A.change(d,x=>{A.updateBlock(x,['text'],2,{type:'title'});
 A.unmark(x,['text'],{start:0,end:2,expand:'none'},'bold');
 A.splice(x,['text'],3,2,'XY');
 A.mark(x,['text'],{start:3,end:5},'color','gold')});
checkRich(d,['text'],[{type:'text',value:'ab'},{type:'block',value:{type:'title'}},
 {type:'text',value:'XY',marks:{color:'gold'}}]);
checkRich(A.view(d,marked),['text'],[{type:'text',value:'ab',marks:{bold:true}},
 {type:'block',value:oldBlock},{type:'text',value:'cd',marks:{color:'teal'}}]);
checkRich(A.view(d,bare),['text'],[{type:'text',value:'abcd'}]);
''')


def test_reconcile_desired_text_blocks_attributes_and_marks():
    check_rich_javascript('''
let d=A.from({text:'obsolete content'});
d=A.change(d,x=>{A.splitBlock(x,['text'],0,{type:'old',removed:true});
 A.mark(x,['text'],{start:1,end:9},'stale',true)});
const desired=[{type:'block',value:{type:'heading',attrs:{level:2}}},
 {type:'text',value:'New',marks:{bold:true,color:'navy'}},
 {type:'text',value:' plain '},
 {type:'block',value:{type:'image',attrs:{src:'local.png',width:42}}},
 {type:'text',value:'tail',marks:{italic:true}}];
d=A.change(d,x=>A.updateSpans(x,['text'],desired));
checkRich(d,['text'],desired);
assert.equal(d.text,'\\uFFFCNew plain \\uFFFCtail');
// Attribute-only reconciliation must also take effect.
const adjusted=structuredClone(desired); adjusted[0].value.attrs={level:4,folded:true};
d=A.change(d,x=>A.updateSpans(x,['text'],adjusted));
checkRich(d,['text'],adjusted);
// Reconciliation must also apply formatting when text and blocks stay fixed.
const restyled=structuredClone(adjusted);
restyled[1].marks={bold:false,highlight:'amber'};
restyled[2].marks={underline:true};
delete restyled[4].marks;
d=A.change(d,x=>A.updateSpans(x,['text'],restyled));
checkRich(d,['text'],restyled);
assert.equal(d.text,'\\uFFFCNew plain \\uFFFCtail');
const final=[{type:'text',value:'finished',marks:{color:'green'}}];
d=A.change(d,x=>A.updateSpans(x,['text'],final));
checkRich(d,['text'],final); assert.equal(d.text,'finished');
const plain=[{type:'text',value:'finished'}];
d=A.change(d,x=>A.updateSpans(x,['text'],plain));
checkRich(d,['text'],plain); assert.equal(d.text,'finished');
''')


def test_reconciliation_boundary_defaults_and_per_mark_precedence():
    check_rich_javascript('''
const policies={none:[false,false],before:[true,false],after:[false,true],both:[true,true]};
const configs=[[undefined,'after','after']];
for(const policy of Object.keys(policies)) configs.push([{defaultExpand:policy},policy,policy]);
configs.push([{perMarkExpand:{bold:'none'}},'none','after']);
configs.push([{defaultExpand:'none',perMarkExpand:{bold:'both'}},'both','none']);
configs.push([{defaultExpand:'both',perMarkExpand:{bold:'before'}},'before','both']);
configs.push([{defaultExpand:'both',perMarkExpand:{bold:'after'}},'after','both']);
for(const [config,boldPolicy,colorPolicy] of configs) {
 for(const [pos,edge] of [[2,0],[4,1]]) {
  let d=A.from({text:''});
  const initial=[{type:'text',value:'ab'},
   {type:'text',value:'cd',marks:{bold:true,color:'red'}},{type:'text',value:'ef'}];
  d=A.change(d,x=>A.updateSpans(x,['text'],initial,config));
  checkRich(d,['text'],initial);
  d=A.change(d,x=>A.splice(x,['text'],pos,0,'!'));
  const marks={};
  if(policies[boldPolicy][edge]) marks.bold=true;
  if(policies[colorPolicy][edge]) marks.color='red';
  const expected=pos===2?
   [initial[0],{type:'text',value:'!',marks},initial[1],initial[2]]:
   [initial[0],initial[1],{type:'text',value:'!',marks},initial[2]];
  checkRich(d,['text'],expected);
  assert.equal(d.text,pos===2?'ab!cdef':'abcd!ef');
 }
}
''')


def test_invalid_block_targets_positions_and_editing_scope():
    check_rich_javascript('''
let d=A.from({text:'abc',map:{},list:[1,2],number:7});
d=A.change(d,x=>A.splitBlock(x,['text'],1,{type:'valid'}));
assert.deepEqual(A.block(d,['text'],1),{type:'valid'});
const mutations=[(x,path,pos)=>A.splitBlock(x,path,pos,{type:'new'}),
 (x,path,pos)=>A.updateBlock(x,path,pos,{type:'new'}),
 (x,path,pos)=>A.joinBlock(x,path,pos)];
for(const op of mutations) {
 for(const path of [['map'],['list'],['number']])
  assert.throws(()=>A.change(d,x=>op(x,path,0)),RangeError);
 assert.throws(()=>op(d,['text'],1),RangeError);
}
for(const op of mutations.slice(1))
 assert.throws(()=>A.change(d,x=>op(x,['text'],d.text.length+3)),RangeError);
assert.throws(()=>A.updateSpans(d,['text'],[{type:'text',value:'no'}]),RangeError);
checkRich(d,['text'],[{type:'text',value:'a'},{type:'block',value:{type:'valid'}},
 {type:'text',value:'bc'}]);
''')
