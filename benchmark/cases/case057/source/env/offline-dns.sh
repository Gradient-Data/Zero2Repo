# casebox and the judge start a root login shell before offline work. Docker
# mounts a fresh resolv.conf at startup, so configure that live file here,
# rather than writing an image-layer file that Docker will hide.
# Networked installation must keep its external resolver.
if [ "$(id -u)" -eq 0 ]; then
    cb_dns_offline=yes
    for cb_dns_interface in /sys/class/net/*; do
        if [ "${cb_dns_interface##*/}" != lo ]; then
            cb_dns_offline=no
        fi
    done
    if [ "$cb_dns_offline" = yes ]; then
        printf 'nameserver 127.0.0.1\noptions timeout:1 attempts:1\n' > /etc/resolv.conf || return 1
    fi
    unset cb_dns_offline cb_dns_interface
fi
