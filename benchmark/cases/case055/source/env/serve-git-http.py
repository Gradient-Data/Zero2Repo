#!/usr/bin/env python3
"""Run the installed Apache CGI backend on loopback as an ordinary user."""
import argparse
import os
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--port', required=True, type=int)
parser.add_argument('--repositories', required=True, type=Path)
parser.add_argument('--runtime', required=True, type=Path)
args = parser.parse_args()
if os.geteuid() == 0:
    parser.error('run as an unprivileged user')
if not 1024 < args.port < 65536:
    parser.error('port must be between 1025 and 65535')
repositories = args.repositories.resolve(strict=True)
runtime = args.runtime.resolve()
runtime.mkdir(parents=True, exist_ok=True)
# Configuration values are quoted; refuse characters with Apache syntax meaning.
for path in (repositories, runtime):
    if any(c in str(path) for c in '\n\r"\\$'):
        parser.error('paths must not contain newlines, quotes, backslashes or dollar signs')
config = runtime / 'httpd.conf'
config.write_text(f'''ServerRoot "{runtime}"
DefaultRuntimeDir "{runtime}"
PidFile "{runtime}/httpd.pid"
Listen 127.0.0.1:{args.port}
ServerName 127.0.0.1
LoadModule mpm_prefork_module /usr/lib/apache2/modules/mod_mpm_prefork.so
LoadModule authz_core_module /usr/lib/apache2/modules/mod_authz_core.so
LoadModule env_module /usr/lib/apache2/modules/mod_env.so
LoadModule alias_module /usr/lib/apache2/modules/mod_alias.so
LoadModule cgi_module /usr/lib/apache2/modules/mod_cgi.so
User #{os.getuid()}
Group #{os.getgid()}
ErrorLog "{runtime}/error.log"
LogLevel warn
DocumentRoot "{runtime}"
<Directory />
    Require all denied
</Directory>
SetEnv GIT_PROJECT_ROOT "{repositories}"
SetEnv GIT_HTTP_EXPORT_ALL 1
ScriptAlias /git/ /usr/lib/git-core/git-http-backend/
<Directory /usr/lib/git-core>
    Options +ExecCGI
    AcceptPathInfo On
    Require all granted
</Directory>
''')
# Apache may signal its process group during shutdown. Isolate callers.
if os.getpgrp() != os.getpid():
    os.setsid()
os.execv('/usr/sbin/apache2', ['apache2', '-f', str(config), '-DFOREGROUND'])
