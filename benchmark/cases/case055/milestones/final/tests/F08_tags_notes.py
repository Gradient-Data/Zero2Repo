# feature: F08
"""Acceptance of tag objects and referenced or detached note associations."""
import json
from _helpers import git_oracle
from F01_helpers import config_sdk, check_config
from F04_helpers import seed_object, object_git, object_identity
from F06_helpers import commit_graph, AUTHOR, COMMITTER
from F08_helpers import tag_note_probe, tag_note_setup, note_content


def test_F08_T01(config_sdk, tmp_path):
    repo, _, ids = commit_graph(tmp_path)
    blob = seed_object(tmp_path, repo, 'blob', b'tagged payload\n')
    body = tag_note_setup([ids[1], blob]) + r'''
 REQUIRE("target",git_object_lookup(&obj,repo,&ids[0],GIT_OBJECT_ANY));
 REQUIRE("light",git_tag_create_lightweight(&out,repo,"release/light",obj,0));oid_value("light_id",&out);
 REQUIRE("annotation",git_tag_create(&out,repo,"release/annotated",obj,author,"Release subject\n\nDetails retained.\n",0));
 oid_value("annotation_id",&out);tag_value("annotation_values",repo,&out);
 ref_value("light_ref",repo,"refs/tags/release/light",0);ref_value("annotation_ref",repo,"refs/tags/release/annotated",0);
 git_object_free(obj);obj=NULL;REQUIRE("blob",git_object_lookup(&obj,repo,&ids[1],GIT_OBJECT_ANY));
 REQUIRE("blob_tag",git_tag_create(&out,repo,"artifact",obj,committer,"Artifact annotation\n",0));oid_value("artifact_id",&out);tag_value("blob_values",repo,&out);
 tags_value("all",repo,NULL);tags_value("selected",repo,"release/*");tags_value("none",repo,"absent-*");
 REQUIRE("delete",git_tag_delete(repo,"release/annotated"));
 tags_value("remaining",repo,NULL);lookup_value("retained_target",repo,&ids[0],0,GIT_OBJECT_ANY);
 git_signature_free(author);git_signature_free(committer);
 '''
    create_body, delete_body = body.split(' REQUIRE("delete",git_tag_delete', 1)
    rows = tag_note_probe(config_sdk, tmp_path, create_body + 'git_signature_free(author);git_signature_free(committer);')
    check_config(rows)
    # FP-08.01 and FP-04.01–02: inspect new annotations after the client exits.
    for label, target, kind, name, sig, message in [
        ('annotation_id', ids[1], 'commit', 'release/annotated', AUTHOR, b'Release subject\n\nDetails retained.\n'),
        ('artifact_id', blob, 'blob', 'artifact', COMMITTER, b'Artifact annotation\n')]:
        oid = rows[label]['value']
        observed = git_oracle('git', ['cat-file', 'tag', oid], root=tmp_path, repository=repo, check=False)
        assert observed.returncode == 0, observed.stderr
        assert oid == object_identity('tag', observed.stdout)
        headers, annotation = observed.stdout.split(b'\n\n', 1)
        fields = [line.split(b' ', 1) for line in headers.splitlines()]
        minutes = abs(sig[3])
        zone = f'{"+" if sig[3] >= 0 else "-"}{minutes // 60:02d}{minutes % 60:02d}'
        for key, value in [('object', target), ('type', kind), ('tag', name),
                           ('tagger', f'{sig[0]} <{sig[1]}> {sig[2]} {zone}')]:
            assert [v.decode() for k, v in fields if k.decode() == key] == [value]
        assert annotation == message
    removed = tag_note_probe(config_sdk, tmp_path, tag_note_setup([ids[1], blob]) + ' REQUIRE("delete",git_tag_delete' + delete_body)
    check_config(removed)
    rows.update(removed)
    assert rows['light_id']['value'] == ids[1]
    assert rows['light_ref']['target'] == ids[1]
    assert rows['annotation_ref']['target'] == rows['annotation_id']['value']
    assert rows['annotation_id']['value'] != ids[1]
    a = rows['annotation_values']
    assert (a['target'], a['kind'], a['name'], a['tagger'], a['message']) == (ids[1], 1, 'release/annotated', AUTHOR, 'Release subject\n\nDetails retained.\n')
    assert (rows['blob_values']['target'], rows['blob_values']['kind'], rows['blob_values']['name'], rows['blob_values']['tagger'], rows['blob_values']['message']) == (blob, 3, 'artifact', COMMITTER, 'Artifact annotation\n')
    assert set(rows['all']['entries']) == {'release/light', 'release/annotated', 'artifact'}
    assert set(rows['selected']['entries']) == {'release/light', 'release/annotated'}
    assert rows['none']['entries'] == []
    assert set(rows['remaining']['entries']) == {'release/light', 'artifact'}
    assert rows['retained_target']['oid'] == ids[1]
    # Independent read of persisted target bytes, not merely an API handle.
    assert object_git(tmp_path, repo, 'cat-file', 'commit', ids[1]).endswith(b'left\n')


def test_F08_T02(config_sdk, tmp_path):
    _, _, ids = commit_graph(tmp_path)
    body = tag_note_setup(ids) + r'''
 REQUIRE("target",git_object_lookup(&obj,repo,&ids[0],GIT_OBJECT_ANY));
 REQUIRE("create",git_tag_create_lightweight(&out,repo,"valid/topic-2",obj,0));
 git_object_free(obj);obj=NULL;REQUIRE("other",git_object_lookup(&obj,repo,&ids[1],GIT_OBJECT_ANY));
 CALL("collision_light",git_tag_create_lightweight(&out,repo,"valid/topic-2",obj,0));
 CALL("collision_annotation",git_tag_create(&out,repo,"valid/topic-2",obj,author,"attempt\n",0));
 ref_value("preserved",repo,"refs/tags/valid/topic-2",0);
 REQUIRE("replace_annotation",git_tag_create(&out,repo,"valid/topic-2",obj,author,"replacement\n",1));
 tag_value("replaced",repo,&out);
 REQUIRE("replace_light",git_tag_create_lightweight(&out,repo,"valid/topic-2",obj,1));
 ref_value("replaced_light",repo,"refs/tags/valid/topic-2",0);
 '''
    bad = ['-option', 'a..b', 'a@{b', '.hidden', 'x.lock', 'a b', 'a?b', 'a*b', 'a[b', 'a\\b', 'a~b', 'a^b', 'a:b', 'end.']
    for i, name in enumerate(bad):
        for kind, expr in [('light', f'git_tag_create_lightweight(&out,repo,{json.dumps(name)},obj,0)'), ('annotated', f'git_tag_create(&out,repo,{json.dumps(name)},obj,author,"bad",0)')]:
            body += f'CALL("bad_{kind}{i}",{expr});\n'
    body += r'''
 REQUIRE("delete",git_tag_delete(repo,"valid/topic-2"));
 CALL("missing_delete",git_tag_delete(repo,"valid/topic-2"));
 ref_value("missing_lookup",repo,"refs/tags/valid/topic-2",0);
 git_signature_free(author);git_signature_free(committer);
 '''
    rows = tag_note_probe(config_sdk, tmp_path, body)
    failures = {f'bad_{kind}{i}':(None if i == 0 else -12,None) for i in range(len(bad)) for kind in ['light','annotated']}
    failures.update(collision_light=(-4,None), collision_annotation=(-4,None), missing_delete=(-3,None), missing_lookup=(-3,None))
    check_config(rows, failures=failures)
    assert rows['preserved']['target'] == ids[0]
    assert rows['replaced']['target'] == ids[1]
    assert rows['replaced']['message'] == 'replacement\n'
    assert rows['replaced_light']['target'] == ids[1]


def test_F08_T03(config_sdk, tmp_path):
    repo, _, ids = commit_graph(tmp_path)
    blob = seed_object(tmp_path, repo, 'blob', b'non-commit peel target\n')
    body = tag_note_setup([ids[2], blob]) + 'git_tag *tag=NULL;git_object *peeled=NULL;\n'
    for i in range(2):
        body += f'REQUIRE("target{i}",git_object_lookup(&obj,repo,&ids[{i}],GIT_OBJECT_ANY));\n'
        for depth in range(3):
            body += f'REQUIRE("create{i}_{depth}",git_tag_create(&out,repo,"chain{i}_{depth}",obj,author,"nested annotation\\n",0));git_object_free(obj);obj=NULL;REQUIRE("load{i}_{depth}",git_object_lookup(&obj,repo,&out,GIT_OBJECT_TAG));\n'
        body += f'REQUIRE("tag{i}",git_tag_lookup(&tag,repo,&out));REQUIRE("peel{i}",git_tag_peel(&peeled,tag));oid_value("peeled{i}",git_object_id(peeled));CALL("kind{i}",git_object_type(peeled)=={1 if i == 0 else 3}?0:-1);git_object_free(peeled);peeled=NULL;git_tag_free(tag);tag=NULL;git_object_free(obj);obj=NULL;\n'
    rows = tag_note_probe(config_sdk, tmp_path, body)
    check_config(rows)
    assert rows['peeled0']['value'] == ids[2]
    assert rows['peeled1']['value'] == blob


def test_F08_T04(config_sdk, tmp_path):
    repo, _, ids = commit_graph(tmp_path)
    before = object_git(tmp_path, repo, 'cat-file', 'commit', ids[0])
    body = tag_note_setup(ids) + r'''
 REQUIRE("create_a",git_note_create(&out,repo,"refs/notes/review",author,committer,&ids[0],"Review A\n",0));oid_value("a_id",&out);
 REQUIRE("create_b",git_note_create(&out,repo,"refs/notes/review",author,committer,&ids[1],"Review B\n",0));oid_value("b_id",&out);
 REQUIRE("other_namespace",git_note_create(&out,repo,"refs/notes/audit",author,committer,&ids[0],"Audit A\n",0));oid_value("audit_id",&out);
 note_value("a",repo,"refs/notes/review",NULL,&ids[0]);note_value("audit",repo,"refs/notes/audit",NULL,&ids[0]);
 CALL("collision",git_note_create(&out,repo,"refs/notes/review",author,committer,&ids[0],"not authorized\n",0));
 note_value("preserved",repo,"refs/notes/review",NULL,&ids[0]);
 REQUIRE("replace",git_note_create(&out,repo,"refs/notes/review",author,committer,&ids[0],"Revised A\n",1));oid_value("replacement_id",&out);
 note_value("revised",repo,"refs/notes/review",NULL,&ids[0]);notes_value("pairs",repo,"refs/notes/review",NULL);
 REQUIRE("remove",git_note_remove(repo,"refs/notes/review",author,committer,&ids[0]));
 note_value("missing",repo,"refs/notes/review",NULL,&ids[0]);
 CALL("missing_remove",git_note_remove(repo,"refs/notes/review",author,committer,&ids[0]));
 note_value("b",repo,"refs/notes/review",NULL,&ids[1]);note_value("audit_after",repo,"refs/notes/audit",NULL,&ids[0]);
 notes_value("after",repo,"refs/notes/review",NULL);lookup_value("object_after",repo,&ids[0],0,GIT_OBJECT_COMMIT);
 '''
    rows = tag_note_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'collision':(-4,None),'missing':(-3,None),'missing_remove':(-3,None)})
    for label, message in [('a','Review A\n'),('preserved','Review A\n'),('revised','Revised A\n'),('b','Review B\n'),('audit','Audit A\n'),('audit_after','Audit A\n')]:
        note_content(rows[label], message)
        assert rows[label]['oid'] == object_identity('blob', message.encode())
    for label, message in [('a_id', b'Review A\n'), ('b_id', b'Review B\n'),
                            ('replacement_id', b'Revised A\n'), ('audit_id', b'Audit A\n')]:
        assert rows[label]['value'] == object_identity('blob', message)
    for label, oid_label in [('a','a_id'),('b','b_id'),('revised','replacement_id'),('audit','audit_id')]:
        assert rows[label]['oid'] == rows[oid_label]['value']
    assert {tuple(p) for p in rows['pairs']['entries']} == {(ids[0],rows['replacement_id']['value']),(ids[1],rows['b_id']['value'])}
    assert rows['after']['entries'] == [[ids[1],rows['b_id']['value']]]
    assert rows['object_after']['oid'] == ids[0]
    assert object_git(tmp_path, repo, 'cat-file', 'commit', ids[0]) == before


def test_F08_T05(config_sdk, tmp_path):
    repo, _, ids = commit_graph(tmp_path)
    body = tag_note_setup(ids) + r'''
 git_commit *base=NULL,*next=NULL,*revised=NULL,*removed=NULL;git_oid base_id,blob;
 REQUIRE("seed",git_note_create(&out,repo,"refs/notes/detached",author,committer,&ids[0],"Original\n",0));oid_value("original_blob",&out);
 ref_value("before",repo,"refs/notes/detached",0);
 REQUIRE("base_id",git_reference_name_to_id(&base_id,repo,"refs/notes/detached"));REQUIRE("base",git_commit_lookup(&base,repo,&base_id));
 REQUIRE("add",git_note_commit_create(&out,&blob,repo,base,author,committer,&ids[1],"Second\n",0));oid_value("second_blob",&blob);REQUIRE("next",git_commit_lookup(&next,repo,&out));
 note_value("retained",repo,NULL,next,&ids[0]);note_value("second",repo,NULL,next,&ids[1]);notes_value("next_pairs",repo,NULL,next);
 note_value("predecessor_missing",repo,NULL,base,&ids[1]);
 REQUIRE("replace",git_note_commit_create(&out,&blob,repo,next,author,committer,&ids[0],"Edited\n",1));oid_value("edited_blob",&blob);REQUIRE("revised",git_commit_lookup(&revised,repo,&out));
 note_value("edited",repo,NULL,revised,&ids[0]);note_value("second_retained",repo,NULL,revised,&ids[1]);note_value("predecessor_original",repo,NULL,next,&ids[0]);
 REQUIRE("remove",git_note_commit_remove(&out,repo,revised,author,committer,&ids[0]));REQUIRE("removed",git_commit_lookup(&removed,repo,&out));
 note_value("removed_note",repo,NULL,removed,&ids[0]);notes_value("removed_pairs",repo,NULL,removed);
 ref_value("after",repo,"refs/notes/detached",0);ref_list("references",repo,0);
 note_value("reference_original",repo,"refs/notes/detached",NULL,&ids[0]);note_value("reference_missing",repo,"refs/notes/detached",NULL,&ids[1]);
 git_commit_free(base);git_commit_free(next);git_commit_free(revised);git_commit_free(removed);
 '''
    rows = tag_note_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={**{k:(-3,None) for k in ['predecessor_missing','removed_note','reference_missing']},'next_pairs':(-31,None),'removed_pairs':(-31,None),'references':(-31,None)})
    for label, msg in [('retained','Original\n'),('second','Second\n'),('edited','Edited\n'),('second_retained','Second\n'),('predecessor_original','Original\n'),('reference_original','Original\n')]:
        note_content(rows[label], msg)
        assert rows[label]['oid'] == object_identity('blob', msg.encode())
    for label, message in [('original_blob', b'Original\n'), ('second_blob', b'Second\n'), ('edited_blob', b'Edited\n')]:
        assert rows[label]['value'] == object_identity('blob', message)
    assert {tuple(p) for p in rows['next_pairs']['entries']} == {(ids[0],rows['original_blob']['value']),(ids[1],rows['second_blob']['value'])}
    assert rows['removed_pairs']['entries'] == [[ids[1],rows['second_blob']['value']]]
    assert rows['edited']['oid'] == rows['edited_blob']['value']
    assert rows['second_retained']['oid'] == rows['second_blob']['value']
    assert rows['predecessor_original']['oid'] == rows['original_blob']['value']
    assert rows['before']['target'] == rows['after']['target']
    assert rows['references']['entries'] == [['refs/notes/detached']]
