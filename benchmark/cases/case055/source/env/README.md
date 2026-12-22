# Offline Git smart HTTP service

The installer provisions checksum-pinned Ubuntu Apache 2.4 binaries, including
mod_cgi and prefork, and installs `serve-git-http` under `/usr/local/libexec`.
Git's HTTP backend is supplied by the base image's Git installation. No system
service is started and no root server is required.

As the judge user, create a private writable temporary directory and a directory
of bare repositories, then start a foreground server (choose an available port
above 1024):

```sh
runtime=$(mktemp -d)
/usr/local/libexec/serve-git-http --port 18080 --repositories /tmp/repositories --runtime "$runtime"
```

A bare `/tmp/repositories/project.git` is then available at
`http://127.0.0.1:18080/git/project.git`. The caller must own or have access to
its repositories. All configuration, PID, runtime files and error logs stay in
`--runtime`; no writes to the product or system directories are needed. Stop
the foreground process with SIGTERM and wait for it before removing its runtime
directory. Use a separate runtime directory and port for each server. This is a
local test service: it exports every repository beneath the selected root.
Apache supplies HTTP/1.1 body framing for CGI advertisements and RPC responses;
Python's unframed CGI server is unsuitable for clients requiring this framing.

All 32 packages are pinned by version and SHA256 from Ubuntu noble and
noble-updates. Downloads use the official Ubuntu snapshot at
`https://snapshot.ubuntu.com/ubuntu/20261111T000000Z/`, preserving the original
archive paths and bytes. All 32 archives were downloaded from this snapshot
and matched their existing checksums during repair. The Alibaba Cloud live
mirror no longer serves the pinned Apache archive (HTTP 404); live distribution
mirrors remove superseded versions and cannot retain these pins reproducibly.
The fixed snapshot serves every pinned archive, without a runtime fallback.
No third-party archives are shipped. The build command and the reusable
unprivileged Apache/mod_cgi/prefork launcher remain unchanged.
