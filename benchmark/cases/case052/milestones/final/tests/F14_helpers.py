# feature: F14
"""Independent syntax observations using the earlier JavaScript driver."""

from F02_helpers import f02_assert_completed, f02_execute

F14_JS = r'''
function f14Shape(code) {
 const tokens=[];
 const tree=acorn.parse(code,{ecmaVersion:'latest',sourceType:'module',onToken:tokens});
 const shape={identifierBytes:0,syntaxNodes:0,spacing:0};
 let end=0;
 for(const token of tokens) {
  shape.spacing += [...code.slice(end,token.start)].filter(c=>/\s/.test(c)).length;
  end=token.end;
 }
 function visit(node) {
  if(!node || typeof node!=='object') return;
  if(typeof node.type==='string') shape.syntaxNodes++;
  if(['FunctionDeclaration','FunctionExpression','ArrowFunctionExpression'].includes(node.type)) {
   for(const param of node.params) if(param.type==='Identifier') shape.identifierBytes+=param.name.length;
  }
  for(const value of Object.values(node)) {
   if(Array.isArray(value)) value.forEach(visit);
   else if(value && typeof value==='object') visit(value);
  }
 }
 visit(tree);
 return shape;
}
'''


def f14_node(body):
    return f02_assert_completed(f02_execute(F14_JS + body))
