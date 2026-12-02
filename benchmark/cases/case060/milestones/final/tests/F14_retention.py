# feature: F14
from pathlib import Path
from F01_helpers import f01_run
from F14_helpers import f14_client
from _helpers import rust_project


def test_f14_t01(f14_client):
    f01_run(f14_client, 'default_unlimited')


def test_f14_t02(f14_client):
    f01_run(f14_client, 'capacities')


def test_f14_t03(f14_client):
    f01_run(f14_client, 'recompute_and_caller')


def test_f14_t04(f14_client):
    f01_run(f14_client, 'disable')


def test_f14_t05():
    template = '''
#[velnora::tracked] struct Key<'db> { #[returns(copy)] value: u32 }
#[velnora::tracked(returns(copy)%s)]
fn query(db: &dyn velnora::Database, key: Key<'_>) -> u32 { key.value(db) }
#[velnora::tracked(returns(copy))]
fn producer(db: &dyn velnora::Database) -> u32 {
    let k = Key::new(db, 7); %s query(db, k)
}
fn main() { let db = velnora::DatabaseImpl::default(); assert_eq!(producer(&db), %s); }
'''
    cases = {'specified': (', specify', 'query::specify(db, k, 9);', 9),
             'bounded': (', lru = 2', '', 7),
             'conflict': (', specify, lru = 2', 'query::specify(db, k, 9);', 9)}
    sources = {f'src/bin/{name}.rs': template % options for name, options in cases.items()}
    # Keep assertions about values out of the invalid operation's capture.
    sources['src/bin/conflict.rs'] = sources['src/bin/conflict.rs'].replace(
        'let db = velnora::DatabaseImpl::default(); assert_eq!(producer(&db), 9);', '''
        let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            let db = velnora::DatabaseImpl::default(); producer(&db);
        }));
        assert!(result.is_err(), "Incompatible result ownership was accepted");
        ''')
    with rust_project(product_dir=Path('/app'), product_name='velnora', cargo=Path('/usr/local/bin/cargo'), sources=sources) as project:
        for name in ('specified', 'bounded'):
            result = project.build(args=('--bin', name))
            project.run(result.executable(name)).require_success()
        result = project.build(args=('--bin', 'conflict'))
        if result.process.returncode:
            assert result.errors_in_source(project.root / 'src/bin/conflict.rs', source_root=project.root), result.process.stderr
        else:
            project.run(result.executable('conflict')).require_success()
