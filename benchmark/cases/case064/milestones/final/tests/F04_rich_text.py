# feature: F04
"""Rich text editing, formatting, and embedded content."""

import secrets

from _helpers import run_js
from F04_helpers import rich_positions, text_positions


def test_f04_t01():
    result = run_js(r"""
const root = new Y.Doc().get();
const read = () => ({text: root.toString(), length: root.length});
root.insert(0, 'A\u{1F680}BC\nD');
const initial = read();
root.insert(3, 'xy');
const interior = read();
root.delete(1, 2);
const removedPair = read();
root.insert(0, '\u{1F642}');
root.insert(root.length, '!');
const ends = read();
root.delete(3, 3);
emit({initial, interior, removedPair, ends, final: read()});
""").value
    assert result == {
        "initial": {"text": "A🚀BC\nD", "length": 7},
        "interior": {"text": "A🚀xyBC\nD", "length": 9},
        "removedPair": {"text": "AxyBC\nD", "length": 7},
        "ends": {"text": "🙂AxyBC\nD!", "length": 10},
        "final": {"text": "🙂AC\nD!", "length": 7},
    }


def test_f04_t02():
    result = run_js(r"""
const root = new Y.Doc().get();
const read = () => root.toDelta().toJSON();
root.insert(0, 'wxyz', {tone: 'warm', strong: true});
const initial = read();
root.insert(2, 'UV');
const interior = read();
root.insert(0, 'L');
root.insert(root.length, 'R');
const edges = read();
root.insert(4, '!', {tone: 'cool', emphasis: false});
emit({initial, interior, edges, final: read()});
""").value
    warm = {"tone": "warm", "strong": True}
    assert rich_positions(result["initial"]) == text_positions("wxyz", warm)
    interior = text_positions("wx", warm) + text_positions("UV") + text_positions("yz", warm)
    assert rich_positions(result["interior"]) == interior
    assert rich_positions(result["edges"]) == text_positions("L") + interior + text_positions("R")
    final = (text_positions("L") + text_positions("wx", warm) + text_positions("U")
             + text_positions("!", {"tone": "cool", "emphasis": False})
             + text_positions("V") + text_positions("yz", warm) + text_positions("R"))
    observed = rich_positions(result["final"])
    assert observed == final
    assert observed[4][2]["emphasis"] is False


def test_f04_t03():
    extra = {"style/" + secrets.token_hex(8): secrets.token_hex(6)
             for _ in range(3)}
    result = run_js(r"""
const root = new Y.Doc().get();
root.insert(0, 'ab\ncdef', {...input, tone: 'warm', strong: true});
const read = () => ({text: root.toString(), state: root.toDelta().toJSON()});
root.format(1, 5, {tone: 'cool'});
const changed = read();
root.format(2, 3, {strong: null});
const removed = read();
root.format(3, 3, {tone: false});
const falsy = read();
root.format(4, 1, {tone: null});
emit({changed, removed, falsy, final: read()});
""", input=extra).value
    warm = dict(extra, tone="warm", strong=True)
    cool = dict(extra, tone="cool", strong=True)
    expected = (text_positions("a", warm) + text_positions("b\ncde", cool)
                + text_positions("f", warm))
    assert rich_positions(result["changed"]["state"]) == expected
    expected = (text_positions("a", warm) + text_positions("b", cool)
                + text_positions("\ncd", dict(extra, tone="cool"))
                + text_positions("e", cool) + text_positions("f", warm))
    assert rich_positions(result["removed"]["state"]) == expected
    expected = (text_positions("a", warm) + text_positions("b", cool)
                + text_positions("\n", dict(extra, tone="cool"))
                + text_positions("cd", dict(extra, tone=False))
                + text_positions("e", dict(extra, tone=False, strong=True))
                + text_positions("f", warm))
    observed = rich_positions(result["falsy"]["state"])
    assert observed == expected
    assert all(observed[i][2]["tone"] is False for i in (3, 4, 5))
    expected[4] = ("text", ord("d"), extra)
    assert rich_positions(result["final"]["state"]) == expected
    for snapshot in result.values():
        assert snapshot["text"] == "ab\ncdef"


def test_f04_t04():
    result = run_js(r"""
import * as delta from 'lib0/delta';
const root = new Y.Doc().get();
root.insert(0, 'ab', {face: 'body'});
root.insert(1, [{image: 'local', size: [3, 5]}, 'literal'], {align: 'center'});
const child = new Y.Node();
root.applyDelta(delta.create().retain(3).insert([child], {role: 'note'}).done());
child.insert(0, 'inner', {ink: 'blue'});
const read = () => ({length: root.length, state: root.toDeltaDeep().toJSON()});
const mixed = read();
root.insert(4, 'Z', {face: 'caption'});
const inserted = read();
root.delete(1, 2);
const removed = read();
child.insert(5, '!');
emit({mixed, inserted, removed, final: read()});
""").value
    node = ("node", text_positions("inner", {"ink": "blue"}), {"role": "note"})
    mixed = (text_positions("a", {"face": "body"})
             + [("embed", {"image": "local", "size": [3, 5]}, {"align": "center"}),
                ("embed", "literal", {"align": "center"}), node]
             + text_positions("b", {"face": "body"}))
    inserted = mixed[:4] + text_positions("Z", {"face": "caption"}) + mixed[4:]
    removed = inserted[:1] + inserted[3:]
    final = removed.copy()
    final[1] = ("node", text_positions("inner", {"ink": "blue"}) + text_positions("!"),
                {"role": "note"})
    for label, expected, length in [("mixed", mixed, 5), ("inserted", inserted, 6),
                                    ("removed", removed, 4), ("final", final, 4)]:
        assert result[label]["length"] == length
        assert rich_positions(result[label]["state"]) == expected


def test_f04_t05():
    result = run_js(r"""
const doc = new Y.Doc();
const attempt = (key, length) => {
  const root = doc.get(key);
  root.insert(0, 'pqrs');
  let threw = false;
  try { root.format(1, length, {mark: 'selected'}); }
  catch (error) { threw = true; }
  return {threw, state: root.toDelta().toJSON()};
};
emit({valid: attempt('valid', 3), beyond: attempt('beyond', 4)});
""").value
    assert result["valid"]["threw"] is False
    assert rich_positions(result["valid"]["state"]) == (
        text_positions("p") + text_positions("qrs", {"mark": "selected"}))
    # Refusal is synchronous throwing. Neither error prose nor rollback is promised.
    assert result["beyond"]["threw"] is True
