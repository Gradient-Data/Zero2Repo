# feature: F17
"""JSON-specific shell adapters and independent published-standard oracles."""
import copy
import json
from decimal import Decimal
from F01_helpers import sql_rows
from _helpers import StructValue, parse_json
from F15_helpers import sql_literal, write_text_material


def json_sql(value):
    return sql_literal(json.dumps(value, ensure_ascii=False)) + '::JSON'


def json_value(connection, expression):
    text = sql_rows(connection, 'SELECT ' + expression)[0][0]
    # SQL validity is observed separately whenever JSON null is a possible result.
    assert text is not None, 'Expected a valid JSON value, received SQL NULL'
    return parse_json(text)


def json_relation(source, options=''):
    argument = ('[' + ','.join(sql_literal(p) for p in source) + ']'
                if isinstance(source, (list, tuple)) else sql_literal(source))
    return f'read_json({argument}' + (',' + options if options else '') + ')'


def json_records_material(path, records, framing):
    if framing == 'array':
        text = json.dumps(records, ensure_ascii=False)
    else:
        separator = '\n' if framing == 'newline_delimited' else ' '
        text = separator.join(json.dumps(row, ensure_ascii=False) for row in records)
    return write_text_material(path, text)


def rfc6901_select(document, pointer):
    """RFC 6901 section 4 evaluation, on unique-key plain-form pointers."""
    value = document
    if not pointer:
        return value
    assert pointer.startswith('/')
    for token in pointer[1:].split('/'):
        token = token.replace('~1', '/').replace('~0', '~')
        value = value[int(token)] if isinstance(value, list) else value[token]
    return value


def rfc7396_patch(target, patch):
    """Independent RFC 7396 section 2 pseudocode; no product output is consulted."""
    if not isinstance(patch, dict):
        return copy.deepcopy(patch)
    result = copy.deepcopy(target) if isinstance(target, dict) else {}
    for key, value in patch.items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = rfc7396_patch(result.get(key), value)
    return result


def json_type_shape(logical):
    """Retain recursive SQL type metadata without internal IDs or storage widths."""
    children = ((name, json_type_shape(child)) for name, child in logical.children)
    return logical.name, (frozenset(children) if logical.name == 'STRUCT' else tuple(children))


def json_named_value(value):
    """Compare inferred struct fields by name, without pinning discovery order."""
    if isinstance(value, StructValue):
        return StructValue(tuple(sorted((name, json_named_value(child)) for name, child in value.fields)))
    if isinstance(value, tuple):
        return tuple(json_named_value(child) for child in value)
    return value


def json_content_key(value):
    """JSON equality: numeric values compare numerically; booleans remain distinct."""
    if value is None:
        return ('null',)
    if isinstance(value, bool):
        return ('boolean', value)
    if isinstance(value, (int, float, Decimal)):
        return ('number', value)
    if isinstance(value, str):
        return ('string', value)
    if isinstance(value, list):
        return ('array', tuple(json_content_key(item) for item in value))
    if isinstance(value, dict):
        return ('object', frozenset((key, json_content_key(item)) for key, item in value.items()))
    raise TypeError(f'Not a JSON value: {value!r}')


def assert_json_content(actual, expected):
    assert json_content_key(actual) == json_content_key(expected), (actual, expected)
