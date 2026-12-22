# feature: F15
import base64
import json

from F06_helpers import run_package_cli, write_package_files
from F09_helpers import conversion_success
from F15_helpers import (
    embedding_module, embedding_rejected, embedding_source, embedding_value,
)


def test_single_file_decoding_and_constraints(tmp_path):
    files = {
        "data.json": '{"label":"café","n":17,"active":true,"order":[8,2]}',
        "data.yaml": 'label: harbor\nn: 23\nactive: false\norder: [3, 9]\n',
        "data.toml": 'label="meadow"\nn=31\nactive=true\norder=[5,1]\n',
        "data.ini": '[service]\nport=8051\nlabel=ready\n',
        "note.txt": 'first café\nsecond line\n',
        "opaque": '{"n":43,"label":"explicit"}',
    }
    body = '''
json: {label: string, n: int & >10, active: bool, order: [...int]} @embed(file="data.json")
yaml: {n: int & >20, ...} @embed(file="data.yaml")
toml: {n: int & >30, ...} @embed(file="data.toml")
ini: {service: {port: string, label: string}} @embed(file="data.ini")
text: string @embed(file="note.txt")
rawJSON: string @embed(file="data.json", type=text)
explicit: {n: int, label: string} @embed(file="opaque", type=json)
binary: bytes @embed(file="payload.bin", type=binary)
'''
    root = embedding_module(tmp_path / "valid", body, files)
    payload = b'\x00\xff\x80A\n\x00'
    (root / "payload.bin").write_bytes(payload)
    embedding_value(root, {
        "json": {"label": "café", "n": 17, "active": True, "order": [8, 2]},
        "yaml": {"label": "harbor", "n": 23, "active": False, "order": [3, 9]},
        "toml": {"label": "meadow", "n": 31, "active": True, "order": [5, 1]},
        "ini": {"service": {"port": "8051", "label": "ready"}},
        "text": files["note.txt"], "rawJSON": files["data.json"],
        "explicit": {"n": 43, "label": "explicit"},
        "binary": base64.b64encode(payload).decode("ascii"),
    })
    assert conversion_success(run_package_cli(root, "export", "-e", "binary", "--out", "binary")) == payload

    # Keep all other inputs unchanged: constraints must apply after decoding.
    for field, constraint in [("json", "{n: <0}"), ("yaml", "{n: <0}"),
                              ("toml", "{n: <0}"), ("ini", "{service: {port: int}}"),
                              ("text", "int"), ("binary", "string")]:
        (root / "main.velnora").write_text(embedding_source(body + f'\n{field}: {constraint}'), encoding="utf-8")
        embedding_rejected(root)
    (root / "main.velnora").write_text(embedding_source(body), encoding="utf-8")
    for filename, invalid in [("data.json", '{"n":'), ("data.yaml", 'n: [1,'),
                              ("data.toml", 'n = ['), ("data.ini", '[service\nport=1\n')]:
        (root / filename).write_text(invalid, encoding="utf-8")
        embedding_rejected(root)
        (root / filename).write_text(files[filename], encoding="utf-8")
    (root / "data.json").unlink()
    embedding_rejected(root)


def test_pattern_collection_and_empty_matches(tmp_path):
    body = 'files: {[string]: {n: int & >0, label: string}} @embed(glob="assets/*.json")'
    files = {"assets/north.json": '{"n":11,"label":"north"}',
             "assets/south.json": '{"n":29,"label":"south"}',
             "assets/east.json": '{"n":7,"label":"east"}'}
    root = embedding_module(tmp_path / "collection", body, files)
    expected = {"files": {name: json.loads(content) for name, content in files.items()}}
    embedding_value(root, expected)
    # Each matched item must be decoded and unified, not merely the first item.
    for name in files:
        for invalid in ['{"n":', '{"n":-1,"label":"invalid"}']:
            (root / name).write_text(invalid, encoding="utf-8")
            embedding_rejected(root)
        (root / name).write_text(files[name], encoding="utf-8")
    embedding_value(root, expected)

    for name in files:
        (root / name).unlink()
    embedding_rejected(root)
    (root / "main.velnora").write_text(embedding_source(body.replace('glob="assets/*.json"', 'glob="assets/*.json", allowEmptyGlob')), encoding="utf-8")
    embedding_value(root, {"files": {}})
    write_package_files(root, files)
    embedding_value(root, expected)


def test_authorization_and_module_boundaries(tmp_path):
    body = 'value: {n: int} @embed(file="data.json")'
    # Authorization in a sibling source file must not authorize this file.
    files = {"data.json": '{"n":37}', "authorized.velnora": "@extern(embed)\npackage lib\n"}
    root = embedding_module(tmp_path / "module", body, files)
    embedding_value(root, {"value": {"n": 37}})
    (root / "main.velnora").write_text(embedding_source(body, authorized=False), encoding="utf-8")
    embedding_rejected(root)
    (root / "main.velnora").write_text(embedding_source(body), encoding="utf-8")

    outside = write_package_files(tmp_path / "outside", {"main.velnora": embedding_source(body), **files})
    embedding_rejected(outside)
    # Even traversal to a file still inside the module must be refused.
    sub = write_package_files(root / "sub", {"main.velnora": embedding_source('value: _ @embed(file="../data.json")')})
    embedding_rejected(sub)
    (sub / "main.velnora").write_text(embedding_source('value: _ @embed(glob="../*.json")'), encoding="utf-8")
    embedding_rejected(sub)

    embedding_module(root / "nested", 'value: 1', {"data.json": '{"n":59}'})
    write_package_files(root, {"data.velnora": 'package lib\nn: 13\n',
                               "source.dat": "n: 30 + 7\n"})
    requests = [
        f'file={json.dumps(str(outside / "data.json"))}',
        f'glob={json.dumps(str(outside / "*.json"))}',
        'file="nested/data.json"', 'glob="nested/*.json"',
        'glob="**/*.json"', 'file="data.velnora"', 'file="source.dat", type=velnora',
    ]
    for request in requests:
        (root / "main.velnora").write_text(embedding_source(f'value: _ @embed({request})'), encoding="utf-8")
        embedding_rejected(root)


def test_explicit_encoding_and_document_streams(tmp_path):
    root = embedding_module(tmp_path / "documents", 'value: _ @embed(file="opaque", type=json)',
                            {"opaque": '{"count":47}'})
    embedding_value(root, {"value": {"count": 47}})
    (root / "main.velnora").write_text(embedding_source('value: _ @embed(file="opaque")'), encoding="utf-8")
    embedding_rejected(root)
    streams = [("many.yaml", 'count: 5\n---\ncount: 19\n', 'yaml'),
               ("many.ndjson", '{"count":5}\n{"count":19}\n', 'json')]
    for filename, content, decoder in streams:
        write_package_files(root, {filename: content})
        (root / "main.velnora").write_text(embedding_source(f'value: _ @embed(file="{filename}")'), encoding="utf-8")
        embedding_rejected(root)
        for interpretation in ("text", "binary"):
            body = f'''raw: _ @embed(file="{filename}", type={interpretation})
value: {decoder}.UnmarshalStream(raw)'''
            (root / "main.velnora").write_text(embedding_source(body, imports=f'import "encoding/{decoder}"'), encoding="utf-8")
            embedding_value(root, [{"count": 5}, {"count": 19}], "-e", "value")
            if interpretation == "text":
                embedding_value(root, content, "-e", "raw")
            else:
                assert conversion_success(run_package_cli(root, "export", "-e", "raw", "--out", "binary")) == content.encode()
