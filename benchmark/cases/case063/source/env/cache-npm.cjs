const fs = require('node:fs');
const cacache = require('/opt/node/lib/node_modules/npm/node_modules/cacache');

async function main() {
  const records = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  for (const record of records) {
    await cacache.put('/opt/npm-cache/_cacache', record.resolved,
      fs.readFileSync(record.archive), { integrity: record.integrity });
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
