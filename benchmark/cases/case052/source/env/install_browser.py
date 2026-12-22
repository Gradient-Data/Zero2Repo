"""Install the locked browser runtime independently of the product tree."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

from download import download
from install_npm import install_locked


ASSETS = Path(__file__).resolve().parent


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def main():
    dependencies = json.loads((ASSETS / 'dependencies.json').read_text())
    libraries = json.loads((ASSETS / 'browser-system-packages.json').read_text())
    with tempfile.TemporaryDirectory(prefix='browser-install-') as temporary:
        directory = Path(temporary)
        # Download every package from the locked Ubuntu graph, without resolving
        # against changing repository indexes during installation.
        def fetch_library(record):
            return download(record, directory / (record['name'] + '.deb'))

        with ThreadPoolExecutor(max_workers=8) as pool:
            packages = list(pool.map(fetch_library, libraries))
        run('dpkg', '--install', *map(str, packages),
            env=dict(os.environ, DEBIAN_FRONTEND='noninteractive'))

        browser = dependencies['browser']
        archive = download(browser, directory / 'chrome.zip')
        target = Path(browser['directory'])
        target.mkdir(parents=True, exist_ok=True)
        # zipfile does not restore Unix executable bits, so preserve them from
        # the archive metadata, including Chrome's helper executables.
        with zipfile.ZipFile(archive) as zipped:
            for entry in zipped.infolist():
                extracted = Path(zipped.extract(entry, target))
                permissions = (entry.external_attr >> 16) & 0o777
                if permissions:
                    extracted.chmod(permissions)

    automation = Path('/opt/browser-automation')
    # Preserve the original manifest and complete lock graph. Transfer retries
    # are bounded separately from npm's strictly offline dependency resolution.
    install_locked(ASSETS / 'browser-package.json',
                   ASSETS / 'browser-package-lock.json', automation)
    module_path = Path('/opt/node/lib/node')
    module_path.mkdir(parents=True, exist_ok=True)
    run('ln', '-sfn', str(automation / 'node_modules/puppeteer'), str(module_path / 'puppeteer'))
    # Puppeteer's documented configuration search reaches / from /app and
    # /tests. Use a system executable, never a per-user browser cache.
    Path('/.puppeteerrc.json').write_text(json.dumps({
        'executablePath': browser['executable'],
        'skipDownload': True,
    }) + '\n')
    run('ln', '-sfn', browser['executable'], '/usr/local/bin/chromium')
    run('chmod', '-R', 'a+rX', browser['directory'], str(automation), str(module_path))
    run('chmod', 'a+r', '/.puppeteerrc.json')
    run('chromium', '--version')
    run('node', '-e', "console.log(require('puppeteer').executablePath())", cwd='/')


if __name__ == '__main__':
    main()
