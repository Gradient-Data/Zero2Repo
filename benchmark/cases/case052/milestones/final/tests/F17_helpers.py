# feature: F17
"""Metadata and readable-analysis observations through the public build APIs."""

from F00_strings import F00_STRINGS_JS
from F02_helpers import f02_assert_completed
from F10_helpers import f10_execute


F17_JS = r'''
function f17Bounds(meta) {
  for (const output of Object.values(meta.outputs)) {
    assert.ok(Number.isInteger(output.bytes) && output.bytes >= 0);
    for (const [name, input] of Object.entries(output.inputs)) {
      assert.ok(Object.hasOwn(meta.inputs,name), 'Unknown contributing input: '+name);
      assert.ok(Number.isInteger(input.bytesInOutput));
      assert.ok(input.bytesInOutput >= 0 && input.bytesInOutput <= output.bytes,
        'Contribution outside containing output: '+name);
    }
  }
}
function f17Delivered(meta, files, sources) {
  assert.deepEqual(Object.keys(meta.inputs).sort(), [...sources].sort());
  for (const name of sources) {
    assert.equal(meta.inputs[name].bytes, fs.readFileSync(path.join(project,name)).length,
      'Input byte total: '+name);
  }
  assert.deepEqual(Object.keys(meta.outputs).sort(), [...files.keys()].sort());
  for (const [name,file] of files) {
    assert.equal(meta.outputs[name].bytes, file.contents.length, 'Output byte total: '+name);
  }
  f17Bounds(meta);
}
function f17Edges(record, expected) {
  const edges=record.imports.map(item=>[item.path,item.kind,item.external===true]);
  const ordered=items=>items.map(item=>JSON.stringify(item)).sort();
  assert.deepEqual(ordered(edges),ordered(expected));
}
function f17CLI(args) {
  const child=require('node:child_process').spawnSync(
    path.join(process.cwd(),'velnora'),args,{cwd:project,encoding:'utf8',timeout:30000});
  if(child.error) throw child.error;
  assert.equal(child.status,0,child.stderr);
  return child;
}
function f17Disk(directory) {
  return new Map(f06DiskFiles(directory).map(name=>{
    const relative=directory+'/'+name;
    return [relative,{contents:fs.readFileSync(path.join(project,relative))}];
  }));
}
function f17Analysis(text, meta, verbose=false) {
  // Read the report's path/size rows and the tree's importer-only rows.
  // Column widths, row order, decimal precision and selected size unit vary.
  const outputs=new Map();
  let output, input;
  for(const line of text.split('\n')) {
    if(!line.trim()) continue;
    const row=/^([ \t│├└─]*)(\S+)[ \t─]+([0-9]+(?:\.[0-9]+)?)\s*(b|kb|mb|gb)(?:[ \t─]+[0-9.]+%)?\s*$/i.exec(line);
    if(row) {
      const [,prefix,name,number,unit]=row;
      const scale={b:1,kb:1024,mb:1024**2,gb:1024**3}[unit.toLowerCase()];
      const decimals=number.includes('.')?number.split('.')[1].length:0;
      const measured={name,value:Number(number)*scale,
        rounding:scale*10**(-decimals)/2, importers:[]};
      if(!/[├└]/.test(prefix)) {
        assert.ok(!outputs.has(name),'Duplicate output analysis row');
        output={...measured,inputs:new Map()};
        outputs.set(name,output);
        input=undefined;
      } else {
        assert.ok(output,'Input analysis row without output');
        assert.ok(!output.inputs.has(name),'Duplicate input analysis row');
        input=measured;
        output.inputs.set(name,input);
      }
      continue;
    }
    const explanation=/^[ \t│]*[├└][ \t]+(\S+)\s*$/.exec(line);
    if(explanation) {
      assert.ok(input,'Import explanation without contribution');
      input.importers.push(explanation[1]);
    }
    // Headings and other prose are not result carriers.
  }
  const close=(row,bytes)=>assert.ok(Math.abs(row.value-bytes)<=row.rounding+1e-8,
    'Incorrect displayed size for '+row.name+': '+row.value+' vs '+bytes);
  // A readable report may not invent output files or retain rows from a
  // previous analysis. Auxiliary source-map rows are optional, but if present
  // they describe real metadata and obey the same displayed-size rule.
  for(const [name,row] of outputs) {
    assert.ok(Object.hasOwn(meta.outputs,name),'Unknown output analysis: '+name);
    if(name.endsWith('.map')) close(row,meta.outputs[name].bytes);
  }
  for(const [name,expected] of Object.entries(meta.outputs)) {
    // Source maps are auxiliary files, not bundle-analysis entries.
    const row=outputs.get(name);
    if(name.endsWith('.map') && !row) continue;
    assert.ok(row,'Missing output analysis: '+name);
    close(row,expected.bytes);
    const contributors=Object.entries(expected.inputs).filter(([,v])=>v.bytesInOutput>0);
    for(const name of row.inputs.keys()) assert.ok(Object.hasOwn(expected.inputs,name),
      'Unknown input analysis: '+name);
    for(const [name,item] of row.inputs) close(item,expected.inputs[name].bytesInOutput);
    for(const [source,contribution] of contributors) {
      const item=row.inputs.get(source);
      assert.ok(item,'Missing input analysis: '+source);
      close(item,contribution.bytesInOutput);
      if(verbose && source!==expected.entryPoint) {
        assert.ok(item.importers.length>0,'Missing importer explanation for '+source);
        let dependency=source;
        for(const importer of item.importers) {
          assert.ok(meta.inputs[importer], 'Unknown importer in explanation');
          assert.ok(meta.inputs[importer].imports.some(edge=>edge.path===dependency),
            'Explanation is not an import relationship');
          dependency=importer;
        }
        assert.equal(dependency,expected.entryPoint,'Explanation must reach the entry');
      }
    }
  }
  return outputs;
}
'''


def f17_execute(files, body):
    """Extend existing real-project drivers without replacing their observations."""
    return f10_execute(files, F00_STRINGS_JS + F17_JS + body)


def f17_project(files, body):
    return f02_assert_completed(f17_execute(files, body))
