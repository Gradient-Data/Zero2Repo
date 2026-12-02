# feature: F17
"""Independent references, replication, load requests and subdocument release."""

from _helpers import run_js
from F08_helpers import UPDATE_JS
from F17_helpers import SUBDOC_JS


def test_f17_t01():
    result = run_js(SUBDOC_JS + r'''
const parent = new Y.Doc();
const root = parent.get('refs');
const refs = [new Y.Doc({guid: 'shared'}), new Y.Doc({guid: 'shared'}),
              new Y.Doc({guid: 'other'})];
root.insert(0, [refs[0], refs[2]]);
root.setAttr('branch', refs[1]);
refs.forEach((doc, i) => doc.get('body').insert(0, ['body-' + i]));
emit({slots: [root.get(0) === refs[0], root.getAttr('branch') === refs[1],
              root.get(1) === refs[2]], membership: f17Membership(parent, refs),
  guids: Array.from(parent.getSubdocGuids()).sort(),
  bodies: refs.map(doc => doc.get('body').toArray()),
  parentLength: root.length});
''').value
    assert result == {'slots': [True] * 3,
                      'membership': {'size': 3, 'members': [True] * 3},
                      'guids': ['other', 'shared'],
                      'bodies': [['body-0'], ['body-1'], ['body-2']],
                      'parentLength': 2}


def test_f17_t02():
    result = run_js(UPDATE_JS + r'''
const outcomes = [];
for (const version of [1, 2]) {
  const family = updateFamily(version);
  const parent = new Y.Doc();
  const child = new Y.Doc({guid: 'manuscript', meta: {title: 'notes', tags: [3, 'x']},
                           autoLoad: true});
  child.get('body').insert(0, ['draft', {revision: 4}]);
  parent.get('refs').setAttr('chapter', child);
  const peer = new Y.Doc();
  family.apply(peer, family.encode(parent));
  const remote = peer.get('refs').getAttr('chapter');
  const before = remote.get('body').toArray();
  family.apply(remote, family.encode(child));
  const after = remote.get('body').toArray();
  remote.get('body').insert(2, ['peer edit']);
  const sourceBefore = child.get('body').toArray();
  family.apply(child, family.encode(remote));
  outcomes.push({distinct: remote !== child, guid: remote.guid, meta: remote.meta,
    autoLoad: remote.autoLoad, before, after, sourceBefore,
    sourceAfter: child.get('body').toArray()});
}
emit(outcomes);
''').value
    expected = {'distinct': True, 'guid': 'manuscript',
                'meta': {'title': 'notes', 'tags': [3, 'x']}, 'autoLoad': True,
                'before': [], 'after': ['draft', {'revision': 4}],
                'sourceBefore': ['draft', {'revision': 4}],
                'sourceAfter': ['draft', {'revision': 4}, 'peer edit']}
    assert result == [expected, expected]


def test_f17_t03():
    result = run_js(SUBDOC_JS + r'''
const parent = new Y.Doc();
const events = f17RecordEvents(parent);
const child = new Y.Doc({guid: 'explicit', shouldLoad: false});
parent.get().insert(0, [child]);
const before = child.shouldLoad;
const addition = f17EventUnion(events, [child]);
const addedCount = events.length;
child.load();
const active = child.shouldLoad;
const firstCount = events.length;
child.load();
const repeatedCount = events.length;
const stillMember = f17Membership(parent, [child]);
parent.get().delete(0, 1);
emit({before, active, repeat: f17EventUnion(events.slice(firstCount, repeatedCount), [child]), stillMember, addition,
  final: f17Membership(parent, [child]),
  loading: f17EventUnion(events.slice(addedCount, firstCount), [child]),
  removal: f17EventUnion(events.slice(repeatedCount), [child])});
''').value
    assert result == {'before': False, 'active': True,
                      'repeat': {'added': [], 'removed': [], 'loaded': []},
                      'stillMember': {'size': 1, 'members': [True]},
                      'final': {'size': 0, 'members': [False]},
                      'addition': {'added': [0], 'removed': [], 'loaded': []},
                      'loading': {'added': [], 'removed': [], 'loaded': [0]},
                      'removal': {'added': [], 'removed': [0], 'loaded': []}}


def test_f17_t04():
    result = run_js(UPDATE_JS + SUBDOC_JS + r'''
const outcomes = [];
for (const version of [1, 2]) {
  const family = updateFamily(version);
  const parent = new Y.Doc();
  parent.get().insert(0, [new Y.Doc({guid: 'manual'})]);
  parent.get().setAttr('auto', new Y.Doc({guid: 'automatic', autoLoad: true}));
  const peer = new Y.Doc();
  const events = f17RecordEvents(peer);
  family.apply(peer, family.encode(parent));
  const refs = [peer.get().get(0), peer.get().getAttr('auto')];
  const received = {shouldLoad: refs.map(doc => doc.shouldLoad),
    membership: f17Membership(peer, refs), event: f17EventUnion(events, refs)};
  const receivedCount = events.length;
  parent.get().delete(0, 1);
  family.apply(peer, family.encode(parent));
  const afterChild = f17Membership(peer, refs);
  const childRemoval = f17EventUnion(events.slice(receivedCount), refs);
  const childEventCount = events.length;
  parent.get().deleteAttr('auto');
  family.apply(peer, family.encode(parent));
  outcomes.push({received, afterChild, final: f17Membership(peer, refs),
    childRemoval, attrRemoval: f17EventUnion(events.slice(childEventCount), refs)});
}
emit(outcomes);
''').value
    received_event = {'added': [0, 1], 'removed': [], 'loaded': [1]}
    expected = {'received': {'shouldLoad': [False, True],
                            'membership': {'size': 2, 'members': [True, True]},
                            'event': received_event},
                'afterChild': {'size': 1, 'members': [False, True]},
                'final': {'size': 0, 'members': [False, False]},
                'childRemoval': {'added': [], 'removed': [0], 'loaded': []},
                'attrRemoval': {'added': [], 'removed': [1], 'loaded': []}}
    assert result == [expected, expected]


def test_f17_t05():
    result = run_js(SUBDOC_JS + r'''
const outcomes = [];
for (const slot of ['child', 'attribute']) {
  const parent = new Y.Doc();
  const root = parent.get();
  const old = new Y.Doc({guid: 'reloadable', autoLoad: true});
  if (slot === 'child') root.insert(0, [old]);
  else root.setAttr('ref', old);
  const events = f17RecordEvents(parent);
  let destroyed = 0;
  old.on('destroy', () => destroyed++);
  old.destroy();
  const replacement = slot === 'child' ? root.get(0) : root.getAttr('ref');
  const before = replacement.shouldLoad;
  const membership = f17Membership(parent, [old, replacement]);
  const release = f17EventUnion(events, [old, replacement]);
  const releaseCount = events.length;
  replacement.load();
  outcomes.push({oldDestroyed: old.isDestroyed, notified: destroyed > 0,
    distinct: replacement !== old, guid: replacement.guid, before,
    active: replacement.shouldLoad, membership,
    release, loading: f17EventUnion(events.slice(releaseCount), [old, replacement])});
}
emit(outcomes);
''').value
    expected = {'oldDestroyed': True, 'notified': True, 'distinct': True,
                'guid': 'reloadable', 'before': False, 'active': True,
                'membership': {'size': 1, 'members': [False, True]},
                'release': {'added': [1], 'removed': [0], 'loaded': []},
                'loading': {'added': [], 'removed': [], 'loaded': [1]}}
    assert result == [expected, expected]
