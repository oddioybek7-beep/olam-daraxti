#!/bin/bash
# sudo ./uninstall.sh  (tor va snowflake-client paketlari qoladi)
[ "$(id -u)" = 0 ] || { echo "sudo bilan ishga tushiring"; exit 1; }
systemctl stop vpn-panel-{auto,warp,riseup,riseup-fr,riseup-nl,riseup-ca,riseup-us,tor,uchlik}.service
rm -f /etc/systemd/system/vpn-panel-{auto,warp,riseup,riseup-fr,riseup-nl,riseup-ca,riseup-us,tor,uchlik}.service /etc/polkit-1/rules.d/49-vpn-panel.rules
rm -rf /usr/local/lib/vpn-panel /etc/vpn-panel /var/lib/vpn-panel
systemctl daemon-reload
echo "Kengaytma: gnome-extensions uninstall vpn-panel@local"
