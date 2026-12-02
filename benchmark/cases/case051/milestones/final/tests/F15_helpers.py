# feature: F15
"""Independent local exchange materials and parsers for file-format features."""
import csv
import gzip
import io
import json
from pathlib import Path

from F01_helpers import sql_ok


def sql_literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def write_text_material(path, text):
    path = Path(path)
    path.write_text(text, encoding='utf-8', newline='')
    return path


def csv_material(path, rows, *, delimiter=',', quotechar='"', escapechar=None,
                 doublequote=True):
    stream = io.StringIO(newline='')
    csv.writer(stream, delimiter=delimiter, quotechar=quotechar,
               escapechar=escapechar, doublequote=doublequote,
               lineterminator='\n').writerows(rows)
    return write_text_material(path, stream.getvalue())


def compress_material(data, compression):
    if compression == 'none':
        return data
    if compression == 'gzip':
        return gzip.compress(data)
    if compression == 'zstd':
        import zstandard
        return zstandard.ZstdCompressor().compress(data)
    raise ValueError(compression)


def decompress_material(data, compression):
    if compression == 'none':
        return data
    if compression == 'gzip':
        return gzip.decompress(data)
    if compression == 'zstd':
        import zstandard
        with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data)) as reader:
            return reader.read()
    raise ValueError(compression)


def exchange_csv_records(path, *, compression='none', **dialect):
    text = decompress_material(Path(path).read_bytes(), compression).decode('utf-8')
    return tuple(tuple(row) for row in csv.reader(io.StringIO(text, newline=''), **dialect))


def json_material(path, value):
    return write_text_material(path, json.dumps(value, ensure_ascii=False))


def csv_relation(path, options):
    if isinstance(path, (list, tuple)):
        argument = '[' + ','.join(sql_literal(p) for p in path) + ']'
    else:
        argument = sql_literal(path)
    return f'read_csv({argument}, {options})'


def csv_result(connection, path, options, projection='*', suffix=''):
    return sql_ok(connection, f'SELECT {projection} FROM {csv_relation(path, options)} {suffix}')
