# feature: F02
"""Real Rust clients for return modes and retention declarations."""

from pathlib import Path

import pytest

from _helpers import rust_project


# Typed bindings intentionally distinguish owning String from borrowed String
# and borrowed str. No pointer identity or allocation strategy is observed.
F02_RUST = r'''
#![allow(dead_code)]
use velnora::{Database, Setter};
use std::marker::PhantomData;
// Generic bounds inspect the actual return type before Rust can coerce it.
trait StringBorrow {}
impl StringBorrow for &String {}
fn exact_string_borrow<T: StringBorrow>(_: T) {}
trait StrBorrow {}
impl StrBorrow for &str {}
fn exact_str_borrow<T: StrBorrow>(_: T) {}
trait ByteView {}
impl ByteView for &[u8] {}
fn exact_byte_view<T: ByteView>(_: T) {}
trait PairView {}
impl PairView for (&str, usize) {}
fn exact_pair_view<T: PairView>(_: T) {}
'''

_MODE_FIELDS = r'''
    plain: String,
    #[returns(ref)]
    reference: String,
    #[returns(copy)]
    copied: i64,
    #[returns(clone)]
    cloned: String,
    #[returns(deref)]
    dereferenced: String,
'''
for _kind, _name, _lifetime in [
    ("input", "Modes", ""),
    ("interned", "InternModes", "<'db>"),
    ("tracked", "TrackModes", "<'db>"),
]:
    F02_RUST += f"#[velnora::{_kind}]\nstruct {_name}{_lifetime} {{\n{_MODE_FIELDS}}}\n"

F02_RUST += r'''
#[velnora::tracked(returns(clone))]
fn inspect_fields(db: &dyn Database, input: Modes) -> Vec<(String, String, i64, String, String)> {
    let label = input.plain(db).clone();
    let number = input.copied(db);
    let reference = format!("{label}/reference");
    let cloned = format!("{label}/clone");
    let dereferenced = format!("{label}/deref");
    let intern = InternModes::new(db, label.clone(), reference.clone(), number,
                                 cloned.clone(), dereferenced.clone());
    let tracked = TrackModes::new(db, label.clone(), reference.clone(), number,
                                 cloned.clone(), dereferenced.clone());
    let mut observed = Vec::new();
'''
for _receiver in ["input", "intern", "tracked"]:
    F02_RUST += f'''
    exact_string_borrow({_receiver}.plain(db));
    exact_string_borrow({_receiver}.reference(db));
    exact_str_borrow({_receiver}.dereferenced(db));
    let a: &String = {_receiver}.plain(db);
    let b: &String = {_receiver}.reference(db);
    let c: i64 = {_receiver}.copied(db);
    let mut d: String = {_receiver}.cloned(db);
    let e: &str = {_receiver}.dereferenced(db);
    assert_eq!(a, &label);
    assert_eq!(b, &reference);
    assert_eq!(c, number);
    assert_eq!(d, cloned);
    assert_eq!(e, dereferenced.as_str());
    d.push_str(" independent");
    assert_eq!({_receiver}.cloned(db), cloned);
    observed.push((a.clone(), b.clone(), c, {_receiver}.cloned(db), e.to_owned()));
'''
F02_RUST += r'''
    observed
}
#[test]
fn field_modes() {
    let db = velnora::DatabaseImpl::new();
    for (label, n) in [("cobalt", 27), ("", -51)] {
        let i = Modes::new(&db, label.into(), format!("{label}/reference"), n,
                           format!("{label}/clone"), format!("{label}/deref"));
        assert_eq!(i.plain(&db), label);
        let expected = (label.to_owned(), format!("{label}/reference"), n,
                        format!("{label}/clone"), format!("{label}/deref"));
        assert_eq!(inspect_fields(&db, i), vec![expected.clone(), expected.clone(), expected]);
    }
}
'''
for _mode, _ty, _body in [
    ("default", "String", "input.plain(db).clone()"),
    ("ref", "String", "input.plain(db).clone()"),
    ("clone", "String", "input.plain(db).clone()"),
    ("deref", "String", "input.plain(db).clone()"),
    ("copy", "i64", "input.copied(db)"),
]:
    _attr = "" if _mode == "default" else f"(returns({_mode}))"
    F02_RUST += f"#[velnora::tracked{_attr}]\nfn query_{_mode}(db: &dyn Database, input: Modes) -> {_ty} {{ {_body} }}\n"
F02_RUST += r'''
#[test]
fn query_modes() {
    let db = velnora::DatabaseImpl::new();
    for (label, n) in [("orchid", -13), ("other content", 89)] {
        let i = Modes::new(&db, label.into(), label.into(), n, label.into(), label.into());
        exact_string_borrow(query_default(&db, i));
        exact_string_borrow(query_ref(&db, i));
        exact_str_borrow(query_deref(&db, i));
        let a: &String = query_default(&db, i);
        let b: &String = query_ref(&db, i);
        let c: i64 = query_copy(&db, i);
        let mut d: String = query_clone(&db, i);
        let e: &str = query_deref(&db, i);
        assert_eq!(a, label);
        assert_eq!(b, label);
        assert_eq!(c, n);
        assert_eq!(d, label);
        assert_eq!(e, label);
        d.clear();
        assert_eq!(query_clone(&db, i), label);
    }
}
#[velnora::input]
struct Branches {
    #[returns(as_ref)]
    optional: Option<String>,
    #[returns(as_deref)]
    optional_deref: Option<String>,
    #[returns(as_ref)]
    result: Result<String, Vec<i32>>,
    #[returns(as_deref)]
    result_deref: Result<String, Vec<i32>>,
}
#[velnora::tracked(returns(as_ref))]
fn optional_ref(db: &dyn Database, i: Branches) -> Option<String> {
    i.optional(db).cloned()
}
#[velnora::tracked(returns(as_deref))]
fn optional_deref(db: &dyn Database, i: Branches) -> Option<String> {
    i.optional(db).cloned()
}
#[velnora::tracked(returns(as_ref))]
fn result_ref(db: &dyn Database, i: Branches) -> Result<String, Vec<i32>> {
    i.result(db).map(Clone::clone).map_err(Clone::clone)
}
#[velnora::tracked(returns(as_deref))]
fn result_deref(db: &dyn Database, i: Branches) -> Result<String, Vec<i32>> {
    i.result(db).map(Clone::clone).map_err(Clone::clone)
}
#[test]
fn container_modes() {
    let db = velnora::DatabaseImpl::new();
    for (o, r) in [(Some("fern".to_owned()), Ok("river".to_owned())),
                   (None, Err(vec![5, -9, 12])),
                   (Some(String::new()), Err(Vec::new()))] {
        let other_o = o.as_ref().map(|text| format!("{text}/separate"));
        let other_r = match &r {
            Ok(text) => Ok(format!("{text}/separate")),
            Err(values) => { let mut values = values.clone(); values.push(31); Err(values) }
        };
        let i = Branches::new(&db, o.clone(), other_o.clone(), r.clone(), other_r.clone());
        let a: Option<&String> = i.optional(&db);
        let b: Option<&str> = i.optional_deref(&db);
        let c: Result<&String, &Vec<i32>> = i.result(&db);
        // The error is Vec, whose deref target is a slice: this binding must
        // still be &Vec, not &[i32].
        let d: Result<&str, &Vec<i32>> = i.result_deref(&db);
        assert_eq!(a, o.as_ref());
        assert_eq!(b, other_o.as_deref());
        assert_eq!(c, r.as_ref());
        assert_eq!(d, other_r.as_deref());
        let a: Option<&String> = optional_ref(&db, i);
        let b: Option<&str> = optional_deref(&db, i);
        let c: Result<&String, &Vec<i32>> = result_ref(&db, i);
        let d: Result<&str, &Vec<i32>> = result_deref(&db, i);
        assert_eq!(a, o.as_ref());
        assert_eq!(b, o.as_deref());
        assert_eq!(c, r.as_ref());
        assert_eq!(d, r.as_deref());
    }
}
#[test]
fn independent_owned() {
    let mut db = velnora::DatabaseImpl::new();
    let i = Modes::new(&db, "before".into(), "ref".into(), 71, "clone before".into(), "deref".into());
    let a: String = i.cloned(&db);
    let b: i64 = i.copied(&db);
    let c: String = query_clone(&db, i);
    let d: i64 = query_copy(&db, i);
    i.set_plain(&mut db).to("after".into());
    i.set_cloned(&mut db).to("clone after".into());
    i.set_copied(&mut db).to(-2);
    assert_eq!((a.as_str(), b, c.as_str(), d), ("clone before", 71, "before", 71));
    assert_eq!(i.cloned(&db), "clone after");
    assert_eq!(query_clone(&db, i), "after");
    assert_eq!(query_copy(&db, i), -2);
}

#[derive(Clone, Debug, PartialEq, Eq, Hash, velnora::VelnoraValue)]
struct Unit;
// Deliberately no VelnoraValue implementation: a static field is sufficient.
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
struct StaticOnly(String);
#[derive(Clone, Debug, PartialEq, Eq, Hash, velnora::VelnoraValue)]
struct Named { text: StaticOnly, unit: Unit }
#[derive(Clone, Debug, PartialEq, Eq, Hash, velnora::VelnoraValue)]
struct Positional(i64, Named);
#[derive(Clone, Debug, PartialEq, Eq, Hash, velnora::VelnoraValue)]
enum Recursive<T> { Empty, Link(T, Box<Self>), Named { item: T }, Unit }
#[derive(Clone, Debug, PartialEq, Eq, Hash, velnora::VelnoraValue)]
struct Generic<T, const N: usize> { item: T, bytes: [u8; N] }
#[velnora::interned]
struct Symbol<'db> { text: String }
#[derive(Clone, PartialEq, Eq, Hash, velnora::VelnoraValue)]
struct BorrowEligible<'db> { symbol: Symbol<'db>, tree: Recursive<Positional>, generic: Generic<Unit, 3> }
#[velnora::input]
struct Seed { #[returns(copy)] n: i64 }
#[velnora::tracked]
fn retained<'db>(db: &'db dyn Database, seed: Seed) -> BorrowEligible<'db> {
    let n = seed.n(db);
    BorrowEligible {
        symbol: Symbol::new(db, format!("symbol {n}")),
        tree: Recursive::Link(Positional(n, Named { text: StaticOnly(format!("payload {n}")), unit: Unit }),
              Box::new(Recursive::Named { item: Positional(n + 1, Named { text: StaticOnly("tail".into()), unit: Unit }) })),
        generic: Generic { item: Unit, bytes: [2, 4, 8] },
    }
}
fn check_retained<'db>(db: &'db dyn Database, seed: Seed, n: i64) {
    // This database lifetime cannot be replaced by a static instantiation.
    let value: &BorrowEligible<'db> = retained(db, seed);
    assert_eq!(value.symbol.text(db), &format!("symbol {n}"));
    match &value.tree {
        Recursive::Link(Positional(actual, named), tail) => {
            assert_eq!(*actual, n);
            assert_eq!(named.text.0, format!("payload {n}"));
            assert!(matches!(named.unit, Unit));
            match tail.as_ref() {
                Recursive::Named { item: Positional(actual, named) } => {
                    assert_eq!(*actual, n + 1);
                    assert_eq!(named.text.0, "tail");
                }
                _ => panic!("Wrong recursive branch"),
            }
        }
        _ => panic!("Wrong root branch"),
    }
    assert_eq!(value.generic.bytes, [2, 4, 8]);
}
#[test]
fn retention_shapes() {
    let mut db = velnora::DatabaseImpl::new();
    let seed = Seed::new(&db, 23);
    check_retained(&db, seed, 23);
    seed.set_n(&mut db).to(-16);
    check_retained(&db, seed, -16);
}

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
struct ForeignMarker<T, U>(PhantomData<fn() -> (T, U)>);
#[derive(Clone, Debug, PartialEq, Eq, Hash, velnora::VelnoraValue)]
struct LifetimeMarker<'db>(PhantomData<&'db ()>);
#[derive(Clone, Debug, PartialEq, Eq, Hash, velnora::VelnoraValue)]
struct Manual<'db> {
    // SAFETY: PhantomData stores no reference and has no destructor.
    #[velnora_value(unsafe(prove_safe_to_retain_manually))]
    marker: ForeignMarker<&'db str, ()>,
    n: i64,
}
#[derive(Clone, Debug, PartialEq, Eq, Hash, velnora::VelnoraValue)]
struct Conditional<T, U> {
    // SAFETY: This field stores no values of T or U.
    #[velnora_value(unsafe(prove(T: velnora::VelnoraValue, U: 'static)))]
    marker: ForeignMarker<T, U>,
    n: i64,
}
#[velnora::tracked]
fn manual<'db>(db: &'db dyn Database, seed: Seed) -> Manual<'db> {
    Manual { marker: ForeignMarker(PhantomData), n: seed.n(db) }
}
#[velnora::tracked]
fn conditional<'db>(db: &'db dyn Database, seed: Seed) -> Conditional<LifetimeMarker<'db>, StaticOnly> {
    Conditional { marker: ForeignMarker(PhantomData), n: seed.n(db) }
}
#[test]
fn retention_assurances() {
    let mut db = velnora::DatabaseImpl::new();
    let i = Seed::new(&db, 42);
    assert_eq!(manual(&db, i).n, 42);
    assert_eq!(conditional(&db, i).n, 42);
    i.set_n(&mut db).to(-7);
    assert_eq!(manual(&db, i).n, -7);
    assert_eq!(conditional(&db, i).n, -7);
}

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
struct Window { prefix: String, selected: String, suffix: String }
impl velnora::VelnoraAsRef for Window {
    type AsRef<'a> = (&'a str, usize);
    fn as_ref(&self) -> Self::AsRef<'_> { (&self.selected, self.prefix.len()) }
}
impl velnora::VelnoraAsDeref for Window {
    type AsDeref<'a> = &'a [u8];
    fn as_deref(&self) -> Self::AsDeref<'_> { self.suffix.as_bytes() }
}
#[velnora::input]
struct Custom {
    #[returns(as_ref)] first: Window,
    #[returns(as_deref)] second: Window,
}
#[velnora::tracked(returns(as_ref))]
fn custom_ref(db: &dyn Database, i: Custom) -> Window {
    let (selected, length) = i.first(db);
    Window { prefix: "p".repeat(length), selected: selected.to_owned(), suffix: "unused".into() }
}
#[velnora::tracked(returns(as_deref))]
fn custom_deref(db: &dyn Database, i: Custom) -> Window {
    Window { prefix: "unused".into(), selected: "unused".into(),
             suffix: String::from_utf8(i.second(db).to_vec()).unwrap() }
}
#[test]
fn custom_views() {
    let mut db = velnora::DatabaseImpl::new();
    for (prefix, selected, suffix) in [("pre", "selected", "end"), ("", "another", "bytes!")] {
        let value = Window { prefix: prefix.into(), selected: selected.into(), suffix: suffix.into() };
        let i = Custom::new(&db, value.clone(), value);
        exact_pair_view(i.first(&db));
        exact_byte_view(i.second(&db));
        exact_pair_view(custom_ref(&db, i));
        exact_byte_view(custom_deref(&db, i));
        let a: (&str, usize) = i.first(&db);
        let b: &[u8] = i.second(&db);
        let c: (&str, usize) = custom_ref(&db, i);
        let d: &[u8] = custom_deref(&db, i);
        assert_eq!(a, (selected, prefix.len()));
        assert_eq!(b, suffix.as_bytes());
        assert_eq!(c, (selected, prefix.len()));
        assert_eq!(d, suffix.as_bytes());
        i.set_first(&mut db).to(Window { prefix: "new".into(), selected: "changed".into(), suffix: "tail".into() });
        assert_eq!(custom_ref(&db, i), ("changed", 3));
    }
}
'''


@pytest.fixture(scope="module")
def f02_client():
    with rust_project(
        product_dir=Path("/app"), product_name="velnora",
        cargo=Path("/usr/local/bin/cargo"), sources={"src/lib.rs": F02_RUST},
    ) as project:
        built = project.build_tests(args=("--lib",))
        yield project, built.executable("suite_client")


def f02_check_client(project, source, *, reject, borrow_error=False):
    """Check a specific consumer; infrastructure errors never count as refusal."""
    path = project.root / "src/bin/probe.rs"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    result = project.check(args=("--bin", "probe"))
    if not reject:
        result.process.require_success()
        return
    assert result.process.returncode != 0, "Invalid consumer was accepted"
    errors = result.errors_in_source(path, source_root=project.root)
    assert errors, result.process.stdout + result.process.stderr
    if borrow_error:
        assert any(d["code"] is not None and d["code"]["code"] == "E0502"
                   for d in errors), result.process.stdout + result.process.stderr
