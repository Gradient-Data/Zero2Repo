# feature: F01
"""Shared document roots and public lifecycle observations."""

from _helpers import run_js


def test_f01_t01():
    result = run_js(r"""
const doc = new Y.Doc();
const left = doc.get(input.keys[0]);
const right = doc.get(input.keys[1]);
const initial = [left.toArray(), right.toArray()];
left.insert(0, input.left);
const leftAgain = doc.get(input.keys[0]);
const afterLeft = [leftAgain.toArray(), right.toArray()];
right.insert(0, input.right);
const other = new Y.Doc();
const otherRoots = input.keys.map(key => other.get(key));
const otherInitial = otherRoots.map(root => root.toArray());
otherRoots[0].insert(0, input.right);
otherRoots[1].insert(0, input.left);
emit({otherInitial, independent: otherRoots[0] !== left && otherRoots[1] !== right,
      otherFinal: otherRoots.map(root => root.toArray()), initial, same: left === leftAgain, distinct: left !== right,
      afterLeft, final: input.keys.map(key => doc.get(key).toArray())});
""", input={"keys": ["draft/root", "reference-root"],
              "left": [17, 29], "right": [43]}).value
    assert result["otherInitial"] == [[], []]
    assert result["independent"] is True
    assert result["otherFinal"] == [[43], [17, 29]]
    assert result["initial"] == [[], []]
    assert result["same"] is True
    assert result["distinct"] is True
    assert result["afterLeft"] == [[17, 29], []]
    assert result["final"] == [[17, 29], [43]]


def test_f01_t02():
    result = run_js(r"""
const doc = new Y.Doc();
const omitted = doc.get();
const initialName = omitted.name;
omitted.insert(0, input.defaultContent);
const empty = doc.get('');
const named = doc.get(input.key, input.name);
const initialNamedContent = named.toArray();
named.insert(0, input.namedContent);
const renamed = doc.get(input.key, input.otherName);
const plainAccess = doc.get(input.key);
const stillNameless = doc.get('', input.otherName);
emit({alias: omitted === empty && empty === stillNameless,
      initialName, defaultName: stillNameless.name,
      defaultContent: empty.toArray(), initialNamedContent,
      namedIdentity: named === renamed && named === plainAccess,
      name: plainAccess.name, namedContent: renamed.toArray()});
""", input={"key": "section-key", "name": "article", "otherName": "aside",
              "defaultContent": [7, 11], "namedContent": [31, 37]}).value
    assert result["alias"] is True
    assert result["initialName"] is None
    assert result["defaultName"] is None
    assert result["defaultContent"] == [7, 11]
    assert result["initialNamedContent"] == []
    assert result["namedIdentity"] is True
    assert result["name"] == "article"
    assert result["namedContent"] == [31, 37]


def test_f01_t03():
    result = run_js(r"""
const doc = new Y.Doc();
const roots = [doc.get('main'), doc.get('auxiliary')];
const channels = ['update', 'updateV2', 'beforeAllTransactions',
  'beforeTransaction', 'beforeObserverCalls', 'afterTransaction',
  'afterTransactionCleanup', 'afterAllTransactions'];
const calls = Object.fromEntries(channels.map(channel => [channel, 0]));
for (const channel of channels) doc.on(channel, () => { calls[channel]++; });
let docDestroyed = 0;
const rootDestroyed = [0, 0];
doc.on('destroy', () => { docDestroyed++; });
roots.forEach((root, i) => root.on('destroy', () => { rootDestroyed[i]++; }));
const initialStatus = doc.isDestroyed;
roots[0].insert(0, [5]);
roots[1].insert(0, [13]);
const baseline = {...calls};
const before = roots.map(root => root.toArray());
doc.destroy();
const atDestroy = {...calls};
const lifecycle = {status: doc.isDestroyed, docDestroyed,
                   rootDestroyed: [...rootDestroyed]};
// A real local edit after teardown demonstrates silence on an active path.
roots[0].insert(1, [19]);
roots[1].insert(1, [23]);
emit({initialStatus, baseline, before, lifecycle, atDestroy,
      after: {...calls}, content: roots.map(root => root.toArray()),
      finalDestruction: {docDestroyed, rootDestroyed}});
""").value
    assert result["initialStatus"] is False
    assert result["before"] == [[5], [13]]
    for channel, count in result["baseline"].items():
        assert count > 0, f"Listener baseline was not live: {channel}"
    assert result["lifecycle"] == {
        "status": True, "docDestroyed": 1, "rootDestroyed": [1, 1]
    }
    assert result["after"] == result["atDestroy"]
    assert result["content"] == [[5, 19], [13, 23]]
    assert result["finalDestruction"] == {"docDestroyed": 1, "rootDestroyed": [1, 1]}
