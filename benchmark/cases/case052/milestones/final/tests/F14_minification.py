# feature: F14
"""Minification effects, lexical correctness and controlled property renaming."""

from _helpers import run_cli
from F02_helpers import F02_ROOT
from F05_helpers import f05_transform, f05_rules, f05_declarations, f05_assert_color
from F14_helpers import f14_node


def test_f14_t01_independent_dimensions_and_defaults():
    f14_node(r'''
const source=`globalThis.answer=(function(veryLongParameterName) {
 const veryLongLocalName=veryLongParameterName;
 return true ? veryLongLocalName + (10 + 20 + 12) : 999;
})(8);`;
const spacingSource=`globalThis.answer = [11, 22, 33];`;
const baseline=await api.transform(source,{minify:false});
const baselineShape=f14Shape(baseline.code);
const defaultShape=f14Shape((await api.transform(source)).code);
const spacingBaseline=f14Shape((await api.transform(spacingSource)).code).spacing;
const identifierShape=f14Shape((await api.transform(source,{minifyIdentifiers:true})).code);
const syntaxShape=f14Shape((await api.transform(source,{minifySyntax:true})).code);
assert.ok(spacingBaseline>0);
for(const [options,white,ident,syntax] of [
 [{},false,false,false],
 [{minify:false},false,false,false],
 [{minifyWhitespace:true},true,false,false],
 [{minifyIdentifiers:true},false,true,false],
 [{minifySyntax:true},false,false,true],
 [{minify:true},true,true,true],
]) {
 const {code}=await api.transform(source,options);
 const shape=f14Shape(code);
 assert.equal(execute(code).answer,50);
 if(ident) assert.ok(shape.identifierBytes<Math.min(baselineShape.identifierBytes,defaultShape.identifierBytes));
 // Independent selection: an unselected dimension stays inactive, so a
 // combined-only implementation cannot pass the single-dimension arms.
 // Syntax arms are exempt: shorter equivalent syntax may legitimately drop a
 // parameter altogether, for example by inlining the call.
 else if(!syntax) assert.ok(shape.identifierBytes>identifierShape.identifierBytes,'Identifiers shortened without selection');
 // AST nodes measure structure independently of literal and identifier spelling.
 if(syntax) assert.ok(shape.syntaxNodes<Math.min(baselineShape.syntaxNodes,defaultShape.syntaxNodes));
 else assert.ok(shape.syntaxNodes>syntaxShape.syntaxNodes,'Syntax reduced without selection');
 const spacingCode=(await api.transform(spacingSource,options)).code;
 assert.deepEqual(plain(execute(spacingCode).answer),[11,22,33]);
 const spacing=f14Shape(spacingCode).spacing;
 if(white) assert.ok(spacing<spacingBaseline);
 else assert.ok(spacing>0,'Removable spacing removed without selection');
}
''')
    source = '.veryLongLocalClassName { color: #ff0000; }'
    # Local CSS provides eligible identifiers; ordinary selectors stay public.
    baseline = f05_transform(source, loader='local-css')['code']
    baseline_selector, baseline_body = f05_rules(baseline)[0]
    baseline_color = dict(f05_declarations(baseline_body))['color']
    baseline_spacing = sum(c.isspace() for c in baseline)
    identifier_code = f05_transform(source, loader='local-css', minifyIdentifiers=True)['code']
    identifier_selector, _ = f05_rules(identifier_code)[0]
    for options, white, ident, syntax in [
        ({}, False, False, False),
        ({'minify': False}, False, False, False),
        ({'minifyWhitespace': True}, True, False, False),
        ({'minifyIdentifiers': True}, False, True, False),
        ({'minifySyntax': True}, False, False, True),
        ({'minify': True}, True, True, True),
    ]:
        code = f05_transform(source, loader='local-css', **options)['code']
        rules = f05_rules(code)
        assert len(rules) == 1
        selector, body = rules[0]
        assert len(selector) == 2 and selector[0] == '.'
        if ident:
            assert len(selector[1]) < len(baseline_selector[1])
        else:
            assert len(selector[1]) > len(identifier_selector[1]), 'Local name shortened without selection'
        values = {name.lower(): value for name, value in f05_declarations(body)}
        assert set(values) == {'color'}
        f05_assert_color(tuple(token.lower() if isinstance(token, str) else token
                               for token in values['color']), (1, 0, 0, 1))
        if syntax:
            # Compare the color representation, so whitespace or identifier
            # shortening cannot masquerade as syntax reduction.
            assert len(str(values['color'])) < len(str(baseline_color))
            assert len(code) < len(baseline)
        spacing = sum(c.isspace() for c in code)
        if white:
            assert spacing < baseline_spacing
        else:
            assert spacing > 0, 'Spacing removed without selection'


def test_f14_t02_lexical_exports_and_preserved_names():
    f14_node(r'''
const source=`
export function calculateLongName(outerLongName) {
 const retainedLongName=outerLongName+3;
 function closureLongName(innerLongName) {
  let shadowLongName=innerLongName+retainedLongName;
  { let retainedLongName=5; shadowLongName+=retainedLongName; }
  try { throw 2; } catch(retainedLongName) { shadowLongName+=retainedLongName; }
  return shadowLongName+a+b+c;
 }
 return [closureLongName(4),closureLongName(9)];
}
export class WidgetLongName { value() { return calculateLongName(10); } }
mark('initialized');
globalThis.names=[calculateLongName.name,WidgetLongName.name];`;
// Name preservation applies to builds as well as single-source transformation.
const built=async options=>(await api.build({stdin:{contents:source},write:false,
 logLevel:'silent',format:'cjs',...options})).outputFiles[0].text;
for(const [options,run] of [[{},'transform'],[{minify:true},'transform'],
 [{minify:true,keepNames:true},'transform'],[{minify:true,keepNames:true},'build']]) {
 const code=run==='build' ? await built(options)
  : (await api.transform(source,{format:'cjs',...options})).code;
 const effects=[];
 const module={exports:{}};
 const scope=execute(code,{module,exports:module.exports,a:1,b:20,c:300,
  mark:value=>effects.push(value)});
 assert.deepEqual(Object.keys(module.exports).sort(),['WidgetLongName','calculateLongName']);
 assert.deepEqual(plain(module.exports.calculateLongName(10)),[345,350]);
 assert.deepEqual(plain(new module.exports.WidgetLongName().value()),[345,350]);
 assert.deepEqual(effects,['initialized']);
 if(!options.minify || options.keepNames)
  assert.deepEqual(plain(scope.names),['calculateLongName','WidgetLongName']);
}
await rejected(()=>api.transform('function Named() {}',{
 keepNames:true,target:'chrome36',logLevel:'silent'}));
// The same supported target succeeds until the capability is disabled.
await api.transform('function Named() {}',{keepNames:true,target:'chrome46'});
await rejected(()=>api.transform('function Named() {}',{
 keepNames:true,target:'chrome46',supported:{'function-name-configurable':false},logLevel:'silent'}));
''')


def test_f14_t03_property_selection_reservation_and_quotes():
    f14_node(r'''
const source=`
const record={value__:11,keep__:17,ordinary:19,not__selected:23,
 'quoted__':29,'quotedKeep__':31,
 method__(n) { this.value__+=n; return this.value__; },
 get getter__() { return this.value__*2; }};
const {value__:initial}=record;
record.value__+=2;
globalThis.answer=[initial,record.method__(3),record.getter__,record.keep__,
 record.ordinary,record.not__selected,record['quoted__'],record['quotedKeep__'],
 'quoted__' in record];
globalThis.keys=Object.keys(record);`;
for(const [options,selected,quoted] of [
 [{},false,false],
 [{mangleProps:/__$/,reserveProps:/^(keep__|quotedKeep__)$/},true,false],
 [{mangleProps:/__$/,reserveProps:/^(keep__|quotedKeep__)$/,mangleQuoted:false},true,false],
 [{mangleProps:/__$/,reserveProps:/^(keep__|quotedKeep__)$/,mangleQuoted:true},true,true],
]) {
 const {code}=await api.transform(source,options);
 const scope=execute(code);
 assert.deepEqual(plain(scope.answer),[11,16,32,17,19,23,29,31,true]);
 const keys=plain(scope.keys);
 assert.equal(keys.length,8);
 for(const name of ['keep__','ordinary','not__selected','quotedKeep__']) assert.ok(keys.includes(name));
 for(const name of ['value__','method__','getter__']) assert.equal(keys.includes(name),!selected);
 assert.equal(keys.includes('quoted__'),!quoted);
}
''')


def test_f14_t04_reusable_assignments_and_configuration_failures():
    f14_node(r'''
const supplied={payload__:'wirePayload',reserved__:false};
const producer=`globalThis.packet={payload__:41,reserved__:43,extra__:47};`;
const first=await api.transform(producer,{mangleProps:/__$/,mangleCache:supplied});
const cache=first.mangleCache;
assert.equal(cache.payload__,'wirePayload');
assert.equal(cache.reserved__,false);
assert.equal(typeof cache.extra__,'string');
assert.notEqual(cache.extra__,'extra__');
assert.notEqual(cache.extra__,'wirePayload');
const packet=execute(first.code).packet;
assert.deepEqual(Object.keys(packet).sort(),['wirePayload','reserved__',cache.extra__].sort());
assert.equal(packet.wirePayload,41);
assert.equal(packet.reserved__,43);
assert.equal(packet[cache.extra__],47);
const consumer=`globalThis.answer=[packet.payload__,packet.reserved__,packet.extra__];
 globalThis.reply={payload__:53,extra__:59,next__:61};`;
const second=await api.build({stdin:{contents:consumer},write:false,logLevel:'silent',
 mangleProps:/__$/,mangleCache:cache});
assert.equal(second.outputFiles.length,1);
const scope=execute(second.outputFiles[0].text,{packet});
assert.deepEqual(plain(scope.answer),[41,43,47]);
for(const key of Object.keys(cache)) assert.equal(second.mangleCache[key],cache[key]);
assert.equal(typeof second.mangleCache.next__,'string');
assert.notEqual(second.mangleCache.next__,'next__');
assert.equal(scope.reply.wirePayload,53);
assert.equal(scope.reply[cache.extra__],59);
assert.equal(scope.reply[second.mangleCache.next__],61);
assert.equal(new Set(Object.keys(scope.reply)).size,3);
for(const value of [true,123,null,[],{}]) {
 await rejected(()=>api.transform(producer,{mangleProps:/__$/,mangleCache:{payload__:value},logLevel:'silent'}));
}
''')
    # The CLI accepts pattern text directly, so malformed syntax reaches the product.
    for flag in ('--mangle-props=[', '--reserve-props=['):
        result = run_cli([F02_ROOT / 'velnora', flag], cwd=F02_ROOT,
                         stdin='globalThis.answer = {value__: 7};')
        assert result.returncode == 1
        assert result.stderr
        assert result.stdout == b''
