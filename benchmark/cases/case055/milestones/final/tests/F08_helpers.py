# feature: F08
"""Tag and note observations using public accessors and explicit statuses."""
from F04_helpers import object_probe
from F06_helpers import _COMMIT_SUPPORT, AUTHOR, COMMITTER
from F07_helpers import _REFERENCE_SUPPORT, reference_setup

_F08_SUPPORT = r'''
static void tag_value(const char *label,git_repository *repo,const git_oid *id) {
 git_tag *t=NULL;int rc=git_tag_lookup(&t,repo,id);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){fputs(",\"target\":",stdout);print_oid(git_tag_target_id(t));
 printf(",\"kind\":%d,\"name\":",git_tag_target_type(t));helper_json_string(git_tag_name(t));
 fputs(",\"tagger\":",stdout);print_signature(git_tag_tagger(t));
 fputs(",\"message\":",stdout);helper_json_string(git_tag_message(t));}
 putchar('}');git_tag_free(t);
}
static void tags_value(const char *label,git_repository *repo,const char *pattern) {
 git_strarray a={0};int rc=pattern?git_tag_list_match(&a,pattern,repo):git_tag_list(&a,repo);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);fputs(",\"entries\":[",stdout);
 if(!rc)for(size_t i=0;i<a.count;i++){if(i)putchar(',');helper_json_string(a.strings[i]);}
 fputs("]}",stdout);git_strarray_dispose(&a);
}
static void note_value(const char *label,git_repository *repo,const char *ns,git_commit *commit,const git_oid *id) {
 git_note *n=NULL;int rc=commit?git_note_commit_read(&n,repo,commit,id):git_note_read(&n,repo,ns,id);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){fputs(",\"oid\":",stdout);print_oid(git_note_id(n));
 fputs(",\"message\":",stdout);helper_json_string(git_note_message(n));
 fputs(",\"author\":",stdout);print_signature(git_note_author(n));
 fputs(",\"committer\":",stdout);print_signature(git_note_committer(n));}
 putchar('}');git_note_free(n);
}
static int note_pair(const git_oid *blob,const git_oid *annotated,void *payload) {
 int *count=payload;if(++*count>100)exit(124);if(*count>1)putchar(',');
 putchar('[');print_oid(annotated);putchar(',');print_oid(blob);putchar(']');return 0;
}
static void notes_value(const char *label,git_repository *repo,const char *ns,git_commit *commit) {
 int rc,count=0;start(label);fputs(",\"entries\":[",stdout);
 if(commit){git_note_iterator *it=NULL;git_oid blob,annotated;
 rc=git_note_commit_iterator_new(&it,commit);
 if(!rc)while((rc=git_note_next(&blob,&annotated,it))==0)note_pair(&blob,&annotated,&count);
 git_note_iterator_free(it);
 }else rc=git_note_foreach(repo,ns,note_pair,&count);
 fputs("],\"status\":",stdout);helper_capture_status(rc);putchar('}');
}
'''


def tag_note_probe(sdk, root, body):
    return object_probe(sdk, root, body, _COMMIT_SUPPORT + _REFERENCE_SUPPORT + _F08_SUPPORT)


def tag_note_setup(ids):
    text = reference_setup(ids) + 'git_signature *author=NULL,*committer=NULL;git_oid out;\n'
    for name, sig in [('author', AUTHOR), ('committer', COMMITTER)]:
        import json
        text += f'REQUIRE("{name}",git_signature_new(&{name},{json.dumps(sig[0])},{json.dumps(sig[1])},{sig[2]},{sig[3]}));\n'
    return text


def note_content(row, message):
    assert row['message'] == message
    assert row['author'] == AUTHOR
    assert row['committer'] == COMMITTER
