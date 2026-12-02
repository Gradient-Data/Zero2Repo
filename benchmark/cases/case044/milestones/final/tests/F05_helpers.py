# feature: F05
"""Public field deadline readers and bounded expiration observations."""
import time
from _helpers import wait_until

HFE_SETTINGS = {'hash-encoding-mode': 'field-expiration'}


def hash_pairs(reply):
    assert isinstance(reply, list) and len(reply) % 2 == 0, reply
    pairs = list(zip(reply[::2], reply[1::2]))
    assert len(dict(pairs)) == len(pairs), reply
    return dict(pairs)


def field_info(c, command, key, *fields):
    reply = c.execute(command, key, 'FIELDS', len(fields), *fields)
    assert isinstance(reply, list) and len(reply) == len(fields), reply
    assert all(isinstance(v, int) for v in reply), reply
    return reply


def field_deadlines(c, key, *fields):
    return field_info(c, 'HPEXPIRETIME', key, *fields)


def field_expire(c, command, key, amount, *fields, condition=None):
    options = () if condition is None else (condition,)
    return c.execute(command, key, amount, *options, 'FIELDS', len(fields), *fields)


def field_seed(c, key, field='f', value='value', lifetime_ms=180000):
    assert c.execute('HSET', key, field, value) in (0, 1)
    deadline = time.time_ns() // 1000000 + lifetime_ms
    assert field_expire(c, 'HPEXPIREAT', key, deadline, field) == [1]
    assert field_deadlines(c, key, field) == [deadline]
    return deadline


def field_timed(c, command, key, amount, fields, unit_ms, relative):
    before = time.time_ns() // 1000000
    result = field_expire(c, command, key, amount, *fields)
    after = time.time_ns() // 1000000
    deadlines = field_deadlines(c, key, *fields)
    for deadline in deadlines:
        if relative:
            assert before + amount * unit_ms <= deadline <= after + amount * unit_ms
        else:
            assert deadline == amount * unit_ms
    return result, deadlines


def fields_eventually(c, key, fields, expected):
    def probe(remaining):
        reply = c.execute('HMGET', key, *fields, timeout=remaining)
        assert isinstance(reply, list) and len(reply) == len(fields), reply
        assert all(value is None or isinstance(value, bytes) for value in reply), reply
        return reply == expected
    return wait_until(probe, timeout=5, description='field visibility after deadline')


def after_field_deadline(deadline):
    # Wait by wall time without reading fields (which could trigger cleanup).
    wait_until(lambda remaining: time.time_ns() // 1000000 > deadline + 20,
               timeout=5, description='assigned field deadline elapsed')
