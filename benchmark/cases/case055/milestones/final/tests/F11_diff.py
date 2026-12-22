# feature: F11
"""Diff, patch exchange, application and email acceptance through public APIs."""
import json
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from F01_helpers import config_sdk, check_config
from F04_helpers import object_c_bytes, object_identity, object_git, seed_object
from F06_helpers import seed_commit
from F10_helpers import check_index, index_expected
from _helpers import binary_value
from F11_helpers import (diff_probe, diff_fixture, diff_setup, DIFF_CLOSE,
                         buffer_patch, diff_deltas, parse_patch, EXPORT, exported_patch)


def test_F11_T01(config_sdk, tmp_path):
    old = {'deleted': b'gone\n', 'edit': b'old\n', 'mode': b'unchanged\n'}
    new = {'added': b'fresh\n', 'edit': b'new\n', 'mode': (b'unchanged\n', 0o100755)}
    repo, a, b = diff_fixture(tmp_path, old, new)
    for p in old:
        (repo / p).unlink()
    for p, v in new.items():
        data, mode = v if isinstance(v, tuple) else (v, 0o100644)
        (repo / p).write_bytes(data); (repo / p).chmod(mode & 0o777)
    # An index matching the new tree makes tree->index differ from index->workdir.
    body = diff_setup(a, b) + '''git_index *idx=NULL;REQUIRE("open_index",git_repository_index(&idx,repo));
 REQUIRE("read_tree",git_index_read_tree(idx,b));
 REQUIRE("tt",git_diff_tree_to_tree(&d,repo,a,b,&opts));diff_value("trees",d);git_diff_free(d);d=NULL;
 REQUIRE("ti",git_diff_tree_to_index(&d,repo,a,idx,&opts));diff_value("index",d);git_diff_free(d);d=NULL;
 REQUIRE("iw",git_diff_index_to_workdir(&d,repo,idx,&opts));diff_value("work_equal",d);git_diff_free(d);d=NULL;
 REQUIRE("old_index",git_index_read_tree(idx,a));opts.flags=GIT_DIFF_INCLUDE_UNTRACKED;
 REQUIRE("iw_old",git_diff_index_to_workdir(&d,repo,idx,&opts));diff_value("work",d);git_diff_free(d);d=NULL;
 REQUIRE("tw",git_diff_tree_to_workdir(&d,repo,a,&opts));diff_value("tree_work",d);git_diff_free(d);d=NULL;
 opts.flags=GIT_DIFF_REVERSE;REQUIRE("reverse",git_diff_tree_to_tree(&d,repo,a,b,&opts));diff_value("reverse_result",d);
 git_index_free(idx);
 ''' + DIFF_CLOSE
    rows = diff_probe(config_sdk, tmp_path, body); check_config(rows)
    expected = {('added','added'): 1, ('deleted','deleted'): 2, ('edit','edit'): 3, ('mode','mode'): 3}
    for label in ('trees', 'index', 'work', 'tree_work'):
        ds = diff_deltas(rows, label)
        assert set(ds) == set(expected)
        for key, kind in expected.items():
            # Untracked inclusion exposes a separate public category.
            assert ds[key]['kind'] == (7 if label in ('work','tree_work') and key[0]=='added' else kind)
        assert ds['edit','edit']['old'][1] == object_identity('blob', b'old\n')
        assert ds['mode','mode']['old'][2] == 0o100644
        assert ds['mode','mode']['new'][2] == 0o100755
    for label in ('trees','index'):
        ds=diff_deltas(rows,label)
        for path,value in old.items():
            assert ds[path,path]['old'][1]==object_identity('blob',value)
        for path,value in new.items():
            data=value[0] if isinstance(value,tuple) else value
            assert ds[path,path]['new'][1]==object_identity('blob',data)
    assert rows['work_equal']['deltas'] == []
    rev = diff_deltas(rows,'reverse_result')
    assert rev['added','added']['kind'] == 2 and rev['deleted','deleted']['kind'] == 1
    assert rev['edit','edit']['old'][1] == object_identity('blob', b'new\n')
    # Exercise all three callback-oriented raw-content entries with distinct identities.
    bid1 = seed_object(tmp_path,repo,'blob',b'old\n'); bid2 = seed_object(tmp_path,repo,'blob',b'new\n')
    body = diff_setup(a,b) + f'''git_blob *x=NULL,*y=NULL;OID("{bid1}");REQUIRE("x",git_blob_lookup(&x,repo,&oid));
 OID("{bid2}");REQUIRE("y",git_blob_lookup(&y,repo,&oid));
 REQUIRE("blobs",git_diff_blobs(x,"before",y,"after",NULL,raw_file,NULL,NULL,NULL,"blob_delta"));
 REQUIRE("blob_buffer",git_diff_blob_to_buffer(x,"before","new\\n",4,"after",NULL,raw_file,NULL,NULL,NULL,"mixed_delta"));
 REQUIRE("buffers",git_diff_buffers("old\\n",4,"before","new\\n",4,"after",NULL,raw_file,NULL,NULL,NULL,"buffer_delta"));
 REQUIRE("blob_add_call",git_diff_blobs(NULL,"before",y,"after",NULL,raw_file,NULL,NULL,NULL,"blob_add"));
 REQUIRE("blob_del_call",git_diff_blobs(x,"before",NULL,"after",NULL,raw_file,NULL,NULL,NULL,"blob_del"));
 REQUIRE("mixed_add_call",git_diff_blob_to_buffer(NULL,"before","new\\n",4,"after",NULL,raw_file,NULL,NULL,NULL,"mixed_add"));
 REQUIRE("mixed_del_call",git_diff_blob_to_buffer(x,"before",NULL,0,"after",NULL,raw_file,NULL,NULL,NULL,"mixed_del"));
 REQUIRE("buffer_add_call",git_diff_buffers(NULL,0,"before","new\\n",4,"after",NULL,raw_file,NULL,NULL,NULL,"buffer_add"));
 REQUIRE("buffer_del_call",git_diff_buffers("old\\n",4,"before",NULL,0,"after",NULL,raw_file,NULL,NULL,NULL,"buffer_del"));
 git_diff_options rawopts=GIT_DIFF_OPTIONS_INIT;rawopts.flags=GIT_DIFF_REVERSE;
 REQUIRE("buffer_reverse_call",git_diff_buffers("old\\n",4,"before","new\\n",4,"after",&rawopts,raw_file,NULL,NULL,NULL,"buffer_reverse"));
 git_blob_free(x);git_blob_free(y);''' + DIFF_CLOSE
    rows=diff_probe(config_sdk,tmp_path,body);check_config(rows)
    for label in ('blob_delta','mixed_delta','buffer_delta'):
        d=rows[label]['delta'];assert d['kind']==3
        assert d['old'][0]=='before' and d['new'][0]=='after'
        assert d['old'][1]==bid1 and d['new'][1]==bid2
    for prefix in ('blob','mixed','buffer'):
        added=rows[prefix+'_add']['delta'];deleted=rows[prefix+'_del']['delta']
        assert added['kind']==1 and added['new'][1]==bid2
        assert deleted['kind']==2 and deleted['old'][1]==bid1
    assert rows['buffer_reverse']['delta']['old'][1]==bid2
    assert rows['buffer_reverse']['delta']['new'][1]==bid1


def test_F11_T02(config_sdk, tmp_path):
    old=b''.join(f'line {i:02d}\n'.encode() for i in range(1,31))
    new=old.replace(b'line 08\n',b'changed eight\n').replace(b'line 17\n',b'changed seventeen\nextra\n')
    for name, options, ranges, context in [
        ('default','NULL',[[5,7,5,7],[14,7,14,8]],12),
        ('zero','&opts',[[8,1,8,1],[17,1,17,2]],0),
        ('joined','&opts',[[8,10,8,11]],8)]:
        body='git_patch *p=NULL;git_diff_options opts=GIT_DIFF_OPTIONS_INIT;'
        if name!='default': body+='opts.context_lines=0;'
        if name=='joined': body+='opts.interhunk_lines=8;'
        rows=diff_probe(config_sdk,tmp_path,body+buffer_patch(old,new,options)+'patch_value("patch_data",p);git_patch_free(p);')
        check_config(rows);p=rows['patch_data'];assert p['counts']==[context,3,2]
        assert [h['range'] for h in p['hunks']]==ranges
        changed=[(l[0],l[1],l[2],binary_value(l[3])) for h in p['hunks'] for l in h['lines'] if l[0] in (43,45)]
        assert changed==[(45,8,-1,b'line 08\n'),(43,-1,8,b'changed eight\n'),(45,17,-1,b'line 17\n'),(43,-1,17,b'changed seventeen\n'),(43,-1,18,b'extra\n')]
        for h in p['hunks']:
            for origin,oldpos,newpos,content in h['lines']:
                if origin==32:
                    assert binary_value(content)==old.splitlines(keepends=True)[oldpos-1]
                    assert binary_value(content)==new.splitlines(keepends=True)[newpos-1]


def test_F11_T03(config_sdk, tmp_path):
    repo,a,b=diff_fixture(tmp_path,{'tracked':b'old\n','.gitignore':b'*.hide\n'}, {})
    (repo/'tracked').write_bytes(b'new\n');(repo/'extra').write_bytes(b'extra\n');(repo/'secret.hide').write_bytes(b'secret\n')
    body=diff_setup(a,b)+'''git_index *idx=NULL;REQUIRE("open_index",git_repository_index(&idx,repo));
 REQUIRE("baseline",git_diff_index_to_workdir(&d,repo,idx,&opts));diff_value("tracked_only",d);git_diff_free(d);d=NULL;
 opts.flags=GIT_DIFF_INCLUDE_UNTRACKED|GIT_DIFF_INCLUDE_IGNORED;
 REQUIRE("all",git_diff_index_to_workdir(&d,repo,idx,&opts));diff_value("included",d);git_diff_free(d);d=NULL;
 char *paths[]={"tracked","*.hide"};opts.pathspec.strings=paths;opts.pathspec.count=2;
 REQUIRE("selected",git_diff_index_to_workdir(&d,repo,idx,&opts));diff_value("selection",d);git_index_free(idx);'''+DIFF_CLOSE
    rows=diff_probe(config_sdk,tmp_path,body);check_config(rows)
    assert {k[1]:d['kind'] for k,d in diff_deltas(rows,'tracked_only').items()}=={'tracked':3}
    assert {k[1]:d['kind'] for k,d in diff_deltas(rows,'included').items()}=={'tracked':3,'extra':7,'secret.hide':6}
    assert {k[1]:d['kind'] for k,d in diff_deltas(rows,'selection').items()}=={'tracked':3,'secret.hide':6}


def test_F11_T04(config_sdk, tmp_path):
    pairs=[(b'alpha beta\n',b'alphabeta\n', [True,False,False]),
           (b'alpha beta\n',b'alpha   beta\n',[True,True,False]),
           (b'alpha beta\n',b'alpha beta  \n',[True,True,True])]
    flags=['GIT_DIFF_IGNORE_WHITESPACE','GIT_DIFF_IGNORE_WHITESPACE_CHANGE','GIT_DIFF_IGNORE_WHITESPACE_EOL']
    for old,new,suppressed in pairs:
        for flag,ignore in [('0',False),*zip(flags,suppressed)]:
            body='git_patch *p=NULL;git_diff_options opts=GIT_DIFF_OPTIONS_INIT;opts.flags='+flag+';'
            rows=diff_probe(config_sdk,tmp_path,body+buffer_patch(old+b'stable\n',new+b'stable\n','&opts')+'patch_value("data",p);git_patch_free(p);')
            check_config(rows);assert rows['data']['counts'][1:]==([0,0] if ignore else [1,1])
            # The same policy must still report a real word change.
            rows=diff_probe(config_sdk,tmp_path,body+buffer_patch(old+b'original\n',new+b'replaced\n','&opts')+'patch_value("data",p);git_patch_free(p);')
            check_config(rows);assert rows['data']['counts'][1:]==([1,1] if ignore else [2,2])


def test_F11_T05(config_sdk, tmp_path):
    # Explicit attributes designate binary content; no automatic heuristic is pinned.
    for name,flag,designated,binary,hunks in [
        ('designated','0',True,True,0),
        ('force_text','GIT_DIFF_FORCE_TEXT',True,False,1),
        ('plain_text','0',False,False,1),
        ('force_binary','GIT_DIFF_FORCE_BINARY',False,True,0)]:
        root=tmp_path/name;root.mkdir()
        old=b'old text\n';new=b'new text\n'
        repo,a,b=diff_fixture(root,{'file':old},{'file':new})
        if designated: (repo/'.gitattributes').write_bytes(b'file -diff\n')
        if designated:
            body=diff_setup(a,b)+f"opts.flags={flag};"+'''
 REQUIRE("diff",git_diff_tree_to_tree(&d,repo,a,b,&opts));
 REQUIRE("patch",git_patch_from_diff(&p,d,0));patch_value("data",p);'''+DIFF_CLOSE
        else:
            body=diff_setup(a,b)+f'''git_blob *x=NULL,*y=NULL;
     OID("{object_identity('blob',old)}");REQUIRE("old_blob",git_blob_lookup(&x,repo,&oid));
     OID("{object_identity('blob',new)}");REQUIRE("new_blob",git_blob_lookup(&y,repo,&oid));
     opts.flags={flag};REQUIRE("patch",git_patch_from_blobs(&p,x,"file",y,"file",&opts));
     patch_value("data",p);git_blob_free(x);git_blob_free(y);'''+DIFF_CLOSE
        rows=diff_probe(config_sdk,root,body)
        check_config(rows);p=rows['data'];assert bool(p['delta']['flags']&1)==binary
        assert len(p['hunks'])==hunks
        if hunks: assert p['counts'][1:]==[1,1]


def test_F11_T06(config_sdk, tmp_path):
    content=b'identical source\nsecond line\n'
    repo,a,b=diff_fixture(tmp_path,{'removed':content,'retained':b'copy source\n'}, {'renamed':content,'retained':b'copy source\n','copied':b'copy source\n'})
    body=diff_setup(a,b)+'''opts.flags=GIT_DIFF_INCLUDE_UNMODIFIED;
 REQUIRE("diff",git_diff_tree_to_tree(&d,repo,a,b,&opts));
 git_diff_find_options find=GIT_DIFF_FIND_OPTIONS_INIT;
 find.flags=GIT_DIFF_FIND_RENAMES|GIT_DIFF_FIND_COPIES|GIT_DIFF_FIND_COPIES_FROM_UNMODIFIED|GIT_DIFF_FIND_REMOVE_UNMODIFIED;
 REQUIRE("find",git_diff_find_similar(d,&find));diff_value("found",d);'''+DIFF_CLOSE
    rows=diff_probe(config_sdk,tmp_path,body);check_config(rows);ds=diff_deltas(rows,'found')
    assert set(ds)=={('removed','renamed'),('retained','copied')}
    assert ds['removed','renamed']['kind']==4 and ds['retained','copied']['kind']==5
    assert all(d['similarity']==100 for d in ds.values())


def test_F11_T07(config_sdk, tmp_path):
    # Scores are supplied by the caller, not predictions of a private metric.
    repo,a,b=diff_fixture(tmp_path,{'source':b'old source\n'}, {'target':b'new target\n'})
    for copy in (False,True):
        for threshold,score,qualified in [(0,49,False),(0,50,True),(70,69,False),(70,70,True),(70,83,True)]:
            body=diff_setup(a,b)
            if copy:
                # Include the retained source through a separate new tree.
                from F05_helpers import snapshot_tree
                target=seed_object(tmp_path,repo,'blob',b'new target\n');source=seed_object(tmp_path,repo,'blob',b'old source\n')
                bt=snapshot_tree(tmp_path,repo,[('source',source,0o100644),('target',target,0o100644)])
                body=diff_setup(a,bt)+'opts.flags=GIT_DIFF_INCLUDE_UNMODIFIED;'
            body+='REQUIRE("diff",git_diff_tree_to_tree(&d,repo,a,b,&opts));'
            flags='GIT_DIFF_FIND_COPIES|GIT_DIFF_FIND_COPIES_FROM_UNMODIFIED' if copy else 'GIT_DIFF_FIND_RENAMES'
            inactive = 99 if qualified else 1
            body+=f'''int score={score};git_diff_similarity_metric metric={{metric_file,metric_buffer,metric_free,metric_score,&score}};
 git_diff_find_options find=GIT_DIFF_FIND_OPTIONS_INIT;find.flags={flags};find.metric=&metric;
 find.rename_threshold={inactive if copy else threshold};find.copy_threshold={threshold if copy else inactive};
 REQUIRE("find",git_diff_find_similar(d,&find));diff_value("found",d);
 if(git_diff_num_deltas(d)==1 || {int(copy)}){{
 for(size_t i=0;i<git_diff_num_deltas(d);i++){{const git_diff_delta *delta=git_diff_get_delta(d,i);
 if(delta->status==GIT_DELTA_RENAMED||delta->status==GIT_DELTA_COPIED){{REQUIRE("residual",git_patch_from_diff(&p,d,i));patch_value("residual_patch",p);break;}}}}}}
 '''+DIFF_CLOSE
            rows=diff_probe(config_sdk,tmp_path,body);check_config(rows);ds=diff_deltas(rows,'found')
            relations=[d for d in ds.values() if d['kind'] in (4,5)]
            assert bool(relations)==qualified
            if qualified:
                d=relations[0];assert d['kind']==(5 if copy else 4)
                assert d['old'][0]=='source' and d['new'][0]=='target' and d['similarity']==score
                assert rows['residual_patch']['counts'][1:]==[1,1]
                lines=[(l[0],binary_value(l[3])) for h in rows['residual_patch']['hunks'] for l in h['lines']]
                assert (45,b'old source\n') in lines and (43,b'new target\n') in lines
            else:
                assert ds['target','target']['kind']==1
                if not copy: assert ds['source','source']['kind']==2


def test_F11_T08(config_sdk, tmp_path):
    old={'text':b'first\nold\nlast\n','binary':b'old\0binary\xff\n','deleted':b'remove me\n'}
    new={'text':b'first\nnew\nextra\nlast\n','binary':b'new\0binary\xfe\n','added':b'added content\n'}
    repo,a,b=diff_fixture(tmp_path,old,new)
    independent=object_git(tmp_path,repo,'diff','--binary','--full-index',a,b)
    body=diff_setup(a,b)+'opts.flags=GIT_DIFF_SHOW_BINARY;REQUIRE("diff",git_diff_tree_to_tree(&d,repo,a,b,&opts));'+EXPORT
    # Export each public patch buffer too, and let independent Git apply it.
    body+=r'''for(size_t i=0;i<git_diff_num_deltas(d);i++){
 char label[32];snprintf(label,sizeof(label),"patch_%lu",(unsigned long)i);
 REQUIRE("patch_make",git_patch_from_diff(&p,d,i));
 git_buf out=GIT_BUF_INIT;int rc=git_patch_to_buf(&out,p);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);fputs(",\"bytes\":",stdout);helper_json_bytes(out.ptr,out.size);putchar('}');
 git_buf_dispose(&out);git_patch_free(p);p=NULL;}
 '''
    # REQUIRE label would repeat; these are prerequisite operations within a bounded loop.
    body=body.replace('REQUIRE("patch_make",git_patch_from_diff(&p,d,i));','if(git_patch_from_diff(&p,d,i))exit(125);')+DIFF_CLOSE
    rows=diff_probe(config_sdk,tmp_path,body);check_config(rows)
    for exported in (exported_patch(rows,'exported'),b''.join(exported_patch(rows,'patch_'+str(i)) for i in range(4))):
        object_git(tmp_path,repo,'read-tree','--reset','-u',a)
        # read-tree need not overwrite locally modified tracked paths; explicitly reset fixture files.
        for name in new.keys()|old.keys():
            if (repo/name).exists(): (repo/name).unlink()
        for name,data in old.items(): (repo/name).write_bytes(data)
        object_git(tmp_path,repo,'apply','--binary','-',input=exported)
        assert {p.name:p.read_bytes() for p in repo.iterdir() if p.is_file()}==new
    rows=diff_probe(config_sdk,tmp_path,diff_setup(a,b)+parse_patch(independent)+'''
 diff_value("imported",d);for(size_t i=0;i<git_diff_num_deltas(d);i++){
 if(!strcmp(git_diff_get_delta(d,i)->new_file.path,"text")){
 REQUIRE("text_patch",git_patch_from_diff(&p,d,i));patch_value("text",p);}}
 git_index *applied=NULL;REQUIRE("import_apply",git_apply_to_tree(&applied,repo,a,d,NULL));
 index_observation("import_result",applied);git_index_free(applied);
 '''+DIFF_CLOSE)
    check_config(rows,failures={'import_result':(-31,None)})
    check_index(rows,'import_result',[index_expected(name,data) for name,data in new.items()])
    ds=diff_deltas(rows,'imported')
    assert {k[1]:v['kind'] for k,v in ds.items()}=={'text':3,'binary':3,'added':1,'deleted':2}
    assert ds['binary','binary']['flags']&1
    assert rows['text']['counts'][1:]==[2,1]
    changed=[(l[0],binary_value(l[3])) for h in rows['text']['hunks'] for l in h['lines'] if l[0] in (43,45)]
    assert changed==[(45,b'old\n'),(43,b'new\n'),(43,b'extra\n')]
    malformed=b'diff --git a/text b/text\n--- a/text\n+++ b/text\n@@ -1,2 +1,2 @@\n-old\n+new\n'
    rows=diff_probe(config_sdk,tmp_path,f'git_diff *d=NULL;CALL("invalid",git_diff_from_buffer(&d,{object_c_bytes(malformed)},{len(malformed)}));git_diff_free(d);')
    check_config(rows,failures={'invalid':(-1,31)})


def test_F11_T09(config_sdk, tmp_path):
    old={'file':b'one\nold\nend\n'};new={'file':b'one\nnew\nend\n'}
    for mode in ('workdir','index','both','tree','check_workdir','check_index','check_both','mismatch','inapplicable'):
        root=tmp_path/mode;root.mkdir();repo,a,b=diff_fixture(root,old,new)
        patch=object_git(root,repo,'diff','--full-index',a,b)
        if mode=='mismatch': (repo/'file').write_bytes(old['file']+b'extra\n')
        if mode=='inapplicable': (repo/'file').write_bytes(b'unrelated\n')
        work_before=(repo/'file').read_bytes()
        body=diff_setup(a,b)+parse_patch(patch)+'git_apply_options apply=GIT_APPLY_OPTIONS_INIT;'
        location={'workdir':0,'index':1,'both':2,'check_workdir':0,'check_index':1,'check_both':2,'mismatch':2,'inapplicable':0}.get(mode,0)
        if mode in ('mismatch', 'inapplicable'):
            body += f'apply.flags=GIT_APPLY_CHECK;CALL("check_refusal",git_apply(repo,d,{location},&apply));apply.flags=0;'
        if mode.startswith('check_'): body+='apply.flags=GIT_APPLY_CHECK;'
        if mode=='tree':
            body+='git_index *result=NULL;CALL("apply",git_apply_to_tree(&result,repo,a,d,&apply));if(result)index_observation("result",result);git_index_free(result);'
        else: body+=f'CALL("apply",git_apply(repo,d,{location},&apply));'
        rows=diff_probe(config_sdk,root,body+DIFF_CLOSE)
        failures={'apply':(-35,None)} if mode in ('mismatch','inapplicable') else {}
        if mode in ('mismatch', 'inapplicable'): failures['check_refusal']=(-35,None)
        if mode=='tree':failures['result']=(-31,None)
        check_config(rows,failures=failures)
        assert (repo/'file').read_bytes()==(new['file'] if mode in ('workdir','both') else work_before)
        assert object_git(root,repo,'show',':file')==(new['file'] if mode in ('index','both') else old['file'])
        if mode=='tree':check_index(rows,'result',[index_expected('file',new['file'])])


def test_F11_T10(config_sdk, tmp_path):
    oldfile=b''.join(f'line {i}\n'.encode() for i in range(1,25))
    newfile=oldfile.replace(b'line 2\n',b'first change\n').replace(b'line 20\n',b'second change\n')
    old={'file':oldfile,'omit':b'old omitted\n'};new={'file':newfile,'omit':b'new omitted\n'}
    for mode in ('baseline','file','hunk','cancel_file','cancel_hunk'):
        root=tmp_path/mode;root.mkdir();repo,a,b=diff_fixture(root,old,new)
        patch=object_git(root,repo,'diff','--full-index','--unified=0',a,b)
        body=diff_setup(a,b)+parse_patch(patch)+'git_apply_options apply=GIT_APPLY_OPTIONS_INIT;int selection=1;'
        if mode!='baseline':
            body+='apply.payload=&selection;'
            body+='apply.delta_cb=apply_file;' if mode in ('file','cancel_file') else 'apply.hunk_cb=apply_hunk;'
        if mode.startswith('cancel'):body+='selection=2;'
        rows=diff_probe(config_sdk,root,body+'CALL("apply",git_apply(repo,d,GIT_APPLY_LOCATION_WORKDIR,&apply));'+DIFF_CLOSE)
        check_config(rows,failures={'apply':(-77,None)} if mode.startswith('cancel') else {})
        if mode in ('baseline','file'):
            assert (repo/'file').read_bytes()==newfile
            assert (repo/'omit').read_bytes()==(old['omit'] if mode=='file' else new['omit'])
        elif mode=='hunk':
            assert (repo/'file').read_bytes()==oldfile.replace(b'line 2\n',b'first change\n')
            assert (repo/'omit').read_bytes()==new['omit']
        else:
            # Cancellation on the first selected callback stops that file before mutation.
            assert (repo/'file').read_bytes()==oldfile
        assert object_git(root,repo,'show',':file')==oldfile


def test_F11_T11(config_sdk, tmp_path):
    body='git_patch *p=NULL;'+buffer_patch(b'old\n',b'new\n')+r'''patch_value("existing",p);
 const git_diff_hunk *h=NULL;const git_diff_line *line=NULL;size_t lines=0;
 CALL("valid_hunk",git_patch_get_hunk(&h,&lines,p,0));
 start("count");fputs(",\"status\":{\"return_code\":0,\"error\":null},\"value\":",stdout);printf("%lu}",(unsigned long)lines);
 CALL("valid_line",git_patch_get_line_in_hunk(&line,p,0,1));
 CALL("bad_hunk",git_patch_get_hunk(&h,&lines,p,1));
 CALL("bad_line",git_patch_get_line_in_hunk(&line,p,0,2));
 CALL("line_bad_hunk",git_patch_get_line_in_hunk(&line,p,1,0));git_patch_free(p);'''
    rows=diff_probe(config_sdk,tmp_path,body)
    check_config(rows,failures={label:(-3,None) for label in ('bad_hunk','bad_line','line_bad_hunk')})
    assert rows['count']['value']==2
    assert [(l[0],binary_value(l[3])) for l in rows['existing']['hunks'][0]['lines']]==[(45,b'old\n'),(43,b'new\n')]


def test_F11_T12(config_sdk, tmp_path):
    old={'file':b'before\n'};new={'file':b'after\n'}
    repo,a,b=diff_fixture(tmp_path,old,new)
    parent=seed_commit(tmp_path,repo,a)
    commit=seed_commit(tmp_path,repo,b,[parent],b'Email subject\n\nDetailed commit message.\n')
    merge=seed_commit(tmp_path,repo,b,[parent,commit],b'merge source\n')
    body=diff_setup(a,b)+fr'''git_commit *c=NULL;OID("{commit}");REQUIRE("commit",git_commit_lookup(&c,repo,&oid));
 git_email_create_options email=GIT_EMAIL_CREATE_OPTIONS_INIT;email.start_number=3;email.flags=GIT_EMAIL_CREATE_ALWAYS_NUMBER;
 REQUIRE("email",git_email_create_from_commit(&buf,c,&email));
 start("mail");fputs(",\"status\":{{\"return_code\":0,\"error\":null}},\"bytes\":",stdout);helper_json_bytes(buf.ptr,buf.size);putchar('}}');
 git_commit_free(c);c=NULL;OID("{merge}");REQUIRE("merge",git_commit_lookup(&c,repo,&oid));
 CALL("unsupported",git_email_create_from_commit(&buf,c,&email));git_commit_free(c);'''+DIFF_CLOSE
    rows=diff_probe(config_sdk,tmp_path,body);check_config(rows,failures={'unsupported':(-1,3)})
    mail=exported_patch(rows,'mail');message=BytesParser(policy=policy.default).parsebytes(mail)
    assert message['From'].addresses[0].display_name=='Fixture'
    assert message['From'].addresses[0].addr_spec=='fixture@example.invalid'
    assert int(parsedate_to_datetime(str(message['Date'])).timestamp())==1700000000
    assert str(message['Subject'])=='[PATCH 3/3] Email subject'
    payload=message.get_payload(decode=True)
    assert b'Detailed commit message.' in payload
    # Git parses the mbox email and extracts its patch, then applies independently.
    (tmp_path/'mail').write_bytes(mail)
    object_git(tmp_path,repo,'mailinfo',str(tmp_path/'message'),str(tmp_path/'patch'),input=mail)
    object_git(tmp_path,repo,'apply','-',input=(tmp_path/'patch').read_bytes())
    assert (repo/'file').read_bytes()==new['file']
