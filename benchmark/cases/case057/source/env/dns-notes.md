# Offline DNS discovery fixtures

`install.py` invokes `install-dns.py`. The installer downloads and verifies
dnsmasq 2.93, builds it with its upstream default options using the base image's
C toolchain, and installs it in `/usr/local/sbin` with a `/usr/local/bin` link.
`dns.json` pins the upstream release archive mirrored by Ubuntu on Alibaba Cloud;
its SHA-256 was also checked against the identical release from
`https://thekelleys.org.uk/dnsmasq/dnsmasq-2.93.tar.gz`. No third-party source or
archive is shipped with the environment assets. The product declares no fixture
version; this pins a maintained dnsmasq release independently of product source.

Docker mounts a new `/etc/resolv.conf` when each container starts. Therefore
writing that file during image installation is insufficient. The installed
`/etc/profile.d/offline-dns.sh` configures the live resolver during the root login
shell which casebox invokes, and which the judge invokes for the offline build
before dropping privileges for tests in the same container. It acts only when
the container has loopback networking alone. Networked installation retains its
external resolver. This is a runtime shell initialization hook, not a daemon or
a replacement resolver implementation. Containers launched without the runner's
root login shell would need equivalent startup initialization.

The actual system resolver then points at `127.0.0.1:53`. No DNS process is
started automatically. Tests own a dnsmasq child, its writable temporary config,
and its lifecycle. Use `--no-daemon --conf-file=TEMP --pid-file=TEMP/pid`, with
`port=53`, `no-resolv`, `no-hosts`, `bind-interfaces`, and
`listen-address=127.0.0.1,::1`. `host-record` and `srv-host` support controlled
A, AAAA and SRV answers. Terminate and wait for the child before starting another
configuration. DNS fixture users sharing port 53 must run serially.

The judge containers set `net.ipv4.ip_unprivileged_port_start=0`; an unprivileged
UID can bind port 53 without a capability, setuid program, or privilege change.
The fixture requires no external service, account, network, or product changes.
