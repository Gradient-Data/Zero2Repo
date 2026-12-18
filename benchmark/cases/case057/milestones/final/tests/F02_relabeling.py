# feature: F02
import json
import time
from urllib.parse import urlsplit, parse_qs

from _helpers import HTTPPeer, PeerResponse, temporary_directory, wait_for, http_request
from F01_helpers import (ConfigServer, config_file, metrics_response, duration_seconds,
                         exposition_samples)
from F02_helpers import (relabel_steps, relabel_job, set_label, relabel_config,
                         check_relabel_config, target_for, relabel_tls)


def test_f02_t01():
    rules = [
        {'source_labels': ['b', 'absent', 'a'], 'target_label': 'joined'},
        {'source_labels': ['joined', 'a'], 'separator': '/', 'target_label': 'a'},
        {'source_labels': ['a'], 'target_label': 'copy'},
        set_label('remove', ''),
    ]
    with temporary_directory() as root, HTTPPeer(lambda r: metrics_response('relabel_probe 23\n')) as peer:
        labels = {'a': 'Alpha', 'b': 'Beta', 'remove': 'old'}
        job = relabel_job('ordered', rules, address=urlsplit(peer.url).netloc, labels=labels)
        with ConfigServer(root, relabel_config([job])) as server:
            steps = relabel_steps(server, 'ordered', labels)
            assert len(steps) == 4
            assert all(s['keep'] is True for s in steps)
            assert steps[0]['output']['joined'] == 'Beta;;Alpha'
            assert steps[1]['output']['a'] == 'Beta;;Alpha/Alpha'
            expected = {'a': 'Beta;;Alpha/Alpha', 'b': 'Beta', 'joined': 'Beta;;Alpha',
                        'copy': 'Beta;;Alpha/Alpha'}
            assert steps[-1]['output'] == expected
            rows = server.expect_value('relabel_probe{job="ordered"}', 23)
            assert rows[0]['metric'] == dict(expected, __name__='relabel_probe', job='ordered',
                                             instance=urlsplit(peer.url).netloc)


def test_f02_t02():
    # Each member of the action set has an observable result; match and nonmatch
    # arms distinguish full-value matching and refusal from unconditional actions.
    scenarios = [
        ('replace', {'source_labels': ['v'], 'regex': '(west)-(.*)', 'target_label': 'out',
                     'replacement': '${2}/${1}'},
         [({'v': 'west-42', 'out': 'old'}, True, {'v': 'west-42', 'out': '42/west'}),
          ({'v': 'xwest-42', 'out': 'old'}, True, {'v': 'xwest-42', 'out': 'old'})]),
        ('lowercase', {'source_labels': ['v'], 'target_label': 'out'},
         [({'v': 'MiXeD-42'}, True, {'v': 'MiXeD-42', 'out': 'mixed-42'})]),
        ('uppercase', {'source_labels': ['v'], 'target_label': 'out'},
         [({'v': 'MiXeD-42'}, True, {'v': 'MiXeD-42', 'out': 'MIXED-42'})]),
        ('keep', {'source_labels': ['v'], 'regex': 'ready'},
         [({'v': 'ready'}, True, {'v': 'ready'}), ({'v': 'unready'}, False, {})]),
        ('drop', {'source_labels': ['v'], 'regex': 'ready'},
         [({'v': 'ready'}, False, {}), ({'v': 'unready'}, True, {'v': 'unready'})]),
        ('keepequal', {'source_labels': ['v'], 'target_label': 'out'},
         [({'v': 'yes', 'out': 'yes'}, True, {'v': 'yes', 'out': 'yes'}),
          ({'v': 'no', 'out': 'yes'}, False, {})]),
        ('dropequal', {'source_labels': ['v'], 'target_label': 'out'},
         [({'v': 'yes', 'out': 'yes'}, False, {}),
          ({'v': 'no', 'out': 'yes'}, True, {'v': 'no', 'out': 'yes'})]),
        ('labelmap', {'regex': 'src_(.*)', 'replacement': 'dst_${1}'},
         [({'src_zone': 'east', 'xsrc_zone': 'other', 'stay': 'ok'}, True,
           {'src_zone': 'east', 'dst_zone': 'east', 'xsrc_zone': 'other', 'stay': 'ok'})]),
        ('labelkeep', {'regex': 'src_.*'},
         [({'src_zone': 'east', 'xsrc_zone': 'other', 'stay': 'ok'}, True, {'src_zone': 'east'})]),
        ('labeldrop', {'regex': 'src_.*'},
         [({'src_zone': 'east', 'xsrc_zone': 'other', 'stay': 'ok'}, True,
           {'xsrc_zone': 'other', 'stay': 'ok'})]),
    ]
    jobs = [relabel_job(action, [dict(rule, action=action)]) for action, rule, _ in scenarios]
    with temporary_directory() as root, ConfigServer(root, relabel_config(jobs)) as server:
        wait_for(lambda: server.data('targets')['activeTargets'])
        for action, _, cases in scenarios:
            for labels, keep, output in cases:
                steps = relabel_steps(server, action, labels)
                assert len(steps) == 1
                assert steps[0]['keep'] is keep, (action, labels, steps)
                assert steps[0]['output'] == output, (action, labels, steps)


def test_f02_t03():
    counts = [1, 7, 1031]
    jobs = [relabel_job(f'partition_{n}', [
        {'action': 'hashmod', 'source_labels': ['tenant', 'region'],
         'separator': '/', 'modulus': n, 'target_label': 'partition'}]) for n in counts]
    inputs = [{'tenant': tenant, 'region': region} for tenant, region in
              [('alpha', 'east'), ('beta', 'west'), ('', 'north'), ('delta', '')]]
    previous = {}
    with temporary_directory() as root:
        # Across fresh server uses as well as repeated calls: no particular hash
        # function, diversity or statistical distribution is promised.
        for use in range(2):
            with ConfigServer(root / str(use), relabel_config(jobs)) as server:
                wait_for(server.targets)
                for _ in range(3):
                    for n in counts:
                        for index, labels in enumerate(inputs):
                            # FP-02.03: only selected source values determine the
                            # partition. Unselected labels and a prior destination
                            # must not affect the result; missing and empty selected
                            # values contribute the same joined value (FP-02.01).
                            variants = [labels, dict(labels, noise=str(use) + ':' + str(_)),
                                        dict(labels, partition='old', unrelated='changed')]
                            if '' in labels.values():
                                variants.append({k: v for k, v in labels.items() if v != ''})
                            for varied in variants:
                                step = relabel_steps(server, f'partition_{n}', varied)[0]
                                assert step['keep'] is True
                                text = step['output']['partition']
                                assert isinstance(text, str), text
                                number = int(text)
                                assert 0 <= number < n
                                key = n, index
                                if key in previous:
                                    assert number == previous[key]
                                previous[key] = number


def test_f02_t04():
    invalid = [
        {'action': 'hashmod', 'source_labels': ['v'], 'modulus': 0, 'target_label': 'out'},
        {'regex': '[', 'target_label': 'out'}, {'action': 'not_an_action'},
    ]
    for action in ['replace', 'lowercase', 'uppercase', 'hashmod', 'keepequal', 'dropequal']:
        rule = {'action': action, 'source_labels': ['v']}
        if action == 'hashmod':
            rule['modulus'] = 7
        invalid.append(rule)
    valid = [set_label('out', 'ok'),
             {'action': 'hashmod', 'modulus': 1, 'target_label': 'out'},
             {'action': 'labeldrop', 'regex': 'remove'},
             {'action': 'keepequal', 'source_labels': ['v'], 'target_label': 'out'}]
    with temporary_directory() as root:
        for rule in valid:
            result = check_relabel_config(root, rule)
            assert result.returncode == 0, (rule, result.stderr_text())
        for rule in invalid:
            result = check_relabel_config(root, rule)
            assert result.returncode == 1, (rule, result)
            assert result.stderr_text().strip(), (rule, result)


def test_f02_t05():
    from F02_helpers import hybrid_histogram_response
    classic = ('# TYPE relabel_classic histogram\n'
               'relabel_classic_bucket{le="1"} 2\n'
               'relabel_classic_bucket{le="+Inf"} 3\n'
               'relabel_classic_sum 4\nrelabel_classic_count 3\n')
    with temporary_directory() as root:
        tls = relabel_tls(root)
        with HTTPPeer(lambda r: metrics_response('route_probe 31\n'), ssl_context=tls) as secure, \
             HTTPPeer(lambda r: metrics_response('route_probe 47\n'), unix_socket=root / 'peer.sock') as unix, \
             HTTPPeer(lambda r: metrics_response(classic)) as text_peer, \
             HTTPPeer(lambda r: hybrid_histogram_response()) as native_peer, \
             HTTPPeer(lambda r: metrics_response('route_probe -1\n')) as decoy:
            address = urlsplit(secure.url).netloc
            route = relabel_job('route', [set_label('__address__', address),
                set_label('__scheme__', 'https'), set_label('__metrics_path__', '/selected'),
                set_label('__param_mode', 'chosen value'), set_label('__scrape_interval__', '2s'),
                set_label('__scrape_timeout__', '750ms')],
                address=urlsplit(decoy.url).netloc, params={'mode': ['old']},
                tls_config={'insecure_skip_verify': True})
            socket_job = relabel_job('socket', [set_label('__unix_socket__', str(root / 'peer.sock'))],
                                    address=urlsplit(decoy.url).netloc)
            jobs = [route, socket_job]
            for enabled in [False, True]:
                jobs.append(relabel_job('convert_' + str(enabled).lower(),
                    [set_label('__convert_classic_histograms_to_nhcb__', str(enabled).lower())],
                    address=urlsplit(text_peer.url).netloc, convert_classic_histograms_to_nhcb=not enabled))
            for name, native, always in [('native', True, False), ('classic', False, False),
                                          ('both', True, True)]:
                jobs.append(relabel_job(name,
                    [set_label('__scrape_native_histograms__', str(native).lower()),
                     set_label('__always_scrape_classic_histograms__', str(always).lower())],
                    address=urlsplit(native_peer.url).netloc,
                    scrape_native_histograms=not native, always_scrape_classic_histograms=not always,
                    scrape_protocols=['PrometheusProto']))
            with ConfigServer(root / 'server', relabel_config(jobs)) as server:
                server.expect_value('route_probe{job="route"}', 31)
                server.expect_value('route_probe{job="socket"}', 47)
                request = wait_for(lambda: secure.requests)[0]
                assert request.method == 'GET'
                assert urlsplit(request.target).path == '/selected'
                assert parse_qs(urlsplit(request.target).query)['mode'] == ['chosen value']
                assert unix.requests
                assert not decoy.requests
                target = target_for(server, 'route')
                assert duration_seconds(target['scrapeInterval']) == 2
                assert duration_seconds(target['scrapeTimeout']) == .75
                assert target['labels']['instance'] == address
                for job, metric, count, total in [('convert_true', 'relabel_classic', 3, 4),
                                                  ('native', 'relabel_hybrid', 2, 2),
                                                  ('both', 'relabel_hybrid', 2, 2)]:
                    server.expect_value(f'histogram_count({metric}{{job="{job}"}})', count)
                    server.expect_value(f'histogram_sum({metric}{{job="{job}"}})', total)
                    row = server.vector(f'{metric}{{job="{job}"}}')[0]
                    assert 'histogram' in row
                for job, metric, count in [('convert_false', 'relabel_classic', 3),
                                           ('classic', 'relabel_hybrid', 2),
                                           ('both', 'relabel_hybrid', 2)]:
                    server.expect_value(f'{metric}_count{{job="{job}"}}', count)
                # Positive successful collections anchor these absence arms.
                assert server.vector('relabel_classic{job="convert_false"}') == []
                assert server.vector('relabel_classic_count{job="convert_true"}') == []
                assert server.vector('relabel_hybrid{job="classic"}') == []
                assert server.vector('relabel_hybrid_count{job="native"}') == []


def test_f02_t06():
    with temporary_directory() as root:
        calls = []
        def respond(request):
            calls.append(request.target)
            return metrics_response(f'identity_probe {len(calls)}\n')
        with HTTPPeer(respond) as peer:
            address = urlsplit(peer.url).netloc
            discovery = config_file(root / 'discovery.json', [{'targets': [address]}])
            metadata_rules = [
                {'source_labels': ['__meta_filepath'], 'regex': '.*/([^/]+)',
                 'target_label': '__tmp_file', 'replacement': '$1'},
                {'source_labels': ['__tmp_file'], 'target_label': 'source_file'},
                set_label('__param_case', 'identity'),
            ]
            base = {'job_name': 'identity', 'file_sd_configs': [{'files': [str(discovery)]}],
                    'relabel_configs': metadata_rules}
            explicit = dict(base, job_name='explicit', relabel_configs=metadata_rules + [set_label('instance', 'chosen')])
            jobs = [base, explicit]
            bad_rules = {
                'bad_address': [set_label('__address__', address + '/invalid')],
                'bad_timing': [set_label('__scrape_interval__', '1s'), set_label('__scrape_timeout__', '2s')],
                'bad_convert': [set_label('__convert_classic_histograms_to_nhcb__', 'invalid')],
                'bad_always': [set_label('__always_scrape_classic_histograms__', 'invalid')],
                'bad_native': [set_label('__scrape_native_histograms__', 'invalid')],
            }
            for name, rules in bad_rules.items():
                jobs.append(relabel_job(name, [set_label('__param_case', name), *rules], address=address))
            with ConfigServer(root / 'server', relabel_config(jobs)) as server:
                def identities():
                    rows = server.vector('identity_probe')
                    return rows if {r['metric']['job'] for r in rows} == {'identity', 'explicit'} else []
                rows = wait_for(identities, timeout=20)
                for row in rows:
                    labels = row['metric']
                    assert labels['source_file'] == 'discovery.json'
                    assert labels['instance'] == (address if labels['job'] == 'identity' else 'chosen')
                    assert not any(k.startswith('__') and k != '__name__' for k in labels)
                discovered = target_for(server, 'identity')['discoveredLabels']
                assert discovered['__meta_filepath'] == str(discovery)

                def failure_counts():
                    response = http_request(server.url + '/metrics')
                    assert response.status == 200
                    return {labels['scrape_job']: value for labels, value in exposition_samples(response.text())
                            if labels['__name__'] == 'velmora_target_sync_failed_total'}
                wait_for(failure_counts, lambda counts: all(counts.get(job, 0) >= 1 for job in bad_rules),
                         timeout=20, description='invalid target failure carriers')
                before = {r['metric']['job']: float(r['value'][1]) for r in rows}
                # Three intervals of live control activity provide opportunities
                # to expose fallback collection; success logs alone cannot pass.
                deadline = time.monotonic() + 3.5
                while time.monotonic() < deadline:
                    assert all(parse_qs(urlsplit(r.target).query).get('case') == ['identity']
                               for r in peer.requests)
                    assert {r['metric']['job'] for r in server.vector('identity_probe')} == {'identity', 'explicit'}
                    time.sleep(.1)
                for job, value in before.items():
                    wait_for(lambda: server.vector(f'identity_probe{{job="{job}"}}'),
                             lambda rs: len(rs) == 1 and float(rs[0]['value'][1]) > value,
                             timeout=5, description='fresh working control samples')
                final_counts = failure_counts()
                for job in bad_rules:
                    assert job in final_counts and final_counts[job] >= 1, (job, final_counts)
