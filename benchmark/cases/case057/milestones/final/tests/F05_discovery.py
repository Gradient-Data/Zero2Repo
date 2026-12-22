# feature: F05
import pathlib
import ipaddress
from urllib.parse import urlsplit
import time

from _helpers import (HTTPPeer, PeerResponse, temporary_directory, wait_for,
                      write_file, run_command)
from F01_helpers import ConfigServer, config_file, metrics_response, duration_seconds
from F05_helpers import (DNSPeer, IPv6DiscoveryPeer, discovery_response, discovery_group, discovery_config,
                         members, scraped_members, discovery_failures)


def test_f05_t01():
    with temporary_directory() as root, DNSPeer() as dns, HTTPPeer(
            lambda r: metrics_response('discovery_probe 37\n')) as peer:
        address = peer.url.split('://')[1]
        source = config_file(root / 'union.json', [discovery_group(address, 'file', region='east')])
        dns.records[('union.test.', 1)] = ['127.0.0.1']
        with HTTPPeer(lambda r: discovery_response([
                discovery_group(address, 'http', job='supplied', region='west')])) as http:
            job = dict(static_configs=[discovery_group(address, 'static', region='north')],
                file_sd_configs=[{'files': [str(source)]}],
                http_sd_configs=[{'url': http.url, 'refresh_interval': '1s'}],
                dns_sd_configs=[{'names': ['union.test.'], 'type': 'A',
                                 'port': peer.address[1], 'refresh_interval': '1s'}],
                relabel_configs=[{'source_labels': ['__meta_dns_name'], 'regex': '.+',
                                  'target_label': 'member', 'replacement': 'dns'}])
            with ConfigServer(root / 'server', discovery_config(job)) as server:
                targets = members(server, {'static', 'file', 'http', 'dns'})
                rows = scraped_members(server, {'static', 'file', 'http', 'dns'})
                for row in targets:
                    label = row['labels']
                    assert label['job'] == ('supplied' if label['member'] == 'http' else 'discovery')
                expected = {'static': 'north', 'file': 'east', 'http': 'west'}
                for row in rows:
                    label = row['metric']
                    if label['member'] in expected:
                        assert label['region'] == expected[label['member']]
                        assert label['job'] == ('supplied' if label['member'] == 'http' else 'discovery')
                assert dns.lookups('union.test.', 1)


def test_f05_t02():
    with temporary_directory() as root, HTTPPeer(lambda r: metrics_response('discovery_probe 37\n')) as peer:
        address = peer.url.split('://')[1]
        first = config_file(root / 'files' / 'one.json', [discovery_group(address, 'one')])
        second = config_file(root / 'files' / 'two.json', [discovery_group(address, 'two')])
        default = config_file(root / 'default.json', [discovery_group(address, 'default')])
        job = {'file_sd_configs': [
            {'files': [str(first.parent / '*.json')], 'refresh_interval': '1s'},
            {'files': [str(root / 'default.json')]}]}
        # Live updates use an explicit interval, allowing polling-only backends.
        # The independent default source also contributes actual changing data.
        with ConfigServer(root / 'server', discovery_config(job)) as server:
            assert duration_seconds(server.accepted()['scrape_configs'][0]['file_sd_configs'][1]['refresh_interval']) == 300
            rows = members(server, {'one', 'two', 'default'})
            scraped_members(server, {'one', 'two', 'default'})
            for row in rows:
                assert row['discoveredLabels']['__meta_filepath'] == str({'one': first, 'two': second, 'default': default}[row['labels']['member']])
            write_file(first, '{malformed')
            config_file(second, [discovery_group(address, 'replacement')])
            members(server, {'one', 'replacement', 'default'})
            scraped_members(server, {'one', 'replacement', 'default'})
            third = config_file(first.parent / 'three.json', [discovery_group(address, 'three')])
            members(server, {'one', 'replacement', 'three', 'default'})
            scraped_members(server, {'one', 'replacement', 'three', 'default'})
            first.unlink()
            third.unlink()
            members(server, {'replacement', 'default'})
            scraped_members(server, {'replacement', 'default'})

            # FP-05.02: a source using the default refresh also updates without
            # a main reload; filesystem watchers may deliver earlier.
            config_file(default, [discovery_group(address, 'changed')])
            members(server, {'replacement', 'changed'}, timeout=320)
            scraped_members(server, {'replacement', 'changed'})


def test_f05_t03():
    with temporary_directory() as root, HTTPPeer(lambda r: metrics_response('discovery_probe 37\n')) as peer:
        address = peer.url.split('://')[1]
        state = [discovery_response([discovery_group(address, 'initial')])]
        with HTTPPeer(lambda r: state[0]) as http:
            config = discovery_config({'http_sd_configs': [{'url': http.url, 'refresh_interval': '1s'}]})
            with ConfigServer(root, config) as server:
                members(server, {'initial'})
                scraped_members(server, {'initial'})
                state[0] = discovery_response([discovery_group(address, 'new')])
                members(server, {'new'})
                scraped_members(server, {'new'})
                for bad in [PeerResponse(503), PeerResponse(200, (('Content-Type', 'application/json'),), b'{'),
                            discovery_response([{'targets': 'not-a-list'}])]:
                    before = discovery_failures(server)
                    state[0] = bad
                    wait_for(lambda: discovery_failures(server), lambda n: n >= before + 2)
                    assert {r['labels']['member'] for r in server.targets()} == {'new'}
                    scraped_members(server, {'new'})
                state[0] = discovery_response([])
                members(server, set())
                scraped_members(server, set())
                state[0] = discovery_response([discovery_group(address, 'returned')])
                members(server, {'returned'})
                scraped_members(server, {'returned'})
                before = discovery_failures(server)
                http.close()
                wait_for(lambda: discovery_failures(server), lambda n: n > before)
                assert {r['labels']['member'] for r in server.targets()} == {'returned'}
                scraped_members(server, {'returned'})


def test_f05_t04():
    with temporary_directory() as root, HTTPPeer(lambda r: metrics_response('discovery_probe 37\n')) as peer:
        address = peer.url.split('://')[1]
        times = []
        state = [discovery_response([discovery_group(address, 'before')])]
        def respond(request):
            times.append(time.monotonic())
            return state[0]
        with HTTPPeer(respond) as http:
            for interval, seconds in [('2s', 2), (None, 60)]:
                times.clear()
                sd = {'url': http.url}
                if interval:
                    sd['refresh_interval'] = interval
                config = discovery_config({'http_sd_configs': [sd]})
                directory = root / str(seconds)
                with ConfigServer(directory, config) as server:
                    members(server, {'before'})
                    scraped_members(server, {'before'})
                    effective = server.accepted()['scrape_configs'][0]['http_sd_configs'][0]
                    if 'refresh_interval' in effective:
                        assert duration_seconds(effective['refresh_interval']) == seconds
                    wait_for(lambda: list(times), lambda ts: len(ts) >= 2, timeout=seconds + 20)
                    # Scheduling reserve is not a performance requirement.
                    assert seconds * .8 <= times[1] - times[0] <= seconds + 15
                state[0] = discovery_response([discovery_group(address, 'after')])
                count = len(times)
                with ConfigServer(directory, config) as server:
                    members(server, {'after'})
                    server.expect_value('discovery_probe{member="after"}', 37)
                    assert len(times) > count
                state[0] = discovery_response([discovery_group(address, 'before')])


def test_f05_t05():
    with temporary_directory() as root, DNSPeer() as dns, IPv6DiscoveryPeer() as ipv6, HTTPPeer(
            lambda r: metrics_response('discovery_probe 37\n'), host='0.0.0.0') as peer:
        port = peer.address[1]
        kinds = [('A', 1, '127.0.0.1'), ('AAAA', 28, '::1'),
                 ('MX', 15, 'localhost.'), ('NS', 2, 'localhost.'), ('SRV', 33, ('localhost.', port))]
        jobs = []
        for kind, number, answer in kinds:
            name = kind.lower() + '.test.'
            dns.records[(name, number)] = [answer]
            sd = {'names': [name], 'port': ipv6.port if kind == 'AAAA' else port, 'refresh_interval': '2s'}
            if kind != 'SRV':
                sd['type'] = kind
            else:
                sd['port'] = 1  # SRV must use the record's port, not this setting.
            jobs.append({'job_name': kind, 'dns_sd_configs': [sd]})
        # The A arm also exercises the omitted thirty-second refresh.
        jobs[0]['dns_sd_configs'].append({'names': ['default.test.'], 'type': 'A', 'port': port})
        dns.records[('default.test.', 1)] = ['127.0.0.4']
        from F02_helpers import relabel_config
        with ConfigServer(root, relabel_config(jobs)) as server:
            targets = wait_for(server.targets, lambda rows: len(rows) == 6)
            assert {r['discoveredLabels']['__meta_dns_name'].lower().rstrip('.') for r in targets} == {k.lower() + '.test' for k, _, _ in kinds} | {'default.test'}
            effective = server.accepted()['scrape_configs'][0]['dns_sd_configs'][1]
            if 'refresh_interval' in effective:
                assert duration_seconds(effective['refresh_interval']) == 30
            for row in targets:
                labels = row['discoveredLabels']
                kind = row['scrapePool']
                queried = labels['__meta_dns_name'].lower().rstrip('.')
                assert queried == ('default.test' if queried == 'default.test' else kind.lower() + '.test')
                host = '127.0.0.4' if queried == 'default.test' else '127.0.0.1' if kind == 'A' else '::1' if kind == 'AAAA' else 'localhost'
                endpoint = urlsplit('http://' + labels['__address__'])
                assert endpoint.port == (ipv6.port if kind == 'AAAA' else port)
                if kind in ('A', 'AAAA'):
                    assert ipaddress.ip_address(endpoint.hostname) == ipaddress.ip_address(host)
                else:
                    assert endpoint.hostname.lower().rstrip('.') == host
                if kind in ('MX', 'NS', 'SRV'):
                    assert labels['__meta_dns_' + kind.lower() + '_record_target'].lower().rstrip('.') == 'localhost'
                if kind == 'SRV':
                    assert int(labels['__meta_dns_srv_record_port']) == port
            wait_for(lambda: server.vector('discovery_probe'), lambda rows: len(rows) == 6)
            assert all(float(r['value'][1]) == 37 for r in server.vector('discovery_probe'))
            for kind, number, _ in kinds:
                assert dns.lookups(kind.lower() + '.test.', number)
            dns.records[('a.test.', 1)] = ['127.0.0.2', '127.0.0.5']
            dns.records[('default.test.', 1)] = ['127.0.0.3']
            wait_for(server.targets, lambda rows: any(r['discoveredLabels']['__address__'] == f'127.0.0.2:{port}' for r in rows), timeout=20)
            wait_for(server.targets, lambda rows: any(r['discoveredLabels']['__address__'] == f'127.0.0.3:{port}' for r in rows), timeout=45)
            for name, seconds in [('a.test.', 2), ('default.test.', 30)]:
                lookups = dns.lookups(name, 1)
                assert len(lookups) >= 2
                assert seconds * .8 <= lookups[1] - lookups[0] <= seconds + 15
            wait_for(lambda: server.vector('discovery_probe'),
                     lambda rows: {r['metric']['instance'] for r in rows if r['metric']['job'] == 'A'} == {f'127.0.0.2:{port}', f'127.0.0.5:{port}', f'127.0.0.3:{port}'}
                     and all(float(r['value'][1]) == 37 for r in rows), timeout=20)
            addresses = {r['discoveredLabels']['__address__'] for r in server.targets() if r['scrapePool'] == 'A'}
            assert addresses == {f'127.0.0.2:{port}', f'127.0.0.5:{port}', f'127.0.0.3:{port}'}


def test_f05_t06():
    with temporary_directory() as root:
        for kind in ['SRV', 'A', 'AAAA', 'MX', 'NS', 'TXT']:
            for port in ([None, 9123] if kind != 'TXT' else [9123]):
                sd = {'names': ['config.test.'], 'type': kind}
                if port is not None:
                    sd['port'] = port
                path = config_file(root / 'check.json', discovery_config({'dns_sd_configs': [sd]}))
                result = run_command([str(pathlib.Path.cwd() / 'velmoratool'), 'check', 'config', str(path)], timeout=20)
                valid = kind == 'SRV' or (kind != 'TXT' and port is not None)
                assert result.returncode == (0 if valid else 1), result
                if not valid:
                    assert result.stderr, result


def test_f05_t07():
    with temporary_directory() as root, HTTPPeer(lambda r: metrics_response('discovery_probe 37\n')) as peer:
        address = peer.url.split('://')[1]
        source = config_file(root / 'targets.json', [discovery_group(address, n) for n in ['keep', 'drop']])
        job = {'file_sd_configs': [{'files': [str(source)], 'refresh_interval': '1s'}],
               'target_limit': 1, 'relabel_configs': [{'source_labels': ['member'], 'regex': 'drop', 'action': 'drop'}]}
        with ConfigServer(root / 'server', discovery_config(job)) as server:
            members(server, {'keep'})
            scraped_members(server, {'keep'})
            dropped = server.data('targets', state='any')['droppedTargets']
            assert {r['discoveredLabels']['member'] for r in dropped} == {'drop'}
            config_file(source, [discovery_group(address, n) for n in ['keep', 'extra', 'drop']])
            members(server, {'keep', 'extra'})
            wait_for(server.targets, lambda rows: all(r['health'] == 'down' and r['lastError'] for r in rows))
            wait_for(lambda: server.vector('up'), lambda rows: len(rows) == 2 and all(float(r['value'][1]) == 0 for r in rows))
            count = len(peer.requests)
            time.sleep(3)
            assert len(peer.requests) == count
            config_file(source, [discovery_group(address, 'extra')])
            members(server, {'extra'})
            scraped_members(server, {'extra'})
        for limit in [None, 0]:
            settings = {'static_configs': [discovery_group(address, n) for n in ['one', 'two']]}
            if limit is not None:
                settings['target_limit'] = limit
            with ConfigServer(root / str(limit), discovery_config(settings)) as server:
                members(server, {'one', 'two'})
                scraped_members(server, {'one', 'two'})
