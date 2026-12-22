# feature: F11
"""Recording-rule fixtures and raw stored-sample observations."""
import time
from F01_helpers import config_file
from F07_helpers import expression_data
from _helpers import wait_for


def recording_config(root, groups, **global_settings):
    path = config_file(root / 'rules.json', {'groups': groups})
    return {'global': {'evaluation_interval': '400ms', **global_settings},
            'scrape_configs': [], 'rule_files': [str(path)]}


def recording_history(server, name):
    data = expression_data(server, name + '[1m]', at=time.time())
    assert data['resultType'] == 'matrix', data
    return data['result']


def recorded_points(server, name, minimum=3):
    rows = wait_for(lambda: recording_history(server, name),
                    lambda rows: len(rows) == 1 and len(rows[0]['values']) >= minimum,
                    timeout=25, description=f'{name} stored samples')
    return rows[0]['values']
