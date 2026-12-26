#!/bin/bash
# Root part of the installation. Usage: install.sh <desktop user>
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "root kerak"; exit 1; }
MODES="auto warp riseup riseup-fr riseup-nl riseup-ca riseup-us tor uchlik"
U=$1; id "$U" >/dev/null; [[ $U =~ ^[a-z_][a-z0-9_-]*$ ]]
S=$(dirname "$(readlink -f "$0")")
had_tor=$(dpkg-query -W -f='${Status}' tor 2>/dev/null | grep -c 'install ok' || true)
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-upgrade tor snowflake-client curl openvpn
[ "$had_tor" != 0 ] || systemctl disable --now tor.service
install -d -m755 /usr/local/lib/vpn-panel; install -d -m700 /etc/vpn-panel /var/lib/vpn-panel
install -m755 "$S/src/vpnpanel.py" "$S/dl/sing-box/x/sing-box" "$S/dl/usque/x/usque" /usr/local/lib/vpn-panel/
install -m600 "$S/secrets/usque.json" /etc/vpn-panel/usque.json
install -m644 "$S/etc/riseup-ca.crt" /etc/vpn-panel/riseup-ca.crt
install -m644 "$S/etc/riseup-gateways.json" "$S/etc/riseup-locations.json" "$S/etc/tor-bridges" /etc/vpn-panel/
install -m600 "$S/secrets/riseup.pem" /var/lib/vpn-panel/riseup.pem
# Tor runs as debian-tor and must reach its own data directory.
chmod 711 /var/lib/vpn-panel
for m in $MODES; do
  others=$(for o in $MODES; do [ $o = $m ] || printf 'vpn-panel-%s.service ' $o; done)
  cat > /etc/systemd/system/vpn-panel-$m.service <<U
[Unit]
Description=VPN panel ($m)
Conflicts=$others
After=network.target $others
[Service]
Type=exec
ExecStart=/usr/local/lib/vpn-panel/vpnpanel.py $m
RuntimeDirectory=vpn-panel
Environment=PYTHONUNBUFFERED=1
Restart=on-failure
RestartSec=3
TimeoutStopSec=20
U
done
cat > /etc/polkit-1/rules.d/49-vpn-panel.rules <<P
polkit.addRule(function(action, subject) {
    if (action.id == "org.freedesktop.systemd1.manage-units" && subject.user == "$U" &&
        subject.local && subject.active &&
        /^vpn-panel-(${MODES// /|})\.service\$/.test(action.lookup("unit")) &&
        ["start", "stop"].indexOf(action.lookup("verb")) >= 0)
        return polkit.Result.YES;
});
P
chmod 644 /etc/polkit-1/rules.d/49-vpn-panel.rules
systemctl daemon-reload
echo INSTALL_OK
