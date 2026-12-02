# feature: F02
"""Repository creation, discovery, state and repository-bound configuration."""
import json
import os
from pathlib import Path
from F01_helpers import config_sdk, check_config
from F02_helpers import repository_probe, repository_location, fixture_repository
from _helpers import git_fixture, git_oracle


def test_F02_T01(config_sdk, tmp_path):
    for bare in (False, True):
        name = 'bare' if bare else 'working'
        body = f'REQUIRE("init", git_repository_init(&repo, path("{name}"), {int(bare)})); STATE("created"); CLOSE();\n'
        body += f'REQUIRE("reopen", git_repository_open(&repo, path("{name}"))); STATE("reopened");'
        rows = repository_probe(config_sdk, tmp_path, body)
        check_config(rows)
        for key in ('created', 'reopened'):
            repository_location(rows[key], tmp_path / name / ('' if bare else '.git'), None if bare else tmp_path / name)
    # Switching repositories within one client must not reuse a prior location.
    rows = repository_probe(config_sdk, tmp_path, r'''
    REQUIRE("first", git_repository_open(&repo, path("working"))); STATE("first_state"); CLOSE();
    REQUIRE("second", git_repository_init(&repo, path("other-café"), 0)); STATE("second_state"); CLOSE();
    REQUIRE("first_again", git_repository_open(&repo, path("working"))); STATE("first_again_state");
    ''')
    check_config(rows)
    for label, name in [('first_state', 'working'), ('second_state', 'other-café'), ('first_again_state', 'working')]:
        repository_location(rows[label], tmp_path / name / '.git', tmp_path / name)
    rows = repository_probe(config_sdk, tmp_path, r'''
    opts.flags = GIT_REPOSITORY_INIT_MKPATH | GIT_REPOSITORY_INIT_BARE;
    REQUIRE("ext", git_repository_init_ext(&repo, path("extended"), &opts)); CLOSE();
    REQUIRE("reopen", git_repository_open(&repo, path("extended"))); STATE("state");
    ''')
    check_config(rows)
    repository_location(rows['state'], tmp_path / 'extended', None)


def test_F02_T02(config_sdk, tmp_path):
    for name, chosen, configured, expected in [('explicit', 'release/start', 'configured', 'release/start'),
                                               ('configured', None, 'preferred', 'preferred'),
                                               ('fallback', None, None, 'master')]:
        root = tmp_path / name
        root.mkdir()
        body = 'CALL("global", git_libnex2_opts(GIT_OPT_SET_SEARCH_PATH, GIT_CONFIG_LEVEL_GLOBAL, path("home")));\n'
        body += 'opts.flags = GIT_REPOSITORY_INIT_MKPATH; opts.initial_head = ' + (json.dumps(chosen) if chosen else 'NULL') + ';\n'
        body += r'''
        REQUIRE("init", git_repository_init_ext(&repo, path("repo"), &opts)); CLOSE();
        REQUIRE("open", git_repository_open(&repo, path("repo"))); STATE("state");
        REQUIRE("headref", git_reference_lookup(&ref, repo, "HEAD"));
        start("target"); fputs(",\"status\":{\"return_code\":0,\"error\":null},\"value\":", stdout);
        helper_json_string(git_reference_symbolic_target(ref)); putchar('}');
        git_reference_free(ref); ref = NULL;
        CALL("head", git_repository_head(&ref, repo));
        '''
        files = {'home/.gitconfig': '[init]\ndefaultBranch = ' + configured + '\n'} if configured else None
        rows = repository_probe(config_sdk, root, body, files)
        check_config(rows, {'target': 'refs/heads/' + expected}, {'head': (-9, None)})
        assert rows['state']['unborn'] == 1
        assert rows['state']['detached'] == 0


def test_F02_T03(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    separate = tmp_path / 'storage'
    linked = fixture_repository(tmp_path, 'linked', extra=['--separate-git-dir=' + str(separate)])
    for location, gitdir, workdir in [(repo, repo / '.git', repo), (repo / '.git', repo / '.git', repo),
                                       (linked, separate, linked)]:
        for entry in ('git_repository_open(&repo, %s)', 'git_repository_open_ext(&repo, %s, GIT_REPOSITORY_OPEN_NO_SEARCH, NULL)'):
            body = 'REQUIRE("open", ' + entry % json.dumps(str(location)) + '); STATE("state");'
            rows = repository_probe(config_sdk, tmp_path, body)
            check_config(rows)
            repository_location(rows['state'], gitdir, workdir)
    (tmp_path / 'missing').mkdir()
    git_fixture('git', ['config', 'core.repositoryformatversion', '99'], root=tmp_path, repository=repo)
    rows = repository_probe(config_sdk, tmp_path, r'''
    CALL("missing", git_repository_open(&repo, path("missing"))); CLOSE();
    CALL("unsupported", git_repository_open(&repo, path("repo")));
    ''')
    check_config(rows, failures={'missing': (-3, 6), 'unsupported': (-1, 6)})


def test_F02_T04(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    nested = repo / 'inside/deep/start'
    nested.mkdir(parents=True)
    body = r'''
    git_buf found = GIT_BUF_INIT;
    int rc = git_repository_discover(&found, path("repo/inside/deep/start"), 0, NULL);
    CALL("discover", rc); start("found"); fputs(",\"status\":{\"return_code\":0,\"error\":null},\"value\":", stdout);
    helper_json_string(found.ptr); putchar('}'); git_buf_dispose(&found);
    '''
    body += 'CALL("within", git_repository_discover(&found, path("repo/inside/deep/start"), 0, root));\n'
    body += r'''
    char ceiling[8192]; snprintf(ceiling, sizeof(ceiling), "%s/repo/inside", root);
    CALL("bounded", git_repository_discover(&found, path("repo/inside/deep/start"), 0, ceiling)); git_buf_dispose(&found);
    snprintf(ceiling, sizeof(ceiling), "%s/repo", root);
    CALL("ancestor_ceiling", git_repository_discover(&found, path("repo/inside/deep/start"), 0, ceiling)); git_buf_dispose(&found);
    '''
    rows = repository_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'bounded': (-3, 6), 'ancestor_ceiling': (-3, 6)})
    assert Path(rows['found']['value']).resolve() == repo / '.git'
    empty = tmp_path / 'empty/child'
    empty.mkdir(parents=True)
    rows = repository_probe(config_sdk, tmp_path, 'git_buf b = GIT_BUF_INIT; CALL("absent", git_repository_discover(&b, path("empty/child"), 0, root)); git_buf_dispose(&b);')
    check_config(rows, failures={'absent': (-3, 6)})



def test_F02_T05(config_sdk, tmp_path):
    # Both layouts must be searched before applying the starting ceiling.
    for bare in (False, True):
        name = 'bare-start' if bare else 'working-start'
        repo = fixture_repository(tmp_path, name, bare=bare)
        assert repo.stat().st_dev == tmp_path.stat().st_dev
        body = r'''
        git_buf found = GIT_BUF_INIT;
        char start_path[8192]; snprintf(start_path, sizeof(start_path), "%s/%s", root, NAME);
        int rc = git_repository_discover(&found, start_path, 0, start_path);
        CALL("starting_ceiling", rc);
        start("found"); fputs(",\"status\":{\"return_code\":0,\"error\":null},\"value\":", stdout);
        helper_json_string(found.ptr); putchar('}'); git_buf_dispose(&found);
        '''.replace('NAME', json.dumps(name))
        rows = repository_probe(config_sdk, tmp_path, body)
        check_config(rows)
        assert Path(rows['found']['value']).resolve() == (repo if bare else repo / '.git').resolve()
    # No repository in this bounded area must have the public absence carrier.
    empty = tmp_path / 'empty/start'
    empty.mkdir(parents=True)
    rows = repository_probe(config_sdk, tmp_path, r'''
    git_buf found = GIT_BUF_INIT;
    CALL("absent", git_repository_discover(&found, path("empty/start"), 0, root));
    git_buf_dispose(&found);
    ''')
    check_config(rows, failures={'absent': (-3, 6)})


def test_F02_T06(config_sdk, tmp_path):
    live = fixture_repository(tmp_path, commit=True)
    fixture_repository(tmp_path, 'unborn')
    fixture_repository(tmp_path, 'bare', bare=True)
    git_fixture('git', ['clone', '--depth=1', live.as_uri(), str(tmp_path / 'shallow')], root=tmp_path)
    git_fixture('git', ['clone', live.as_uri(), str(tmp_path / 'detached')], root=tmp_path)
    git_fixture('git', ['checkout', '--detach'], root=tmp_path, repository=tmp_path / 'detached')
    for name, unborn, detached, shallow in [('repo', 0, 0, 0), ('unborn', 1, 0, 0), ('bare', 1, 0, 0),
                                            ('shallow', 0, 0, 1), ('detached', 0, 1, 0)]:
        rows = repository_probe(config_sdk, tmp_path, f'REQUIRE("open", git_repository_open(&repo, path("{name}"))); STATE("state"); CALL("head", git_repository_head(&ref, repo));')
        check_config(rows, failures={'head': (-9, None)} if unborn else None)
        repository_location(rows['state'], tmp_path / name / ('' if name == 'bare' else '.git'), None if name == 'bare' else tmp_path / name)
        assert [rows['state'][k] for k in ('unborn', 'detached', 'shallow')] == [unborn, detached, shallow]


def test_F02_T07(config_sdk, tmp_path):
    template = tmp_path / 'template'
    (template / 'custom').mkdir(parents=True)
    (template / 'custom/note').write_bytes(b'caller template\n')
    rows = repository_probe(config_sdk, tmp_path, r'''
    opts.flags = GIT_REPOSITORY_INIT_MKPATH | GIT_REPOSITORY_INIT_EXTERNAL_TEMPLATE;
    opts.template_path = path("template");
    /* path() has one scratch buffer; template must survive the next call. */
    char template_path[8192]; snprintf(template_path, sizeof(template_path), "%s/template", root);
    opts.template_path = template_path;
    REQUIRE("init", git_repository_init_ext(&repo, path("parents/deeper/repo"), &opts)); CLOSE();
    REQUIRE("reopen", git_repository_open(&repo, path("parents/deeper/repo"))); STATE("state"); CLOSE();
    opts.flags |= GIT_REPOSITORY_INIT_NO_REINIT;
    CALL("refuse", git_repository_init_ext(&repo, path("parents/deeper/repo"), &opts)); CLOSE();
    REQUIRE("preserved", git_repository_open(&repo, path("parents/deeper/repo"))); STATE("after");
    ''')
    check_config(rows, failures={'refuse': (-4, 6)})
    for label in ('state', 'after'):
        repository_location(rows[label], tmp_path / 'parents/deeper/repo/.git', tmp_path / 'parents/deeper/repo')
    assert (tmp_path / 'parents/deeper/repo/.git/custom/note').read_bytes() == b'caller template\n'


def test_F02_T08(config_sdk, tmp_path):
    assert os.geteuid() != 0, 'permission measurement requires the non-root judge'
    for name in ('writable', 'denied'):
        (tmp_path / name).mkdir()
    (tmp_path / 'denied').chmod(0o500)
    try:
        try:
            (tmp_path / 'denied/probe').write_text('permission prerequisite')
        except PermissionError:
            pass
        else:
            raise AssertionError('environment did not enforce permission denial')
        rows = repository_probe(config_sdk, tmp_path, r'''
        REQUIRE("baseline", git_repository_init(&repo, path("writable/repo"), 0)); CLOSE();
        CALL("denied", git_repository_init(&repo, path("denied/repo"), 0));
        ''')
        check_config(rows, failures={'denied': (None, 2)})
    finally:
        (tmp_path / 'denied').chmod(0o700)


def test_F02_T09(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path, 'CaseRepo', branch='release/one', commit=True)
    gitdir = repo / '.git'
    conditions = [('gitdir:' + str(gitdir), 'exact'),
                  ('gitdir:' + str(gitdir).replace('CaseRepo', 'caserepo'), 'wrongcase'),
                  ('gitdir/i:' + str(gitdir).upper(), 'folded'),
                  ('gitdir:' + str(tmp_path / 'elsewhere/.git'), 'elsewhere'),
                  ('onbranch:release/**', 'branch'), ('onbranch:other/**', 'otherbranch')]
    with (gitdir / 'config').open('a') as cfg:
        for condition, key in conditions:
            cfg.write(f'[includeIf "{condition}"]\npath = {key}.inc\n')
            (gitdir / (key + '.inc')).write_text(f'[observed]\n{key} = included-{key}\n')
    for detached in (False, True):
        if detached:
            git_fixture('git', ['checkout', '--detach'], root=tmp_path, repository=repo)
        body = 'REQUIRE("open", git_repository_open(&repo, path("CaseRepo"))); REQUIRE("config", git_repository_config(&cfg, repo));\n'
        for _, key in conditions:
            body += f'string_value("{key}", cfg, "observed.{key}");\n'
        included = {'exact', 'folded'} | (set() if detached else {'branch'})
        for _, key in conditions:
            oracle = git_oracle('git', ['config', '--includes', '--get', 'observed.' + key],
                                root=tmp_path, repository=repo, check=False)
            if key in included:
                assert oracle.returncode == 0, oracle.stderr
                assert oracle.stdout == ('included-' + key + '\n').encode()
            else:
                # Git config documents status 1 for a missing queried key.
                assert oracle.returncode == 1, oracle.stderr
        rows = repository_probe(config_sdk, tmp_path, body)
        check_config(rows, {k: 'included-' + k for k in included},
                     {k: (-3, None) for _, k in conditions if k not in included})


def test_F02_T10(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    git_fixture('git', ['config', 'extensions.worktreeConfig', 'true'], root=tmp_path, repository=repo)
    (repo / '.git/config.worktree').write_text('[route]\ndefault = worktree-original\n')
    body = r'''
    REQUIRE("open", git_repository_open(&repo, path("repo")));
    REQUIRE("config", git_repository_config(&cfg, repo));
    CALL("default", git_config_set_string(cfg, "route.default", "repository"));
    CALL("addapp", git_config_add_file_ondisk(cfg, path("appconfig"), GIT_CONFIG_LEVEL_APP, NULL, 0));
    REQUIRE("focus", git_config_open_level(&other, cfg, GIT_CONFIG_LEVEL_APP));
    CALL("focused", git_config_set_string(other, "route.focused", "application"));
    git_config_free(other); other = NULL;
    { git_config_level_t order[] = {GIT_CONFIG_LEVEL_APP}; CALL("order", git_config_set_writeorder(cfg, order, 1)); }
    CALL("ordered", git_config_set_string(cfg, "route.ordered", "application"));
    git_config_free(cfg); cfg = NULL; CLOSE();
    REQUIRE("local", git_config_open_ondisk(&cfg, path("repo/.git/config")));
    string_value("localdefault", cfg, "route.default"); string_value("localfocused", cfg, "route.focused"); string_value("localordered", cfg, "route.ordered");
    REQUIRE("app", git_config_open_ondisk(&other, path("appconfig")));
    string_value("appdefault", other, "route.default"); string_value("appfocused", other, "route.focused"); string_value("appordered", other, "route.ordered");
    git_config_free(other); other = NULL;
    REQUIRE("worktree", git_config_open_ondisk(&other, path("repo/.git/config.worktree")));
    string_value("worktreedefault", other, "route.default");
    '''
    rows = repository_probe(config_sdk, tmp_path, body, {'appconfig': ''})
    check_config(rows, {'localdefault': 'repository', 'appfocused': 'application', 'appordered': 'application', 'worktreedefault': 'worktree-original'},
                 {key: (-3, None) for key in ('localfocused', 'localordered', 'appdefault')})
