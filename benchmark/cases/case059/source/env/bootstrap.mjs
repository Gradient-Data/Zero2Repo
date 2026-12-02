import { createRequire } from 'node:module';
import { readFile, writeFile, mkdir, copyFile, symlink } from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const root = process.cwd();
const require = createRequire(path.join(root, 'package.json'));
const esbuild = require('esbuild');
const manifest = require('./package.json');
const bootstrap = path.join(root, '.source-bootstrap');
await mkdir(path.join(bootstrap, 'dist'), { recursive: true });
await writeFile(path.join(bootstrap, 'package.json'), JSON.stringify(manifest));
const interfaces = JSON.parse(await readFile('/opt/offline/external-interfaces.json', 'utf8'));
for (const name of [manifest.name]) {
  await symlink(bootstrap, path.join(root, 'node_modules', name));
}
function compatibilitySource(code, id) { if (!id.replaceAll('\\', '/').endsWith('/src/utils/PluginContext.ts')) return code; const keys = interfaces.flatMap(item => (item.context_keys || []).map(key => [key, key.replaceAll(item.name, manifest.name)])); if (!keys.length) return code; return code.replace(/meta:\s*\{([^}]+)\}/, (_, body) => `meta: Object.defineProperties({${body}}, {${keys.map(([key, neutral]) => `${JSON.stringify(key)}: { value: ${neutral} }`).join(', ')}})`); } async function registerExternalInterfaces(target) { for (const item of interfaces) { if (item.name === manifest.name) continue; const folder = path.join(root, '.external-interfaces', item.name); await mkdir(folder, { recursive: true }); const exports = {}; const rename = value => value.replace(new RegExp(manifest.name, 'gi'), part => part === part.toUpperCase() ? item.name.toUpperCase() : part[0] === part[0].toUpperCase() ? item.name[0].toUpperCase() + item.name.slice(1) : item.name); for (const [entry, spec] of Object.entries(manifest.exports)) { if (typeof spec !== 'object') continue; const stem = entry === '.' ? 'index' : entry.slice(2); const runtime = path.join(target, spec.require || spec.default); const relative = './' + path.relative(folder, runtime).replaceAll('\\', '/'); const api = require(path.join(bootstrap, spec.require || spec.default)); const names = [...new Set([...Object.keys(api), ...Object.keys(api).map(rename)])]; const assignments = names.map(key => `exports[${JSON.stringify(key)}] = api[${JSON.stringify(Object.keys(api).find(source => rename(source) === key) || key)}];`).join('\n'); await writeFile(path.join(folder, stem + '.cjs'), `const api = require(${JSON.stringify(relative)});\n${assignments}\n`); await writeFile(path.join(folder, stem + '.mjs'), `import api from './${stem}.cjs';\nexport const { ${names.join(', ')} } = api;\n`); const declaration = path.join(target, spec.types); const types = await readFile(declaration, 'utf8'); const aliases = [...types.matchAll(/^export (?:declare )?(?:type|interface|class|function|const|enum) (\w+)/gm)].map(match => match[1]).filter(name => rename(name) !== name && (item.export_aliases || []).includes(rename(name))); const source = './' + path.relative(folder, declaration).replace(/\.d\.ts$/, '').replaceAll('\\', '/'); await writeFile(path.join(folder, stem + '.d.ts'), `export * from ${JSON.stringify(source)};\nexport { ${[...new Set(aliases)].map(name => `${name} as ${rename(name)}`).join(', ')} } from ${JSON.stringify(source)};\n`); exports[entry] = { types: './' + stem + '.d.ts', import: './' + stem + '.mjs', require: './' + stem + '.cjs' }; } exports['./package.json'] = './package.json'; await writeFile(path.join(folder, 'package.json'), JSON.stringify({ name: item.name, version: manifest.version, main: 'index.cjs', types: 'index.d.ts', exports })); const link = path.join(root, 'node_modules', item.name); await import('node:fs/promises').then(fs => fs.rm(link, { force: true })); await symlink(folder, link); } }
const aliases = {
  'package.json': path.join(root, 'package.json'),
  'help.md': path.join(root, 'cli/help.md')
};
const plugin = {
  name: 'source-bootstrap',
  setup(build) {
    build.onResolve({ filter: /./ }, args => {
      if (aliases[args.path]) return { path: aliases[args.path] };
      if (args.path.startsWith('.') && path.resolve(args.resolveDir, args.path) === path.join(root, 'native')) {
        return { path: path.join(root, 'native.js'), external: true };
      }
    });
    build.onLoad({ filter: /\.ts$/ }, async args => ({ contents: compatibilitySource(await readFile(args.path, 'utf8'), args.path), loader: 'ts' })); build.onLoad({ filter: /\.md$/ }, async args => ({
      contents: await readFile(args.path, 'utf8'), loader: 'text'
    }));
  }
};
const entries = {
  [path.basename(manifest.main)]: 'src/node-entry.ts',
  'parseAst.js': 'src/utils/parseAst.ts',
  'getLogFilter.js': 'src/utils/getLogFilter.ts',
  'loadConfigFile.js': 'cli/run/loadConfigFile.ts'
};
for (const [output, input] of Object.entries(entries)) {
  await esbuild.build({
    entryPoints: [input], outfile: path.join(bootstrap, 'dist', output),
    bundle: true, platform: 'node', format: 'cjs', target: 'node24',
    external: ['fsevents'], plugins: [plugin], logLevel: 'info'
  });
}
await mkdir(path.join(bootstrap, 'dist/es'), { recursive: true });
await writeFile(path.join(bootstrap, 'dist/es/package.json'), '{"type":"module"}');
for (const [output] of Object.entries(entries)) {
  const api = require(path.join(bootstrap, 'dist', output));
  await writeFile(path.join(bootstrap, 'dist/es', output),
    `import api from '../${output}';\nexport const { ${Object.keys(api).join(', ')} } = api;\n`);
}
await copyFile(path.join(root, 'src', manifest.name, 'types.d.ts'), path.join(bootstrap, manifest.types));
for (const [output, input] of Object.entries({
  'loadConfigFile.d.ts': 'cli/run/loadConfigFileType.d.ts',
  'getLogFilter.d.ts': 'src/utils/getLogFilterType.d.ts',
  'parseAst.d.ts': 'src/utils/parseAstType.d.ts'
})) {
  const text = (await readFile(input, 'utf8')).replaceAll('../../src/' + manifest.name + '/types', './' + manifest.name).replaceAll('../' + manifest.name + '/types', './' + manifest.name);
  await writeFile(path.join(bootstrap, 'dist', output), text);
}
await registerExternalInterfaces(bootstrap); const config = path.join(root, manifest.name + '.config.ts');
const configOutput = path.join(root, '.source-config.mjs');
await esbuild.build({
  entryPoints: [config], outfile: configOutput, bundle: true,
  packages: 'external', platform: 'node', format: 'esm', target: 'node24',
  plugins: [{
    name: 'preserve-source-module-locations',
    setup(build) {
      build.onLoad({ filter: /\.ts$/ }, async args => ({
        contents: (await readFile(args.path, 'utf8')).replaceAll('import.meta.url', JSON.stringify(pathToFileURL(args.path).href)),
        loader: 'ts'
      }));
    }
  }]
});
const { default: getConfig } = await import(pathToFileURL(configOutput));
const engine = require(path.join(bootstrap, manifest.main));
for (const config of await getConfig({})) {
  config.plugins = [...(config.plugins || []), { name: 'external-interface-aliases', transform(code, id) { const changed = compatibilitySource(code, id); if (changed === code) return null; const range = /meta:\s*\{([^}]+)\}/.exec(code); const MagicString = require('magic-string'); const text = new (MagicString.default || MagicString)(code); text.overwrite(range.index, range.index + range[0].length, compatibilitySource(range[0], id)); return { code: text.toString(), map: text.generateMap({ hires: true, source: id, includeContent: true }) }; } }]; const bundle = await engine[manifest.name](config);
  for (const output of Array.isArray(config.output) ? config.output : [config.output]) {
    await bundle.write(output);
  }
  await bundle.close();
} await registerExternalInterfaces(root);
