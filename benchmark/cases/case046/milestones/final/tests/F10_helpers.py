# feature: F10
"""Compare public rich-text spans without pinning text-run segmentation."""
from F01_helpers import check_javascript


def check_rich_javascript(body):
    check_javascript(r'''
function richUnits(spans) {
 const units=[];
 for(const span of spans) {
  assert.ok(span.type==='text' || span.type==='block');
  if(span.type==='block') units.push({type:'block',value:span.value});
  else {
   assert.equal(typeof span.value,'string');
   for(const char of span.value) units.push({type:'text',value:char,marks:span.marks??{}});
  }
 }
 return units;
}
function checkRich(doc,path,expected) {
 assert.deepEqual(richUnits(A.spans(doc,path)),richUnits(expected));
}
''' + body)
