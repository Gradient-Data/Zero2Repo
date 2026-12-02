# feature: F07
"""Set result readers and an independent atomic-movement model."""


def set_members(reply):
    assert isinstance(reply, list), reply
    assert all(isinstance(member, bytes) for member in reply), reply
    assert len(reply) == len(set(reply)), reply
    return set(reply)


def set_history_step(state, record):
    command, *args = record.arguments
    if command == 'SMEMBERS':
        return state, state[args[0]]
    source, destination, member = args
    found = member in state[source]
    if found:
        state[source].remove(member)
        state[destination].add(member)
    return state, int(found)
