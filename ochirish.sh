#!/bin/bash
# Olam daraxtini olib tashlaydi (VPN uchun: sudo bash vpn/uninstall.sh)
D="$HOME/olam-daraxti"
rm -f "$D"/{daraxt,daraxt.py,globus.py,ildiz.py,kirish.py,ochish.py,tugmalar.py,tmux.conf} -- "$HOME/.local/bin/-a34"
rm -rf "$D/__pycache__"; rmdir "$D" 2>/dev/null || echo "$D ichida boshqa fayllar bor, ular qoldirildi"
echo "Olib tashlandi"
