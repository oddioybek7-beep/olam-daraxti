"""Shoxdagi faylni o‘z dasturida ochadi, ILOVALAR shoxidagi ilovani esa ishga tushiradi.

Fayl sifatida bosilgan dastur va skriptlar hech qachon ishga tushirilmaydi: skript matn muharririda,
ishga tushadigan fayl esa Fayllar oynasida ko‘rsatiladi.
"""
import os, shutil, subprocess, threading

TEXT = {"application/json", "application/xml", "application/x-shellscript", "application/x-desktop", "application/javascript", "application/toml",
        "application/x-yaml", "application/yaml", "application/x-python-code", "application/sql", "application/x-perl", "application/x-ruby",
        "application/x-php", "application/x-zerosize", "application/pgp-keys"}
RUNS = {"application/x-executable", "application/x-pie-executable", "application/x-sharedlib", "application/vnd.appimage", "application/x-ms-dos-executable",
        "application/vnd.microsoft.portable-executable", "application/x-msdownload", "application/x-java-archive"}


def kind_of(path):
    try:
        r = subprocess.run(["gio", "info", "-a", "standard::content-type", path], capture_output=True, text=True, errors="replace", timeout=5,
                           env=dict(os.environ, LC_ALL="C.UTF-8"))
        return next((l.split("standard::content-type:", 1)[1].strip() for l in r.stdout.splitlines() if l.strip().startswith("standard::content-type:")), "")
    except (OSError, subprocess.TimeoutExpired):
        return ""


def command(path, kind):
    show = ["nautilus", "--select", path]
    if kind in RUNS or not kind or kind == "application/octet-stream":     # noma’lum fayl ham faqat ko‘rsatiladi
        return show
    if kind in TEXT or kind.startswith("text/") and kind != "text/html" or kind.endswith(("+json", "+yaml")):
        return ["gnome-text-editor", "--new-window", path] if shutil.which("gnome-text-editor") else show
    return ["gio", "open", path]


def spawn(cmd):
    """Dasturni daraxtdan mustaqil ochadi: daraxt yangilansa ham yopilmaydi."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("TMUX", "CLAUDE"))}
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                             cwd=os.path.expanduser("~"), env=env)
    except OSError:
        return False
    try:
        return p.wait(6) == 0
    except subprocess.TimeoutExpired:       # dastur ochiq turibdi
        threading.Thread(target=p.wait, daemon=True).start()
        return True


def launch(entry, name, tell):
    """Ilovani o‘zining .desktop yozuvi bo‘yicha, xuddi menyudan bosilgandek ochadi."""
    def work():
        if not os.path.exists(entry):
            tell(f"ilova topilmadi: {name}")
        else:
            tell(("ochildi: " if spawn(["gio", "launch", entry]) else "ishga tushmadi: ") + name)

    threading.Thread(target=work, daemon=True).start()


def start(path, tell):
    """Fonda ochadi; natijani tell(matn) orqali aytadi."""
    name = "".join(c if c.isprintable() else "?" for c in os.path.basename(path))

    def work():
        if not os.path.exists(path):
            tell(f"topilmadi: {name}")
            return
        if not os.access(path, os.R_OK):
            tell(f"o‘qishga ruxsat yo‘q: {name}")
            return
        cmd = command(path, kind_of(path))
        for c in (cmd, ["nautilus", "--select", path]):
            if spawn(c):
                tell(("Fayllar oynasida ko‘rsatildi: " if c[0] == "nautilus" else "ochildi: ") + name)
                return
        tell(f"ochib bo‘lmadi: {name}")

    threading.Thread(target=work, daemon=True).start()
