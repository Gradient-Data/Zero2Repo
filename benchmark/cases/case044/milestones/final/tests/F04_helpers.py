# feature: F04
"""Independent string models and externally bracketed deadline observations."""
import time


def string_seed(c, key, value=b'old', *, lifetime_ms=180_000):
    deadline = time.time_ns() // 1_000_000 + lifetime_ms
    assert c.execute('SET', key, value, 'PXAT', deadline) == b'OK'
    assert c.execute('GET', key) == value
    assert c.execute('PEXPIRETIME', key) == deadline
    return deadline


def string_state(c, key, value, deadline):
    assert c.execute('GET', key) == value
    assert c.execute('PEXPIRETIME', key) == deadline


def timed_string_call(c, command, args, key, mode, amount):
    before = time.time_ns() // 1_000_000
    result = c.execute(command, *args, mode, amount)
    after = time.time_ns() // 1_000_000
    deadline = c.execute('PEXPIRETIME', key)
    if mode in ('EX', 'PX'):
        delta = amount * (1000 if mode == 'EX' else 1)
        assert before + delta <= deadline <= after + delta
    else:
        assert deadline == amount * (1000 if mode == 'EXAT' else 1)
    return result


def lcs_length(a, b):
    row = [0] * (len(b) + 1)
    for x in a:
        previous = row[:]
        for j, y in enumerate(b, 1):
            row[j] = previous[j-1] + 1 if x == y else max(previous[j], row[j-1])
    return row[-1]


def is_subsequence(value, source):
    it = iter(source)
    return all(any(x == y for y in it) for x in value)


def string_history_step(state, record):
    cmd, *args = record.arguments
    if cmd == 'MSETNX':
        pairs = list(zip(args[::2], args[1::2]))
        ok = all(k not in state for k, _ in pairs)
        if ok:
            state.update(pairs)
        return state, int(ok)
    if cmd == 'MGET':
        return state, [state.get(k) for k in args]
    key = args[0]
    old = state.get(key)
    if cmd == 'GETSET':
        state[key] = args[1]
    elif cmd == 'GETDEL':
        state.pop(key, None)
    return state, old


def bitmap_seed(c, key, data):
    """Create a bitmap through public bit writes, including its trailing zero bits."""
    for offset in range(len(data) * 8):
        bit = (data[offset // 8] >> (7 - offset % 8)) & 1
        assert c.execute('SETBIT', key, offset, bit) == 0
    assert c.execute('GET', key) == data
