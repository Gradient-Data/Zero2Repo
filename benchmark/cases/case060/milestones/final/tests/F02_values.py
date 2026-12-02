# feature: F02
"""Acceptance tests for access modes, borrow safety and retained values."""

from F01_helpers import f01_run
from F02_helpers import F02_RUST, f02_client, f02_check_client


def test_f02_t01(f02_client):
    f01_run(f02_client, "field_modes")


def test_f02_t02(f02_client):
    f01_run(f02_client, "query_modes")


def test_f02_t03(f02_client):
    f01_run(f02_client, "container_modes")


def test_f02_t04(f02_client):
    f01_run(f02_client, "independent_owned")
    project, _ = f02_client
    setup = r'''
fn main() {
    let mut db = velnora::DatabaseImpl::new();
    let i = Modes::new(&db, "value".into(), "reference".into(), 11, "clone".into(), "deref".into());
    let intern = InternModes::new(&db, "intern".to_owned(), "reference".to_owned(), 12, "clone".to_owned(), "deref".to_owned());
    let tracked = TrackModes::new(&db, "tracked".into(), "reference".into(), 13, "clone".into(), "deref".into());
    let b = Branches::new(&db, Some("optional".into()), Some("optional".into()),
                          Ok("success".into()), Ok("success".into()));
'''
    # Each near-neighbor moves only the last use of the borrow. Rejection must
    # be the Rust database-borrow error in this client, not an unrelated error.
    for access in ["i.plain(&db)", "i.reference(&db)", "i.dereferenced(&db)",
                   "intern.plain(&db)", "tracked.plain(&db)",
                   "query_default(&db, i)", "query_ref(&db, i)", "query_deref(&db, i)",
                   "b.optional(&db)", "b.optional_deref(&db)",
                   "b.result(&db)", "b.result_deref(&db)",
                   "optional_ref(&db, b)", "optional_deref(&db, b)",
                   "result_ref(&db, b)", "result_deref(&db, b)"]:
        before = f"let view = {access};\n"
        use = 'let _ = std::hint::black_box(view);\n'
        update = 'i.set_plain(&mut db).to("changed".into());\n'
        f02_check_client(project, F02_RUST + setup + before + use + update + "}", reject=False)
        f02_check_client(project, F02_RUST + setup + before + update + use + "}",
                         reject=True, borrow_error=True)


def test_f02_t05(f02_client):
    f01_run(f02_client, "retention_shapes")
    project, _ = f02_client
    # Static reference is legal, while the otherwise identical ordinary
    # database-lifetime reference is not safe for automatic retention.
    template = r'''
#[derive(Clone, Debug, PartialEq, Eq, Hash, velnora::VelnoraValue)]
struct Reference%s { value: &%s str }
#[velnora::interned]
struct Holder<'db> { value: Reference%s }
fn main() {}
'''
    f02_check_client(project, template % ("", "'static", ""), reject=False)
    f02_check_client(project, template % ("<'db>", "'db", "<'db>"), reject=True)
    # Generic eligibility must not accidentally allow an ordinary borrowed
    # instantiation merely because the generic declaration itself compiles.
    generic = r'''
#[derive(velnora::VelnoraValue)]
struct Composite<T>(T);
fn require<T: velnora::VelnoraValue>(_: T) {}
fn use_value%s(value: %s) { require(Composite(value)); }
fn main() {}
'''
    f02_check_client(project, generic % ("", "String"), reject=False)
    f02_check_client(project, generic % ("<'a>", "&'a str"), reject=True)


def test_f02_t06(f02_client):
    f01_run(f02_client, "retention_assurances")
    project, _ = f02_client
    # The same declaration has two independent predicates. Exercise one
    # unsatisfied predicate at a time, with both satisfied in the neighbor.
    declaration = r'''
use std::marker::PhantomData;
struct Foreign<T, U>(PhantomData<fn() -> (T, U)>);
#[derive(velnora::VelnoraValue)]
struct Eligible<'a>(PhantomData<&'a ()>);
#[derive(velnora::VelnoraValue)]
struct Assured<T, U> {
    // SAFETY: The marker stores no T or U values and has no destructor.
    #[velnora_value(unsafe(prove(T: velnora::VelnoraValue, U: 'static)))]
    value: Foreign<T, U>,
}
fn require<T: velnora::VelnoraValue>(_: T) {}
fn exercise<'a>(_: &'a str) {
'''
    for first, second, rejected in [
        ("Eligible<'a>", "String", False),
        ("&'a str", "String", True),
        ("Eligible<'a>", "&'a str", True),
    ]:
        source = declaration + f"require(Assured::<{first}, {second}> {{ value: Foreign(PhantomData) }});\n}}\nfn main() {{ exercise(\"live\"); }}"
        f02_check_client(project, source, reject=rejected)


def test_f02_t07(f02_client):
    f01_run(f02_client, "custom_views")
    project, _ = f02_client
    setup = r'''
fn main() {
    let mut db = velnora::DatabaseImpl::new();
    let w = Window { prefix: "pre".into(), selected: "selection".into(), suffix: "tail".into() };
    let i = Custom::new(&db, w.clone(), w.clone());
'''
    for access, use in [
        ("i.first(&db)", 'assert_eq!(view.0, "selection");'),
        ("i.second(&db)", 'assert_eq!(view, b"tail");'),
        ("custom_ref(&db, i)", 'assert_eq!(view.0, "selection");'),
        ("custom_deref(&db, i)", 'assert_eq!(view, b"tail");'),
    ]:
        before = f"let view = {access};\n"
        update = "i.set_first(&mut db).to(w);\n"
        f02_check_client(project, F02_RUST + setup + before + use + update + "}", reject=False)
        f02_check_client(project, F02_RUST + setup + before + update + use + "}",
                         reject=True, borrow_error=True)
