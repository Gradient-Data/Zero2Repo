# feature: F08
"""Public heterogeneous query acceptance tests."""
from pathlib import Path

import pytest
from _helpers import rust_project
from F01_helpers import f01_run


RUST = r'''
use velnora::{Database, Setter};
use std::sync::atomic::{AtomicUsize, Ordering};
static CALLS: AtomicUsize = AtomicUsize::new(0);
#[velnora::input(debug)]
struct Input { #[returns(copy)] value: u32 }
#[velnora::interned(debug)]
struct Interned<'db> { #[returns(copy)] value: u32 }
#[velnora::tracked(debug)]
struct Entity<'db> { #[returns(copy)] value: u32 }
#[velnora::tracked(returns(copy))]
fn entity(db: &dyn Database, input: Input) -> Entity<'_> {
    Entity::new(db, input.value(db))
}
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, velnora::Supertype)]
enum Group<'db> { Input(Input), Entity(Entity<'db>), Interned(Interned<'db>) }
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, velnora::Supertype)]
enum Outer<'db> { Group(Group<'db>), Other(Other) }
#[velnora::input(debug)]
struct Other { #[returns(copy)] value: u32 }
#[velnora::tracked(returns(copy))]
fn value(db: &dyn Database, key: Group<'_>) -> u32 {
    CALLS.fetch_add(1, Ordering::SeqCst);
    match key { Group::Input(v) => v.value(db), Group::Entity(v) => v.value(db),
                Group::Interned(v) => v.value(db) }
}
#[velnora::tracked(returns(copy))]
fn nested(db: &dyn Database, key: Outer<'_>) -> u32 {
    match key { Outer::Group(v) => value(db, v), Outer::Other(v) => v.value(db) }
}
#[test]
fn direct() {
    let db = velnora::DatabaseImpl::new();
    let a = Input::new(&db, 11); let b = Input::new(&db, 22);
    let c = entity(&db, a); let d = Interned::new(&db, 33);
    let keys = [Group::Input(a), Group::Input(b), Group::Entity(c), Group::Interned(d)];
    for (key, expected) in keys.into_iter().zip([11, 22, 11, 33]) {
        assert_eq!(value(&db, key), expected);
    }
    assert_eq!(CALLS.load(Ordering::SeqCst), 4);
    for (key, expected) in keys.into_iter().zip([11, 22, 11, 33]) {
        assert_eq!(value(&db, key), expected);
    }
    assert_eq!(CALLS.load(Ordering::SeqCst), 4);
}
#[test]
fn nesting() {
    let mut db = velnora::DatabaseImpl::new();
    let a = Input::new(&db, 14); let b = Interned::new(&db, 29);
    let other = Other::new(&db, 41);
    let x = Outer::Group(Group::Input(a)); let y = Outer::Group(Group::Interned(b));
    assert_eq!(x, Outer::Group(Group::Input(a)));
    assert_ne!(x, Outer::Group(Group::Input(Input::new(&db, 14))));
    assert_eq!(nested(&db, x), 14); assert_eq!(nested(&db, y), 29);
    assert_eq!(nested(&db, Outer::Other(other)), 41);
    a.set_value(&mut db).to(19);
    assert_eq!(nested(&db, Outer::Group(Group::Input(a))), 19);
    assert_eq!(nested(&db, Outer::Group(Group::Interned(Interned::new(&db, 29)))), 29);
}
'''

DECLARATIONS = r'''
#[velnora::input(debug)]
struct A { #[returns(copy)] value: u32 }
#[velnora::input(debug)]
struct B { #[returns(copy)] value: u32 }
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, velnora::Supertype)]
enum Inner { A(A), B(B) }
'''


@pytest.fixture(scope="module")
def f08_client():
    with rust_project(product_dir=Path("/app"), product_name="velnora",
                      cargo=Path("/usr/local/bin/cargo"), sources={"src/lib.rs": RUST}) as project:
        built = project.build_tests(args=("--lib",))
        yield project, built.executable("suite_client")


def test_f08_t01(f08_client):
    f01_run(f08_client, "direct")


def test_f08_t02(f08_client):
    f01_run(f08_client, "nesting")


def test_f08_t03(f08_client):
    project, _ = f08_client
    path = project.root / "src/bin/empty.rs"
    path.parent.mkdir(parents=True, exist_ok=True)
    prefix = DECLARATIONS + '\n#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, velnora::Supertype)]\n'
    path.write_text(prefix + 'enum Valid { A(A) }\nfn main() {}\n')
    project.check(args=("--bin", "empty")).process.require_success()
    path.write_text(prefix + 'enum Empty {}\nfn main() {}\n')
    result = project.check(args=("--bin", "empty"))
    assert result.process.returncode != 0
    assert result.errors_in_source(path, source_root=project.root), result.process.stderr


def test_f08_t04(f08_client):
    project, _ = f08_client
    path = project.root / "src/bin/overlap.rs"
    path.parent.mkdir(parents=True, exist_ok=True)
    prefix = DECLARATIONS + '\n#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, velnora::Supertype)]\n'
    suffix = '''
#[velnora::tracked(returns(copy))]
fn query(db: &dyn velnora::Database, key: Group) -> u32 {
    match key { MATCH }
}
fn main() {
    OBSERVE
}
'''
    cases = [
        ('enum Group { A(A), B(B) }', 'Group::A(x) => x.value(db), Group::B(x) => x.value(db)', 'Group::A(a)', True),
        ('enum Group { A(A), Again(A) }', 'Group::A(x) | Group::Again(x) => x.value(db)', 'Group::A(a)', False),
        ('enum Group { Inner(Inner), A(A) }', 'Group::Inner(Inner::A(x)) | Group::A(x) => x.value(db), Group::Inner(Inner::B(x)) => x.value(db)', 'Group::A(a)', False),
    ]
    for declaration, arms, key, valid in cases:
        operations = f'let db = velnora::DatabaseImpl::new(); let a = A::new(&db, 17);'
        observation = (f'{operations} assert_eq!(query(&db, {key}), 17);' if valid else f'''
    let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {{ {operations} query(&db, {key}); }}));
    assert!(result.is_err(), "Ambiguous group was accepted");
''')
        path.write_text(prefix + declaration + suffix.replace('MATCH', arms).replace('OBSERVE', observation))
        result = project.build(args=("--bin", "overlap"))
        if result.process.returncode:
            assert not valid
            assert result.errors_in_source(path, source_root=project.root), result.process.stderr
        else:
            run = project.run(result.executable("overlap"))
            run.require_success()
