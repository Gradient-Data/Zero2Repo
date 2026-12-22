# feature: F09
"""Local command observations and public encoded-file construction."""
import json
import re

from _helpers import run_command, write_json


_F09_ANSI = re.compile(r'\x1b\[[0-9;]*m')


def local_sections(text):
    """Read the named pretty-output sections; ignore ANSI color and padding."""
    sections = {}
    current = None
    for line in _F09_ANSI.sub('', text).splitlines():
        if line in ('Postings:', 'Meta:', 'Accounts meta:'):
            assert line not in sections, text
            current = sections[line] = []
        elif line.strip() and current is not None:
            current.append(line)
    return sections


def local_table(lines, columns):
    """Read pipe-delimited rows by their published column labels."""
    assert lines, 'missing table'
    rows = []
    for line in lines:
        assert line.startswith('|') and line.endswith('|'), line
        rows.append([cell.strip() for cell in line[1:-1].split('|')])
    header, *body = rows
    assert len(set(header)) == len(header), header
    assert set(columns) <= set(header), header
    assert all(len(row) == len(header) for row in body), rows
    records = [dict(zip(header, row)) for row in body]
    return [{column: row[column] for column in columns} for row in records]


def local_json_result(process, postings, tx_meta, account_meta):
    assert process.returncode == 0, process.stdout + process.stderr
    result = json.loads(process.stdout)
    assert result['postings'] == postings, result
    assert result['txMeta'] == tx_meta, result
    # Account metadata order is not part of the requirement.
    assert sorted(result['accountsMeta'], key=lambda row: (row['account'], row.get('scope', ''), row['key'], row['value'])) == sorted(
        account_meta, key=lambda row: (row['account'], row.get('scope', ''), row['key'], row['value'])), result
    return result


def local_refusal(process, *, detail=False, check_file=False):
    """Assert the observed command failure carriers, without pinning prose."""
    assert process.returncode == 1, process
    if check_file:
        assert process.stderr.strip(), process
    else:
        assert process.stdout.strip(), process
        if detail:
            assert process.stderr.strip(), process


def local_diagnostic_headers(process, path):
    """Read zero-based locations and severity from diagnostic headers only."""
    text = _F09_ANSI.sub('', process.stdout)
    pattern = re.compile(re.escape(str(path)) + r':(\d+):(\d+) - (Error|Warning)')
    headers = []
    for line in text.splitlines():
        match = pattern.fullmatch(line)
        if match:
            headers.append((int(match[1]), int(match[2]), match[3]))
    return headers


_LOCAL_ENCODER = r'''package main
import (
 "encoding/json"
 "encoding/binary"
 "os"
 "github.com/velqora/velqora"
)
func main() {
 source,err:=os.ReadFile(os.Args[1]); if err!=nil { panic(err) }
 raw,err:=os.ReadFile(os.Args[2]); if err!=nil { panic(err) }
 var bindings map[string]string
 if err=json.Unmarshal(raw,&bindings); err!=nil { panic(err) }
 encoder,program,err:=velqora.Compile(string(source)); if err!=nil { panic(err) }
 vars,err:=encoder.Encode(bindings); if err!=nil { panic(err) }
 write:=func(path string,b []byte) { if err:=os.WriteFile(path,b,0600); err!=nil { panic(err) } }
 write(os.Args[3],program.Encode())
 write(os.Args[4],vars.Encode())
 ints:=make([]string,len(vars.IntsPool))
 for i:=range vars.IntsPool { ints[i]=vars.IntsPool[i].String() }
 pool,err:=json.Marshal(map[string]any{"strings":vars.StringsPool,"ints":ints}); if err!=nil { panic(err) }
 write(os.Args[5],pool)
 // Retain the valid payload and change only the public interchange version fields.
 for i,b:=range [][]byte{program.Encode(),vars.Encode()} {
  foreign:=append([]byte(nil),b...)
  binary.LittleEndian.PutUint16(foreign[4:6],velqora.CurrentBytecodeVersion.Major+1)
  write(os.Args[6+i],foreign)
 }
}'''


def local_encoded_files(directory, source, bindings):
    """Build files through public Compile/Encode, preserving generation errors."""
    directory.mkdir()
    source_path = directory / 'source.num'
    source_path.write_text(source, encoding='utf-8')
    bindings_path = write_json(directory / 'bindings.json', bindings)
    generator = directory / 'generate.go'
    generator.write_text(_LOCAL_ENCODER, encoding='utf-8')
    paths = {key: directory / name for key, name in (
        ('program', 'program.numb'), ('vars', 'vars.nvar'), ('pool', 'pool.json'),
        ('foreign_program', 'foreign.numb'), ('foreign_vars', 'foreign.nvar'))}
    process = run_command(['go', 'run', str(generator), str(source_path), str(bindings_path),
                           *(str(path) for path in paths.values())], timeout=120)
    assert process.returncode == 0, process.stdout + process.stderr
    return paths
