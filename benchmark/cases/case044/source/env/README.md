# Pinned Ubuntu build dependencies

All 22 packages in `ubuntu-packages.json` come from the official Ubuntu
snapshot archive at `20261112T142833Z`, the recorded installation snapshot.
This preserves the package versions, pool paths and checksums while avoiding
the rolling archive's removal of superseded versions. The installer verifies
SHA256 and MD5 checksums for every package and has no live archive fallback.

# Runtime export target

The installer builds Redis 7.4.12, with TLS support, into `/usr/local/bin`.
Both `redis-server` and `redis-cli` run without a project checkout or root
privileges. Tests start their own local instance in a writable temporary
directory; installation does not start a service.

The export documentation requires `HPEXPIREAT` for live hash field deadlines.
The older Redis 6.2.14 used in the repository's CI cannot supply that command,
so the runtime pin uses a maintained patch release of Redis 7.4, which introduced
hash field expiration. The archive is downloaded and SHA256-checked during
installation, not shipped with the environment assets. There is no Alibaba
Cloud source listed for Redis release archives; the pin uses Redis's official
release server. Existing build dependency pins and recipe commands are unchanged.
