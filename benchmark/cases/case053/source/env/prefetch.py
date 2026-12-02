import json
import subprocess

entries = {}
with open('/env-assets/dependencies.sum', encoding='utf-8') as source:
    for line in source:
        module, version, checksum = line.split()
        is_mod = version.endswith('/go.mod')
        version = version.removesuffix('/go.mod')
        entries.setdefault((module, version), {})['GoModSum' if is_mod else 'Sum'] = checksum

for (module, version), checksums in entries.items():
    result = subprocess.run(
        ['/usr/local/go/bin/go', 'mod', 'download', '-json', module + '@' + version],
        check=True, stdout=subprocess.PIPE, text=True, timeout=120,
    )
    downloaded = json.loads(result.stdout)
    for key, expected in checksums.items():
        if downloaded.get(key) != expected:
            raise ValueError(f'{module}@{version}: {key} checksum mismatch')
