# feature: F13
from pathlib import Path
from F01_helpers import f01_run
from F13_helpers import f13_client
from _helpers import rust_project


def test_f13_t01(f13_client):
    f01_run(f13_client, 'results')


def test_f13_t02(f13_client):
    f01_run(f13_client, 'context_and_refresh')


def test_f13_t03(f13_client):
    f01_run(f13_client, 'entities')


def test_f13_t04(f13_client):
    f01_run(f13_client, 'results')
    cases = {
        'initial': '#[velnora::tracked(returns(copy), cycle_result = |_, _| 1, cycle_initial = |_, _, _| 0)]',
        'refine': '#[velnora::tracked(returns(copy), cycle_result = |_, _| 1, cycle_fn = |_, _, _, value| value)]',
    }
    sources = {f'src/bin/{name}.rs': attr + '\nfn query(db: &dyn velnora::Database) -> u32 { query(db) }\nfn main() { query(&velnora::DatabaseImpl::default()); }' for name, attr in cases.items()}
    with rust_project(product_dir=Path('/app'), product_name='velnora', cargo=Path('/usr/local/bin/cargo'), sources=sources) as project:
        for name in cases:
            result = project.check(args=('--bin', name))
            assert result.process.returncode != 0
            assert result.errors_in_source(project.root / f'src/bin/{name}.rs', source_root=project.root)


def test_f13_t05(f13_client):
    f01_run(f13_client, 'shared')
