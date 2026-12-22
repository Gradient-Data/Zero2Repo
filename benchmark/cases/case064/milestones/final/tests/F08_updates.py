# feature: F08
"""Portable updates, disconnected replicas, pending history and synchronization."""

from _helpers import run_js
from F05_helpers import TREE_SETUP, _expected_tree, decode_delta, assert_semantic_equal
from F06_helpers import event_content_counts
from F04_helpers import text_positions
from F08_helpers import UPDATE_JS, coverage_ids, coverage_progress


def test_f08_t01():
    for version in (1, 2):
        # The producer has exited before either consumer starts. Only bytes cross.
        producer = run_js(UPDATE_JS + f'const f = updateFamily({version});\n' +
                          TREE_SETUP.replace("const root =", "const updates = captureUpdates(doc, f);\nconst root =") + r'''
const second = doc.get('notes'); second.insert(0, ['memo', 23]);
second.setAttr('ready', true);
const metadata = new Y.Node('Metadata'); second.setAttr('detail', metadata);
metadata.setAttr('revision', 6); metadata.insert(0, 'nested attribute', {ink:'violet'});
const deep = new Y.Node('Inner'); metadata.setAttr('nested', deep);
deep.insert(0, [false, {value:19}]);
emit({full: f.encode(doc), updates});
''')
        assert isinstance(producer.value['full'], bytes)
        assert producer.value['updates'] and all(isinstance(b, bytes) for b in producer.value['updates'])
        for stream in ([producer.value['full']], producer.value['updates']):
            result = run_js(UPDATE_JS + f'const f = updateFamily({version});\n' + r'''
const doc = new Y.Doc();
doc.get('source', 'Panel');
for (const bytes of input) f.apply(doc, bytes);
emit({tree: doc.get('source', 'Panel').toDeltaDeep().toJSON(),
  notes: doc.get('notes').toDeltaDeep().toJSON()});
''', input=stream).value
            assert_semantic_equal(decode_delta(result['tree']), _expected_tree())
            assert_semantic_equal(decode_delta(result['notes']), {
                'name': None, 'attrs': {'ready': True, 'detail': {
                    'name':'Metadata', 'attrs':{'revision':6, 'nested': {
                        'name':'Inner', 'attrs':{},
                        'positions':[('embed',False,{}),('embed',{'value':19},{})]}},
                    'positions':text_positions('nested attribute',{'ink':'violet'})}},
                'positions': [('embed', 'memo', {}), ('embed', 23, {})]})


def test_f08_t02():
    for version in (1, 2):
        prefix = UPDATE_JS + f'const f = updateFamily({version});\n'
        initial = run_js(prefix + r'''
const seed = new Y.Doc(); seed.get('items').insert(0, ['anchor', 'remove']);
emit(f.encode(seed));
''').value
        # Disconnected authors share bytes only, never an allocator or live object.
        authors = [run_js(prefix + r'''
const d = new Y.Doc(); f.apply(d, input.seed);
const updates = captureUpdates(d, f), i = input.actor;
d.get('items').insert(1, [`p${i}`, `q${i}`]);
d.get('items').setAttr(`key${i}`, i + 10);
if (i === 0) d.get('items').delete(3, 1);
emit({updates, state: f.encode(d)});
''', input={'seed': initial, 'actor': i}).value for i in range(3)]
        all_updates = [u for author in authors for u in author['updates']]
        result = []
        for i in range(5):
            schedule = (list(reversed(all_updates)) if i % 2 else
                        all_updates[i:] + all_updates[:i])
            result.append(run_js(prefix + r'''
const d = new Y.Doc();
if (input.local !== null) f.apply(d, input.local);
f.apply(d, input.seed);
for (const u of input.schedule) f.apply(d, u);
emit({items: d.get('items').toArray(), attrs: d.get('items').getAttrs()});
''', input={'seed': initial, 'local': authors[i]['state'] if i < 3 else None,
             'schedule': schedule + list(reversed(schedule))}).value)
        assert all(state == result[0] for state in result)
        items = result[0]['items']
        assert sorted(items) == sorted(['anchor', 'p0', 'q0', 'p1', 'q1', 'p2', 'q2'])
        assert items[0] == 'anchor'
        for i in range(3):
            assert items.index(f'p{i}') < items.index(f'q{i}')
        assert result[0]['attrs'] == {'key0': 10, 'key1': 11, 'key2': 12}


def test_f08_t03():
    for version in (1, 2):
        result = run_js(UPDATE_JS + f'const f = updateFamily({version});\n' + r'''
const seed = new Y.Doc(); seed.get().insert(0, ['left', 'right']);
seed.get('survivor').insert(0, 'base');
const initial = f.encode(seed), peers = [new Y.Doc(), new Y.Doc(), new Y.Doc()];
peers.forEach(d => f.apply(d, initial));
const updates = peers.map(d => captureUpdates(d, f));
peers.forEach((d, i) => {d.get().insert(1, [`a${i}`, `b${i}`, `c${i}`]);
 d.get().setAttr('conflict', ['red', 'blue', 'green'][i]);
 d.get().setAttr(`own${i}`, i);
 d.get('survivor').insert(4, String(i));});
const all = updates.flat().slice();
peers.forEach((d, i) => {for (const bytes of (i % 2 ? all.slice().reverse() : all)) f.apply(d, bytes);});
emit(peers.map(d => ({items: d.get().toArray(), attrs: d.get().getAttrs(),
  survivor: d.get('survivor').toString()})));
''').value
        assert all(state == result[0] for state in result)
        state = result[0]
        assert sorted(state['items']) == sorted(['left', 'right'] + [f'{c}{i}' for i in range(3) for c in 'abc'])
        assert state['items'][0] == 'left' and state['items'][-1] == 'right'
        for i in range(3):
            assert state['items'].index(f'a{i}') < state['items'].index(f'b{i}') < state['items'].index(f'c{i}')
            assert state['attrs'][f'own{i}'] == i
        assert state['attrs']['conflict'] in ('red', 'blue', 'green')
        assert state['survivor'].startswith('base')
        assert sorted(state['survivor'][4:]) == ['0', '1', '2']


def test_f08_t04():
    for version in (1, 2):
        result = run_js(UPDATE_JS + f'const f = updateFamily({version});\n' + r'''
const source = new Y.Doc(), stream = captureUpdates(source, f);
source.get().insert(0, 'abcd');
source.get().insert(4, 'XY');
source.get().delete(1, 2);
// Both a dependent insertion and a deletion arrive without their history.
const recipient = new Y.Doc(); f.apply(recipient, stream[1]); f.apply(recipient, stream[2]);
const forwarded = new Y.Doc(); f.apply(forwarded, f.encode(recipient));
const before = [recipient, forwarded].map(d => d.get().toString());
for (const d of [recipient, forwarded]) f.apply(d, stream[0]);
emit({before, after: [recipient, forwarded].map(d => d.get().toString()), source: source.get().toString()});
''').value
        assert result == {'before': ['', ''], 'after': ['adXY', 'adXY'], 'source': 'adXY'}


def test_f08_t05():
    for version in (1, 2):
        result = run_js(UPDATE_JS + f'const f = updateFamily({version});\n' + r'''
const source = new Y.Doc(), target = new Y.Doc(), stream = captureUpdates(source, f);
source.get().insert(0, 'abcdef');
f.apply(target, f.encode(source));
const progress = Y.encodeStateVector(target);
const known = Array.from(Y.decodeStateVector(progress), ([client, clock]) => ({client, clock}));
source.get().insert(6, 'XY');
source.get().delete(1, 2);
target.get('own').insert(0, 'private');
const diff = f.encode(source, progress);
const coverage = readUpdateCoverage(diff, f);
f.apply(target, diff);
// A deletion-only synchronization after the recipient already knows insertions.
const nextProgress = Y.encodeStateVector(target);
source.get().delete(0, 1);
const deletion = f.encode(source, nextProgress);
const deletionCoverage = readUpdateCoverage(deletion, f);
f.apply(target, deletion);
emit({known, coverage, deletionCoverage, edits: stream.map(bytes => readUpdateCoverage(bytes, f)),
  text: target.get().toString(), own: target.get('own').toString()});
''').value
        initial, added, removed, removed_again = result['edits']
        initial_ids = coverage_ids(initial['inserts'])
        added_ids = coverage_ids(added['inserts'])
        removed_ids = coverage_ids(removed['deletes'])
        removed_again_ids = coverage_ids(removed_again['deletes'])
        assert initial_ids and added_ids and removed_ids and removed_again_ids
        assert initial_ids.isdisjoint(added_ids)
        assert removed_ids | removed_again_ids <= initial_ids
        # FP-08.01: these transactions remove disjoint still-live content.
        assert removed_ids.isdisjoint(removed_again_ids)
        # Identity coordinates come from the edits, not from visible text offsets.
        assert {r['client']: r['clock'] for r in result['known']} == coverage_progress(initial['inserts'])
        assert coverage_ids(result['coverage']['inserts']) == added_ids
        assert coverage_ids(result['coverage']['deletes']) == removed_ids
        assert coverage_ids(result['deletionCoverage']['inserts']) == set()
        assert coverage_ids(result['deletionCoverage']['deletes']) == removed_ids | removed_again_ids
        assert result['text'] == 'defXY' and result['own'] == 'private'


def test_f08_t06():
    for version in (1, 2):
        result = run_js(UPDATE_JS + f'const f = updateFamily({version});\n' + r'''
const source = new Y.Doc(); source.get().insert(0, 'remote');
const target = new Y.Doc(), root = target.get(), origin = {connection: 1}, events = [];
root.observe((event, transaction) => events.push({same: transaction.origin === origin,
  local: transaction.local, delta: event.delta.toJSON()}));
const bytes = f.encode(source); f.apply(target, bytes, origin);
const first = root.toString(), remote = events.splice(0);
f.apply(target, bytes, origin);
const duplicate = root.toString(), repeated = events.splice(0);
root.insert(6, '!');
emit({first, duplicate, remote, repeated, local: events, final: root.toString()});
''').value
        assert result['first'] == result['duplicate'] == 'remote'
        assert len(result['remote']) == 1
        assert result['remote'][0]['same'] is True
        assert result['remote'][0]['local'] is False
        assert event_content_counts(result['remote'][0]['delta']) == (6, 0)
        assert all(event_content_counts(e['delta']) == (0, 0) for e in result['repeated'])
        assert len(result['local']) == 1 and result['local'][0]['local'] is True
        assert event_content_counts(result['local'][0]['delta']) == (1, 0)
        assert result['final'] == 'remote!'
