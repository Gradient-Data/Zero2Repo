# feature: F18
from F18_helpers import browser_probe, browser_value
from F04_helpers import SUPPLIED_FILESYSTEM


def test_F18_T01():
    observed = browser_value(browser_probe(r'''
const results = [];
for (const seed of [13, 29]) {
  globalThis.browserEffects = [];
  const modules = {
    entry: `import {value, bump} from 'counter'; import 'effect'; bump(); export const answer = value * 3; export default value + 2;`,
    counter: `export let value = ${seed}; export function bump() { value += 4; }`,
    effect: `globalThis.browserEffects.push('loaded');`
  };
  const exports = await browserGenerate({input: 'entry', plugins: [{name: 'source-provider',
    resolveId(source) { if (Object.hasOwn(modules, source)) return source; },
    load(id) { return modules[id]; }
  }]});
  results.push({answer: exports.answer, default: exports.default, effects: globalThis.browserEffects});
}
return results;
'''))
    assert observed == [
        {'answer': 51, 'default': 19, 'effects': ['loaded']},
        {'answer': 99, 'default': 35, 'effects': ['loaded']},
    ]


def test_F18_T02():
    observed = browser_value(browser_probe(SUPPLIED_FILESYSTEM + r'''
const results = [];
for (const seed of [7, 21]) {
  const {fs} = suppliedFilesystem([
    ['/virtual/main.js', "import {value} from './dep.js'; import note from 'plugin-note'; export const answer = value + note;"],
    ['/virtual/dep.js', `export const value = ${seed};`],
    ['/virtual/note.txt', String(seed * 2)]
  ]);
  const exports = await browserGenerate({input: '/virtual/main.js', fs, plugins: [{name: 'note-loader',
    resolveId(source) { if (source === 'plugin-note') return '\0note'; },
    async load(id) {
      if (id === '\0note') return 'export default ' + Number(await this.fs.readFile('/virtual/note.txt', 'utf8'));
    }
  }]});
  results.push(exports.answer);
}
return results;
'''))
    assert observed == [21, 63]


def test_F18_T03():
    observed = browser_value(browser_probe(r'''
const control = await browserGenerate({input: 'working', plugins: [{name: 'control',
  resolveId: id => id, load: () => 'export const value = 37;'
}]});
const errors = [];
for (const input of ['unprovided-entry', 'resolved-but-unloaded']) {
  let outcome;
  try {
    const build = await velora({input, plugins: input === 'resolved-but-unloaded' ? [{name: 'resolve-only', resolveId: id => id}] : []});
    try { await build.generate({format: 'es'}); outcome = {status: 'success'}; }
    finally { await build.close(); }
  } catch (error) {
    outcome = {status: 'failure', code: error.code, watchFiles: error.watchFiles || []};
  }
  errors.push(outcome);
}
return {control: control.value, errors};
'''))
    assert observed['control'] == 37
    unresolved, unavailable = observed['errors']
    assert unresolved['status'] == 'failure'
    assert unresolved['code'] == 'UNRESOLVED_ENTRY'
    assert unavailable['status'] == 'failure'
    assert unavailable['code'] == 'NO_FS_IN_BROWSER'
    assert 'resolved-but-unloaded' in unavailable['watchFiles']
