# feature: F16
"""Independent attribution fixtures and public blame/mailmap observations."""
import json
from F02_helpers import fixture_repository
from F04_helpers import object_git, seed_object, object_probe, object_c_bytes
from F05_helpers import snapshot_tree
from F06_helpers import _COMMIT_SUPPORT
from F07_helpers import REFERENCE_OPEN


def attribution_commit(root, repo, name, files, parents=()):
    tree = snapshot_tree(root, repo, [(p, seed_object(root, repo, 'blob', b), 0o100644)
                                     for p, b in files.items()])
    author = [f'Author {name}', f'{name}@author.invalid', 1700000000, 120]
    committer = [f'Committer {name}', f'{name}@committer.invalid', 1700000010, -60]
    data = (f'tree {tree}\n' + ''.join(f'parent {p}\n' for p in parents) +
            f'author {author[0]} <{author[1]}> {author[2]} +0200\n' +
            f'committer {committer[0]} <{committer[1]}> {committer[2]} -0100\n\n{name}\n').encode()
    return seed_object(root, repo, 'commit', data), author, committer, data


def attribution_fixture(root):
    repo = fixture_repository(root)
    contents = [b'anchor sentence\nkeep space\nvintage sentence\ntail sentence\n',
                b'introduction sentence\nanchor sentence\nkeep space\nrevised sentence\ntail sentence\n',
                b'introduction sentence\nanchor sentence\nkeep    space\nrevised sentence\ntail sentence\n']
    records = {}
    for name, data, parent, path in [('a', contents[0], None, 'tracked.txt'),
                                     ('b', contents[1], 'a', 'tracked.txt'),
                                     ('c', contents[2], 'b', 'tracked.txt'),
                                     ('d', contents[2], 'c', 'renamed.txt')]:
        records[name] = attribution_commit(root, repo, name, {path: data},
                                           [records[parent][0]] if parent else [])
    object_git(root, repo, 'update-ref', 'refs/heads/topic', records['d'][0])
    return repo, records, contents


_ATTRIBUTION_SUPPORT = r'''
static void blame_lines(const char *label,git_blame *b,size_t n) {
 start(label);fputs(",\"status\":{\"return_code\":0,\"error\":null},\"lines\":[",stdout);
 for(size_t i=1;i<=n;i++) {
  if(i>1)putchar(',');const git_blame_hunk *h=git_blame_hunk_byline(b,i);
  if(!h){fputs("null",stdout);continue;}
  fputs("{\"final\":",stdout);print_oid(&h->final_commit_id);
  fputs(",\"origin\":",stdout);print_oid(&h->orig_commit_id);
  fputs(",\"path\":",stdout);helper_json_string(h->orig_path);
  printf(",\"line\":%lu,\"boundary\":%d",(unsigned long)(h->orig_start_line_number+i-h->final_start_line_number),(int)h->boundary);
  fputs(",\"author\":",stdout);if(h->final_signature)print_signature(h->final_signature);else fputs("null",stdout);
  fputs(",\"committer\":",stdout);if(h->final_committer)print_signature(h->final_committer);else fputs("null",stdout);
  fputs(",\"origin_author\":",stdout);if(h->orig_signature)print_signature(h->orig_signature);else fputs("null",stdout);
  fputs(",\"origin_committer\":",stdout);if(h->orig_committer)print_signature(h->orig_committer);else fputs("null",stdout);
  putchar('}');
 }
 fputs("]}",stdout);
}
static void resolve_identity(const char *label,git_mailmap *mm,const char *name,const char *email) {
 const char *n=NULL,*e=NULL;int rc=git_mailmap_resolve(&n,&e,mm,name,email);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){fputs(",\"identity\":[",stdout);helper_json_string(n);putchar(',');helper_json_string(e);putchar(']');}putchar('}');
}
static void mapped_commit(const char *label,git_commit *c,git_mailmap *mm,int committer) {
 git_signature *s=NULL;int rc=committer?git_commit_committer_with_mailmap(&s,c,mm):git_commit_author_with_mailmap(&s,c,mm);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){fputs(",\"signature\":",stdout);print_signature(s);}putchar('}');git_signature_free(s);
}
'''


def attribution_probe(sdk, root, body):
    return object_probe(sdk, root, REFERENCE_OPEN + body,
                        _COMMIT_SUPPORT + _ATTRIBUTION_SUPPORT)


def attribution_call(label, *, path='renamed.txt', newest=None, oldest=None,
                     minimum=0, maximum=0, flags='0', count=5, defaults=False):
    options = f'o.flags={flags};o.min_line={minimum};o.max_line={maximum};'
    for field, value in [('newest_commit', newest), ('oldest_commit', oldest)]:
        if value:
            options += f'require_oid(&o.{field},"{value}",GIT_OID_SHA1);'
    return ('{git_blame *b=NULL;git_blame_options o=GIT_BLAME_OPTIONS_INIT;' + options +
            f'REQUIRE("call_{label}",git_blame_file(&b,repo,{json.dumps(path)},{"NULL" if defaults else "&o"}));' +
            f'blame_lines("{label}",b,{count});git_blame_free(b);}}\n')


def mapping_parse(text):
    return ('git_mailmap *mm=NULL;' +
            f'REQUIRE("parse",git_mailmap_from_buffer(&mm,{object_c_bytes(text.encode())},{len(text.encode())}));')


def mapping_resolve(label, name, email):
    return f'resolve_identity({json.dumps(label)},mm,{json.dumps(name)},{json.dumps(email)});'
