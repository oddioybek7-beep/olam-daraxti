#!/bin/bash
# VPN fayllarini tayyorlaydi (root'siz): dasturlarni yuklab, sha256 bilan tekshiradi, SHAXSIY kalitlaringizni yaratadi.
set -euo pipefail
[ "$(id -u)" != 0 ] || { echo "sudo'siz ishga tushiring"; exit 1; }
[ "$(uname -m)" = x86_64 ] || { echo "Faqat x86_64 (amd64) kompyuterlar uchun"; exit 1; }
B=$(dirname "$(readlink -f "$0")"); cd "$B"; umask 077
for p in python3 curl tar; do command -v "$p" >/dev/null || { echo "$p kerak"; exit 1; }; done
mkdir -p secrets dl/usque/x dl/sing-box/x
if [ ! -x dl/usque/x/usque ]; then
  python3 -I fetch.py Diniboy1123/usque '_linux_amd64\.zip$' dl/usque
  python3 -I -m zipfile -e dl/usque/usque_*_linux_amd64.zip dl/usque/x; chmod 755 dl/usque/x/usque
fi
if [ ! -x dl/sing-box/x/sing-box ]; then
  python3 -I fetch.py SagerNet/sing-box '^sing-box-[0-9.]+-linux-amd64\.tar\.gz$' dl/sing-box
  tar -xzf dl/sing-box/sing-box-*-linux-amd64.tar.gz -C dl/sing-box/x --strip-components=1
fi
if [ ! -s secrets/riseup.pem ]; then
  curl -fsS -m 30 https://api.black.riseup.net/3/cert -o secrets/riseup.pem.new
  grep -q 'PRIVATE KEY' secrets/riseup.pem.new && grep -q 'BEGIN CERTIFICATE' secrets/riseup.pem.new
  mv secrets/riseup.pem.new secrets/riseup.pem; echo "OK Riseup sertifikati"
fi
if [ ! -s secrets/usque.json ]; then
  echo "WARP uchun Cloudflare shartlarini o'qib, roziligingizni bildiring:"
  dl/usque/x/usque -c secrets/usque.json register -n linux
fi
echo; echo "Tayyor. Endi:  sudo bash $B/install.sh $(id -un)"
