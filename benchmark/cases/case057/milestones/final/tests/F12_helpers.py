# feature: F12
"""Alert API observations and externally supplied condition/history samples."""
import datetime
import time
from _helpers import wait_for
from F03_helpers import send_storage, storage_series
from F09_helpers import rule_state
from F11_helpers import recording_history


def alert_epoch(text):
    return datetime.datetime.fromisoformat(text.replace('Z', '+00:00')).timestamp()


def alert_rule(server, name):
    return rule_state(server, name, 'ok')


def alert_state(server, name, state, count=1):
    return wait_for(lambda: alert_rule(server, name),
                    lambda r: r['state'] == state and len(r['alerts']) == count,
                    timeout=25, description=f'{name}: {state}/{count}')


def first_firing_epoch(server, name):
    rows = wait_for(lambda: recording_history(server, 'ALERTS{alertname="' + name + '",alertstate="firing"}'),
                    lambda rows: any(row['values'] for row in rows),
                    timeout=15, description=f'{name} stored firing transition')
    return min(stamp for row in rows for stamp, _ in row['values'])


def alert_input(server, value):
    stamp = time.time()
    reply = send_storage(server, storage_series({'__name__': 'alert_gate'}, [(int(stamp*1000), value)]))
    assert reply.status == 204, reply.text()
    # Observe an evaluation whose query timestamp is safely after the write.
    wait_for(lambda: server.data('rules')['groups'],
             lambda groups: all(alert_epoch(g['lastEvaluation']) > stamp + .5 for g in groups),
             timeout=15, description='evaluation after condition update')
    return stamp


def alert_series(server, name, states):
    expected = {(state, side, 1.0) for state, side in states}
    rows = wait_for(lambda: server.vector('ALERTS{alertname="' + name + '"}'),
                    lambda rows: {(r['metric']['alertstate'], r['metric'].get('side', ''), float(r['value'][1]))
                                  for r in rows} == expected,
                    timeout=15, description=f'{name} current synthetic states {expected}')
    return rows
