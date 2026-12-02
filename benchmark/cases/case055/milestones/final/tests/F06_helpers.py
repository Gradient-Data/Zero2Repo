# feature: F06
"""Commit fixtures and observations through public APIs."""
import json
from F04_helpers import object_probe, seed_object, object_c_bytes
from F05_helpers import snapshot_tree, SNAPSHOT_OPEN
from F02_helpers import fixture_repository


AUTHOR = ['Record Author', 'author@example.invalid', 1700012345, 330]
COMMITTER = ['Record Committer', 'committer@example.invalid', 1700023456, -420]


def seed_commit(root, repo, tree, parents=(), message=b'fixture\n'):
    data = (f'tree {tree}\n' + ''.join(f'parent {p}\n' for p in parents) +
            'author Fixture <fixture@example.invalid> 1700000000 +0000\n'
            'committer Fixture <fixture@example.invalid> 1700000001 +0000\n\n').encode() + message
    return seed_object(root, repo, 'commit', data)


def commit_graph(root):
    repo = fixture_repository(root, bare=True)
    tree = snapshot_tree(root, repo, [])
    a = seed_commit(root, repo, tree, message=b'root\n')
    b = seed_commit(root, repo, tree, [a], b'left\n')
    c = seed_commit(root, repo, tree, [a], b'right\n')
    m = seed_commit(root, repo, tree, [b, c], b'merge\n')
    return repo, tree, [a, b, c, m]


_COMMIT_SUPPORT = r'''
static void print_oid(const git_oid *id) {
 char text[GIT_OID_MAX_HEXSIZE+1];git_oid_tostr(text,sizeof(text),id);helper_json_string(text);
}
static void print_signature(const git_signature *s) {
 putchar('[');helper_json_string(s->name);putchar(',');helper_json_string(s->email);
 printf(",%" PRId64 ",%d]",(int64_t)s->when.time,s->when.offset);
}
static void commit_value(const char *label,git_commit *c) {
 start(label);fputs(",\"status\":{\"return_code\":0,\"error\":null},\"oid\":",stdout);print_oid(git_commit_id(c));
 fputs(",\"tree\":",stdout);print_oid(git_commit_tree_id(c));
 fputs(",\"parents\":[",stdout);
 for(unsigned int i=0;i<git_commit_parentcount(c);i++){if(i)putchar(',');print_oid(git_commit_parent_id(c,i));}
 fputs("],\"author\":",stdout);print_signature(git_commit_author(c));
 fputs(",\"committer\":",stdout);print_signature(git_commit_committer(c));
 fputs(",\"encoding\":",stdout);helper_json_string(git_commit_message_encoding(c));
 fputs(",\"raw\":",stdout);helper_json_string(git_commit_message_raw(c));
 fputs(",\"summary\":",stdout);helper_json_string(git_commit_summary(c));
 fputs(",\"body\":",stdout);helper_json_string(git_commit_body(c));putchar('}');
}
static void history_value(const char *label,git_commit *c,unsigned int n,int ancestor) {
 git_commit *out=NULL;int rc=ancestor ? git_commit_nth_gen_ancestor(&out,c,n) : git_commit_parent(&out,c,n);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){fputs(",\"oid\":",stdout);print_oid(git_commit_id(out));}putchar('}');git_commit_free(out);
}
static void extract_value(const char *label,git_repository *repo,git_oid *id,const char *field) {
 git_buf sig=GIT_BUF_INIT,data=GIT_BUF_INIT;int rc=git_commit_extract_signature(&sig,&data,repo,id,field);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){fputs(",\"signature\":",stdout);helper_json_bytes(sig.ptr,sig.size);
 fputs(",\"unsigned\":",stdout);helper_json_bytes(data.ptr,data.size);}putchar('}');
 git_buf_dispose(&sig);git_buf_dispose(&data);
}
static int record_sign(git_commitbuilder *builder,git_repository *repo,const char *content,void *payload) {
 (void)repo;
 start("sign_input");fputs(",\"status\":{\"return_code\":0,\"error\":null},\"bytes\":",stdout);
 helper_json_bytes(content,strlen(content));putchar('}');
 return git_commitbuilder_add_header(builder,"gpgsig",(const char *)payload);
}
'''


def commit_probe(sdk, root, body):
    return object_probe(sdk, root, body, _COMMIT_SUPPORT)


def commit_setup(tree, parents=()):
    text = SNAPSHOT_OPEN + 'git_tree *tree=NULL;git_signature *author=NULL,*committer=NULL;git_commit *created=NULL;\n'
    text += f'OID("{tree}");REQUIRE("tree",git_tree_lookup(&tree,repo,&oid));\n'
    for name, sig in [('author', AUTHOR), ('committer', COMMITTER)]:
        text += f'REQUIRE("{name}",git_signature_new(&{name},{json.dumps(sig[0])},{json.dumps(sig[1])},{sig[2]},{sig[3]}));\n'
    text += f'git_commit *parents[{max(1,len(parents))}]={{0}};\n'
    for i, oid in enumerate(parents):
        text += f'OID("{oid}");REQUIRE("parent{i}",git_commit_lookup(&parents[{i}],repo,&oid));\n'
    return text


def commit_create(label, message, count=0, options='NULL'):
    return (f'REQUIRE("create_{label}",git_commit_create_ext(&oid,repo,author,committer,{object_c_bytes(message)},tree,{count},parents,{options}));\n'
            f'REQUIRE("lookup_{label}",git_commit_lookup(&created,repo,&oid));commit_value("{label}",created);git_commit_free(created);created=NULL;\n')


def commit_cleanup(count=0):
    return ('git_tree_free(tree);git_signature_free(author);git_signature_free(committer);' +
            ''.join(f'git_commit_free(parents[{i}]);' for i in range(count)))
