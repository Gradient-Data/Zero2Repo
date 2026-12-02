# feature: F10
"""Operator console files and labeled rendered output through HTTP."""
from _helpers import http_request, parse_xml, write_file, wait_for
from F01_helpers import config_file
from F03_helpers import StorageServer


def console_server(directory, pages, *, libraries='', rules=()):
    for name, text in pages.items():
        write_file(directory / 'consoles' / name, text)
    write_file(directory / 'libraries' / 'shared.lib', libraries)
    config = {'global': {'external_labels': {'site': 'west'}, 'evaluation_interval': '1s'},
              'scrape_configs': []}
    if rules:
        path = config_file(directory / 'rules.json',
                           {'groups': [{'name': 'templates', 'rules': list(rules)}]})
        config['rule_files'] = [str(path)]
    return StorageServer(directory, config, flags=(
        '--web.console.templates=' + str(directory / 'consoles'),
        '--web.console.libraries=' + str(directory / 'libraries'),
        '--web.external-url=https://monitor.example.net/public',
        '--web.route-prefix=/'))


def console_reply(server, name, params=(), *, status=200):
    response = http_request(server.url + '/consoles/' + name, params=params)
    assert response.status == status, (response.status, response.text())
    return response


def console_tree(server, name, params=()):
    return parse_xml(console_reply(server, name, params).body)


def template_alert(server, name):
    def read():
        rows = [r for g in server.data('rules')['groups'] for r in g['rules'] if r['name'] == name]
        assert len(rows) == 1, rows
        return rows[0]
    row = wait_for(read, lambda r: r['state'] == 'firing' and bool(r['alerts']),
                   timeout=20, description='rendered firing alert ' + name)
    assert row['health'] == 'ok', row
    assert len(row['alerts']) == 1, row
    return row['alerts'][0]
