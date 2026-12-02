# feature: F00
"""Side-effect-free syntax reader shared by content observers."""

F00_STRINGS_JS = r'''
function f00Constant(node) {
  if(node?.type==='Literal' && (node.value===null || ['string','number','boolean'].includes(typeof node.value)))
    return {value:node.value};
  if(node?.type==='BinaryExpression' && node.operator==='+') {
    const left=f00Constant(node.left),right=f00Constant(node.right);
    if(left && right) return {value:left.value+right.value};
  }
  if(node?.type==='TemplateLiteral') {
    let value=node.quasis[0].value.cooked;
    if(value===null) return;
    for(let i=0;i<node.expressions.length;i++) {
      const part=f00Constant(node.expressions[i]);
      const tail=node.quasis[i+1].value.cooked;
      if(!part || tail===null) return;
      value+=String(part.value)+tail;
    }
    return {value};
  }
}
function f00ConstantString(node) {
  const result=f00Constant(node);
  if(result && typeof result.value==='string') return result.value;
}
'''
