# feature: F00
"""Completion receipts owned by the probe, never supplied by the product."""
import re
import secrets
from pathlib import Path
from dataclasses import replace
from _helpers import run_native, HelperError

_receipts = {}


def write_rust_probe(path, source):
    path = Path(path)
    token = secrets.token_hex(24)
    # Every supplied Rust probe has one ordinary main, including early returns.
    source, count = re.subn(r"\bfn main\s*\(\s*\)", "fn suite_body()", source)
    assert count == 1, "Probe must have one main"
    source += '\nfn main() { suite_body(); eprintln!("\\n' + token + '"); }\n'
    path.write_text(source)
    _receipts[str(path.with_suffix("").resolve())] = ("\n" + token + "\n").encode()


def write_c_probe(path, source):
    path = Path(path)
    token = secrets.token_hex(24)
    source, count = re.subn(r"\bint main\s*\(", "int suite_body(", source)
    assert count == 1, "Probe must have one main"
    source += ('\n#include <stdio.h>\nint main(int argc, char **argv) {'
               ' int status = suite_body(argc, argv); fputs("\\n' + token +
               '\\n", stderr); return status; }\n')
    path.write_text(source)
    _receipts[str(path.with_suffix("").resolve())] = ("\n" + token + "\n").encode()


def completed_probe(result, executable):
    marker = _receipts[str(Path(executable).resolve())]
    if result.returncode == 0 and marker not in result.stderr:
        raise HelperError("Probe exited successfully before its assertions completed")
    return replace(result, stderr=result.stderr.replace(marker, b"", 1))


def run_probe(command, **options):
    return completed_probe(run_native(command, **options), command[0])


# Compare data maps by entries and documented scalar wrappers by public value. Their prototype is not part of the
# document shell. Retain arrays, scalar classes, typed arrays, error identities,
# and the actual objects used by callers for mutation/aliasing checks.
JAVASCRIPT_ASSERTIONS = r'''
import nodeAssert from 'node:assert/strict';
class ComparedCounter { constructor(value) { this.value=value; } }
class ComparedString { constructor(value) { this.value=value; } }
function dataMaps(value, seen=new WeakMap()) {
 if(value===null || typeof value!=='object') return value;
 const array=Array.isArray(value);
 if(value instanceof A.Counter) return new ComparedCounter(value.value);
 if(A.isImmutableString(value)) return new ComparedString(value.toString());
 if(value instanceof Date) return new Date(value.getTime());
 if(value instanceof Uint8Array) return new Uint8Array(value);
 if(!array && (ArrayBuffer.isView(value) || value instanceof ArrayBuffer ||
    value instanceof Set || value instanceof Map || value instanceof Error ||
    value instanceof RegExp)) return value;
 if(seen.has(value)) return seen.get(value);
 const result=array ? new Array(value.length) : {};
 seen.set(value,result);
 for(const key of Object.keys(value))
  Object.defineProperty(result,key,{value:dataMaps(value[key],seen),
   enumerable:true,writable:true,configurable:true});
 return result;
}
const assert=new Proxy(nodeAssert,{
 get(target,key,receiver) {
  if(key==='deepEqual') return (actual,expected,message)=>
   target.deepEqual(dataMaps(actual),dataMaps(expected),message);
  return Reflect.get(target,key,receiver);
 }
});
'''
