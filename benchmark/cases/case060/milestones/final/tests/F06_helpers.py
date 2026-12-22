# feature: F06
"""Rust consumers for tracked entity acceptance tests."""
from pathlib import Path

import pytest
from _helpers import rust_project

F06_RUST = r'''
use velnora::Setter;
use velnora::plumbing::AsId;
use std::hash::{Hash, Hasher};
use std::sync::{Arc, Mutex};

#[velnora::db]
trait View: velnora::Database { fn record(&self, name: &'static str); }
#[velnora::db]
#[derive(Default)]
struct Db { storage: velnora::Storage<Self>, calls: Mutex<Vec<&'static str>> }
#[velnora::db]
impl velnora::Database for Db {}
#[velnora::db]
impl View for Db { fn record(&self, name: &'static str) { self.calls.lock().unwrap().push(name); } }
impl Db { fn count(&self, name: &str) -> usize { self.calls.lock().unwrap().iter().filter(|x| **x == name).count() } }

#[derive(Clone, Debug, PartialEq, Eq, Hash, velnora::VelnoraValue)]
struct Key(u32);
#[derive(Clone, Debug, PartialEq, Eq, velnora::VelnoraValue)]
struct Collision(u32);
impl Hash for Collision { fn hash<H: Hasher>(&self, h: &mut H) { 0u8.hash(h); } }
#[velnora::tracked]
struct Colliding<'db> { key: Collision }
#[velnora::tracked(returns(clone))]
fn collisions(db: &dyn View, input: Input) -> Vec<Colliding<'_>> {
    input.rows(db).into_iter().map(|(k,_,_)| Colliding::new(db, Collision(k))).collect()
}
#[derive(Clone, Debug, velnora::VelnoraValue)]
struct NoEq(u32);
#[velnora::input]
struct Input { #[returns(clone)] rows: Vec<(u32, u32, u32)>, #[returns(copy)] tick: u32 }
#[velnora::tracked]
struct Entity<'db> {
    key: Key,
    #[tracked] #[returns(copy)] x: u32,
    #[tracked] #[returns(copy)] y: u32,
    #[tracked] #[no_eq] extra: NoEq,
}
#[velnora::tracked(returns(clone))]
fn produce(db: &dyn View, input: Input) -> Vec<Entity<'_>> {
    let _ = input.tick(db);
    input.rows(db).into_iter().map(|(k,x,y)| Entity::new(db, Key(k), x, y, NoEq(x))).collect()
}
#[velnora::tracked(returns(clone))]
fn other(db: &dyn View, input: Input) -> Vec<Entity<'_>> {
    input.rows(db).into_iter().map(|(k,x,y)| Entity::new(db, Key(k), x, y, NoEq(x))).collect()
}
#[velnora::tracked(returns(copy))]
fn read_x<'db>(db: &'db dyn View, e: Entity<'db>) -> u32 { db.record("x"); e.x(db) }
#[velnora::tracked(returns(copy))]
fn read_y<'db>(db: &'db dyn View, e: Entity<'db>) -> u32 { db.record("y"); e.y(db) }
#[velnora::tracked(returns(copy))]
fn read_extra<'db>(db: &'db dyn View, e: Entity<'db>) -> u32 { db.record("extra"); e.extra(db).0 }
#[velnora::tracked(returns(copy))]
fn total(db: &dyn View, input: Input) -> u32 { produce(db,input).into_iter().map(|e| read_x(db,e)).sum() }
#[velnora::tracked]
struct Witness<'db> { #[returns(copy)] value: u32 }
#[velnora::tracked(returns(copy))]
fn retained<'db>(db: &'db dyn View, e: Entity<'db>) -> Witness<'db> {
    Witness::new(db, e.x(db))
}

#[test]
fn producer_identity() {
    let db = Db::default();
    let a = Input::new(&db, vec![(1,4,5),(1,4,5)], 0);
    let b = Input::new(&db, vec![(1,4,5)], 0);
    let aa = produce(&db,a); let bb = produce(&db,b); let cc = other(&db,a);
    assert_eq!((aa[0].x(&db),aa[1].y(&db),bb[0].x(&db),cc[0].y(&db)), (4,5,4,5));
    let ids = [aa[0].as_id(), aa[1].as_id(), bb[0].as_id(), cc[0].as_id(), cc[1].as_id()];
    for i in 0..ids.len() { for j in i+1..ids.len() { assert_ne!(ids[i],ids[j]); } }
}
#[test]
fn occurrence_identity() {
    let mut db = Db::default();
    let input = Input::new(&db, vec![(1,10,0),(2,20,0),(1,11,0)], 0);
    let before: Vec<_> = produce(&db,input).iter().map(|e| e.as_id()).collect();
    assert_ne!(before[0],before[1]); assert_ne!(before[0],before[2]);
    let collided = collisions(&db,input);
    assert_ne!(collided[0].as_id(), collided[1].as_id());
    assert_eq!((collided[0].key(&db).0, collided[1].key(&db).0), (1,2));
    input.set_rows(&mut db).to(vec![(2,21,0),(3,30,0),(1,12,0),(1,13,0)]);
    let after = produce(&db,input);
    assert_eq!((after[0].x(&db),after[2].x(&db),after[3].x(&db)),(21,12,13));
    assert_eq!((after[0].as_id(),after[2].as_id(),after[3].as_id()),(before[1],before[0],before[2]));
    assert!(!before.contains(&after[1].as_id()));
}
#[test]
fn field_dependencies() {
    let mut db = Db::default(); let input = Input::new(&db,vec![(1,4,8)],0);
    let e = produce(&db,input)[0]; let id = e.as_id();
    assert_eq!((read_x(&db,e),read_y(&db,e)),(4,8));
    input.set_rows(&mut db).to(vec![(1,7,8)]);
    let e = produce(&db,input)[0]; assert_eq!(e.as_id(),id);
    assert_eq!((read_x(&db,e),read_y(&db,e)),(7,8)); assert_eq!((db.count("x"),db.count("y")),(2,1));
    input.set_rows(&mut db).to(vec![(1,7,9)]);
    let e = produce(&db,input)[0]; assert_eq!(e.as_id(),id);
    assert_eq!((read_x(&db,e),read_y(&db,e)),(7,9)); assert_eq!((db.count("x"),db.count("y")),(2,2));
}
#[test]
fn always_changed() {
    let mut db = Db::default(); let input = Input::new(&db,vec![(1,4,8)],0);
    let e = produce(&db,input)[0]; let id = e.as_id(); assert_eq!(read_extra(&db,e),4);
    input.set_tick(&mut db).to(1);
    let e = produce(&db,input)[0]; assert_eq!(e.as_id(),id); assert_eq!(read_extra(&db,e),4);
    assert_eq!(db.count("extra"),2);
    input.set_rows(&mut db).to(vec![(1,9,8)]);
    let e = produce(&db,input)[0]; assert_eq!(read_extra(&db,e),9); assert_eq!(db.count("extra"),3);
}
#[test]
fn construction_boundary() {
    let db = Db::default(); let input = Input::new(&db,vec![(1,4,8)],0);
    assert_eq!(produce(&db,input)[0].x(&db),4);
    let failure = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| Entity::new(&db, Key(1),4,8,NoEq(4))));
    assert!(failure.is_err());
}
#[test]
fn retirement() {
    // FP-16.01 and the Contract fix the event carrier and affected query key;
    // FP-16.03 fixes retirement events. Physical reclamation timing is not fixed.
    let events = Arc::new(Mutex::new(Vec::new()));
    let observed = events.clone();
    let mut db = Db { storage: velnora::Storage::new(Some(Box::new(move |event| {
        observed.lock().unwrap().push(event.kind);
    }))), ..Db::default() };
    let input = Input::new(&db,vec![(1,4,8),(2,7,9)],0);
    assert_eq!(total(&db,input),11);
    let entity = produce(&db,input)[0];
    events.lock().unwrap().clear();
    let first_witness = retained(&db, entity);
    assert_eq!(first_witness.value(&db), 4);
    let first_witness = first_witness.as_id();
    let executed: Vec<_> = events.lock().unwrap().iter().filter_map(|event| match event {
        velnora::EventKind::WillExecute { database_key } => Some(*database_key),
        _ => None,
    }).collect();
    assert_eq!(executed.len(), 1);
    let retained_key = executed[0];
    let second_witness = retained(&db, produce(&db,input)[1]);
    assert_eq!(second_witness.value(&db), 7);
    let second_witness = second_witness.as_id();
    input.set_rows(&mut db).to(vec![(2,7,9)]); assert_eq!(total(&db,input),7);
    assert!(events.lock().unwrap().iter().any(|event| matches!(event,
        velnora::EventKind::DidDiscard { key } if *key == retained_key)),
        "Retired entity query result was not reported as retired");
    // FP-06.06 and FP-16.03: the retired query result's own output is retired too
    // (the live graph changes, not only the query result); the surviving entity's is not.
    let discarded: Vec<_> = events.lock().unwrap().iter().filter_map(|event| match event {
        velnora::EventKind::DidDiscard { key } => Some(key.key_index()),
        _ => None,
    }).collect();
    assert!(discarded.contains(&first_witness),
        "Output of the retired query result was not retired: {discarded:?}");
    assert!(!discarded.contains(&second_witness),
        "Output of a surviving entity's query result was retired: {discarded:?}");
    input.set_rows(&mut db).to(vec![(1,13,8),(2,7,9)]);
    let es = produce(&db,input); assert_eq!(es.len(),2); assert_eq!(es[0].x(&db),13);
    assert_eq!(total(&db,input),20);
    // FP-06.06: recreation supplies current derived results as well as fields.
    assert_eq!(retained(&db, es[0]).value(&db), 13);
    assert_eq!(retained(&db, es[1]).value(&db), 7);
}
'''

@pytest.fixture(scope="module")
def f06_client():
    with rust_project(product_dir=Path("/app"), product_name="velnora",
                      cargo=Path("/usr/local/bin/cargo"),
                      sources={"src/lib.rs": F06_RUST}) as project:
        built = project.build_tests(args=("--lib",))
        yield project, built.executable("suite_client")
