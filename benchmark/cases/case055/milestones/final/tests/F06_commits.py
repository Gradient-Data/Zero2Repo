# feature: F06
"""Standalone commit recording, amendment and message handling."""
import json
from F01_helpers import config_sdk, check_config
from F04_helpers import object_c_bytes, seed_object, object_git
from F05_helpers import snapshot_tree
from F06_helpers import (AUTHOR, COMMITTER, commit_graph, commit_setup,
                         commit_create, commit_cleanup, commit_probe)
from _helpers import binary_value, git_oracle


def test_F06_T01(config_sdk, tmp_path):
    repo, tree, graph = commit_graph(tmp_path)
    blob = seed_object(tmp_path, repo, 'blob', b'new standalone snapshot')
    tree = snapshot_tree(tmp_path, repo, [('recorded', blob, 0o100755)])
    # An existing HEAD must not supply implicit parents to standalone creation.
    object_git(tmp_path, repo, 'update-ref', 'refs/heads/topic', graph[3])
    message = b'\n\nUnclean subject  \ncontinued\n\n\nbody \t\n'
    body = commit_setup(tree, [graph[2], graph[1], graph[0]])
    body += 'git_commit_create_ext_options opts=GIT_COMMIT_CREATE_EXT_OPTIONS_INIT;opts.message_encoding="ISO-8859-1";\n'
    for label, count, opts in [('root', 0, 'NULL'), ('ordinary', 1, '&opts'), ('merge', 3, '&opts')]:
        body += commit_create(label, message, count, opts)
    body += commit_cleanup(3)
    rows = commit_probe(config_sdk, tmp_path, body); check_config(rows)
    def recorded(*args):
        observed = git_oracle('git', list(args), root=tmp_path, repository=repo, check=False)
        assert observed.returncode == 0, observed.stderr
        return observed.stdout
    assert recorded('rev-parse', 'HEAD').strip().decode() == graph[3]
    assert recorded('symbolic-ref', 'HEAD').strip() == b'refs/heads/topic'
    for label, count, encoding in [('root', 0, None), ('ordinary', 1, 'ISO-8859-1'), ('merge', 3, 'ISO-8859-1')]:
        row = rows[label]
        assert row['tree'] == tree
        assert row['parents'] == [graph[2], graph[1], graph[0]][:count]
        assert row['author'] == AUTHOR
        assert row['committer'] == COMMITTER
        assert row['raw'] == message.decode()
        assert row['encoding'] == encoding
        # FP-06.01: inspect the durable Git commit, allowing header order latitude.
        raw = recorded('cat-file', 'commit', row['oid'])
        headers, stored_message = raw.split(b'\n\n', 1)
        fields = [line.split(b' ', 1) for line in headers.splitlines()]
        assert [v.decode() for k, v in fields if k == b'tree'] == [tree]
        assert [v.decode() for k, v in fields if k == b'parent'] == [graph[2], graph[1], graph[0]][:count]
        assert [v.decode() for k, v in fields if k == b'encoding'] == ([] if encoding is None else [encoding])
        assert [v for k, v in fields if k == b'author'] == [b'Record Author <author@example.invalid> 1700012345 +0530']
        assert [v for k, v in fields if k == b'committer'] == [b'Record Committer <committer@example.invalid> 1700023456 -0700']
        assert stored_message == message


def test_F06_T02(config_sdk, tmp_path):
    repo, tree, graph = commit_graph(tmp_path)
    blob = seed_object(tmp_path, repo, 'blob', b'amended snapshot')
    replacement = snapshot_tree(tmp_path, repo, [('changed', blob, 0o100644)])
    message = b'\n\nOriginal subject\n\nOriginal body \n'
    body = commit_setup(tree, [graph[1], graph[2]])
    body += 'git_commit_create_ext_options opts=GIT_COMMIT_CREATE_EXT_OPTIONS_INIT;opts.message_encoding="ISO-8859-1";\n'
    body += commit_create('original', message, 2, '&opts')
    body += 'git_commit *original=NULL;git_tree *other_tree=NULL;git_signature *other_sig=NULL;\n'
    body += 'REQUIRE("original_lookup",git_commit_lookup(&original,repo,&oid));\n'
    body += f'OID("{replacement}");REQUIRE("other_tree",git_tree_lookup(&other_tree,repo,&oid));\n'
    body += 'REQUIRE("other_sig",git_signature_new(&other_sig,"Replacement","replacement@example.invalid",1700098765,60));\n'
    variants = [('keep', ['NULL']*5, {}),
                ('author_only', ['other_sig','NULL','NULL','NULL','NULL'], {'author': ['Replacement','replacement@example.invalid',1700098765,60]}),
                ('committer_only', ['NULL','other_sig','NULL','NULL','NULL'], {'committer': ['Replacement','replacement@example.invalid',1700098765,60]}),
                ('encoding_only', ['NULL','NULL','"UTF-8"','NULL','NULL'], {'encoding': 'UTF-8'}),
                ('message_only', ['NULL','NULL','NULL','"New subject\\n\\nNew body\\n"','NULL'], {'raw': 'New subject\n\nNew body\n'}),
                ('tree_only', ['NULL','NULL','NULL','NULL','other_tree'], {'tree': replacement})]
    for label, args, _ in variants:
        body += f'REQUIRE("amend_{label}",git_commit_amend(&oid,original,NULL,{",".join(args)}));\n'
        body += f'REQUIRE("lookup_{label}",git_commit_lookup(&created,repo,&oid));commit_value("{label}",created);git_commit_free(created);created=NULL;\n'
    body += 'git_oid original_id=*git_commit_id(original);git_commit_free(original);original=NULL;REQUIRE("reopen_original",git_commit_lookup(&original,repo,&original_id));commit_value("after",original);git_commit_free(original);git_tree_free(other_tree);git_signature_free(other_sig);\n'
    body += commit_cleanup(2)
    rows = commit_probe(config_sdk, tmp_path, body); check_config(rows)
    original = {k: rows['original'][k] for k in ['tree','parents','author','committer','encoding','raw']}
    assert original == dict(tree=tree, parents=[graph[1],graph[2]], author=AUTHOR,
                            committer=COMMITTER, encoding='ISO-8859-1', raw=message.decode())
    for label, _, replacements in variants:
        expected = dict(original, raw=message.decode().lstrip('\n'))
        expected.update(replacements)
        assert {k: rows[label][k] for k in original} == expected
    assert {k: rows['after'][k] for k in original} == original
    assert rows['after']['oid'] == rows['original']['oid']


def test_F06_T03(config_sdk, tmp_path):
    _, tree, graph = commit_graph(tmp_path)
    body = commit_setup(tree)
    body += f'OID("{graph[3]}");REQUIRE("merge_lookup",git_commit_lookup(&created,repo,&oid));\n'
    for i in range(3):
        body += f'history_value("parent{i}",created,{i},0);\n'
    for i in range(4):
        body += f'history_value("generation{i}",created,{i},1);\n'
    body += 'git_commit_free(created);created=NULL;\n' + commit_cleanup()
    rows = commit_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'parent2': (-3,None), 'generation3': (-3,None)})
    for label, oid in {'parent0':graph[1], 'parent1':graph[2],
                       'generation0':graph[3], 'generation1':graph[1], 'generation2':graph[0]}.items():
        assert rows[label]['oid'] == oid


def test_F06_T04(config_sdk, tmp_path):
    _, tree, _ = commit_graph(tmp_path)
    signature = b'-----BEGIN TEST SIGNATURE-----\nopaque caller data\n-----END TEST SIGNATURE-----'
    body = commit_setup(tree)
    body += 'git_commit_create_ext_options opts=GIT_COMMIT_CREATE_EXT_OPTIONS_INIT;git_commit_header headers[]={{"x-proof","retained header"},{"x-signature",NULL}};headers[1].value=' + object_c_bytes(signature) + ';\n'
    body += 'opts.extra_headers=headers;opts.extra_headers_len=1;opts.sign=record_sign;opts.payload=(void *)' + object_c_bytes(signature) + ';\n'
    body += commit_create('signed', b'Signed record\n', 0, '&opts')
    body += 'extract_value("default_signature",repo,&oid,NULL);extract_value("missing",repo,&oid,"absent-signature");\n'
    body += 'REQUIRE("signed_lookup",git_commit_lookup(&created,repo,&oid));\n'
    body += r'''start("extra");fputs(",\"status\":{\"return_code\":0,\"error\":null},\"value\":",stdout);helper_json_string(git_commit_raw_header(created));putchar('}');git_commit_free(created);created=NULL;''' + '\n'
    body += 'opts.sign=NULL;opts.extra_headers_len=2;\n' + commit_create('custom', b'Signed record\n', 0, '&opts')
    body += 'extract_value("custom_signature",repo,&oid,"x-signature");\n' + commit_cleanup()
    rows = commit_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'missing': (-3,None)})
    unsigned = (f'tree {tree}\nauthor Record Author <author@example.invalid> 1700012345 +0530\n'
                'committer Record Committer <committer@example.invalid> 1700023456 -0700\n'
                'x-proof retained header\n\nSigned record\n').encode()
    assert binary_value(rows['sign_input']['bytes']) == unsigned
    for label in ['default_signature','custom_signature']:
        assert binary_value(rows[label]['signature']) == signature
        assert binary_value(rows[label]['unsigned']) == unsigned
    assert 'x-proof retained header' in rows['extra']['value'].splitlines()
    for label in ['signed','custom']:
        assert rows[label]['raw'] == 'Signed record\n'
        assert rows[label]['tree'] == tree


def test_F06_T05(config_sdk, tmp_path):
    _, tree, _ = commit_graph(tmp_path)
    vectors = [(b'First paragraph\ncontinues here\n\n \tSecond paragraph\nmore body\n\nThird paragraph\n\n',
                'First paragraph continues here', 'Second paragraph\nmore body\n\nThird paragraph'),
               (b'Only summary\n\n \t\n', 'Only summary', None),
               (b'No final newline', 'No final newline', None)]
    body = commit_setup(tree)
    for i, (message, _, _) in enumerate(vectors):
        body += commit_create(f'message{i}', message)
    body += commit_cleanup()
    rows = commit_probe(config_sdk, tmp_path, body); check_config(rows)
    for i, (message, summary, remainder) in enumerate(vectors):
        assert rows[f'message{i}']['summary'] == summary
        assert rows[f'message{i}']['body'] == remainder
        assert rows[f'message{i}']['raw'] == message.decode()


def test_F06_T06(config_sdk, tmp_path):
    _, tree, _ = commit_graph(tmp_path)
    raw = b'\n\nSubject \t\n;drop selected comment\n#keep other comment\n\n\nBody  \t\n\n\n'
    body = commit_setup(tree) + commit_create('raw', raw)
    vectors = [(raw, 0, ';', b'Subject\n;drop selected comment\n#keep other comment\n\nBody\n'),
               (raw, 1, ';', b'Subject\n#keep other comment\n\nBody\n'),
               (b'\n#only comment\n\n', 1, '#', b''),
               (b'\n \t\n', 0, '#', b''),
               (b'No terminal newline  ', 0, '#', b'No terminal newline\n')]
    for i, (message, strip, char, _) in enumerate(vectors):
        body += f'REQUIRE("cleanup{i}",git_message_prettify(&buf,{object_c_bytes(message)},{strip},{json.dumps(char)}[0]));\n'
        body += f'start("clean{i}");fputs(",\\\"status\\\":{{\\\"return_code\\\":0,\\\"error\\\":null}},\\\"bytes\\\":",stdout);helper_json_bytes(buf.ptr,buf.size);putchar(\'}}\');git_buf_dispose(&buf);\n'
    body += commit_cleanup()
    rows = commit_probe(config_sdk, tmp_path, body); check_config(rows)
    assert rows['raw']['raw'] == raw.decode()
    for i, (_, _, _, expected) in enumerate(vectors):
        assert binary_value(rows[f'clean{i}']['bytes']) == expected
