# feature: F03
"""Independent WKT/WKB readers for the spatial interchange assertions."""
import math
import re
import struct


def geometry_wkt(text):
    tokens = []
    end = 0
    for match in re.finditer(r'[A-Za-z]+|[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?|[(),]', text):
        assert not text[end:match.start()].strip(), 'Invalid WKT token'
        tokens.append(match.group())
        end = match.end()
    assert not text[end:].strip(), 'Trailing WKT material'
    index = 0

    def take():
        nonlocal index
        token = tokens[index]
        index += 1
        return token

    def group():
        assert take() == '('
        values = []
        while tokens[index] != ')':
            if tokens[index] == '(':
                values.append(group())
            else:
                point = []
                while tokens[index] not in (',', ')'):
                    point.append(float(take()))
                values.append(tuple(point))
            if tokens[index] == ',':
                take()
        take()
        return tuple(values)

    def geom():
        kind = take().upper()
        dim = ''
        if tokens[index].upper() in ('Z', 'M', 'ZM'):
            dim = take().upper()
        if tokens[index].upper() == 'EMPTY':
            take()
            return kind, dim, ()
        if kind == 'GEOMETRYCOLLECTION':
            assert take() == '('
            children = [geom()]
            while tokens[index] == ',':
                take()
                children.append(geom())
            assert take() == ')'
            data = tuple(children)
        else:
            data = group()
            if kind == 'POINT':
                assert len(data) == 1
                data = data[0]
            if kind == 'MULTIPOINT':
                data = tuple(p[0] if len(p) == 1 and isinstance(p[0], tuple) else p for p in data)
        return kind, dim, data

    result = geom()
    assert index == len(tokens)
    return result


def geometry_wkb(blob):
    """Decode standard endian markers and ISO dimensional type numbers."""
    offset = 0
    names = ('', 'POINT', 'LINESTRING', 'POLYGON', 'MULTIPOINT',
             'MULTILINESTRING', 'MULTIPOLYGON', 'GEOMETRYCOLLECTION')

    def geom():
        nonlocal offset
        marker = blob[offset]
        assert marker in (0, 1)
        endian = '<' if marker else '>'
        offset += 1

        def read(fmt):
            nonlocal offset
            result = struct.unpack_from(endian + fmt, blob, offset)
            offset += struct.calcsize(endian + fmt)
            return result[0] if len(result) == 1 else result

        code = read('I')
        # Both ISO WKB and EWKB dimensional flags are public binary forms.
        z = bool(code & 0x80000000)
        m = bool(code & 0x40000000)
        assert not code & 0x20000000  # no SRID in these unassigned fixtures
        code &= 0x0fffffff
        dimension, kind = divmod(code, 1000)
        z = z or dimension in (1, 3)
        m = m or dimension in (2, 3)
        dim = 'ZM' if z and m else 'Z' if z else 'M' if m else ''
        count = 2 + int(z) + int(m)

        def point():
            return tuple(read('d') for _ in range(count))

        def line():
            return tuple(point() for _ in range(read('I')))

        if kind == 1:
            data = point()
            if all(math.isnan(x) for x in data):
                data = ()
        elif kind == 2:
            data = line()
        elif kind == 3:
            data = tuple(line() for _ in range(read('I')))
        else:
            assert kind in (4, 5, 6, 7)
            children = tuple(geom() for _ in range(read('I')))
            if kind != 7:
                assert all(c[0] == names[kind - 3] and c[1] == dim for c in children)
                data = tuple(c[2] for c in children)
            else:
                data = children
        return names[kind], dim, data

    result = geom()
    assert offset == len(blob), 'Trailing WKB data'
    return result


def point_binary(x, y, endian='<'):
    return bytes([int(endian == '<')]) + struct.pack(endian + 'Idd', 1, x, y)


def collection_binary(children, endian='<'):
    return bytes([int(endian == '<')]) + struct.pack(endian + 'II', 7, len(children)) + b''.join(children)


def binary_geometry_sql(blob):
    return "ST_GeomFromWKB(from_hex('" + blob.hex() + "'))"
