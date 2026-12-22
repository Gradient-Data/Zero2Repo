# feature: F15
"""Source Map Revision 3 observations through the existing public API driver."""

from F00_strings import F00_STRINGS_JS
from F02_helpers import f02_assert_completed
from F06_helpers import f06_execute

F15_JS = r'''
// Independent decoder of the published Base64 VLQ source-map format.
function f15Map(text) {
  const map=JSON.parse(text);
  assert.equal(map.version,3);
  assert.ok(Array.isArray(map.sources) && Array.isArray(map.names));
  assert.equal(typeof map.mappings,'string');
  const alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
  let source=0, originalLine=0, originalColumn=0, name=0;
  const lines=map.mappings.split(';').map(line=>{
    let column=0;
    return line ? line.split(',').map(segment=>{
      let values=[], value=0, shift=0;
      for (const character of segment) {
        const digit=alphabet.indexOf(character);
        assert.ok(digit>=0,'Invalid VLQ digit');
        value+=(digit&31)*2**shift;
        if(digit&32) {shift+=5; assert.ok(shift<50);}
        else {values.push(value&1 ? -Math.floor(value/2) : value/2);value=0;shift=0;}
      }
      assert.equal(shift,0,'Incomplete VLQ');
      assert.ok([1,4,5].includes(values.length),'Invalid segment shape');
      column+=values[0];
      assert.ok(column>=0);
      if(values.length===1) return {column};
      source+=values[1]; originalLine+=values[2]; originalColumn+=values[3];
      assert.ok(source>=0 && source<map.sources.length && originalLine>=0 && originalColumn>=0);
      const result={column,source,line:originalLine,originalColumn};
      if(values.length===5) {
        name+=values[4]; assert.ok(name>=0 && name<map.names.length); result.name=map.names[name];
      }
      return result;
    }) : [];
  });
  for(const line of lines) for(let i=1;i<line.length;i++) assert.ok(line[i].column>=line[i-1].column);
  return {map,lines};
}
function f15Original(decoded,code,needle) {
  let offset;
  if(needle.startsWith('.')) {
    // CSS lexical tokens: comments and quoted values are not class selectors.
    const lex=/\/\*[\s\S]*?\*\/|"(?:\\[\s\S]|[^"\\])*"|'(?:\\[\s\S]|[^'\\])*'|\.((?:\\(?:[0-9a-fA-F]{1,6}\s?|[^\r\n\f])|[\w-])+)/g;
    const unescape=s=>s.replace(/\\([0-9a-fA-F]{1,6})\s?|\\([^\r\n\f])/g,
      (_,hex,char)=>hex?String.fromCodePoint(parseInt(hex,16)):char);
    const matches=[...code.matchAll(lex)].filter(m=>m[1] && unescape(m[1])===needle.slice(1));
    assert.ok(matches.length,'Generated selector is missing '+needle);
    offset=matches[0].index;
  } else {
    // Observe the argument or assigned value's role, independent of literal printing.
    const matches=[];
    function visit(node) {
      if(!node || typeof node!=='object') return;
      if(node.type==='CallExpression') for(const argument of node.arguments) {
        if(f00ConstantString(argument)===needle) matches.push(argument.start);
      }
      if(node.type==='AssignmentExpression') {
        const value=f00Constant(node.right);
        if(value && String(value.value)===needle) matches.push(node.right.start);
      }
      for(const value of Object.values(node)) {
        if(Array.isArray(value)) value.forEach(visit);
        else if(value && typeof value==='object') visit(value);
      }
    }
    visit(acorn.parse(code,{ecmaVersion:'latest',sourceType:'module'}));
    assert.equal(matches.length,1,'Expected one generated value construct for '+needle);
    offset=matches[0];
  }
  const before=code.slice(0,offset).split('\n');
  const segments=decoded.lines[before.length-1] || [];
  const eligible=segments.filter(s=>s.column<=before.at(-1).length);
  assert.ok(eligible.length,'No mapping for '+needle);
  const segment=eligible.at(-1);
  assert.ok(segment.source!==undefined,'Unmapped generated marker '+needle);
  return {...segment,identity:decoded.map.sources[segment.source]};
}
function f15Identity(decoded,identity,base='https://maps.example/output/') {
  const root=decoded.map.sourceRoot;
  return new URL(identity,root ? new URL(root.replace(/\/?$/, '/'),base) : base).href;
}
function f15AssertLocation(decoded,code,needle,source,identity,from,base='https://maps.example/output/') {
  assert.ok(source.indexOf(needle)>=0,'Original content is missing marker');
  const position=f15Original(decoded,code,needle);
  assert.equal(position.line,source.slice(0,source.indexOf(needle)).split('\n').length-1);
  assert.equal(f15Identity(decoded,position.identity,base),new URL(identity,base).href);
  assert.ok(position.originalColumn<=source.split('\n')[position.line].length);
  if(from!==undefined) {
    // Optional column window: the mapped original offset must lie within the
    // caller-named original construct that produces the marker (from its
    // start through the marker itself), so line-only or neighbour mappings fail while
    // statement-, token- and character-granular mappings all pass.
    const lower=source.indexOf(from), marker=source.indexOf(needle);
    assert.ok(lower>=0 && lower<=marker,'Invalid original window');
    const offset=source.split('\n').slice(0,position.line).reduce((n,l)=>n+l.length+1,0)+position.originalColumn;
    const upper=marker+needle.length-1;
    assert.ok(offset>=lower && offset<=upper,
      'Mapped original column outside the construct for '+needle+': '+offset+' not in ['+lower+','+upper+']');
  }
}
function f15AssertNames(decoded,original,generated) {
  const originalTokens=[],generatedTokens=[];
  const options={ecmaVersion:'latest',sourceType:'module'};
  const sourceTree=acorn.parse(original,{...options,onToken:originalTokens});
  const generatedTree=acorn.parse(generated,{...options,onToken:generatedTokens});
  const functions=[];
  function visit(n) {
    if(!n || typeof n!=='object') return;
    if(n.type==='FunctionDeclaration') functions.push(n);
    for(const value of Object.values(n)) {
      if(Array.isArray(value)) value.forEach(visit);
      else if(value && typeof value==='object') visit(value);
    }
  }
  visit(generatedTree);
  const originalFunction=sourceTree.body.find(n=>n.type==='FunctionDeclaration');
  const generatedFunction=functions.find(n=>n.id && n.params[0]?.type==='Identifier');
  const bindings=new Map(generatedFunction ? [[generatedFunction.id.name,originalFunction.id.name],
    [generatedFunction.params[0].name,originalFunction.params[0].name]] : []);
  const offset=(text,line,column)=>text.split('\n').slice(0,line).reduce((n,s)=>n+s.length+1,0)+column;
  for(const [line,segments] of decoded.lines.entries()) for(const segment of segments) {
    if(segment.name===undefined) continue;
    const sourceOffset=offset(original,segment.line,segment.originalColumn);
    // A token's end boundary can carry its attribution, e.g. a parameter-list opener.
    assert.ok(originalTokens.some(token=>token.type.label==='name' && token.value===segment.name &&
      token.start<=sourceOffset && sourceOffset<=token.end),'Mapped name must identify the complete original identifier');
    const generatedOffset=offset(generated,line,segment.column);
    const expected=generatedTokens.filter(token=>token.type.label==='name' && bindings.has(token.value) &&
      token.start<=generatedOffset && generatedOffset<=token.end).map(token=>bindings.get(token.value));
    if(expected.length) assert.ok(expected.includes(segment.name),'Renamed binding has wrong original name');
  }
}
function f15Links(code,css=false) {
  // JavaScript links are '//#' line comments; CSS links are '/*# ... */'
  // block comments. Any marker spelled another way is not a usable link.
  const links=css
    ? [...code.matchAll(/\/\*#\s*sourceMappingURL=([^\s*]+)\s*\*\//g)].map(m=>m[1])
    : [...code.matchAll(/\/\/#\s*sourceMappingURL=(\S+)/g)].map(m=>m[1]);
  assert.equal(links.length,code.split('sourceMappingURL=').length-1,'Malformed source-map link comment');
  return links;
}
function f15Inline(link) {
  assert.ok(link.startsWith('data:application/json'));
  const comma=link.indexOf(',');
  assert.ok(comma>=0);
  return f15Map(link.slice(0,comma).split(';').includes('base64')
    ? Buffer.from(link.slice(comma+1),'base64').toString('utf8')
    : decodeURIComponent(link.slice(comma+1)));
}
function f15AssertValue(code,value) {
  assert.equal(execute(code).answer,value);
}
'''


def f15_execute(files, body):
    return f06_execute(files, F00_STRINGS_JS + F15_JS + body)


def f15_project(files, body):
    return f02_assert_completed(f15_execute(files, body))
