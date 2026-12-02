# feature: F06
"""Bounded blocking-request coordination and independent atomic list model."""
import select

from _helpers import parse_client_list, wait_until


class BlockingRequest:
    """Own a client; send once, observe processed command, then read one reply.

    Command-field readiness is coordination only. Tests must check delivery and actual data
    mutations, not infer successful queue consumption from the command field.
    """
    def __init__(self, server, name):
        self.client = server.client(timeout=6)
        self.name = name

    def __enter__(self):
        assert self.client.execute('CLIENT', 'SETNAME', self.name) == b'OK'
        return self

    def start(self, observer, *command):
        self.client.send(*command)

        def registered(remaining):
            records = parse_client_list(observer.execute('CLIENT', 'LIST', timeout=min(remaining, 2)))
            matches = [row for row in records if row['name'] == self.name]
            assert len(matches) == 1, records
            return matches[0]['cmd'].lower() == command[0].lower()
        wait_until(registered, timeout=3, description='blocking command processing')

    def pending(self, duration=0.15):
        readable, _, _ = select.select([self.client.socket], [], [], duration)
        assert not readable, 'blocking request replied or closed before producer/timeout'

    def result(self, timeout=5):
        return self.client.read_reply(timeout=timeout)

    def __exit__(self, *exc):
        self.client.close()


def list_history_step(state, record):
    command, *args = record.arguments
    if command == 'LRANGE':
        return state, list(state[args[0]])
    source, destination, src_end, dst_end = args
    value = None
    if state[source]:
        value = state[source].pop(0 if src_end == 'LEFT' else -1)
        if dst_end == 'LEFT':
            state[destination].insert(0, value)
        else:
            state[destination].append(value)
    return state, value
