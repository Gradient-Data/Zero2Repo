# feature: F16
"""Independent Parquet materials; bundled CPython 3.13 Linux PyArrow wheel."""
import sys
import tempfile
import zipfile
from pathlib import Path
from F15_helpers import sql_literal

_arrow_directory = tempfile.TemporaryDirectory(prefix='F16_arrow_')
with zipfile.ZipFile(Path(__file__).with_name('F16_pyarrow.whl')) as archive:
    archive.extractall(_arrow_directory.name)
sys.path.insert(0, _arrow_directory.name)
import pyarrow as pa
import pyarrow.parquet as pq
import pyarrow.dataset as ds


def parquet_material(path, rows, schema=None, **options):
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), path, **options)
    return path


def parquet_relation(source, options=''):
    argument = ('[' + ','.join(sql_literal(p) for p in source) + ']'
                if isinstance(source, (list, tuple)) else sql_literal(source))
    return f'read_parquet({argument}' + (',' + options if options else '') + ')'


def independent_rows(path):
    # ParquetFile avoids accidental Hive inference from a file's parent path.
    return pq.ParquetFile(path).read().to_pylist()
