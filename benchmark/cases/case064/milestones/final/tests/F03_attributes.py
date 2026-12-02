# feature: F03
"""Keyed shared attributes and live nested attribute values."""

import secrets

from _helpers import UNDEFINED, run_js


def test_f03_t01():
    values = {"caption": "field text", "ratio": -23.75, "enabled": True,
              "disabled": False, "empty": None, "unset": UNDEFINED,
              "record": {"inner": {"count": 8}, "tags": ["a", None]},
              "list": [19, "entry", False], "binary": bytes([0, 213, 255, 38])}
    # Vary the caller's key namespace and dictionary width, retaining the
    # fixed examples that independently exercise each supported value kind.
    namespace = secrets.token_hex(8)
    values.update({f"{namespace}/field-{i}": {"index": i, "token": secrets.token_hex(5)}
                   for i in range(18 + secrets.randbelow(17))})
    result = run_js(r"""
const root = new Y.Doc().get();
root.insert(0, [61, 24, 83]);
for (const [key, value] of Object.entries(input)) root.setAttr(key, value);
root.setAttr('nested', new Y.Node());
root.getAttr('nested').insert(0, [47, 12]);
const project = value => value instanceof Y.Node ? {nested: value.toArray()} : value;
const read = () => ({
  individual: Object.fromEntries([...Object.keys(input), 'nested'].map(
    key => [key, project(root.getAttr(key))])),
  all: Object.fromEntries(Object.entries(root.getAttrs()).map(
    ([key, value]) => [key, project(value)])),
  children: root.toArray()
});
const before = read();
root.setAttr('caption', {replacement: [52, null]});
root.setAttr('ratio', 'new value');
emit({before, after: read()});
""", input=values).value
    expected = dict(values, nested={"nested": [47, 12]})
    for phase in ("before", "after"):
        if phase == "after":
            expected = dict(expected, caption={"replacement": [52, None]}, ratio="new value")
        assert result[phase]["individual"] == expected
        assert result[phase]["all"] == expected
        for carrier in ("individual", "all"):
            assert result[phase][carrier]["enabled"] is True
            assert result[phase][carrier]["disabled"] is False
            assert result[phase][carrier]["unset"] is UNDEFINED
        assert result[phase]["children"] == [61, 24, 83]


def test_f03_t02():
    result = run_js(r"""
const root = new Y.Doc().get();
const read = () => {
  const visits = [];
  root.forEachAttr((value, key) => visits.push([key, value]));
  return {size: root.attrSize, keys: [...root.attrKeys()],
    values: [...root.attrValues()], pairs: [...root.attrEntries()], visits,
    lookups: input.keys.map(key => root.getAttr(key)),
    membership: input.keys.map(key => root.hasAttr(key))};
};
const initial = read();
for (const [key, value] of Object.entries(input.values)) root.setAttr(key, value);
const populated = read();
root.deleteAttr('retired');
root.setAttr('count', 29);
emit({initial, populated, current: read()});
""", input={"keys": ["count", "nil", "void", "off", "repeat", "retired", "missing"],
              "values": {"count": 17, "nil": None, "void": UNDEFINED,
                         "off": False, "repeat": 17, "retired": "old"}}).value
    phases = [{}, {"count": 17, "nil": None, "void": UNDEFINED,
                   "off": False, "repeat": 17, "retired": "old"},
              {"count": 29, "nil": None, "void": UNDEFINED,
               "off": False, "repeat": 17}]
    keys = ["count", "nil", "void", "off", "repeat", "retired", "missing"]
    for phase, expected in zip(("initial", "populated", "current"), phases):
        observed = result[phase]
        assert observed["size"] == len(expected)
        assert sorted(observed["keys"]) == sorted(expected)
        assert sorted(observed["values"], key=repr) == sorted(expected.values(), key=repr)
        for traversal in ("pairs", "visits"):
            # Keep multiplicity: converting directly to a dict would hide repeated visits.
            assert sorted(observed[traversal], key=lambda pair: pair[0]) == sorted(
                [[key, value] for key, value in expected.items()], key=lambda pair: pair[0])
            for key, value in observed[traversal]:
                if key == "off":
                    assert value is False
                if key == "void":
                    assert value is UNDEFINED
        assert observed["lookups"] == [expected.get(key, UNDEFINED) for key in keys]
        assert observed["membership"] == [key in expected for key in keys]
        assert all(type(value) is bool for value in observed["membership"])
        if expected:
            assert observed["lookups"][3] is False
            assert observed["lookups"][2] is UNDEFINED
            assert any(value is False for value in observed["values"])


def test_f03_t03():
    result = run_js(r"""
const root = new Y.Doc().get();
root.insert(0, [93, 28, 54]);
root.setAttr('first', 21);
root.setAttr('second', null);
root.setAttr('third', false);
const read = () => ({attrs: root.getAttrs(), size: root.attrSize,
  membership: ['first', 'second', 'third', 'never'].map(key => root.hasAttr(key)),
  removed: root.getAttr('first'), children: root.toArray()});
const before = read();
root.deleteAttr('first');
const deleted = read();
root.deleteAttr('first');
root.deleteAttr('never');
const absentDeletion = read();
root.clearAttrs();
const cleared = read();
root.clearAttrs();
emit({before, deleted, absentDeletion, cleared, clearedAgain: read()});
""").value
    assert result["before"] == {"attrs": {"first": 21, "second": None, "third": False},
                                "size": 3, "membership": [True, True, True, False],
                                "removed": 21, "children": [93, 28, 54]}
    after_delete = {"attrs": {"second": None, "third": False}, "size": 2,
                    "membership": [False, True, True, False],
                    "removed": UNDEFINED, "children": [93, 28, 54]}
    assert result["deleted"] == after_delete
    assert result["absentDeletion"] == after_delete
    empty = {"attrs": {}, "size": 0, "membership": [False] * 4,
             "removed": UNDEFINED, "children": [93, 28, 54]}
    assert result["cleared"] == empty
    assert result["clearedAgain"] == empty


def test_f03_t04():
    result = run_js(r"""
const root = new Y.Doc().get();
root.insert(0, [72, 36]);
root.setAttr('label', 'outer');
root.setAttr('draft', new Y.Node('section'));
root.setAttr('aside', new Y.Node('note'));
const draft = root.getAttr('draft');
const aside = root.getAttr('aside');
draft.insert(0, 'blue');
draft.setAttr('version', 3);
aside.insert(0, 'quiet');
aside.setAttr('folded', false);
const read = () => ({draft: {text: root.getAttr('draft').toArray().join(''),
                              attrs: root.getAttr('draft').getAttrs()},
                     aside: {text: root.getAttr('aside').toArray().join(''),
                              attrs: root.getAttr('aside').getAttrs()},
                     label: root.getAttr('label'), children: root.toArray()});
const before = read();
root.getAttr('draft').insert(4, ' sky');
root.getAttr('draft').setAttr('version', 4);
const afterDraft = read();
aside.delete(0, 1);
aside.setAttr('folded', true);
emit({parents: [draft.parent === root, aside.parent === root], before, afterDraft,
      final: read(), heldDraft: {text: draft.toArray().join(''), version: draft.getAttr('version')}});
""").value
    assert result["parents"] == [True, True]
    base = {"draft": {"text": "blue", "attrs": {"version": 3}},
            "aside": {"text": "quiet", "attrs": {"folded": False}},
            "label": "outer", "children": [72, 36]}
    assert result["before"] == base
    changed = dict(base, draft={"text": "blue sky", "attrs": {"version": 4}})
    assert result["afterDraft"] == changed
    assert result["final"] == dict(changed, aside={"text": "uiet", "attrs": {"folded": True}})
    assert result["heldDraft"] == {"text": "blue sky", "version": 4}
