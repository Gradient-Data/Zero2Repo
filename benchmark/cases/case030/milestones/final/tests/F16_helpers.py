# feature: F16
"""Run real collective compilation in bounded, independent MPI jobs."""
import base64
import inspect
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _helpers import make_environment, read_json, run_command, write_text
from F00_candidate import materialize_candidate
from F00_configuration_support import require_success


def collective_observation(directory, root_source, other_source, check, *,
                           root_only=False, partitioned=False):
    directory.mkdir(parents=True)
    candidate = materialize_candidate(directory)
    # Supply the real upstream dependency offline, including license/metadata.
    dependency = directory / 'tblib-3.2.2-py3-none-any.whl'
    dependency.write_bytes(base64.b64decode(_TBLIB_WHEEL_BASE64, validate=True))
    process_count = 4 if partitioned else 3
    if partitioned:
        # Two independent groups must compile their own root's computation.
        # Neither source names nor values can stand in for communicator scope.
        for group, offset in ((0, 0), (1, 97)):
            work = directory / f'group_{group}'
            work.mkdir()
            varied = root_source.replace('x * x - 3 * y + 7',
                                         f'x * x - 3 * y + {7 + offset}')
            write_text(work, 'root_input.py', f'OFFSET = {offset}\n' + varied)
            write_text(work, 'other_input.py', other_source)
        setup = (
            'group = world.rank % 2\n'
            'work = Path(f"group_{group}").resolve()\n'
            'sys.path.insert(0, str(work))\n'
            'import root_input\nimport other_input\n'
            'os.chdir(work)\n'
            'comm = world.Split(color=group, key=-world.rank)\n'
            'assert comm.size == 2\n')
    else:
        write_text(directory, 'root_input.py', root_source)
        write_text(directory, 'other_input.py', other_source)
        # Reordered full membership preserves the original three-recipient
        # check while exposing substitution of COMM_WORLD and its ranks.
        setup = (
            'import root_input\nimport other_input\n'
            'comm = world.Split(color=0, key=-world.rank)\n'
            'assert comm.size == 3\n')
    driver = write_text(directory, 'collective_driver.py',
        'import sys\nimport os\nimport json\nfrom pathlib import Path\n'
        + f'sys.path.insert(0, {str(candidate)!r})\n'
        + f'sys.path.insert(0, {str(dependency)!r})\n'
        + 'from mpi4py import MPI\nfrom zelvori import ezelvori\n'
        + f'sys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n'
        + textwrap.dedent(inspect.getsource(check))
        + '\nworld = MPI.COMM_WORLD\n' + setup
        + "for language in ('c', 'fortran'):\n"
        + f'    check(comm, ezelvori, root_input, other_input, language, {root_only!r})\n'
        + 'comm.Barrier()\n'
        + f'Path({str(directory)!r}, f"completed_{{world.rank}}.json").write_text(json.dumps(world.rank))\n')
    result = run_command(
        # mpi4py aborts on an assertion, rather than leaving another group
        # blocked in a collective. The whole owned job also has a deadline.
        ['mpiexec', '--oversubscribe', '-n', str(process_count), sys.executable,
         '-m', 'mpi4py', driver],
        # Avoid the image's reproduced PMIx/vader shared-memory crashes.
        cwd=directory, env=make_environment({
            'PMIX_MCA_gds': 'hash', 'OMPI_MCA_btl': 'self,tcp',
            'OMPI_MCA_pml': 'ob1', 'OMPI_MCA_btl_tcp_if_include': 'lo',
            'OMPI_MCA_oob_tcp_if_include': 'lo',
        }), timeout=480,
    )
    require_success(result)
    # Receipts follow actual consumption, including positive None delivery.
    for rank in range(process_count):
        assert read_json(directory / f'completed_{rank}.json') == rank
    return result


# Unmodified PyPI tblib 3.2.2 wheel, including its BSD 2-Clause license.
# SHA-256: 26bdccf339bcce6a88b2b5432c988b266ebbe63a4e593f6b578b1d2e723d2b76
# Encoded here so feature file discovery sees only runnable Python modules.
_TBLIB_WHEEL_BASE64 = (
    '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'
    'd7eWvQ/sF9/yVCw7lO2RU5bLi4t1oAMnQFVKvZNDSFDRLRDOA6NUAqq6eMN7NjLXJjJfLKQinFVLt95k99jjzen3eTsrYhOs'
    'jENZ423Z4Hjje+vBYpKy0iF8416+bNt9odFkZeoeNNAw6fhEiU4nuzsaiCTXsO79TbA/rLWDGFvEJAO8EXlHoiYf8kbmI3/J'
    '8dACe+gt9I0XQ+H7iNShf5lYfwcw9OCuAt41VQp6uHnSu6pvWwd/LUkffwBQSwECFAMUAAAACAAnYmxbbkoTh8UIAADuHQAA'
    'EQAAAAAAAAAAAAAApIEAAAAAdGJsaWIvX19pbml0X18ucHlQSwECFAMUAAAACAAlVX9aO89NTewBAAAPBQAAEwAAAAAAAAAA'
    'AAAApIH0CAAAdGJsaWIvZGVjb3JhdG9ycy5weVBLAQIUAxQAAAAIABFibFsdcFIAcgcAAMcYAAAZAAAAAAAAAAAAAACkgREL'
    'AAB0YmxpYi9waWNrbGluZ19zdXBwb3J0LnB5UEsBAhQDFAAAAAgAN2JsW7bbULDUAgAAMgUAACYAAAAAAAAAAAAAAKSBuhIA'
    'AHRibGliLTMuMi4yLmRpc3QtaW5mby9saWNlbnNlcy9MSUNFTlNFUEsBAhQDFAAAAAgAN2JsW4+ta88/FwAA2mwAAB4AAAAA'
    'AAAAAAAAAKSB0hUAAHRibGliLTMuMi4yLmRpc3QtaW5mby9NRVRBREFUQVBLAQIUAxQAAAAIADdibFt05srsXAAAAFsAAAAb'
    'AAAAAAAAAAAAAACkgU0tAAB0YmxpYi0zLjIuMi5kaXN0LWluZm8vV0hFRUxQSwECFAMUAAAACAA3YmxbdpJrQwgAAAAGAAAA'
    'IwAAAAAAAAAAAAAApIHiLQAAdGJsaWItMy4yLjIuZGlzdC1pbmZvL3RvcF9sZXZlbC50eHRQSwECFAMUAAAACAA3YmxbHpTw'
    '35cBAABpAgAAHAAAAAAAAAAAAAAAtIErLgAAdGJsaWItMy4yLjIuZGlzdC1pbmZvL1JFQ09SRFBLBQYAAAAACAAIAEsCAAD8'
    'LwAAAAA='
)
