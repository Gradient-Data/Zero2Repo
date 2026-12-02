# feature: F11
"""Independent populations and predeclared statistical decisions."""
import math
import random
import time

from _helpers import RespError
from F05_helpers import hash_pairs


def summary_fields(c, command, key):
    return hash_pairs(c.execute(command, key))


def population(rng, n):
    values = [rng.getrandbits(128).to_bytes(16, 'big') for _ in range(n)]
    assert len(set(values)) == n
    return values


def nonmember(rng, values):
    known = set(values)
    while True:
        value = rng.getrandbits(128).to_bytes(16, 'big')
        if value not in known:
            return value


def batch(c, commands):
    replies = [frame.unwrap() for frame in c.pipeline(commands, timeout=120)]
    pending = list(replies)
    while pending:
        value = pending.pop()
        assert not isinstance(value, RespError), value
        if isinstance(value, list):
            pending.extend(value)
    return replies


def add_observations(c, key, values):
    for offset in range(0, len(values), 500):
        assert c.execute('TDIGEST.ADD', key, *values[offset:offset + 500]) == b'OK'


def binomial_design(p):
    # One Bernoulli per independent population. Chernoff/KL bounds apply to
    # both tails, including independent unequal probabilities bounded by p.
    # At most 20 decisions use alpha=1e-8 each (<1e-6 family-wide).
    # Cutoff 1.6p; false acceptance at 2p is at most .01 (>=99% power).
    q = 1.6 * p
    def divergence(a, b):
        return a * math.log(a / b) + (1-a) * math.log((1-a) / (1-b))
    n = math.ceil(max(math.log(1e8) / divergence(q, p),
                      math.log(100) / divergence(q, 2*p)))
    return n, math.floor(n*q)


def statistical_run(label, p, seed, trial, *, client, channels=('result',)):
    n, cutoff = binomial_design(p)
    rng = random.Random(seed)
    started = time.monotonic()
    print({'experiment': label, 'seed': seed, 'populations': n, 'cutoff': cutoff}, flush=True)
    counts = [0] * len(channels)
    request_bytes = peak_request_bytes = 0
    for i in range(n):
        # Keep the current population's wire evidence for diagnostics, rather
        # than retaining gigabytes from already-checked populations. Clearing
        # these transcripts does not touch the framed reader's pending buffer.
        client.sent.clear()
        client.received.clear()
        sample = trial(rng, i)
        request_bytes += len(client.sent)
        peak_request_bytes = max(peak_request_bytes, len(client.sent))
        if not isinstance(sample, tuple):
            sample = (sample,)
        assert len(sample) == len(channels), sample
        for j, value in enumerate(sample):
            assert value in (0, 1), value
            counts[j] += int(value)
        # A count cannot decrease: stop a demonstrably bad product once the
        # final cutoff is already exceeded, without reducing conforming samples.
        assert all(count <= cutoff for count in counts), (label, counts, i + 1, n, cutoff)
        if (i + 1) % 1000 == 0:
            print({'experiment': label, 'seed': seed, 'completed': i + 1,
                   'total': n, 'seconds': time.monotonic() - started}, flush=True)
    elapsed = time.monotonic() - started
    for channel, failures in zip(channels, counts):
        print({'experiment': label + '/' + channel, 'seed': seed,
               'populations': n, 'failures': failures, 'cutoff': cutoff,
               'seconds': elapsed, 'request_bytes': request_bytes,
               'peak_population_request_bytes': peak_request_bytes}, flush=True)
    # Each stream has independent populations. No independence is assumed
    # between the individual and batch observations of the same population.
    assert all(count <= cutoff for count in counts), (label, counts, n, cutoff)
