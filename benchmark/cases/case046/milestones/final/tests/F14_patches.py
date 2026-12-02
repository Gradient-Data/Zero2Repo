# feature: F14
from F14_helpers import check_diff_js, check_incremental_native
from F09_helpers import MARK_OBSERVATIONS
from F10_helpers import check_rich_javascript


def test_revision_diff_bidirectional_and_restore():
    check_diff_js(r'''
const before={title:'one',nested:{keep:true,value:1},gone:{x:7,items:[false,9]},list:[1,2],count:3};
const after={title:'two',nested:{keep:true,value:2},list:[1,8,2],count:5};
let d=A.from({...before,count:new A.Counter(3)});
const h0=A.getHeads(d);
d=A.change(d,x=>{x.title='two'; delete x.gone; x.nested.value=2;
 x.list.splice(1,0,8); x.count.increment(2)});
const h1=A.getHeads(d);
assert.deepEqual(plain(d),after);
assert.deepEqual(replay(before,A.diff(d,h0,h1)),after);
assert.deepEqual(replay(after,A.diff(d,h1,h0)),before);
assert.deepEqual(replay({},A.diff(d,[],h0)),before);
assert.deepEqual(replay(before,A.diff(d,h0,h0)),before);
''')


    check_rich_javascript(r'''
const first=[{type:'text',value:'ab',marks:{bold:true,color:'red'}},
 {type:'block',value:{type:'note',attrs:{level:1,obsolete:true,flags:[false,true]}}},
 {type:'text',value:'cd',marks:{underline:true}}];
const styled=structuredClone(first);
styled[0].marks={bold:false,color:'blue',italic:true};delete styled[2].marks;
const attributed=structuredClone(styled);
attributed[1].value={type:'note',attrs:{level:3,flags:[true]},label:'changed'};
let rich=A.from({text:''});
rich=A.change(rich,x=>A.updateSpans(x,['text'],first));
const revisions=[A.getHeads(rich)],values=[first,styled,attributed];
for(const wanted of [styled,attributed]) {
 rich=A.change(rich,x=>A.updateSpans(x,['text'],wanted));
 revisions.push(A.getHeads(rich));checkRich(rich,['text'],wanted);
 assert.equal(rich.text,'ab\uFFFCcd');
}
// diff permits map deletion, while applyPatches accepts only sequence del.
// Replay map deletions with public edits, independent of the patch applier.
function applyDifference(target,patches) {
 return A.change(target,x=>{
  for(const patch of patches) {
   const path=patch.path,last=path.at(-1);
   if(patch.action!=='del'||typeof last!=='string') {
    A.applyPatches(x,[patch]);continue;
   }
   let parent=x,handled=false;const traversed=[];
   for(const [depth,key] of path.slice(0,-1).entries()) {
    if(typeof parent==='string'&&typeof key==='number') {
     const block=JSON.parse(JSON.stringify(A.block(x,traversed,key)));
     const relative=path.slice(depth+1);let owner=block;
     for(const part of relative.slice(0,-1))owner=owner[part];
     delete owner[relative.at(-1)];
     A.updateBlock(x,traversed,key,block);handled=true;break;
    }
    parent=parent[key];traversed.push(key);
   }
   if(!handled)delete parent[last];
  }
 });
}
for(const [from,to] of [[0,1],[1,0],[1,2],[2,1]]) {
 let target=A.clone(A.view(rich,revisions[from]));
 checkRich(target,['text'],values[from]);
 const patches=A.diff(rich,revisions[from],revisions[to]);
 target=applyDifference(target,patches);
 checkRich(target,['text'],values[to]);assert.equal(target.text,'ab\uFFFCcd');
}
''')


def test_native_incremental_checkpoint_and_explicit_diff():
    check_incremental_native()


def test_nested_diff_shallow_excludes_retained_descendants():
    check_diff_js(r'''
const before={outside:0,obj:{direct:1,child:{value:10},removed:true}};
let d=A.from(before); const h0=A.getHeads(d);
d=A.change(d,x=>{x.outside=9;x.obj.direct=2;x.obj.child.value=20;delete x.obj.removed});
const h1=A.getHeads(d);
const deepExpected={outside:0,obj:{direct:2,child:{value:20}}};
for(const options of [undefined,{recursive:true}])
 assert.deepEqual(replay(before,A.diffPath(d,['obj'],h0,h1,options)),deepExpected);
assert.deepEqual(replay(before,A.diffPath(d,['obj'],h0,h1,{recursive:false})),
 {outside:0,obj:{direct:2,child:{value:10}}});
assert.deepEqual(replay(deepExpected,A.diffPath(d,['obj'],h1,h0)),before);
// A selected object may sit below a sequence and several containing maps.
const start={rows:[{keep:7},{obj:{direct:11,child:{n:13}},sibling:17}],outside:19};
let nested=A.from(start);const old=A.getHeads(nested);
nested=A.change(nested,x=>{x.rows[0].keep=71;x.rows[1].sibling=73;
 x.outside=79;x.rows[1].obj.direct=23;x.rows[1].obj.child.n=29});
const now=A.getHeads(nested),path=['rows',1,'obj'];
const selected={rows:[{keep:7},{obj:{direct:23,child:{n:29}},sibling:17}],outside:19};
assert.deepEqual(replay(start,A.diffPath(nested,path,old,now)),selected);
assert.deepEqual(replay(selected,A.diffPath(nested,path,now,old)),start);
assert.deepEqual(replay(start,A.diffPath(nested,path,old,now,{recursive:false})),
 {rows:[{keep:7},{obj:{direct:23,child:{n:13}},sibling:17}],outside:19});
''')


def test_patch_callbacks_attribute_operation_and_snapshots():
    check_diff_js(r'''
let events=[],override=[];
function capture(destination){return (patches,meta)=>{
 const before=plain(meta.before),after=plain(meta.after);
 assert.deepEqual(replay(before,patches),after);
 destination.push({before,after,source:meta.source});
};}
let d=A.clone(A.from({n:0,items:[1]}),{patchCallback:capture(events)});
events.length=0;
d=A.change(d,x=>{x.n=1;x.items.push(2)});
assert.deepEqual(events,[{before:{n:0,items:[1]},after:{n:1,items:[1,2]},source:'change'}]);
d=A.change(d,{patchCallback:capture(override)},x=>{x.n=2});
assert.equal(events.length,1);
assert.deepEqual(override,[{before:{n:1,items:[1,2]},after:{n:2,items:[1,2]},source:'change'}]);
let other=A.clone(d,{patchCallback:()=>{}});other=A.change(other,x=>{x.remote={ok:true}});
d=A.merge(d,other);
assert.deepEqual(events.at(-1),{before:{n:2,items:[1,2]},after:{n:2,items:[1,2],remote:{ok:true}},source:'merge'});
other=A.change(other,x=>{x.imported=17});
d=A.loadIncremental(d,A.save(other));
assert.deepEqual(events.at(-1),{before:{n:2,items:[1,2],remote:{ok:true}},after:{n:2,items:[1,2],remote:{ok:true},imported:17},source:'loadIncremental'});
assert.equal(events.length,3);
''')


def test_apply_caller_authored_ordinary_and_rich_text_patches():
    check_diff_js(MARK_OBSERVATIONS + r'''
const initial={map:{a:1,old:true},list:[1,2,3],count:3,text:'hi'};
const patches=[{action:'put',path:['map','b'],value:false},
 {action:'put',path:['map','old'],value:null},
 {action:'put',path:['list',0],value:{nested:[false,17]}},
 {action:'insert',path:['list',1],values:[8,9]},
 {action:'del',path:['list',3],length:2},
 {action:'inc',path:['count'],value:-2},
 {action:'splice',path:['text',2],value:'!'},
 {action:'del',path:['text',0],length:1}];
const expected={map:{a:1,b:false,old:null},list:[{nested:[false,17]},8,9],count:1,text:'i!'};
let ordinary=structuredClone(initial);A.applyPatches(ordinary,patches);
assert.deepEqual(ordinary,expected);
let d=A.from({...initial,count:new A.Counter(3)});
d=A.change(d,x=>A.applyPatches(x,patches));assert.deepEqual(plain(d),expected);
let rich=A.from({text:'abcd'});
const richPatches=[{action:'insert',path:['text',2],values:[{type:'note',attrs:{level:1}}]},
 {action:'put',path:['text',2,'attrs','level'],value:4},
 {action:'mark',path:['text'],marks:[{start:0,end:2,name:'bold',value:true}]}];
rich=A.change(rich,x=>A.applyPatches(x,richPatches));
assert.equal(rich.text,'ab\uFFFCcd');
assert.deepEqual(A.block(rich,['text'],2),{type:'note',attrs:{level:4}});
checkFormatting(rich,['text'],[{bold:true},{bold:true},{},{},{}]);
rich=A.change(rich,x=>A.applyPatches(x,[{action:'unmark',path:['text'],start:0,end:2,name:'bold'}]));
assert.deepEqual(A.marks(rich,['text']),[]);
const plainText={text:'abcd'};A.applyPatches(plainText,richPatches);
assert.deepEqual(plainText,{text:'ab\uFFFCcd'});
''')


def test_invalid_revision_and_patch_target_are_refused():
    check_diff_js(r'''
let d=A.from({x:1,map:{},list:[1],text:'a'});const h=A.getHeads(d);
assert.deepEqual(replay({},A.diff(d,[],h)),plain(d));
for(const bad of [null,'bad',['ab']]) {
 assert.throws(()=>A.diff(d,bad,h),Error);
 assert.throws(()=>A.diff(d,h,bad),Error);
}
for(const patch of [
 {action:'insert',path:['x',0],values:[2]},
 {action:'splice',path:['map',0],value:'a'},
 {action:'inc',path:['map'],value:1}]) {
 assert.throws(()=>A.applyPatches({x:1,map:{}},[patch]),RangeError);
 assert.throws(()=>A.change(d,x=>A.applyPatches(x,[patch])),RangeError);
}
assert.deepEqual(plain(d),{x:1,map:{},list:[1],text:'a'});
''')
