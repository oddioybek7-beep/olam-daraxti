"""Daraxt tagidagi tugmalar: holatni o‘qiydi, faqat bosilganda buyruq beradi."""
import glob, os, shutil, subprocess, threading, time

ENV = dict(os.environ, LC_ALL="C.UTF-8")
SEARCH = os.environ.get("PATH", "") + ":/usr/sbin:/sbin"
ORDER = ("wifi", "bt", "vol", "mic", "sun", "moon", "power", "lock", "off", "clock")
NAMES = dict(wifi="Wi-Fi", bt="Bluetooth", vol="Ovoz", mic="Mikrofon", sun="Yorug‘lik", moon="Tungi nur",
             power="Quvvat", lock="Qulflash", off="O‘chirish", clock="Soat")
HINT = dict(wifi="chap: yoqish/o‘chirish, o‘ng: tarmoqlar", bt="chap: yoqish/o‘chirish, o‘ng: qurilmalar",
            vol="chap: ovozsiz, g‘ildirak: balandlik", mic="chap: yoqish/o‘chirish", sun="g‘ildirak yoki chap: yorug‘lik",
            moon="chap: yoqish/o‘chirish", power="chap: tejamkor, muvozanat, kuchli", lock="ekranni qulflaydi", off="tasdiq oynasi chiqadi", clock="bugungi sana")


def shown():
    return ORDER


PANEL = dict(wifi="wifi", bt="bluetooth", vol="sound", mic="sound", sun="display", moon="display", power="power")
MONTHS = ("yan", "fev", "mart", "apr", "may", "iyun", "iyul", "avg", "sen", "okt", "noy", "dek")
PROFILES = {"power-saver": "tejamkor", "balanced": "muvozanat", "performance": "kuchli"}
ICONS = {k: v.split("/") for k, v in dict(          # 12 x 12 nuqta
    wifi="............/...######.../.##......##./#..........#/...######.../..#......#../............/.....##...../....#..#..../............/.....##...../.....##.....",
    bt=".....#....../.....##...../.....#.#..../..#..#..#.../...#.#.#..../....###...../....###...../...#.#.#..../..#..#..#.../.....#.#..../.....##...../.....#......",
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
        self.lock = threading.Lock()

    def run(self):
        while True:
            self.state = self.read()
            self.wake.wait(3)
            self.wake.clear()

    @staticmethod
    def audio(target):
        ok, out = run("wpctl", "get-volume", target)
        try:
            v = float(out.split()[1])
        except (IndexError, ValueError):
            return 0, "yo‘q"
        return (0, "ovozsiz") if "MUTED" in out else (max(.15, min(1, v)), f"{v:.0%}")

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
        if key == "clock" or key in self.busy or (step and key not in ("vol", "mic", "sun")) or (panel and key not in PANEL):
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
