"""Daraxt tagidagi tugmalar: holatni o‘qiydi, faqat bosilganda buyruq beradi."""
import glob, json, os, shutil, subprocess, threading, time

import globus

ENV = dict(os.environ, LC_ALL="C.UTF-8")
SEARCH = os.environ.get("PATH", "") + ":/usr/sbin:/sbin"
ORDER = ("wifi", "bt", "vol", "mic", "sun", "moon", "power", "lock", "off", "clock")
UNITS = "/etc/systemd/system"
VPN_STATUS = "/run/vpn-panel/status.json"      # hisobsiz VPN’lar (~/vpn-panel) holati
VPN_MODES = {"uchlik": "3 VPN", "riseup": "Riseup", "riseup-fr": "Fransiya", "riseup-nl": "Niderland", "riseup-ca": "Kanada", "riseup-us": "AQSH",
             "tor": "Tor", "warp": "WARP", "auto": "Avto"}
VPN_NAMES = {"warp": "WARP", "riseup": "Riseup", "tor": "Tor", "uchlik": "3 VPN"}


def installed():
    """Faqat kompyuterga o‘rnatilgan VPN turlari tanlanadi."""
    return [m for m in VPN_MODES if os.path.exists(f"{UNITS}/vpn-panel-{m}.service")] or list(VPN_MODES)
VPN_OPEN = False         # Ctrl+Shift+Bo‘sh joy: VPN tugmasi soat o‘rnida ko‘rinadi yoki yashirinadi
NAMES = dict(wifi="Wi-Fi", bt="Bluetooth", vpn="VPN", vol="Ovoz", mic="Mikrofon", sun="Yorug‘lik", moon="Tungi nur",
             power="Quvvat", lock="Qulflash", off="O‘chirish", clock="Soat")
HINT = dict(wifi="chap: yoqish/o‘chirish, o‘ng: tarmoqlar", bt="chap: yoqish/o‘chirish, o‘ng: qurilmalar", vpn="chap: ulash/uzish, g‘ildirak: 3 VPN, davlat yoki tur tanlash",
            vol="chap: ovozsiz, g‘ildirak: balandlik", mic="chap: yoqish/o‘chirish", sun="g‘ildirak yoki chap: yorug‘lik",
            moon="chap: yoqish/o‘chirish", power="chap: tejamkor, muvozanat, kuchli", lock="ekranni qulflaydi", off="tasdiq oynasi chiqadi", clock="bugungi sana")


def shown():
    return ORDER[:-1] + ("vpn",) if VPN_OPEN else ORDER


PANEL = dict(wifi="wifi", bt="bluetooth", vpn="network", vol="sound", mic="sound", sun="display", moon="display", power="power")
MONTHS = ("yan", "fev", "mart", "apr", "may", "iyun", "iyul", "avg", "sen", "okt", "noy", "dek")
PROFILES = {"power-saver": "tejamkor", "balanced": "muvozanat", "performance": "kuchli"}
ICONS = {k: v.split("/") for k, v in dict(          # 12 x 12 nuqta
    wifi="............/...######.../.##......##./#..........#/...######.../..#......#../............/.....##...../....#..#..../............/.....##...../.....##.....",
    bt=".....#....../.....##...../.....#.#..../..#..#..#.../...#.#.#..../....###...../....###...../...#.#.#..../..#..#..#.../.....#.#..../.....##...../.....#......",
    vpn=".....##...../..###..###../.#........#./.#........#./.#......#.#./.#.....#..#./.#.#..#...#./.#..##....#./..#......#../...#....#.../....#..#..../.....##.....",
    vol=".....#....../....##...#../...#.#....#./####.#.#...#/#....#..#..#/#....#..#..#/#....#..#..#/#....#..#..#/####.#.#...#/...#.#....#./....##...#../.....#......",
    mic="....####..../....#..#..../....#..#..../....#..#..../.#..#..#..#./.#..#..#..#./.#..####..#./..#......#../...######.../.....##...../.....##...../...######...",
    sun=".....##...../.#...##...#./..#......#../....####..../...#....#.../##.#....#.##/##.#....#.##/...#....#.../....####..../..#......#../.#...##...#./.....##.....",
    moon="....###...../..##.#....../.##.#......./.#..#......./#...#......./#...#......./#....#....../#.....##...#/.#......###./.##......#../..##...##.../....###.....",
    power="......##..../.....##...../....##....../...##......./..##......../.########.../...########./........##../.......##.../......##..../.....##...../....##......",
    lock="....####..../...#....#.../..#......#../..#......#../.##########./.#........#./.#...##...#./.#...##...#./.#...##...#./.#........#./.##########./............",
    clock="....####..../..##....##../.#........#./.#...#....#./#....#.....#/#....#.....#/#....####..#/#..........#/.#........#./.#........#./..##....##../....####....",
    off=".....##...../.....##...../..#..##..#../.#...##...#./#....##....#/#....##....#/#..........#/#..........#/#..........#/.#........#./..##....##../....####....").items()}


def run(*cmd, wait=8):
    """(muvaffaqiyat, chiqish matni)"""
    path = shutil.which(cmd[0], path=SEARCH)
    if not path:
        return False, cmd[0] + " topilmadi"
    try:
        r = subprocess.run([path, *cmd[1:]], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=wait, env=ENV)
        return r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr or r.stdout).strip()
    except subprocess.TimeoutExpired:
        return False, cmd[0] + " javob bermadi"
    except OSError as e:
        return False, str(e)


def backlight():
    for d in sorted(glob.glob("/sys/class/backlight/*")):
        try:
            with open(d + "/brightness") as a, open(d + "/max_brightness") as b:
                return os.path.basename(d), int(a.read()), int(b.read())
        except (OSError, ValueError):
            pass


def soft_blocked(kind):
    seen = []
    for d in glob.glob("/sys/class/rfkill/*"):
        try:
            with open(d + "/type") as a, open(d + "/soft") as b, open(d + "/hard") as c:
                if a.read().strip() == kind:
                    seen.append(b.read().strip() == "1" or c.read().strip() == "1")
        except OSError:
            pass
    return any(seen) if seen else None


class Buttons(threading.Thread):
    """state[k] = (yoqilganmi 0..1, qisqa holat)"""

    def __init__(self):
        super().__init__(daemon=True)
        self.state = {k: (0, "…") for k in ORDER}
        self.busy, self.note, self.wake = set(), "", threading.Event()
        self.vpn = {"state": "", "far": None, "home": globus.here(), "since": time.monotonic(), "via": "", "hops": []}
        self.mode, self.asked, self.said, self.sure, self.chosen = "riseup", -99, "", False, False
        self.lock = threading.Lock()

    def run(self):
        while True:
            self.state = self.read()
            self.wake.wait(.8 if VPN_OPEN and self.vpn["state"] == "Connecting" else 3)
            self.wake.clear()

    @staticmethod
    def audio(target):
        ok, out = run("wpctl", "get-volume", target)
        try:
            v = float(out.split()[1])
        except (IndexError, ValueError):
            return 0, "yo‘q"
        return (0, "ovozsiz") if "MUTED" in out else (max(.15, min(1, v)), f"{v:.0%}")

    def tunnel(self):
        old, now = self.vpn, time.monotonic()
        try:
            with open(VPN_STATUS, encoding="utf-8") as f:
                d = json.load(f)
            word = "Connected" if d.get("state") == "connected" else "Connecting"
        except (OSError, ValueError):
            d, word = {}, "Connecting" if now - self.asked < 6 else "Disconnected"
        if d.get("mode") in VPN_MODES:
            self.mode, self.chosen = d["mode"], True
        elif not self.chosen and "uchlik" in installed():         # o‘rnatilishi bilan asosiy tanlov bo‘ladi
            self.mode = "uchlik"
        far = globus.spot(d["loc"]) if word == "Connected" and d.get("loc") else None
        error = d.get("error") or ""
        if error and error != self.said:
            self.note = "VPN: " + error[:60]
        self.said = error
        home = old["home"]
        if word == "Disconnected" and not self.sure:              # soat mintaqasi adashishi mumkin, bir marta aniqlanadi
            ok, out = run("mullvad", "status")
            seen = globus.named(out) if ok and out.startswith("Disconnected") else None
            home, self.sure = seen or home, seen is not None
        via = VPN_NAMES.get((d.get("vpn") or "").split("-")[0], "")
        chain = d.get("hops") or ([{"vpn": n} for n in ("warp", "riseup", "tor")] if word == "Connecting" and self.mode == "uchlik" else [])
        hops, was = [], {h["name"]: h for h in old["hops"]}
        for h in chain:
            name, ok = VPN_NAMES.get(h.get("vpn"), ""), bool(h.get("ok"))
            before = was.get(name)
            hops.append({"name": name, "ok": ok, "far": globus.spot(h["loc"]) if ok and h.get("loc") else None,
                         "since": before["since"] if before and before["ok"] == ok else now})
        self.vpn = {"state": word, "far": far, "home": home, "via": via, "hops": hops, "since": old["since"] if old["state"] == word else now}
        return {"Connected": (1, far[1] if far else "ulangan"), "Connecting": (.4, "ulanmoqda")}.get(word, (0, VPN_MODES[self.mode]))

    def read(self):
        s = {}
        ok, out = run("nmcli", "-t", "-f", "WIFI", "radio")
        if out != "enabled":
            s["wifi"] = 0, "o‘chiq" if ok else "yo‘q"
        else:
            _, dev = run("nmcli", "-t", "-f", "TYPE,STATE,CONNECTION", "device")
            name = next((l.split(":", 2)[2].replace("\\:", ":") for l in dev.splitlines() if l.startswith("wifi:connected:")), None)
            s["wifi"] = (1, name) if name else (.35, "ulanmagan")
        blocked = soft_blocked("bluetooth")
        active = blocked is False and run("systemctl", "is-active", "bluetooth")[0]
        s["bt"] = (0, "yo‘q") if blocked is None else (1, "yoqilgan") if active else (0, "o‘chiq")
        if VPN_OPEN:
            s["vpn"] = self.tunnel()
        s["vol"], s["mic"] = self.audio("@DEFAULT_AUDIO_SINK@"), self.audio("@DEFAULT_AUDIO_SOURCE@")
        b = backlight()
        s["sun"] = (max(.15, b[1] / b[2]), f"{b[1] / b[2]:.0%}") if b else (0, "yo‘q")
        on = run("gsettings", "get", "org.gnome.settings-daemon.plugins.color", "night-light-enabled")[1] == "true"
        s["moon"] = (1, "yoqilgan") if on else (0, "o‘chiq")
        p = run("powerprofilesctl", "get")[1]
        s["power"] = {"power-saver": .3, "balanced": .6, "performance": 1}.get(p, 0), PROFILES.get(p, "yo‘q")
        s["lock"], s["off"] = (.4, "ekran"), (.4, "kompyuter")
        s["clock"] = .6, f"{time.localtime().tm_mday}-{MONTHS[time.localtime().tm_mon - 1]}"
        return s

    def press(self, key, step=0, panel=False):
        """step: g‘ildirak (+1/-1); panel: sozlama oynasi."""
        if key == "clock" or key in self.busy or (step and key not in ("vol", "mic", "sun", "vpn")) or (panel and key not in PANEL):
            return
        if key == "vpn" and step and self.vpn["state"] == "Disconnected":      # ulanmagan paytda tanlov darhol almashadi
            names = installed()
            self.chosen = True
            self.mode = names[(names.index(self.mode) + step) % len(names)]
            self.state = dict(self.state, vpn=(0, VPN_MODES[self.mode]))
            return
        self.busy.add(key)
        threading.Thread(target=self.work, args=(key, step, panel), daemon=True).start()

    def work(self, key, step, panel):
        try:
            with self.lock:
                ok, out = self.act(key, step, panel)
            if not ok:
                lines = out.splitlines()
                self.note = f"{NAMES[key]}: {lines[-1] if lines else 'bajarilmadi'}"
        finally:
            self.state = self.read()
            self.busy.discard(key)

    def act(self, key, step, panel):
        if panel:
            path = shutil.which("gnome-control-center", path=SEARCH)
            if not path:
                return False, "sozlamalar topilmadi"
            subprocess.Popen([path, PANEL[key]], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return True, ""
        now = self.read()[key]
        on = now[0] > 0
        if key == "wifi":
            return run("nmcli", "radio", "wifi", "off" if on else "on")
        if key == "bt":
            if on:
                return run("rfkill", "block", "bluetooth")
            ok, out = run("rfkill", "unblock", "bluetooth")
            if ok and not run("systemctl", "is-active", "bluetooth")[0]:
                ok, out = run("systemctl", "start", "bluetooth", wait=90)     # tizim parol so‘rashi mumkin
            if ok:
                run("bluetoothctl", "power", "on")
            return ok, out
        if key == "vpn":
            if step:
                names = installed()
                self.chosen = True
                self.mode = names[(names.index(self.mode) + step) % len(names)]
            if on and not step:
                self.asked = -99
                return run("systemctl", "--no-ask-password", "stop", *(f"vpn-panel-{m}.service" for m in installed()), wait=30)
            self.asked = time.monotonic()
            return run("systemctl", "--no-ask-password", "start", f"vpn-panel-{self.mode}.service", wait=30)
        if key in ("vol", "mic"):
            target = "@DEFAULT_AUDIO_SINK@" if key == "vol" else "@DEFAULT_AUDIO_SOURCE@"
            if step:
                return run("wpctl", "set-volume", "-l", "1.0", target, "5%+" if step > 0 else "5%-")
            return run("wpctl", "set-mute", target, "toggle")
        if key == "sun":
            b = backlight()
            if not b:
                return False, "ekran yorug‘ligi topilmadi"
            share = b[1] / b[2]
            share = share + step * .05 if step else next((x for x in (.25, .5, .75, 1) if x > share + .02), .25)
            value = round(max(.05, min(1, share)) * b[2])
            return run("busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1/session/auto",
                       "org.freedesktop.login1.Session", "SetBrightness", "ssu", "backlight", b[0], str(value))
        if key == "moon":
            return run("gsettings", "set", "org.gnome.settings-daemon.plugins.color", "night-light-enabled", "false" if on else "true")
        if key == "power":
            order = list(PROFILES)
            cur = next((i for i, p in enumerate(order) if PROFILES[p] == now[1]), 0)
            have = run("powerprofilesctl", "list")[1]
            for i in range(1, 4):
                p = order[(cur + i) % 3]
                if p + ":" in have:
                    return run("powerprofilesctl", "set", p)
            return False, "rejimlar topilmadi"
        if key == "lock":
            return run("gdbus", "call", "--session", "-d", "org.gnome.ScreenSaver", "-o", "/org/gnome/ScreenSaver", "-m", "org.gnome.ScreenSaver.Lock")
        # o‘chirish: tizimning o‘z tasdiq oynasi chiqadi
        path = shutil.which("gnome-session-quit", path=SEARCH)
        if not path:
            return False, "gnome-session-quit topilmadi"
        subprocess.Popen([path, "--power-off"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True, ""
