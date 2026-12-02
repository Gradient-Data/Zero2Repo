# feature: F01
"""F01 Rust consumer and explicit Cargo transport configuration."""

from pathlib import Path

import pytest

from _helpers import rust_project


F01_RUST = r'''
use velnora::{Durability, Setter};
use std::panic::{catch_unwind, AssertUnwindSafe};

#[velnora::input]
struct Record {
    #[returns(copy)]
    count: i64,
    text: String,
}

#[velnora::db]
trait CountView: velnora::Database {
    fn application_number(&self) -> i64;
}
#[velnora::db]
trait TextView: velnora::Database {
    fn application_text(&self) -> &str;
}
#[velnora::db]
#[derive(Clone, Default)]
struct AppDb {
    storage: velnora::Storage<Self>,
    number: i64,
    label: String,
}
#[velnora::db]
impl velnora::Database for AppDb {}
#[velnora::db]
impl CountView for AppDb {
    fn application_number(&self) -> i64 { self.number }
}
#[velnora::db]
impl TextView for AppDb {
    fn application_text(&self) -> &str { &self.label }
}

#[derive(Clone, Debug, PartialEq, Eq, velnora::VelnoraValue)]
struct ApplicationDefault(String);
impl Default for ApplicationDefault {
    fn default() -> Self { Self("application supplied default".to_owned()) }
}
#[velnora::input]
struct Defaulted {
    #[returns(copy)]
    required: i64,
    #[default]
    optional: ApplicationDefault,
    #[default]
    other: ApplicationDefault,
}
#[velnora::input(singleton)]
struct Settings {
    #[returns(copy)]
    number: i64,
    label: String,
}
#[velnora::input]
struct Pair {
    #[returns(copy)]
    left: i64,
    #[returns(copy)]
    right: i64,
}

#[velnora::tracked(returns(copy))]
fn pair_sum(db: &dyn velnora::Database, pair: Pair) -> i64 {
    pair.left(db) + pair.right(db)
}

#[velnora::tracked(returns(copy))]
fn doubled_sum(db: &dyn velnora::Database, pair: Pair) -> i64 {
    pair_sum(db, pair) * 2
}

// Only public operations are inside the capture. Assertions and subsequent
// reads stay outside it, so an assertion failure cannot masquerade as refusal.
fn refused(action: impl FnOnce()) {
    assert!(catch_unwind(AssertUnwindSafe(action)).is_err(),
            "The public operation unexpectedly accepted an invalid action");
}
fn frozen_left(db: &mut velnora::DatabaseImpl, pair: Pair, expected: i64) {
    refused(|| { pair.set_left(db).to(expected + 1); });
    assert_eq!(pair.left(db), expected);
}
fn frozen_right(db: &mut velnora::DatabaseImpl, pair: Pair, expected: i64) {
    refused(|| { pair.set_right(db).to(expected + 1); });
    assert_eq!(pair.right(db), expected);
}

#[test]
fn database_scope() {
    let mut plain_a = velnora::DatabaseImpl::new();
    let plain_b = velnora::DatabaseImpl::default();
    let a = Record::new(&plain_a, 17, "first".to_owned());
    let b = Record::new(&plain_b, -24, "second".to_owned());
    a.set_count(&mut plain_a).to(51);
    assert_eq!(a.count(&plain_a), 51);
    assert_eq!(b.count(&plain_b), -24);
    assert_eq!(b.text(&plain_b), "second");

    let mut db = AppDb { number: 39, label: "application state".to_owned(),
                         ..AppDb::default() };
    let mut other = AppDb { number: -8, label: "separate state".to_owned(),
                            ..AppDb::default() };
    let input = Record::new(&db, 10, "shared".to_owned());
    let separate = Record::new(&other, 70, "independent".to_owned());
    let count_view: &dyn CountView = &db;
    let text_view: &dyn TextView = &db;
    assert_eq!(input.count(count_view), 10);
    assert_eq!(input.count(text_view), 10);
    assert_eq!(input.text(count_view), "shared");
    assert_eq!(input.text(text_view), "shared");
    assert_eq!(count_view.application_number(), 39);
    assert_eq!(text_view.application_text(), "application state");
    assert_eq!(input.set_count(&mut db).to(21), 10);
    assert_eq!(input.set_text(&mut db).to("updated".to_owned()), "shared");
    assert_eq!(input.count(&db as &dyn TextView), 21);
    assert_eq!(input.count(&db as &dyn CountView), 21);
    assert_eq!(input.text(&db as &dyn CountView), "updated");
    assert_eq!(input.text(&db as &dyn TextView), "updated");
    assert_eq!(separate.count(&other), 70);
    separate.set_count(&mut other).to(88);
    assert_eq!(input.count(&db), 21);
    assert_eq!(separate.count(&other), 88);
    assert_eq!(db.application_number(), 39);
    assert_eq!(db.application_text(), "application state");
    assert_eq!(other.application_number(), -8);
    assert_eq!(other.application_text(), "separate state");
}

#[test]
fn identity_and_replacement() {
    let mut db = velnora::DatabaseImpl::new();
    let a = Record::new(&db, 12, "equal".to_owned());
    let b = Record::new(&db, 12, "equal".to_owned());
    let saved = a;
    assert!(a != b);
    assert_eq!(a.count(&db), 12);
    assert_eq!(b.count(&db), 12);
    assert_eq!(a.set_count(&mut db).to(-19), 12);
    assert!(a == saved);
    assert_eq!(saved.count(&db), -19);
    assert_eq!(b.count(&db), 12);
    assert_eq!(a.text(&db), "equal");
    let old = a.set_text(&mut db).to(String::new());
    assert_eq!(old, "equal");
    assert_eq!(a.text(&db), "");
    let changed = old + " replacement";
    assert_eq!(a.set_text(&mut db).to(changed.clone()), "");
    assert_eq!(saved.text(&db), &changed);
    assert_eq!(b.text(&db), "equal");
    assert_eq!(a.set_count(&mut db).to(-19), -19);
    assert_eq!(a.count(&db), -19);
    assert!(a == saved);
}

#[test]
fn defaults_and_overrides() {
    let db = velnora::DatabaseImpl::new();
    let direct = Defaulted::new(&db, 14);
    let omitted = Defaulted::builder(-6).new(&db);
    let explicit = ApplicationDefault("explicit initial contents".to_owned());
    let supplied = Defaulted::builder(27).optional(explicit.clone()).new(&db);
    let empty = Defaulted::builder(35).other(ApplicationDefault(String::new())).new(&db);
    for (input, required) in [(direct, 14), (omitted, -6)] {
        assert_eq!(input.required(&db), required);
        assert_eq!(input.optional(&db), &ApplicationDefault::default());
        assert_eq!(input.other(&db), &ApplicationDefault::default());
    }
    assert_eq!(supplied.required(&db), 27);
    assert_eq!(supplied.optional(&db), &explicit);
    assert_eq!(supplied.other(&db), &ApplicationDefault::default());
    assert_eq!(empty.required(&db), 35);
    assert_eq!(empty.optional(&db), &ApplicationDefault::default());
    assert_eq!(empty.other(&db), &ApplicationDefault(String::new()));
}

#[test]
fn singleton_scope() {
    let mut a = velnora::DatabaseImpl::new();
    let b = velnora::DatabaseImpl::new();
    assert!(Settings::try_get(&a).is_none());
    assert!(Settings::try_get(&b).is_none());
    refused(|| { Settings::get(&a); });
    assert!(Settings::try_get(&a).is_none());
    let first = Settings::new(&a, 19, "first database".to_owned());
    assert!(Settings::try_get(&a) == Some(first));
    assert!(Settings::get(&a) == first);
    assert_eq!(first.number(&a), 19);
    assert_eq!(first.label(&a), "first database");
    assert!(Settings::try_get(&b).is_none());
    refused(|| { Settings::get(&b); });
    assert!(Settings::try_get(&b).is_none());
    let second = Settings::new(&b, -31, "second database".to_owned());
    assert!(Settings::get(&b) == second);
    assert!(Settings::try_get(&b) == Some(second));
    assert_eq!(second.number(&b), -31);
    assert_eq!(second.label(&b), "second database");
    refused(|| { Settings::new(&a, 77, "duplicate".to_owned()); });
    assert!(Settings::get(&a) == first);
    assert_eq!(first.number(&a), 19);
    assert_eq!(first.label(&a), "first database");
    refused(|| { Settings::new(&b, 88, "duplicate".to_owned()); });
    assert!(Settings::get(&b) == second);
    assert_eq!(second.number(&b), -31);
    assert_eq!(second.label(&b), "second database");
    assert_eq!(first.set_number(&mut a).to(46), 19);
    assert_eq!(Settings::get(&a).number(&a), 46);
    assert_eq!(Settings::get(&b).number(&b), -31);
}

#[test]
fn durability_selection() {
    assert!(Durability::LOW < Durability::MEDIUM);
    assert!(Durability::MEDIUM < Durability::HIGH);
    assert!(Durability::HIGH < Durability::NEVER_CHANGE);
    let mut db = velnora::DatabaseImpl::new();
    let defaulted = Pair::new(&db, 4, 9);
    assert_eq!(defaulted.set_left(&mut db).to(5), 4);
    assert_eq!(defaulted.set_right(&mut db).to(10), 9);
    // Each mutable level must override a previous freeze for both builder forms.
    for level in [Durability::LOW, Durability::MEDIUM, Durability::HIGH] {
        let p = Pair::builder(13, 29).durability(Durability::NEVER_CHANGE)
            .left_durability(level).new(&db);
        assert_eq!(p.set_left(&mut db).to(16), 13);
        assert_eq!(p.left(&db), 16);
        frozen_right(&mut db, p, 29);
        let q = Pair::builder(41, 53).left_durability(Durability::NEVER_CHANGE)
            .right_durability(Durability::NEVER_CHANGE).durability(level).new(&db);
        assert_eq!(q.set_left(&mut db).to(42), 41);
        assert_eq!(q.set_right(&mut db).to(54), 53);
        assert_eq!((q.left(&db), q.right(&db)), (42, 54));
    }
    let p = Pair::builder(61, 72).durability(Durability::HIGH)
        .left_durability(Durability::NEVER_CHANGE).new(&db);
    frozen_left(&mut db, p, 61);
    assert_eq!(p.set_right(&mut db).to(73), 72);
    assert_eq!(p.right(&db), 73);
    let q = Pair::builder(81, 92).left_durability(Durability::LOW)
        .durability(Durability::NEVER_CHANGE).new(&db);
    frozen_left(&mut db, q, 81);
    frozen_right(&mut db, q, 92);
    let r = Pair::builder(103, 114).left_durability(Durability::NEVER_CHANGE)
        .left_durability(Durability::MEDIUM).right_durability(Durability::LOW)
        .right_durability(Durability::NEVER_CHANGE).new(&db);
    assert_eq!(r.set_left(&mut db).to(104), 103);
    assert_eq!(r.left(&db), 104);
    frozen_right(&mut db, r, 114);
}

#[test]
fn durability_effect() {
    use durability_cost::*;
    for (kind, label) in [(0, "whole input high"), (1, "field medium"),
                          (2, "raised by update"), (3, "preserved by update")] {
        let mut db = velnora::DatabaseImpl::new();
        // Created without a durability selection: changes to it are low-durability changes.
        let noise = Noise::new(&db, 0);
        let mut tick = 0;
        let mut write = |db: &mut velnora::DatabaseImpl| { tick += 1; noise.set_value(db).to(tick); };
        let small = build(&mut db, SMALL, kind);
        let large = build(&mut db, LARGE, kind);
        assert_constant(&mut db, label, small, large, &mut write);
    }
}

#[test]
fn irreversible_freezing() {
    let mut db = velnora::DatabaseImpl::new();
    let initial = Pair::builder(15, 26).left_durability(Durability::NEVER_CHANGE).new(&db);
    let changed = Pair::new(&db, 37, 48);
    assert_eq!(changed.set_left(&mut db).with_durability(Durability::HIGH).to(38), 37);
    assert_eq!(changed.set_left(&mut db).with_durability(Durability::NEVER_CHANGE).to(39), 38);
    let equal = Pair::new(&db, 59, 60);
    assert_eq!(equal.set_left(&mut db).with_durability(Durability::NEVER_CHANGE).to(59), 59);
    for (p, expected, other) in [(initial, 15, 26), (changed, 39, 48), (equal, 59, 60)] {
        assert_eq!(p.left(&db), expected);
        refused(|| { p.set_left(&mut db).to(expected); });
        assert_eq!(p.left(&db), expected);
        frozen_left(&mut db, p, expected);
        for level in [Durability::LOW, Durability::MEDIUM, Durability::HIGH, Durability::NEVER_CHANGE] {
            refused(|| { p.set_left(&mut db).with_durability(level).to(expected + 2); });
            assert_eq!(p.left(&db), expected);
        }
        // A refusal must not break the database or freeze unrelated fields.
        assert_eq!(p.set_right(&mut db).to(other + 1), other);
        assert_eq!(p.right(&db), other + 1);
        frozen_left(&mut db, p, expected);
    }

    let durable = Pair::builder(11, 22).durability(Durability::HIGH).new(&db);
    assert_eq!(doubled_sum(&db, durable), 66);
    assert_eq!(durable.set_left(&mut db).with_durability(Durability::LOW).to(11), 11);
    assert_eq!(doubled_sum(&db, durable), 66);
    assert_eq!(durable.set_left(&mut db).to(19), 11);
    assert_eq!(doubled_sum(&db, durable), 82);
}
'''


# Shared revalidation-cost workload (FP-01.05, FP-01.06, FP-09.02). The same
# application graph is built at two sizes; only the number of dependencies
# differs. Every measurement follows its own change, so no implementation can
# reuse a verification from an earlier request in the same revision.
F01_DURABILITY_RUST = r"""
mod durability_cost {
    use velnora::{Database, Durability, Setter};
    use std::sync::atomic::{AtomicUsize, Ordering};
    use std::time::{Duration, Instant};
    pub const SMALL: usize = 2_000;
    pub const LARGE: usize = 500_000;
    #[velnora::input]
    pub struct Item { #[returns(copy)] pub value: u64 }
    #[velnora::input]
    pub struct Graph { #[returns(ref)] pub items: Vec<Item> }
    #[velnora::input]
    pub struct Noise { #[returns(copy)] pub value: u64 }
    static RUNS: AtomicUsize = AtomicUsize::new(0);
    #[velnora::tracked(returns(copy))]
    pub fn total(db: &dyn Database, graph: Graph) -> u64 {
        RUNS.fetch_add(1, Ordering::SeqCst);
        graph.items(db).iter().map(|item| item.value(db)).sum()
    }
    /// kind 0: whole-input HIGH; 1: field MEDIUM; 2: created with the default
    /// and raised to HIGH by an update; 3: whole-input HIGH, then updated
    /// without selecting a durability; 4: never-changing.
    pub fn build<D: Database>(db: &mut D, n: usize, kind: u8) -> (Graph, u64) {
        let mut items = Vec::with_capacity(n);
        for i in 0..n as u64 {
            items.push(match kind {
                // Earlier, weaker selections are overridden by the later one.
                0 | 3 => Item::builder(i).value_durability(Durability::LOW)
                    .durability(Durability::HIGH).new(&*db),
                1 => Item::builder(i).durability(Durability::LOW)
                    .value_durability(Durability::MEDIUM).new(&*db),
                4 => Item::builder(i).durability(Durability::NEVER_CHANGE).new(&*db),
                _ => Item::new(&*db, i),
            });
        }
        let mut expected: u64 = (0..n as u64).sum();
        let level = if kind == 4 { Durability::NEVER_CHANGE } else { Durability::HIGH };
        let graph = Graph::builder(items.clone()).durability(level).new(&*db);
        assert_eq!(total(&*db, graph), expected);
        if kind == 2 || kind == 3 {
            for (i, item) in items.iter().enumerate() {
                let i = i as u64;
                if kind == 2 { item.set_value(db).with_durability(Durability::HIGH).to(i + 1); }
                else { item.set_value(db).to(i + 1); }
            }
            expected += n as u64;
            assert_eq!(total(&*db, graph), expected);
        }
        (graph, expected)
    }
    fn best<D: Database>(db: &mut D, graph: Graph, expected: u64,
                         trigger: &mut dyn FnMut(&mut D)) -> Duration {
        let mut best = Duration::MAX;
        for _ in 0..9 {
            let mut elapsed = Duration::ZERO;
            for _ in 0..16 {
                trigger(db);
                let runs = RUNS.load(Ordering::SeqCst);
                let start = Instant::now();
                let value = total(&*db, graph);
                elapsed += start.elapsed();
                assert_eq!(value, expected);
                assert_eq!(RUNS.load(Ordering::SeqCst), runs, "An unchanged result was recomputed");
            }
            best = best.min(elapsed);
        }
        best
    }
    /// The larger graph has 250 times the dependencies. Revalidation that
    /// walks them grows accordingly. Grouping independent confirmations reduces
    /// timer noise. Earlier reference measurements found a ratio near 1.
    pub fn assert_constant<D: Database>(db: &mut D, label: &str,
                                        small: (Graph, u64), large: (Graph, u64),
                                        trigger: &mut dyn FnMut(&mut D)) {
        let s = best(db, small.0, small.1, trigger);
        let l = best(db, large.0, large.1, trigger);
        println!("revalidation {label}: small={s:?} large={l:?}");
        assert!(l <= s * 10,
                "{label}: revalidation grew with dependency count: small={s:?} large={l:?}");
    }
}
"""


@pytest.fixture(scope="module")
def f01_client():
    with rust_project(
        product_dir=Path("/app"), product_name="velnora",
        cargo=Path("/usr/local/bin/cargo"), sources={"src/lib.rs": F01_RUST + F01_DURABILITY_RUST},
    ) as project:
        built = project.build_tests(args=("--lib",))
        executable = built.executable("suite_client")
        yield project, executable


def f01_run(f01_client, scenario):
    project, executable = f01_client
    result = project.run(executable, args=(scenario, "--exact", "--nocapture"))
    result.require_success()
    # The exact filter must actually execute its named client test.
    assert "1 passed; 0 failed" in result.stdout, result.stdout
