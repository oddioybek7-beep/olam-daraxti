#!/bin/bash
# Olam daraxtini o'rnatadi. Root kerak emas. VPN alohida: vpn/tayyorlash.sh
set -euo pipefail
[ "$(id -u)" != 0 ] || { echo "Oddiy foydalanuvchi sifatida ishga tushiring (sudo'siz)"; exit 1; }
B=$(dirname "$(readlink -f "$0")"); D="$HOME/olam-daraxti"; BIN="$HOME/.local/bin"
yoq=(); for p in tmux python3 gnome-terminal gio; do command -v "$p" >/dev/null || yoq+=("$p"); done
if [ ${#yoq[@]} -gt 0 ]; then
  echo "Yetishmayapti: ${yoq[*]}"; echo "Avval: sudo apt install tmux python3 gnome-terminal libglib2.0-bin"; exit 1
fi
mkdir -p "$D" "$BIN"
install -m755 "$B/src/daraxt" "$B/src/daraxt.py" "$D/"
install -m644 "$B/src/"{globus,ildiz,kirish,ochish,tugmalar}.py "$B/src/tmux.conf" "$D/"
cat > "$BIN/-a34" <<'E'
#!/bin/sh
# Terminalda  -a34  yozilsa, "Olam daraxti" animatsiya bilan shu terminalning o'zida ochiladi
case "${TMUX:-}" in
  */olam-daraxti,*) echo "Siz allaqachon Olam daraxti ichidasiz."; exit 0 ;;
esac
exec "$HOME/olam-daraxti/daraxt" "$@"
E
chmod 755 "$BIN/-a34"
echo "Tayyor. Yangi terminal ochib yozing:  -a34"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "Diqqat: $BIN PATH ichida emas. ~/.bashrc yoki ~/.zshrc ga qo'shing: export PATH=\"\$HOME/.local/bin:\$PATH\"" ;; esac
