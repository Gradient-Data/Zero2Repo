# feature: F01
"""Acceptance coverage for persistent and layered configuration."""
import json
from F01_helpers import config_sdk, config_probe, check_config
from _helpers import git_oracle


def test_layered_lookup(config_sdk, tmp_path):
    levels = ['SYSTEM', 'XDG', 'GLOBAL', 'LOCAL', 'WORKTREE', 'APP']
    files = {f'level{i}': f'[choice]\nvalue = layer-{i}\n' for i in range(6)}
    body = 'CALL("new", git_config_new(&cfg));\n'
    # Add in reverse priority order: precedence must not depend on insertion.
    for i in reversed(range(6)):
        body += f'CALL("add{i}", git_config_add_file_ondisk(cfg, path("level{i}"), GIT_CONFIG_LEVEL_{levels[i]}, NULL, 0));\n'
        body += f'string_value("winner{i}", cfg, "choice.value");\n'
    for i, level in enumerate(levels):
        body += f'CALL("focus{i}", git_config_open_level(&other, cfg, GIT_CONFIG_LEVEL_{level})); string_value("focused{i}", other, "choice.value"); git_config_free(other); other = NULL;\n'
    # Separate prefixes also prove every adjacent precedence relationship.
    for top in range(5):
        body += 'git_config_free(cfg); cfg = NULL; CALL("newprefix%d", git_config_new(&cfg));\n' % top
        for i in range(top + 1):
            body += f'CALL("prefix{top}add{i}", git_config_add_file_ondisk(cfg, path("level{i}"), GIT_CONFIG_LEVEL_{levels[i]}, NULL, 0));\n'
        body += f'string_value("prefix{top}", cfg, "choice.value");\n'
    expected = {f'winner{i}': 'layer-5' for i in range(6)}
    expected.update({f'focused{i}': f'layer-{i}' for i in range(6)})
    expected.update({f'prefix{i}': f'layer-{i}' for i in range(5)})
    check_config(config_probe(config_sdk, tmp_path, body, files), expected)


def test_write_routing(config_sdk, tmp_path):
    body = r'''
    CALL("new", git_config_new(&cfg));
    CALL("low", git_config_add_file_ondisk(cfg, path("low"), GIT_CONFIG_LEVEL_GLOBAL, NULL, 0));
    CALL("high", git_config_add_file_ondisk(cfg, path("high"), GIT_CONFIG_LEVEL_APP, NULL, 0));
    CALL("default", git_config_set_string(cfg, "route.value", "highest"));
    { git_config_level_t order[] = {GIT_CONFIG_LEVEL_GLOBAL};
      CALL("order", git_config_set_writeorder(cfg, order, 1)); }
    CALL("override", git_config_set_string(cfg, "route.value", "global"));
    CALL("focus", git_config_open_level(&other, cfg, GIT_CONFIG_LEVEL_APP));
    CALL("focusedwrite", git_config_set_string(other, "route.extra", "focused"));
    git_config_free(other); other = NULL;
    CALL("reopenlow", git_config_open_ondisk(&other, path("low")));
    string_value("lowvalue", other, "route.value");
    string_value("lowextra", other, "route.extra");
    git_config_free(other); other = NULL;
    CALL("reopenhigh", git_config_open_ondisk(&other, path("high")));
    string_value("highvalue", other, "route.value"); string_value("highextra", other, "route.extra");
    '''
    check_config(config_probe(config_sdk, tmp_path, body, {'low': '', 'high': ''}),
                 {'lowvalue': 'global', 'highvalue': 'highest', 'highextra': 'focused'},
                 {'lowextra': (-3, None)})


def test_typed_persistence_and_booleans(config_sdk, tmp_path):
    persisted_text = 'café: spaces and # punctuation\nsecond "quoted" \\ tail\tend'
    body = r'''
    CALL("open", git_config_open_ondisk(&cfg, path("config")));
    CALL("settext", git_config_set_string(cfg, "persist.text", "spaces and # punctuation"));
    CALL("settrue", git_config_set_bool(cfg, "persist.yes", 1));
    CALL("setfalse", git_config_set_bool(cfg, "persist.no", 0));
    CALL("seti32", git_config_set_int32(cfg, "persist.small", -1234567));
    CALL("seti64", git_config_set_int64(cfg, "persist.large", INT64_C(9000000000)));
    git_config_free(cfg); cfg = NULL;
    CALL("reopen", git_config_open_ondisk(&cfg, path("config")));
    string_value("textvalue", cfg, "persist.text");
    number_value("yesvalue", cfg, "persist.yes", 0); number_value("novalue", cfg, "persist.no", 0);
    number_value("smallvalue", cfg, "persist.small", 32); number_value("largevalue", cfg, "persist.large", 64);
    '''
    body = body.replace('"spaces and # punctuation"', json.dumps(persisted_text, ensure_ascii=False))
    cases = {'true': ('TrUe', 1), 'yes': ('YES', 1), 'on': ('On', 1),
             'false': ('FaLsE', 0), 'no': ('NO', 0), 'off': ('Off', 0),
             'bare': (None, 1), 'empty': ('', 0), 'zero': ('0', 0),
             'negative': ('-7', 1), 'hex': ('0x10', 1), 'octal': ('010', 1),
             'scaled': ('1k', 1), 'bad': ('perhaps', None), 'overflow': ('2147483648', None)}
    text = '[boolean]\n' + ''.join(f'{k}\n' if v is None else f'{k} = {v}\n' for k, (v, _) in cases.items())
    for key in cases:
        body += f'number_value("{key}", cfg, "boolean.{key}", 0);\n'
    values = {'textvalue': persisted_text, 'yesvalue': 1, 'novalue': 0,
              'smallvalue': -1234567, 'largevalue': 9000000000}
    values.update({k: v for k, (_, v) in cases.items() if v is not None})
    check_config(config_probe(config_sdk, tmp_path, body, {'config': text}), values,
                 {k: (None, 7) for k, (_, v) in cases.items() if v is None})
    # FP-01.01–02: persisted Git configuration must interoperate independently.
    for key, kind, expected in [('text', None, persisted_text.encode('utf-8')),
                                ('yes', 'bool', b'true'), ('no', 'bool', b'false'),
                                ('small', 'int', b'-1234567'), ('large', 'int', b'9000000000')]:
        typed = ['--type=' + kind] if kind else []
        observed = git_oracle('git', ['config', '--file', str(tmp_path / 'config'),
                                     '--null', *typed, '--get', 'persist.' + key],
                              root=tmp_path, product_dir=config_sdk.product_dir, check=False)
        assert observed.returncode == 0, observed.stderr
        assert observed.stdout == expected + b'\0'


def test_path_expansion(config_sdk, tmp_path):
    body = r'''
    CALL("open", git_config_open_ondisk(&cfg, path("config")));
    path_value("home", cfg, "paths.home"); path_value("ordinary", cfg, "paths.ordinary");
    path_value("named", cfg, "paths.named");
    '''
    rows = config_probe(config_sdk, tmp_path, body, {'config': '[paths]\nhome = ~/documents/file\nordinary = relative/folder\nnamed = ~anotheruser/file\n'})
    check_config(rows, {'home': str(tmp_path / 'home/documents/file'), 'ordinary': 'relative/folder'}, {'named': (None, 7)})


def test_integer_conversion(config_sdk, tmp_path):
    # Independent fixed arithmetic vectors, not an implementation of the parser.
    cases = [('decimal', '12345', 12345), ('plus', '+37', 37), ('minus', '-37', -37),
             ('octal', '0755', 493), ('hex', '0x2a', 42), ('neghex', '-0x20', -32),
             ('lowerk', '2k', 2048), ('upperk', '3K', 3072), ('lowerm', '2m', 2097152),
             ('upperm', '3M', 3145728), ('lowerg', '1g', 1073741824), ('upperg', '1G', 1073741824),
             ('min32', '-2147483648', -2147483648), ('max32', '2147483647', 2147483647),
             ('below32', '-2147483649', -2147483649), ('above32', '2147483648', 2147483648),
             ('min64', '-9223372036854775808', -9223372036854775808),
             ('max64', '9223372036854775807', 9223372036854775807),
             ('over64', '9223372036854775808', None), ('under64', '-9223372036854775809', None),
             ('scaledover', '8589934592g', None), ('bad', '12oops', None), ('badoctal', '089', None)]
    body = 'CALL("open", git_config_open_ondisk(&cfg, path("config")));\n'
    values, failures = {}, {}
    for name, _, expected in cases:
        for width in (32, 64):
            label = name + str(width)
            body += f'number_value("{label}", cfg, "num.{name}", {width});\n'
            if expected is None or not -(2 ** (width - 1)) <= expected < 2 ** (width - 1):
                failures[label] = (None, 7)
            else:
                values[label] = expected
    text = '[num]\n' + ''.join(f'{name} = {value}\n' for name, value, _ in cases)
    check_config(config_probe(config_sdk, tmp_path, body, {'config': text}), values, failures)


def test_entry_and_multivar_filters(config_sdk, tmp_path):
    files = {'config': '[Remote "Origin"]\nURL = red12\nurl = Blue7\nurl = xred123y\nurl = green\n[other]\nkey = remote.Origin.url\n'}
    all_values = [('remote.Origin.url', v) for v in ['red12', 'Blue7', 'xred123y', 'green']]
    body = 'CALL("open", git_config_open_ondisk(&cfg, path("config")));\n'
    queries = [('all', None, None, all_values + [('other.key', 'remote.Origin.url')]),
               ('keys', None, r'^remote\.Origin\.(url|pushurl)$', all_values),
               ('keysubstring', None, 'Origin', all_values), ('keycase', None, 'origin', []),
               ('values', 'remote.Origin.url', r'^(red[0-9]+|Blue[0-9])$', all_values[:2]),
               ('substring', 'remote.Origin.url', 'red[0-9]+', [all_values[0], all_values[2]]),
               ('valuecase', 'remote.Origin.url', 'blue|green', [all_values[3]])]
    expected = {}
    for label, key, pattern, matches in queries:
        body += f'entries("{label}", cfg, {json.dumps(key) if key else "NULL"}, {json.dumps(pattern) if pattern else "NULL"});\n'
        expected[label] = matches
    body += 'entries("badpattern", cfg, NULL, "["); iterator_values("iterator", cfg, "remote.Origin.url");\n'
    expected['iterator'] = all_values
    # An empty value selection reports not found; the case probe above has a green match.
    check_config(config_probe(config_sdk, tmp_path, body, files), entry_sets=expected,
                 failures={'badpattern': (None, 8), 'iterator': (-31, None)})


def test_multivar_editing(config_sdk, tmp_path):
    body = r'''
    CALL("open", git_config_open_ondisk(&cfg, path("config")));
    CALL("ambiguous", git_config_set_string(cfg, "multi.item", "destroyed"));
    CALL("replace", git_config_set_multivar(cfg, "multi.item", "^red[0-9]+$", "selected"));
    CALL("append", git_config_set_multivar(cfg, "multi.item", "^absent$", "appended"));
    CALL("delete", git_config_delete_multivar(cfg, "multi.item", "^Blue$"));
    CALL("badset", git_config_set_multivar(cfg, "multi.item", "[", "bad"));
    CALL("baddelete", git_config_delete_multivar(cfg, "multi.item", "["));
    CALL("missingdelete", git_config_delete_entry(cfg, "multi.absent"));
    CALL("missingmulti", git_config_delete_multivar(cfg, "multi.absent", ".*"));
    entries("missingquery", cfg, "multi.absent", NULL);
    git_config_free(cfg); cfg = NULL;
    CALL("reopen", git_config_open_ondisk(&cfg, path("config")));
    entries("remaining", cfg, "multi.item", NULL); string_value("untouched", cfg, "other.keep");
    CALL("singledelete", git_config_delete_entry(cfg, "other.keep"));
    git_config_free(cfg); cfg = NULL;
    CALL("reopenagain", git_config_open_ondisk(&cfg, path("config")));
    string_value("deleted", cfg, "other.keep");
    '''
    failures = {'ambiguous': (None, 7), 'badset': (None, 8), 'baddelete': (None, 8),
                'missingdelete': (-3, None), 'missingmulti': (-3, None), 'missingquery': (-3, None), 'deleted': (-3, None)}
    check_config(config_probe(config_sdk, tmp_path, body, {'config': '[multi]\nitem=red12\nitem=Blue\nitem=red3\nitem=green\n[other]\nkeep=preserved\n'}),
                 {'untouched': 'preserved'}, failures,
                 {'remaining': [('multi.item', v) for v in ['selected', 'selected', 'green', 'appended']]})


def test_relative_includes(config_sdk, tmp_path):
    files = {'nested/main': '[choice]\nvalue=before\n[include]\npath=child\npath=missing\n[choice]\nafter=parent-after\n',
             'nested/child': '[choice]\nvalue=child\nafter=child-before\n[include]\npath=deeper/leaf\n',
             'nested/deeper/leaf': '[choice]\nnested=leaf\n',
             'child': '[choice]\nvalue=wrong-directory\n'}
    body = r'''
    CALL("open", git_config_open_ondisk(&cfg, path("nested/main")));
    string_value("included", cfg, "choice.value"); string_value("later", cfg, "choice.after");
    string_value("nested", cfg, "choice.nested");
    '''
    check_config(config_probe(config_sdk, tmp_path, body, files), {'included': 'child', 'later': 'parent-after', 'nested': 'leaf'})


def test_readonly_snapshot(config_sdk, tmp_path):
    body = r'''
    CALL("open", git_config_open_ondisk(&cfg, path("config")));
    CALL("snapshot", git_config_snapshot(&snap, cfg));
    string_value("captured", snap, "view.value");
    CALL("change", git_config_set_string(cfg, "view.value", "new"));
    CALL("add", git_config_set_string(cfg, "view.added", "live-only"));
    string_value("live", cfg, "view.value"); string_value("stable", snap, "view.value");
    string_value("absent", snap, "view.added");
    CALL("write", git_config_set_string(snap, "view.value", "bad"));
    string_value("stillstable", snap, "view.value");
    CALL("reopen", git_config_open_ondisk(&other, path("config")));
    string_value("persisted", other, "view.value"); string_value("added", other, "view.added");
    '''
    check_config(config_probe(config_sdk, tmp_path, body, {'config': '[view]\nvalue=old\n'}),
                 {'captured': 'old', 'stable': 'old', 'stillstable': 'old', 'live': 'new', 'persisted': 'new', 'added': 'live-only'},
                 {'absent': (-3, None), 'write': (None, 7)})


def test_exclusive_commit_and_rollback(config_sdk, tmp_path):
    body = r'''
    CALL("open", git_config_open_ondisk(&cfg, path("config")));
    CALL("lock", git_config_lock(&tx, cfg));
    CALL("edit", git_config_set_string(cfg, "edit.value", "committed"));
    CALL("reader", git_config_open_ondisk(&other, path("config")));
    string_value("beforecommit", other, "edit.value");
    CALL("competitor", git_config_set_string(other, "edit.value", "intruder"));
    CALL("commit", git_transaction_commit(tx)); git_transaction_free(tx); tx = NULL;
    git_config_free(other); other = NULL;
    CALL("reader2", git_config_open_ondisk(&other, path("config")));
    string_value("aftercommit", other, "edit.value");
    CALL("lock2", git_config_lock(&tx, cfg));
    CALL("discardedit", git_config_set_string(cfg, "edit.value", "discarded"));
    git_transaction_free(tx); tx = NULL;
    git_config_free(other); other = NULL;
    CALL("reader3", git_config_open_ondisk(&other, path("config")));
    string_value("afterabort", other, "edit.value");
    CALL("unlocked", git_config_set_string(other, "edit.value", "after-unlock"));
    git_config_free(other); other = NULL;
    CALL("reader4", git_config_open_ondisk(&other, path("config")));
    string_value("final", other, "edit.value");
    '''
    check_config(config_probe(config_sdk, tmp_path, body, {'config': '[edit]\nvalue=initial\n'}),
                 {'beforecommit': 'initial', 'aftercommit': 'committed', 'afterabort': 'committed', 'final': 'after-unlock'},
                 {'competitor': (-14, None)})


def test_key_grammar_case_and_invalid_content(config_sdk, tmp_path):
    files = {'config': '[CoRe]\nMiXeD=first\nmixed=last\n[Remote "Team.Sub"]\nURL=upper\n[valid-section]\nname-with-dash=legal\n',
             'malformed': '[broken\nvalue=bad\n', 'badassignment': '[valid]\nvalue ! bad\n',
             'badescape': '[valid]\nvalue = "bad\\q"\n'}
    body = r'''
    CALL("open", git_config_open_ondisk(&cfg, path("config")));
    string_value("last", cfg, "CORE.MIXED"); string_value("upper", cfg, "REMOTE.Team.Sub.URL");
    string_value("lower", cfg, "remote.team.sub.url"); string_value("hyphen", cfg, "valid-section.name-with-dash");
    string_value("missingcase", cfg, "remote.TEAM.SUB.url");
    '''
    invalid = ['', '.', 'core.', 'bad#.name', 'core.bad#', 'core.bad\nname']
    failures = {'missingcase': (-3, None), 'malformed': (None, 7),
                'badassignment': (None, 7), 'badescape': (None, 7)}
    for i, key in enumerate(invalid):
        body += f'string_value("badget{i}", cfg, {json.dumps(key)}); CALL("badset{i}", git_config_set_string(cfg, {json.dumps(key)}, "bad"));\n'
        failures[f'badget{i}'] = (-12, None)
        failures[f'badset{i}'] = (-12, None)
    for name in ['malformed', 'badassignment', 'badescape']:
        body += f'CALL("{name}", git_config_open_ondisk(&other, path("{name}"))); git_config_free(other); other = NULL;\n'
    rows = config_probe(config_sdk, tmp_path, body, files)
    expected = {'lower': None}
    for label, key in [('last', 'CORE.MIXED'), ('upper', 'REMOTE.Team.Sub.URL'),
                       ('hyphen', 'valid-section.name-with-dash')]:
        result = git_oracle('git', ['config', '--file', str(tmp_path / 'config'), '--get', key],
                            root=tmp_path, product_dir=config_sdk.product_dir)
        expected[label] = result.stdout.decode('utf-8').removesuffix('\n')
    check_config(rows, {k:v for k,v in expected.items() if v is not None}, {**failures, 'lower': (-3, None)})
