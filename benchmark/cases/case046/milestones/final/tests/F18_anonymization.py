# feature: F18
from F00_probes import run_probe
from F18_helpers import (check_anonymization_js, anonymization_bytes,
                         anonymization_native_executable)
from _helpers import run_cli, isolated_workspace
import json


def test_loadable_history_shape_and_successful_cli():
    result = run_probe([str(anonymization_native_executable()), "shape"])
    assert result.returncode == 0, result.text("stderr")
    check_anonymization_js(r'''
const {d}=fixture(),before=sourceState(d);
const anon=A.load(A.save(A.anonymize(d)));
history(d,anon);payloads(d,anon);
assert.deepEqual(sourceState(d),before);
''')
    # Both standard streams and explicit file paths must produce real documents.
    original = anonymization_bytes()
    with isolated_workspace({'source': original}) as directory:
        for file_mode in (False, True):
            output = directory / 'output'
            args = ['rust/target/debug/quorvella', 'anonymize']
            if file_mode:
                args += [str(directory / 'source'), '--out', str(output)]
            result = run_cli(args, input=None if file_mode else original)
            assert result.returncode == 0, result.text('stderr')
            artifact = output.read_bytes() if file_mode else result.stdout
            artifact_path = directory / 'observed'
            artifact_path.write_bytes(artifact)
            check_anonymization_js("import fs from 'node:fs';\n" +
                "const source=A.load(new Uint8Array(fs.readFileSync(" + json.dumps(str(directory / 'source')) + ")));\n" +
                "const anon=A.load(new Uint8Array(fs.readFileSync(" + json.dumps(str(artifact_path)) + ")));\n" +
                "history(source,anon);payloads(source,anon);")
            assert (directory / 'source').read_bytes() == original


def test_all_committed_payloads_including_transient_edits_are_replaced():
    check_anonymization_js(r'''
const {d}=fixture(),anon=A.anonymize(d);
history(d,anon);payloads(d,anon);
const ops=changes(d).flatMap(c=>c.ops);
assert.ok(ops.some(o=>o.action==='inc'&&integerPayload(o.value)===7n));
// Mandatory overwritten/deleted data is committed across separate changes.
let committed=A.change(A.init(),x=>{x.secret=new A.ImmutableString('first committed secret')});
const first=A.getHeads(committed);
committed=A.change(committed,x=>{x.secret=new A.ImmutableString('second committed secret')});
const second=A.getHeads(committed);
committed=A.change(committed,x=>{delete x.secret});
const hidden=A.anonymize(committed),ps=pairs(committed,hidden),n=names(ps);
history(committed,hidden);payloads(committed,hidden);
const committedOps=changes(committed).flatMap(c=>c.ops);
for(const [heads,wanted] of [[first,'first committed secret'],[second,'second committed secret']]) {
 assert.equal(String(A.view(committed,heads).secret),wanted);
 assert.ok(committedOps.some(o=>o.value===wanted));
 const redacted=ps.find(([s])=>s.hash===heads[0])[1].hash;
 assert.notEqual(String(A.view(hidden,[redacted])[n.get('secret')]),wanted);
}
assert.deepEqual(Object.keys(committed),[]);assert.deepEqual(Object.keys(hidden),[]);
''')


def test_names_unicode_content_messages_and_binary_lengths():
    check_anonymization_js(r'''
const {d}=fixture(),anon=A.load(A.save(A.anonymize(d))),ps=pairs(d,anon);
const n=names(ps);
assert.equal(new Set(n.values()).size,n.size);
for(const [k,v] of n) {
 assert.equal(Buffer.byteLength(v,'utf8'),Buffer.byteLength(k,'utf8'));
 assert.equal(v.length,k.length);
 assert.equal(Array.from(v).length,Array.from(k).length);
 if(k) assert.notEqual(v,k);
}
for(const [s,a] of ps) {
 chars(s.message,a.message,true);
 for(let i=0;i<s.ops.length;i++) {
  const o=s.ops[i],v=a.ops[i];
  if(typeof o.value==='string') chars(o.value,v.value,true);
  if(o.value instanceof Uint8Array || Array.isArray(o.value)) assert.equal(v.value.length,o.value.length);
 }
}
payloads(d,anon);
''')


def test_recorded_timestamps_and_application_metadata_are_replaced():
    check_anonymization_js(r'''
const {d}=fixture();
for(const [s,a] of pairs(d,A.anonymize(d))) {
 assert.notEqual(a.time,s.time);chars(s.message,a.message,true);
}
''')
    result = run_probe([str(anonymization_native_executable())])
    assert result.returncode == 0, result.text('stderr')


def test_historical_selection_and_safe_cli_output():
    check_anonymization_js(r'''
const {d,first}=fixture(),selected=A.view(d,first);
const anon=A.load(A.save(A.anonymize(selected)));
assert.equal(changes(anon).length,1);
const expected=A.clone(selected);
history(expected,anon);payloads(expected,anon);
assert.equal(changes(d).length,3);
''')
    original = anonymization_bytes()
    with isolated_workspace({'source': original, 'output': b'existing output',
                             'invalid': b'not a document'}) as directory:
        source = directory / 'source'
        alias = directory / 'alias'
        alias.symlink_to(source)
        hard_alias = directory / 'hard-alias'
        hard_alias.hardlink_to(source)
        for target in [alias, hard_alias]:
            refused = run_cli(['rust/target/debug/quorvella', 'anonymize', str(source), '--out', str(target)])
            assert refused.returncode == 1
            assert refused.stderr
            assert source.read_bytes() == original
        output = directory / 'output'
        for invalid in (directory / 'invalid', directory / 'missing'):
            refused = run_cli(['rust/target/debug/quorvella', 'anonymize', str(invalid), '--out', str(output)])
            assert refused.returncode == 1
            assert refused.stderr
            assert output.read_bytes() == b'existing output'
