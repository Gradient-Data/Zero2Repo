# feature: F06
"""Read callback-time ordinary change deltas as edits of known state."""

from copy import deepcopy
from F04_helpers import rich_positions
from F05_helpers import decode_delta


def replay_event(before, change):
    """Interpret public edit operations, accepting equivalent run segmentation."""
    assert change['type'] == 'delta', change
    state = deepcopy(before)
    for key, op in change.get('attrs', {}).items():
        kind = op.get('type')
        if kind == 'insert':
            value = op['value']
            state['attrs'][key] = (decode_delta(value) if isinstance(value, dict)
                                   and value.get('type') == 'delta' else value)
        elif kind == 'modify':
            state['attrs'][key] = replay_event(state['attrs'][key], op['value'])
        else:
            assert kind == 'delete', op
            state['attrs'].pop(key, None)
    positions = state['positions']
    cursor = 0
    for op in change.get('children', []):
        if 'delete' in op:
            assert 0 <= op['delete'] <= len(positions) - cursor, op
            del positions[cursor:cursor + op['delete']]
        elif op.get('type') == 'insert':
            inserted = decode_delta({'type': 'delta', 'children': [op]})['positions']
            positions[cursor:cursor] = inserted
            cursor += len(inserted)
        elif op.get('type') in ('retain', 'modify'):
            count = op['retain'] if op['type'] == 'retain' else 1
            assert 0 <= count <= len(positions) - cursor, op
            for i in range(cursor, cursor + count):
                tag, value, fmt = positions[i]
                fmt = dict(fmt)
                if op['type'] == 'modify':
                    assert tag == 'node', (tag, op)
                    value = replay_event(value, op['value'])
                for key, setting in op.get('format', {}).items():
                    if setting is None:
                        fmt.pop(key, None)
                    else:
                        fmt[key] = setting
                positions[i] = (tag, value, fmt)
            cursor += count
        else:
            raise AssertionError(op)
    return state


def event_content_counts(change):
    """Count only direct insertion/deletion effects, not retention or nested edits."""
    inserted = deleted = 0
    for op in change.get('children', []):
        if 'delete' in op:
            deleted += op['delete']
        elif op.get('type') == 'insert':
            inserted += len(rich_positions({'children': [op]}))
    return inserted, deleted


def event_content_effects(change, path=()):
    """Count effects at each original child path, independent of run packing.

    Input positions advance on retention/modification/deletion, not insertion.
    Counts and independent replay together reject replacement of surviving nodes.
    """
    effects = {path: event_content_counts(change)}
    cursor = 0
    for op in change.get('children', []):
        if 'delete' in op:
            cursor += op['delete']
        elif op.get('type') == 'retain':
            cursor += op['retain']
        elif op.get('type') == 'modify':
            nested = event_content_effects(op['value'], path + (cursor,))
            assert effects.keys().isdisjoint(nested), (effects, nested)
            effects.update(nested)
            cursor += 1
    return effects
