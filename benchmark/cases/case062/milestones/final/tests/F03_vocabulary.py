# feature: F03
"""Vocabulary acceptance checks through the public C API."""
from F03_helpers import f03_probe, f03_surface


def test_members_and_direct_conformances(f03_probe):
    source = '''public struct Parcel: Readable {
 public var size: Int { get { return 17 } }
 public func move(_ distance: Int) -> Bool { return true }
 public init(size: Int) { }
 public subscript(index: Int) -> Int { return 5 }
}
public extension Parcel: Writable {
 func clear() { }
}
public enum Tone { case low, high }
'''
    observations = f03_probe(
        ("add", "Surface", source), ("snapshot",),
        ("add", "Surface", source), ("snapshot",),
    )
    expected = {
        "Surface": {"deps": frozenset(), "types": {
            "Parcel": ("STRUCT", frozenset({"Readable", "Writable"}), frozenset({
                ("PROPERTY", "size: Int"),
                ("FUNC", "move(_ distance: Int) -> Bool"),
                ("INIT", "init(size: Int)"),
                ("SUBSCRIPT", "subscript(index: Int) -> Int"),
                ("FUNC", "clear()"),
            })),
            "Tone": ("ENUM", frozenset(), frozenset({("CASE", "low"), ("CASE", "high")})),
        }},
    }
    assert observations[0] == 2
    assert observations[2] == 0
    assert f03_surface(observations[1]) == expected
    assert f03_surface(observations[3]) == expected


def test_public_type_surfaces(f03_probe):
    source = '''public struct Packet: Readable, Writable {
 public var outer: Int { get }
 public struct Header: HeaderProtocol { public func inner() -> Bool }
}
public class Channel {}
public enum Mode {}
public protocol Sink {}
public actor Worker {}
public typealias Count = Int
open class OpenChannel {}
struct Hidden {}
internal class InternalChannel {}
private enum Secret {}
fileprivate actor LocalWorker {}
'''
    added, snapshot, names = f03_probe(
        ("add", "Transport", source), ("snapshot",), ("module", "Transport"),
    )
    kinds = {"Packet": "STRUCT", "Header": "STRUCT", "Channel": "CLASS",
             "Mode": "ENUM", "Sink": "PROTOCOL", "Worker": "ACTOR",
             "Count": "TYPEALIAS", "OpenChannel": "CLASS"}
    surface = f03_surface(snapshot)
    assert set(surface) == {"Transport"}
    assert {name: record[0] for name, record in surface["Transport"]["types"].items()} == kinds
    assert surface["Transport"]["types"]["Packet"][1:] == (
        frozenset({"Readable", "Writable"}), frozenset({("PROPERTY", "outer: Int")}))
    assert surface["Transport"]["types"]["Header"][1:] == (
        frozenset({"HeaderProtocol"}), frozenset({("FUNC", "inner() -> Bool")}))
    assert added == len(kinds)
    assert names["count"] == names["named_count"] == len(kinds)
    assert len(names["names"]) == len(kinds)
    assert set(names["names"]) == set(kinds)


def test_extension_targets_and_primary_kinds(f03_probe):
    first, before, second, after, third, extended = f03_probe(
        ("add", "Overlay", "extension Remote.Foreign {}\nextension Orphan {}"),
        ("snapshot",),
        ("add", "Overlay", "public class Foreign {}\npublic enum Orphan {}"),
        ("snapshot",),
        ("add", "Overlay", "extension Foreign: Readable, Writable { func read() -> Int }\nextension Orphan {}"),
        ("snapshot",),
    )
    assert first == 2
    assert set(f03_surface(before)["Overlay"]["types"]) == {"Foreign", "Orphan"}
    assert second == 0
    assert {name: record[0] for name, record in f03_surface(after)["Overlay"]["types"].items()} == {
        "Foreign": "CLASS", "Orphan": "ENUM",
    }

    assert third == 0
    expected = f03_surface(after)
    expected["Overlay"]["types"]["Foreign"] = (
        "CLASS", frozenset({"Readable", "Writable"}), frozenset({("FUNC", "read() -> Int")}))
    assert f03_surface(extended) == expected


def test_merge_direct_types_and_absence(f03_probe):
    kinds = ["STRUCT", "CLASS", "ENUM", "PROTOCOL", "ACTOR", "TYPEALIAS"]
    commands = [("add", "Merged", "public class Anchor {}"),
                ("add", "Merged", "public class Anchor {}\npublic actor Added {}"),
                ("add", "Merged", "public class Anchor {}\npublic actor Added {}")]
    commands += [("type", "Direct", "Named" + kind, kind) for kind in kinds]
    commands += [("type", "Direct", "Named" + kind, kinds[(i + 1) % len(kinds)])
                 for i, kind in enumerate(kinds)]
    commands += [("type", "Merged", "Anchor", "ENUM"), ("snapshot",),
                 ("add", "Merged", ""), ("snapshot",), ("module", "Direct"),
                 ("module", "Missing"), ("bounds",)]
    results = f03_probe(*commands)
    assert results[:3] == [1, 1, 0]
    assert results[3:9] == [1] * 6
    assert results[9:16] == [0] * 7
    surface = f03_surface(results[16])
    assert set(surface) == {"Merged", "Direct"}
    assert {name: item[0] for name, item in surface["Merged"]["types"].items()} == {
        "Anchor": "CLASS", "Added": "ACTOR",
    }
    assert {name: item[0] for name, item in surface["Direct"]["types"].items()} == {
        "Named" + kind: kind for kind in kinds
    }
    assert results[17] == 0
    assert f03_surface(results[18]) == surface
    assert results[19]["count"] == results[19]["named_count"] == 6
    assert len(results[19]["names"]) == 6
    assert set(results[19]["names"]) == {"Named" + kind for kind in kinds}
    assert results[20] == {"count": 0, "named_count": 0, "names": None}
    assert results[21] == {"module": None, "type_module": None, "type_index": None}

    first, second, snapshot = f03_probe(
        ("type", "First", "Shared", "CLASS"),
        ("type", "Second", "Shared", "ENUM"), ("snapshot",))
    assert (first, second) == (1, 1)
    assert f03_surface(snapshot) == {
        "First": {"deps": frozenset(), "types": {"Shared": ("CLASS", frozenset(), frozenset())}},
        "Second": {"deps": frozenset(), "types": {"Shared": ("ENUM", frozenset(), frozenset())}},
    }


def test_testable_visibility_and_restore(f03_probe):
    source = '''public struct PublicType {}
open class OpenType {}
struct ImplicitInternal {}
internal actor ExplicitInternal {}
private class PrivateType {}
fileprivate enum FileType {}
'''
    untouched = '''import RemoteDependency
public class Other: Readable {
 public var amount: Int { get }
 public func read() -> Int
}
'''
    ordinary = f03_probe(("add", "Target", source), ("snapshot",))
    testable = f03_probe(("testable", "Target", source), ("snapshot",))
    assert ordinary[0] == 2
    assert {name: item[0] for name, item in f03_surface(ordinary[1])["Target"]["types"].items()} == {
        "PublicType": "STRUCT", "OpenType": "CLASS",
    }
    assert testable[0] == 4
    assert {name: item[0] for name, item in f03_surface(testable[1])["Target"]["types"].items()} == {
        "PublicType": "STRUCT", "OpenType": "CLASS",
        "ImplicitInternal": "STRUCT", "ExplicitInternal": "ACTOR",
    }
    results = f03_probe(
        ("add", "Target", source), ("add", "Neighbor", untouched),
        ("snapshot",), ("module", "Target"),
        ("testable", "Target", source), ("snapshot",),
        ("truncate", "Target", 4), ("truncate", "Target", 9),
        ("truncate", "Missing", 0), ("truncate", "Target", 2),
        ("module", "Target"),
    )
    before = f03_surface(results[2])
    assert before["Neighbor"] == {
        "deps": frozenset({"RemoteDependency"}), "types": {
            "Other": ("CLASS", frozenset({"Readable"}), frozenset({
                ("PROPERTY", "amount: Int"), ("FUNC", "read() -> Int"),
            })),
        },
    }
    assert results[3]["count"] == results[3]["named_count"] == 2
    assert results[4] == 2
    expanded = f03_surface(results[5])
    assert set(expanded["Target"]["types"]) == {
        "PublicType", "OpenType", "ImplicitInternal", "ExplicitInternal",
    }
    assert expanded["Neighbor"] == before["Neighbor"]
    for snapshot in results[6:9]:
        assert f03_surface(snapshot) == expanded
    restored = f03_surface(results[9])
    assert restored == before
    assert results[10]["count"] == results[10]["named_count"] == results[3]["count"]
    assert len(results[10]["names"]) == results[3]["count"]
    assert set(results[10]["names"]) == set(results[3]["names"])

    results = f03_probe(("add", "Empty", "import Neighbor"), ("snapshot",),
                        ("add", "Neighbor", untouched), ("type", "Empty", "Temporary", "STRUCT"),
                        ("truncate", "Empty", 0), ("snapshot",))
    empty = f03_surface(results[1])["Empty"]
    restored = f03_surface(results[5])
    assert restored["Empty"] == empty == {"deps": frozenset({"Neighbor"}), "types": {}}
    assert restored["Neighbor"] == before["Neighbor"]
    deep = """import Dependency
internal struct Outer: Readable, Writable {
 var value: Int { get }
 func read() -> String
 struct Inner { func nested() -> Bool }
 private struct Secret {}
 fileprivate class Sealed {}
}
"""
    added, snapshot = f03_probe(("testable", "Deep", deep), ("snapshot",))
    assert added == 2
    assert f03_surface(snapshot) == {"Deep": {"deps": frozenset({"Dependency"}), "types": {
        "Outer": ("STRUCT", frozenset({"Readable", "Writable"}),
                  frozenset({("PROPERTY", "value: Int"), ("FUNC", "read() -> String")})),
        "Inner": ("STRUCT", frozenset(), frozenset({("FUNC", "nested() -> Bool")})),
    }}}


def test_portable_persistence_and_loading(f03_probe):
    from F03_helpers import f03_read_portable

    source = '''import Dependency
public struct Stored: Readable {
 public var value: Int { get }
 public func fetch(_ index: Int) -> Int
 public init(value: Int)
 public subscript(index: Int) -> Int { get }
}
public class Container {}
public enum Choice {}
public protocol Readable {}
public actor Owner {}
public typealias Value = Int
'''
    expected = {"Archive": {"deps": frozenset({"Dependency"}), "types": {
        "Stored": ("STRUCT", frozenset({"Readable"}), frozenset({
            ("PROPERTY", "value: Int"), ("FUNC", "fetch(_ index: Int) -> Int"),
            ("INIT", "init(value: Int)"), ("SUBSCRIPT", "subscript(index: Int) -> Int"),
        })),
        **{name: (kind, frozenset(), frozenset()) for name, kind in {
            "Container": "CLASS", "Choice": "ENUM", "Readable": "PROTOCOL",
            "Owner": "ACTOR", "Value": "TYPEALIAS",
        }.items()},
    }}, "Dependency": {"deps": frozenset(), "types": {
        "External": ("PROTOCOL", frozenset(), frozenset()),
    }}}
    expected["Relay"] = {"deps": frozenset({"Dependency"}), "types": {}}
    results = f03_probe(("add", "Archive", source),
                        ("type", "Dependency", "External", "PROTOCOL"),
                        ("add", "Relay", "import Dependency"), ("snapshot",), ("serialize",), ("roundtrip",))
    assert f03_surface(results[3]) == expected
    assert f03_read_portable(results[4]) == expected
    assert f03_surface(results[5]) == expected

    # Independent, caller-authored syntax covers all three portable generations.
    names = "module Legacy 2\nA Worker\nT Size\nmodule Extra 1\nE Tone\n"
    member_text = "module Legacy 1\nimport Remote\nC Reader\n\tf read() -> Int\n\tp size: Int\n\ti init()\n\ts subscript(i: Int) -> Int\nmodule Extra 1\nE Tone\n\tc low\n"
    conformance_text = "module Legacy 1\nimport Remote\nS Reader : Readable Writable\n\tf read() -> Int\nmodule Extra 1\nP Readable\n"
    for version, payload in [(1, names), (2, member_text), (3, conformance_text)]:
        text = f"arovocab {version}\n" + payload
        wanted = f03_read_portable(text)
        parsed, serialized, reloaded = f03_probe(("parse", text), ("serialize",), ("roundtrip",))
        assert f03_surface(parsed) == wanted
        assert f03_read_portable(serialized) == wanted
        assert f03_surface(reloaded) == wanted
    empty, unknown, refused = f03_probe(("parse", ""),
        ("parse", "unrecognized record\nZ ignored\n"), ("parse_null",))
    assert empty == []
    assert unknown == []
    assert refused is None
    text = "arovocab 1\nmodule Known 1\nS Entry\nZ ignored\nunrecognized record\n"
    assert f03_surface(f03_probe(("parse", text))[0]) == {
        "Known": {"deps": frozenset(), "types": {
            "Entry": ("STRUCT", frozenset(), frozenset()),
        }},
    }


def test_transitive_import_closure(f03_probe):
    commands = []
    graph = {"Start": ["Middle", "Missing"], "Middle": ["Leaf", "Start"],
             "Leaf": ["Middle"], "Other": ["Tail"], "Tail": [], "Isolated": []}
    for name, deps in graph.items():
        source = "\n".join("import " + dep for dep in deps) + ("" if name == "Middle" else "\npublic struct Marker {}")
        commands.append(("add", name, source))
    queries = [(["Middle"], 10, {"Start", "Middle", "Leaf"}), ([], 10, set()), (["Missing"], 10, set()),
               (["Start"], 10, {"Start", "Middle", "Leaf"}),
               (["Start", "Other", "Start", "Missing"], 0,
                {"Start", "Middle", "Leaf", "Other", "Tail"}),
               (["Start", "Other", "Start", "Missing"], 2,
                {"Start", "Middle", "Leaf", "Other", "Tail"}),
               (["Start", "Other", "Start", "Missing"], 10,
                {"Start", "Middle", "Leaf", "Other", "Tail"})]
    commands += [("closure", capacity, len(seeds), *seeds) for seeds, capacity, _ in queries]
    results = f03_probe(*commands)
    assert results[:len(graph)] == [int(name != "Middle") for name in graph]
    for result, (_, capacity, wanted) in zip(results[len(graph):], queries):
        assert result["total"] == len(wanted)
        count = min(capacity, len(wanted))
        written = result["slots"][:count]
        assert None not in written
        assert len(written) == len(set(written)) == count
        assert set(written) <= wanted
        if capacity >= len(wanted):
            assert set(written) == wanted


def test_member_selection_by_access_intent(f03_probe):
    for declarations in (
        "public var measure: Int { get }\npublic func measure(_ unit: Int) -> Int",
        "public func measure(_ unit: Int) -> Int\npublic var measure: Int { get }",
    ):
        source = "public class Gauge {\n" + declarations + '''
 public var name: String { get }
 public func reset() -> Bool
}
public class Other { public func elsewhere() -> Int }
'''
        lookups = [("measure", 0, "PROPERTY", "measure: Int"),
                   ("measure", 1, "FUNC", "measure(_ unit: Int) -> Int"),
                   ("name", 1, "PROPERTY", "name: String"),
                   ("reset", 0, "FUNC", "reset() -> Bool")]
        results = f03_probe(("add", "Metrics", source),
            *(("find", "Gauge", name, prefer) for name, prefer, _, _ in lookups),
            ("find", "Gauge", "missing", 0), ("find", "Absent", "measure", 1),
            ("find", "Gauge", "mea", 1), ("find", "Gauge", "elsewhere", 1),
            ("find", "Other", "measure", 0))
        assert results[0] == 2
        for result, (_, _, kind, signature) in zip(results[1:5], lookups):
            assert result == {"signature": signature, "kind": kind}
        assert results[5:] == [{"signature": None, "kind": None}] * 5


def test_actual_import_dependencies(f03_probe):
    source = '''import Core
import Core
import struct Geometry.Point
import func Math.sine
// import CommentOnly
/*
import BlockOnly
*/
let note = """
import StringOnly
"""
public struct Item {}
'''
    for entry in ("add", "testable"):
        results = f03_probe((entry, "Client", source), ("snapshot",),
                            (entry, "Client", "import Core\nimport Extra\n"), ("snapshot",))
        before = f03_surface(results[1])
        assert set(before) == {"Client"}
        assert before["Client"]["deps"] == {"Core", "Geometry", "Math"}
        assert before["Client"]["types"] == {"Item": ("STRUCT", frozenset(), frozenset())}
        after = f03_surface(results[3])
        assert set(after) == {"Client"}
        assert after["Client"]["deps"] == {"Core", "Geometry", "Math", "Extra"}
        assert after["Client"]["types"] == before["Client"]["types"]
