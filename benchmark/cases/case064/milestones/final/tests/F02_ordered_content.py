# feature: F02
"""Ordered shared children, ranges, and nested ownership."""

import random
import secrets

from _helpers import UNDEFINED, run_js


def test_f02_t01():
    result = run_js(r"""
const root = new Y.Doc().get();
root.insert(0, [71, 19]);
const child = new Y.Node();
root.insert(1, [...input, child]);
child.insert(0, [63, 27]);
const read = () => root.toArray().map(v =>
  v instanceof Y.Node ? {nested: v.toArray()} : v);
const middle = read();
root.insert(0, [82]);
const beginning = read();
root.insert(root.length, [46]);
const end = read();
root.unshift([94, 38]);
const prepended = read();
root.push([53, 16]);
emit({middle, beginning, end, prepended, final: read()});
""", input=["child text", -12.5, True, False, None,
              {"kind": "record", "payload": [5, None]}, [9, "inner"],
              bytes([0, 255, 41])]).value
    middle = [71, "child text", -12.5, True, False, None,
              {"kind": "record", "payload": [5, None]}, [9, "inner"],
              bytes([0, 255, 41]), {"nested": [63, 27]}, 19]
    assert result["middle"] == middle
    assert result["middle"][3] is True
    assert result["middle"][4] is False
    assert result["beginning"] == [82] + middle
    assert result["end"] == [82] + middle + [46]
    assert result["prepended"] == [94, 38, 82] + middle + [46]
    assert result["final"] == [94, 38, 82] + middle + [46, 53, 16]


def test_f02_t02():
    result = run_js(r"""
const root = new Y.Doc().get();
root.insert(0, [14, 39, 8, 52]);
root.delete(1);
root.insert(2, [23, 6]);
const visits = [];
root.forEach((value, index) => visits.push([index, value]));
emit({length: root.length,
      indexed: [root.get(0), root.get(1), root.get(2), root.get(3), root.get(4)],
      absent: root.get(5), farAbsent: root.get(20),
      all: root.toArray(), range: root.slice(1, 4),
      mapped: root.map((value, index) => value * 3 + index), visits});
""").value
    assert result["length"] == 5
    assert result["indexed"] == [14, 8, 23, 6, 52]
    assert result["absent"] is UNDEFINED
    assert result["farAbsent"] is UNDEFINED
    assert result["all"] == [14, 8, 23, 6, 52]
    assert result["range"] == [8, 23, 6]
    assert result["mapped"] == [42, 25, 71, 21, 160]
    assert result["visits"] == [[0, 14], [1, 8], [2, 23], [3, 6], [4, 52]]


    # A bounded caller-generated trace exercises current reads after fragmented
    # edits, and supplies a different transformation from the literal example.
    # The seed is included in assertion diagnostics for exact reproduction.
    seed = secrets.randbits(128)
    rng = random.Random(seed)
    model = [rng.randrange(-100000, 100000) for _ in range(37)]
    initial = model.copy()
    factor, offset = rng.randrange(7, 32), rng.randrange(-80, 81)
    edits, expected = [], []
    for step in range(24):
        kind = ('insert', 'delete', 'push', 'unshift')[step % 4]
        index = rng.randrange(len(model) + 1)
        values = [rng.randrange(-100000, 100000) for _ in range(rng.randrange(2, 10))]
        count = rng.randrange(min(7, len(model)-index) + 1)
        if kind == 'insert':
            model[index:index] = values
        elif kind == 'push':
            model.extend(values)
        elif kind == 'unshift':
            model[:0] = values
        else:
            del model[index:index+count]
        start = rng.randrange(len(model)+1)
        end = rng.randrange(start, len(model)+1)
        edits.append({'kind':kind, 'index':index, 'values':values, 'count':count,
                      'start':start, 'end':end})
        expected.append({'length':len(model), 'all':model.copy(),
                         'indexed':model.copy()+[UNDEFINED], 'range':model[start:end],
                         'mapped':[v*factor+i+offset for i,v in enumerate(model)],
                         'visits':[[i,v] for i,v in enumerate(model)]})
    observed = run_js(r'''
const root = new Y.Doc().get(); root.insert(0,input.initial);
const observations = [];
for (const edit of input.edits) {
  if (edit.kind === 'insert') root.insert(edit.index,edit.values);
  else if (edit.kind === 'delete') root.delete(edit.index,edit.count);
  else if (edit.kind === 'push') root.push(edit.values);
  else root.unshift(edit.values);
  const visits = [];
  root.forEach((value,index)=>visits.push([index,value]));
  observations.push({length:root.length,all:root.toArray(),
    indexed:Array.from({length:root.length+1},(_,index)=>root.get(index)),
    range:root.slice(edit.start,edit.end),
    mapped:root.map((value,index)=>value*input.factor+index+input.offset),visits});
}
emit(observations);
''', input={'initial':initial, 'edits':edits, 'factor':factor, 'offset':offset}).value
    assert observed == expected, {'seed':seed,'observed':observed,'expected':expected}


def test_f02_t03():
    result = run_js(r"""
const root = new Y.Doc().get();
root.insert(0, [31, 12, 48, 7, 65, 24]);
emit({all: root.slice(), omittedEnd: root.slice(2),
      omittedStart: root.slice(undefined, 3), interior: root.slice(1, 4),
      negativeStart: root.slice(-3), negativeEnd: root.slice(1, -2),
      bothNegative: root.slice(-5, -1), empty: root.slice(3, 3)});
""").value
    assert result == {"all": [31, 12, 48, 7, 65, 24],
                      "omittedEnd": [48, 7, 65, 24],
                      "omittedStart": [31, 12, 48], "interior": [12, 48, 7],
                      "negativeStart": [7, 65, 24], "negativeEnd": [12, 48, 7],
                      "bothNegative": [12, 48, 7, 65], "empty": []}


def test_f02_t04():
    result = run_js(r"""
const root = new Y.Doc().get();
root.insert(0, [41, 9, 32, 76, 18, 55]);
root.delete(1, 2);
const range = root.toArray();
root.delete(2);
const omitted = root.toArray();
root.delete(1, 0);
const zeroInterior = root.toArray();
root.delete(root.length, 0);
emit({range, omitted, zeroInterior, zeroEnd: root.toArray()});
""").value
    assert result == {"range": [41, 76, 18, 55], "omitted": [41, 76, 55],
                      "zeroInterior": [41, 76, 55], "zeroEnd": [41, 76, 55]}


def test_f02_t05():
    result = run_js(r"""
const doc = new Y.Doc();
const attempt = index => {
  const root = doc.get('gap-' + index);
  root.insert(0, [26, 73]);
  let threw = false;
  try { root.insert(index, [44, 11]); }
  catch (error) { threw = true; }
  return {threw, content: root.toArray()};
};
emit({atEnd: attempt(2), beyond: attempt(3)});
""").value
    assert result["atEnd"] == {"threw": False, "content": [26, 73, 44, 11]}
    # The failure carrier is a thrown exception; its wording and rollback are free.
    assert result["beyond"]["threw"] is True


def test_f02_t06():
    result = run_js(r"""
const root = new Y.Doc().get();
root.insert(0, [new Y.Node(), new Y.Node()]);
root.get(0).insert(0, [62, 15]);
root.get(1).insert(0, [87, 34]);
const before = root.toArray().map(child => child.toArray());
root.get(0).insert(1, [49]);
root.get(0).delete(0);
const afterFirst = root.toArray().map(child => child.toArray());
root.get(1).push([91]);
emit({rootParent: root.parent,
      parents: [root.get(0).parent === root, root.get(1).parent === root],
      before, afterFirst, final: root.toArray().map(child => child.toArray())});
""").value
    assert result["rootParent"] is None
    assert result["parents"] == [True, True]
    assert result["before"] == [[62, 15], [87, 34]]
    assert result["afterFirst"] == [[49, 15], [87, 34]]
    assert result["final"] == [[49, 15], [87, 34, 91]]
