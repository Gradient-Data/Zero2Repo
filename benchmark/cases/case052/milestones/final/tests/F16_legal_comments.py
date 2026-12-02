# feature: F16
"""Acceptance checks for legal text recognition, placement and delivery."""

from pathlib import PurePosixPath

from _helpers import run_cli, temporary_project
from F02_helpers import F02_ROOT
from F06_helpers import f06_css_dimensions, f06_project
from F16_helpers import f16_assert_placement, f16_bodies, f16_comments


def test_recognize_included_javascript_and_css_legal_comments():
    observed = f06_project({}, r'''
const results=[];
const sources={
  // The annotations may appear anywhere in the comment, not only first.
  js:'/* @license Alpha terms */\nglobalThis.answer=17;\n// Delta terms under @license\nglobalThis.answer+=1;\n/* Beta terms, see @preserve */\nglobalThis.answer+=2;\n// @preserve Epsilon terms\nglobalThis.answer+=3;\n/*! Gamma terms */\nglobalThis.answer+=4;\n//! Zeta terms\nglobalThis.answer+=5;',
  css:'/* Alpha terms under @license */\n.a{width:17px}\n/* @preserve Beta terms */\n.b{height:4px}\n/*! Gamma terms */\n.c{width:8px}'
};
for(const loader of ['js','css']) {
  const transformed=await api.transform(sources[loader],{loader,minify:true,legalComments:'inline'});
  f06Put('included.'+loader, loader==='js'
    ?'/*! Imported terms */\nglobalThis.included=71;'
    :'/*! Imported terms */\n.included{width:71px}');
  f06Put('entry.'+loader,(loader==='js'?'import \"./included.js\";\n':'@import \"./included.css\";\n')+sources[loader]);
  const built=await f06Build({entryPoints:['entry.'+loader],bundle:true,minify:true,legalComments:'inline',outfile:'out/result.'+loader});
  const code=f06Files(built).get('out/result.'+loader).text;
  if(loader==='js') for(const output of [transformed.code,code]) assert.equal(execute(output).answer,32);
  if(loader==='js') assert.equal(execute(code).included,71);
  results.push({loader,outputs:[transformed.code,code]});
}
console.log(JSON.stringify(results));
''')
    for item in observed:
        if item['loader'] == 'js':
            expected = ['@license Alpha terms', 'Beta terms, see @preserve', '! Gamma terms',
                        'Delta terms under @license', '@preserve Epsilon terms', '! Zeta terms']
        else:
            expected = ['Alpha terms under @license', '@preserve Beta terms', '! Gamma terms']
        for index, code in enumerate(item['outputs']):
            wanted = expected + (['! Imported terms'] if index == 1 else [])
            assert set(wanted) <= set(f16_bodies(code, item['loader']))
            if item['loader'] == 'css':
                css = ('.included{width:71px}' if index == 1 else '')
                assert f06_css_dimensions(code) == f06_css_dimensions(css + '.a{width:17px}.b{height:4px}.c{width:8px}')


def test_five_treatments_defaults_and_collection_deduplication():
    observed = f06_project({}, r'''
const results=[];
for(const loader of ['js','css']) {
  const first='/*! Orchard terms */\n', second='/* @license River terms */\n';
  const source=loader==='js'
    ?first+'globalThis.answer=23;\n'+second+'globalThis.answer+=7;\n'+first+'globalThis.answer+=11;'
    :first+'.orchard{width:23px}\n'+second+'.river{height:7px}\n'+first+'.last{width:11px}';
  f06Put('dependency.'+loader, first+(loader==='js'
    ?'globalThis.imported=true;' : '.dependency{width:31px}'));
  // A declared side-effect-free package whose unused import is not included:
  // its legal comment does not belong to included code.
  f06Put('node_modules/excluded/package.json',JSON.stringify({sideEffects:false,main:'index.js'}));
  f06Put('node_modules/excluded/index.js','/*! Excluded terms */\nexport const unused=1;');
  for(const bundle of [false,true]) {
    f06Put('entry.'+loader,(bundle
      ?(loader==='js'?'import \"./dependency.js\";\nimport {unused} from \"excluded\";\n':'@import \"./dependency.css\";\n'):'')+source);
    for(const mode of (bundle?[undefined,'none','inline','eof','linked','external']:[undefined])) {
    const result=await f06Build({entryPoints:['entry.'+loader],bundle,minify:true,
      outfile:'dist/nested/result.'+loader,...(mode===undefined?{}:{legalComments:mode})});
    const files=Object.fromEntries([...f06Files(result)].map(([name,file])=>[name,file.text]));
    const code=files['dist/nested/result.'+loader];
    if(loader==='js') {
      const scope=execute(code);
      assert.equal(scope.answer,41);
      if(bundle) assert.equal(scope.imported,true);
    }
    results.push({loader,bundle,mode:mode===undefined?'default':mode,files});
    }
  }
  for(const mode of [undefined,'none','eof']) {
    const result=await api.transform(source,{loader,minify:true,...(mode===undefined?{}:{legalComments:mode})});
    if(loader==='js') assert.equal(execute(result.code).answer,41);
    results.push({loader,bundle:false,mode:mode===undefined?'default':mode,
      files:{['dist/nested/result.'+loader]:result.code}});
  }
}
console.log(JSON.stringify(results));
''')
    unique = ['! Orchard terms', '@license River terms']
    for item in observed:
        loader = item['loader']
        for text in item['files'].values():
            assert '! Excluded terms' not in f16_bodies(text, loader)
        name = 'dist/nested/result.' + loader
        code = item['files'][name]
        if loader == 'css':
            prefix = '.dependency{width:31px}' if item['bundle'] else ''
            assert f06_css_dimensions(code) == f06_css_dimensions(prefix + '.orchard{width:23px}.river{height:7px}.last{width:11px}')
        mode = item['mode']
        if mode == 'default':
            mode = 'eof' if item['bundle'] else 'inline'
        if mode in ('inline', 'eof'):
            expected = unique if mode == 'eof' else [unique[0], unique[1], unique[0]]
            f16_assert_placement(code, loader, expected, mode)
            assert set(item['files']) == {name}
        elif mode == 'none':
            assert not set(unique).intersection(f16_bodies(code, loader))
            assert set(item['files']) == {name}
        else:
            separate = name + '.LEGAL.txt'
            assert set(item['files']) == {name, separate}
            collected = f16_bodies(item['files'][separate], loader)
            assert all(collected.count(body) == 1 for body in unique)
            comments = f16_comments(code, loader)
            assert not set(unique).intersection(comment['body'].strip() for comment in comments)
            target = PurePosixPath(separate).name
            if mode == 'external':
                assert all(target not in comment['body'].split() for comment in comments)
            else:
                # Read the output-relative path as a token within a comment;
                # no wording of the human-readable notice is required.
                references = [comment for comment in comments if target in comment['body'].split()]
                assert references
                assert PurePosixPath(name).parent / target == PurePosixPath(separate)


def test_separate_transform_delivery_and_invalid_configurations():
    observed = f06_project({}, r'''
const results=[];
for(const loader of ['js','css']) {
  const source=loader==='js'
    ?'/*! Cedar terms */\nglobalThis.answer=53;\n/* ordinary note */\n/*! Cedar terms */\nglobalThis.answer+=6;\n// plain remark about licenses\n/* ! spaced bang */\nglobalThis.answer+=0;'
    :'/*! Cedar terms */\n.cedar{width:53px}\n/* ordinary note */\n/* ! spaced bang */\n/*! Cedar terms */\n.leaf{height:6px}';
  const result=await api.transform(source,{loader,minify:true,legalComments:'external'});
  if(loader==='js') assert.equal(execute(result.code).answer,59);
  results.push({loader,code:result.code,legalComments:result.legalComments});
  await rejected(()=>api.transform(source,{loader,legalComments:'linked',logLevel:'silent'}));
  for(const legalComments of ['linked','external']) {
    await rejected(()=>f06Build({stdin:{contents:source,loader},legalComments}));
  }
}
console.log(JSON.stringify(results));
''')
    for item in observed:
        # Only recognized legal comments are collected; ordinary comments that
        # merely mention licences or put "!" after a space are not legal text.
        # A separate result may carry its own heading, so only these are read.
        assert f16_bodies(item['legalComments'], item['loader']).count('! Cedar terms') == 1
        for decoy in ('ordinary note', 'plain remark', 'spaced bang'):
            assert decoy not in item['legalComments']
        assert '! Cedar terms' not in f16_bodies(item['code'], item['loader'])
        if item['loader'] == 'css':
            assert f06_css_dimensions(item['code']) == f06_css_dimensions('.cedar{width:53px}.leaf{height:6px}')
    with temporary_project() as project:
        for loader, source in [('js', '/*! Maple terms */\nglobalThis.answer=67;'),
                               ('css', '/*! Maple terms */\n.maple{width:67px}')]:
            # Identical source and options except the requested delivery mode.
            baseline = run_cli([F02_ROOT / 'velnora', '--loader=' + loader,
                                '--legal-comments=inline', '--log-level=warning'],
                               cwd=project, stdin=source)
            assert baseline.returncode == 0, baseline.stderr.decode()
            assert '! Maple terms' in f16_bodies(baseline.stdout.decode(), loader)
            for mode in ['linked', 'external']:
                result = run_cli([F02_ROOT / 'velnora', '--loader=' + loader,
                                  '--legal-comments=' + mode, '--log-level=warning'],
                                 cwd=project, stdin=source)
                assert result.returncode == 1
                assert b'[ERROR]' in result.stderr
