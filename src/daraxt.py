#!/usr/bin/env python3
"""Yashil tolalardan to‘qilgan jonli olam daraxti, besh bo‘limli.

Har bir tola haqiqiy narsa va ildizdan uchigacha uzluksiz: terminallar, fayllar,
ilovalar, paketlar, tizim. Daraxt faqat o‘qiydi; tagidagi tugmalar (tugmalar.py) bosilganda ishlaydi.
Bo‘limni bosish uni ochadi, tanani yoki yuqoridagi yo‘lni bosish orqaga qaytaradi.
"""
import math, os, random, re, select, signal, sys, termios, threading, time, tty, zlib

import globus
import ochish
import tugmalar

FPS = 12
HOME = os.path.expanduser("~")
DPKG = "/var/lib/dpkg/status"
ROUTE = "/proc/net/route"
APPS = ("/usr/share/applications", os.path.join(HOME, ".local/share/applications"))
BIT = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))
LEVELS = 24
STRANDS = dict(term=24, file=40, app=16, pack=26, sys=8)     # asosiy tolalar chegarasi
SPIN = .13           # aylanish tezligi: to‘liq aylanish taxminan 48 soniya
FRESH = 20          # yangi shox necha soniya yorug‘ turadi
TINTS = {"term": (40, 214, 160), "file": (150, 220, 70), "app": (52, 220, 96), "pack": (96, 206, 84), "sys": (70, 222, 190), "btn": (120, 240, 170), "wave": (70, 226, 236), "ring": (226, 190, 84), "vpn": (178, 128, 255)}
HEART, MIXES = (236, 236, 128), 6     # tana o‘rtasidagi oltin nur; undan bo‘lim rangiga silliq o‘tadi
TIP = (150, 255, 226)                  # shox uchidagi tiniq nur
#          kalit    nomi          balandlik, uzunlik, ko‘tarilish (daraja)
LAYOUT = (("term", "TERMINALLAR", .40, .37, 34), ("sys", "TIZIM", .55, .35, 40), ("file", "FAYLLAR", .70, .39, 48),
          ("app", "ILOVALAR", .86, .34, 56), ("pack", "PAKETLAR", 1.0, .15, 82))
CATS = (("kali", "Xavfsizlik"), ("Development", "Dasturlash"), ("Network", "Internet"), ("Office", "Ofis"), ("Graphics", "Grafika"),
        ("AudioVideo", "Media"), ("Audio", "Media"), ("Video", "Media"), ("Game", "O‘yinlar"), ("Settings", "Sozlamalar"),
        ("System", "Tizim vositalari"), ("Utility", "Yordamchilar"))


def shades(tint):
    dark, bright = [c * .2 + 4 for c in tint], [min(255, c * .35 + 160) for c in tint]
    out = []
    for i in range(LEVELS):
        v = i / (LEVELS - 1)
        a, b, f = (dark, tint, v / .7) if v < .7 else (tint, bright, (v - .7) / .3)
        out.append("\x1b[38;2;%d;%d;%dm" % tuple(round(p + (q - p) * f) for p, q in zip(a, b)))
    return out


SHADE = {k: [shades(tuple(a + (b - a) * m / (MIXES - 1) * .85 for a, b in zip(c, HEART))) for m in range(MIXES)] for k, c in TINTS.items()}
for _k, _c in TINTS.items():             # manfiy bosqichlar: bo‘lim rangidan uchdagi tiniq nurga
    SHADE[_k] += [shades(tuple(a + (b - a) * m / 3 * .62 for a, b in zip(_c, TIP))) for m in (3, 2, 1)]


def night(band, halo, aurora, violet):
    """Katak foni: daraxt nuri (pastda oltin, tepada zumrad) va qutb shafag‘i."""
    key = band, halo, aurora, violet
    if key not in NIGHT:
        f = band / 5
        tree = [a + (b - a) * f for a, b in zip((12, 60, 38), (44, 58, 20))]
        sky = [a + (b - a) * violet / 3 for a, b in zip((6, 56, 46), (46, 26, 84))]
        g, a = (halo / 11) ** 1.35, aurora / 11
        NIGHT[key] = "\x1b[48;2;%d;%d;%dm" % tuple(round(p + q * g + z * a) for p, q, z in zip((4, 10, 7), tree, sky))
    return NIGHT[key]


NIGHT = {}
PALE, SOFT = "\x1b[38;2;226;255;216m", "\x1b[38;2;104;190;128m"
clean = lambda s: "".join(c if c.isprintable() else "?" for c in s)


def connected():
    """Internetga chiqish yo‘li bormi (hech qayerga so‘rov yuborilmaydi)."""
    try:
        with open(ROUTE) as f:
            return any(l.split()[1] == "00000000" for l in list(f)[1:])
    except (OSError, IndexError):
        return False


def amount(total):
    """Ma’lumot soniga qarab nechta novda o‘sadi: 3→3, 30→7, 400→11, 1200→13."""
    return total if total <= 4 else int(1.5 + 1.15 * math.log2(total))


def seeded(key):
    return random.Random(zlib.crc32(key.encode("utf-8", "replace")))


class Item:
    __slots__ = ("key", "name", "kind", "kids", "total", "load", "note")

    def __init__(self, key, name, kind, kids=(), total=None, load=None, note=""):
        self.key, self.name, self.kind, self.kids = key, clean(name), kind, list(kids)
        self.total = len(self.kids) if total is None else total
        self.load, self.note = load, note


# ---------- haqiqiy ma’lumot ----------
def scan_dir(path, depth, cap):
    found = []
    try:
        with os.scandir(path) as it:
            for e in it:
                if not e.name.startswith("."):
                    try:
                        st = e.stat(follow_symlinks=False)
                        found.append((st.st_mtime, e.name, e.path, e.is_dir(follow_symlinks=False), st.st_size))
                    except OSError:
                        pass
    except OSError:
        return [], 0
    found.sort(key=lambda f: (-f[0], f[1]))
    out = []
    for _, name, full, is_dir, size in found[:cap]:
        if is_dir:
            kids, total = scan_dir(full, depth - 1, 30 if depth > 1 else 8) if depth else ([], 0)
            out.append(Item(full, name, "papka", kids, total, note=(f"{total} ta" if total else "bo‘sh") if depth else ""))
        else:
            out.append(Item(full, name, "fayl", note=human(size)))
    return out, len(found)


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            break
        n /= 1024
    else:
        unit = "TB"
    return f"{n:.0f} {unit}" if n >= 10 or unit == "B" else f"{n:.1f} {unit}"


def scan_packages():
    sections, name, section, ok = {}, None, "boshqa", False
    with open(DPKG, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("Package: "):
                name, section, ok = line[9:].strip(), "boshqa", False
            elif line.startswith("Status: "):
                ok = line.endswith(" installed\n")
            elif line.startswith("Section: "):
                section = line[9:].strip().split("/")[-1]
            elif line == "\n":
                if name and ok:
                    sections.setdefault(section, []).append(name)
                name = None
    if name and ok:
        sections.setdefault(section, []).append(name)
    when = {}
    try:
        with os.scandir("/var/lib/dpkg/info") as it:
            for e in it:
                if e.name.endswith(".list"):
                    when[e.name[:-5].split(":")[0]] = e.stat().st_mtime
    except OSError:
        pass
    out = []
    for s in sorted(sections, key=lambda s: -len(sections[s])):
        names = sorted(sections[s], key=lambda n: (-when.get(n, 0), n))
        out.append(Item("tur:" + s, s, "paket turi", [Item("paket:" + n, n, "paket") for n in names], note=f"{len(names)} ta"))
    return out


def scan_apps():
    groups, seen = {}, set()
    for folder in APPS[::-1]:
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for fn in names:
            if not fn.endswith(".desktop") or fn in seen:
                continue
            seen.add(fn)
            d, on = {}, False
            try:
                with open(os.path.join(folder, fn), encoding="utf-8", errors="replace") as f:
                    for line in f:
                        if line.startswith("["):
                            on = line.startswith("[Desktop Entry]")
                        elif on and "=" in line:
                            k, v = line.split("=", 1)
                            d.setdefault(k.strip(), v.strip())
            except OSError:
                continue
            if d.get("Type") != "Application" or "true" in (d.get("NoDisplay"), d.get("Hidden")) or not d.get("Name"):
                continue
            cats = d.get("Categories", "").split(";")
            group = next((label for c, label in CATS if any(x == c or (c == "kali" and re.match(r"(X-)?kali|\d\d-", x, re.I)) for x in cats)), "Boshqa")
            groups.setdefault(group, []).append(Item("ilova:" + fn, d["Name"], "ilova"))
    return [Item("guruh:" + g, g, "ilovalar", groups[g], note=f"{len(groups[g])} ta") for g in sorted(groups, key=lambda g: -len(groups[g]))]


def scan_terminals():
    ttys = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/stat", errors="replace") as f:
                head, tail = f.read().rsplit(")", 1)
        except OSError:
            continue
        f = tail.split()
        dev, front = int(f[4]), int(f[5])
        if 136 <= dev >> 8 & 0xfff <= 143:
            n = (dev & 0xff) + ((dev >> 8 & 0xfff) - 136) * 256
            ttys.setdefault(n, []).append((int(pid), head.split("(", 1)[1], front))
    out = []
    for n, procs in sorted(ttys.items()):
        procs.sort()
        name = next((c for p, c, front in procs if p == front), procs[0][1])
        out.append(Item(f"pts/{n}", name, "terminal", [Item(f"pid:{p}", c, "jarayon", note=f"pid {p}") for p, c, _ in procs], note=f"pts/{n}"))
    return out


class System:
    def __init__(self):
        self.cpu, self.net = {}, None

    def scan(self):
        now, cores, whole = time.monotonic(), [], 0
        with open("/proc/stat") as f:
            for line in f:
                if not line.startswith("cpu"):
                    break
                p = line.split()
                v = list(map(int, p[1:9]))
                total, idle = sum(v), v[3] + v[4]
                t0, i0 = self.cpu.get(p[0], (0, 0))
                self.cpu[p[0]] = total, idle
                use = 1 - (idle - i0) / max(1, total - t0)
                if p[0] == "cpu":
                    whole = use
                else:
                    cores.append(Item(p[0], f"{int(p[0][3:]) + 1}-yadro", "yadro", load=use, note=f"{use:.0%}"))
        with open("/proc/meminfo") as f:
            mem = {l.split(":")[0]: int(l.split()[1]) * 1024 for l in f}
        used = mem["MemTotal"] - mem["MemAvailable"]
        st = os.statvfs("/")
        full, taken = st.f_blocks * st.f_frsize, (st.f_blocks - st.f_bfree) * st.f_frsize
        down = up = 0
        with open("/proc/net/dev") as f:
            for line in list(f)[2:]:
                name, rest = line.split(":", 1)
                if os.path.exists(f"/sys/class/net/{name.strip()}/device"):
                    r = rest.split()
                    down, up = down + int(r[0]), up + int(r[8])
        online = connected()
        d0, u0, t0 = self.net or (down, up, now - 1)
        self.net = down, up, now
        dt = max(.1, now - t0)
        dv, uv = max(0, down - d0) / dt, max(0, up - u0) / dt
        speed = f"↓{human(dv)}/s ↑{human(uv)}/s"
        out = [Item("sys:cpu", "Protsessor", "tizim", cores, load=whole, note=f"{whole:.0%}"),
               Item("sys:ram", "RAM", "tizim", load=used / mem["MemTotal"], note=f"{human(used)} / {human(mem['MemTotal'])}"),
               Item("sys:disk", "Disk", "tizim", load=taken / full, note=f"{taken / full:.0%} band, {human(full - taken)} bo‘sh"),
               Item("sys:net", "Internet", "tizim", load=min(1, .25 + (dv + uv) / 2e6) if online else 0, note=speed if online else "ulanmagan")]
        for b in ("BAT0", "BAT1"):
            try:
                with open(f"/sys/class/power_supply/{b}/capacity") as f:
                    c = int(f.read())
                out.append(Item("sys:bat", "Batareya", "tizim", load=c / 100, note=f"{c}%"))
                break
            except (OSError, ValueError):
                pass
        return out


class World(threading.Thread):
    """Kompyuterni fonda kuzatadi."""

    def __init__(self):
        super().__init__(daemon=True)
        self.data, self.folder, self.wake = None, None, threading.Event()

    def run(self):
        system, stamps, packs, apps = System(), {}, [], []

        def changed(path):
            try:
                m = os.stat(path).st_mtime
            except OSError:
                m = 0
            old, stamps[path] = stamps.get(path), m
            return m != old

        def safe(fn, old):
            try:
                return fn()
            except (OSError, ValueError, KeyError, IndexError):
                return old

        terms = files = sysm = []
        while True:
            if changed(DPKG):
                packs = safe(scan_packages, packs)
            if any([changed(p) for p in APPS]):
                apps = safe(scan_apps, apps)
            terms, sysm = safe(scan_terminals, terms), safe(system.scan, sysm)
            files, n = scan_dir(HOME, 2, 200)
            folder = self.folder
            inside = (folder, *scan_dir(folder, 1, 400)) if folder else None
            count = {"term": len(terms), "file": n, "app": sum(a.total for a in apps), "pack": sum(p.total for p in packs), "sys": len(sysm)}
            kids = {"term": terms, "file": files, "app": apps, "pack": packs, "sys": sysm}
            self.data = {k: Item("bolim:" + k, name, "bo‘lim", kids[k], count[k]) for k, name, *_ in LAYOUT}, inside
            self.wake.wait(1.5)
            self.wake.clear()


# ---------- daraxt ----------
class Tree:
    """Tola: (nuqtalar, yorug‘lik, kalit, bo‘lim). Nuqta: x, y, egiluvchanlik, ildizdan masofa, yorug‘lik, chuqurlik (None: aylanmaydi)."""

    TILT = .16       # yuqoridan biroz qaralgandagi qiyalik

    def __init__(self, cols, rows, sections, section=None, items=None, flow=None, flow_t=0, sky=False):
        self.flow, self.flow_t = flow or [0.0, 0.0], flow_t
        self.cols, self.rows = cols, rows
        self.w = cols * 2
        self.per_row = max(1, min(5, cols // 15))
        self.deck = 8 if rows >= 36 else 4 if rows >= 24 else 0     # tugmalar uchun qatorlar
        self.h, self.full = (rows - self.deck) * 4, rows * 4
        self.lines, self.info, self.labels = [], {}, []   # yozuv: x, y, matn, izoh, kalit, bo‘lim, egiluvchanlik, tomon, chuqurlik
        self.cx, self.top, self.base = self.w / 2, self.h * .42, self.h * .86
        self.half = max(2.5, min(self.w, self.h) * .036)
        if section:
            self.focus(section, items)
        else:
            self.whole(sections)
        self.sky = 0
        if sky and not section and rows >= 40:
            self.lower(int(rows * .215) * 4)
        self.pads_and_roots()
        rnd = random.Random(5)
        self.stars = [(rnd.randrange(self.w), rnd.randrange(int(self.h))) for _ in range(46)]

    def lower(self, sky):
        """Tepada uchta VPN globusiga joy ochadi: daraxt yergacha bir tekis pasayadi."""
        self.sky, k = sky, (self.base - sky) / self.base
        fit = lambda y: self.base - (self.base - y) * k if y < self.base else y
        self.lines = [([(x, fit(y), f, d, lum, z) for x, y, f, d, lum, z in pts], *rest) for pts, *rest in self.lines]
        self.labels = [(l[0], fit(l[1]), *l[2:]) for l in self.labels]
        self.top = fit(self.top)

    def pads_and_roots(self):
        """Har tugma ildiz uchida: ildiz tanadan uning belgisigacha boradi."""
        self.pads = {}
        wide = self.cols / self.per_row
        for i, key in enumerate(tugmalar.shown()[:self.per_row * (self.deck // 4)]):
            r, c = divmod(i, self.per_row)
            left = int(c * wide + max(0, wide - 17) / 2)
            row = self.rows - self.deck + 1 + r * 4 - (1 if self.deck == 4 else 0)
            self.pads[key] = left, row, int(wide)
            u = (c + .5) / self.per_row * 2 - 1
            x0, y0 = self.cx + self.half * u * 1.4, self.base - 2
            x1, y1 = left * 2 + 6, row * 4 - 2
            if r:                                  # ikkinchi qatorga birinchi qator oralig‘idan o‘tadi
                x1, y1 = left * 2 - 3, row * 4 - 8
            pts = []
            for j in range(17):
                v = j / 16
                k = v * v * (3 - 2 * v)
                pts.append((x0 + (x1 - x0) * (v * .55 + k * .45) + math.sin(v * 9 + i) * 2 * math.sin(v * math.pi),
                            y0 + (y1 - y0) * v ** 2.1, 0, -self.h * .32 * v, 1.1, None))
            if r:
                pts += [(x1, y1 + 6, 0, -self.h * .34, 1.1, None), (x1 + 2, y1 + 12, 0, -self.h * .36, 1.1, None)]
            it = Item("btn:" + key, tugmalar.NAMES[key], "tugma")
            self.add(it, pts[::-1], .5, "btn")

    def add(self, item, pts, light, sec):
        if len(pts) > 1:
            self.lines.append((pts, light, item.key, sec))
        self.info[item.key] = item

    # ----- 3D shakl: beshta arqondan eshilgan poya, har arqon o‘z balandligida shoxga aylanadi -----
    @staticmethod
    def turn(d, theta, phi):
        """d yo‘nalishini theta ga og‘diradi, phi esa qaysi tomonga ekanini beradi."""
        x, y, z = d
        l = math.hypot(x, z)
        p = (-z / l, 0, x / l) if l > .05 else (1, 0, 0)
        q = (y * p[2] - z * p[1], z * p[0] - x * p[2], x * p[1] - y * p[0])
        s, c, a, b = math.sin(theta), math.cos(theta), math.cos(phi), math.sin(phi)
        return tuple(d[i] * c + (p[i] * a + q[i] * b) * s for i in range(3))

    def extend(self, pts, d, size, steps, bend, phi, lift=.03):
        """Chiziqni d yo‘nalishida egib uzaytiradi; oxirgi yo‘nalishni qaytaradi."""
        x, y, f, dist, lum, z = pts[-1]
        x -= self.cx
        for _ in range(steps):
            d = self.turn(d, bend / steps, phi)
            d = (d[0], d[1] - lift, d[2])
            l = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2)
            d = (d[0] / l, d[1] / l, d[2] / l)
            k = size / steps
            nx, ny, nz = x + d[0] * k, y + d[1] * k, z + d[2] * k
            if math.hypot(nx, nz) > self.w / 2 - 5:
                break
            roof = 6 + self.TILT * math.hypot(nx, nz) + self.h * .10 * (math.hypot(nx, nz) / (self.w / 2)) ** 2
            if ny < roof:                               # tepaga yetsa, gumbaz bo‘ylab yon tomonga egiladi
                ny, d = roof, (d[0], .12, d[2])
            x, y, z, dist = nx, ny, nz, dist + k
            f = min(1.2, f + .05)
            pts.append((self.cx + x, y, f, dist, lum, z))
        return d

    def cord(self, item, az, y_end, i, m):
        """Bitta tolaning ildizdan poyadagi ajralish joyigacha bo‘lgan yo‘li (nuqtalar pastdan yuqoriga)."""
        rnd, tall = seeded(item.key), self.base - self.top
        twist, inner = 9.5 / tall, .34 * m ** .5
        orbit = lambda y: self.half * (.75 + 1.1 * max(0, (y - self.top) / tall) ** 3)
        dist = lambda y: self.h * .3 * (self.base - y) / tall
        pts = []
        a0 = az + twist * (self.base - y_end)
        aim, span = a0 + rnd.uniform(-.7, .7), self.w * rnd.uniform(.12, .44)
        o0 = orbit(self.base)
        for j in range(9, 0, -1):                       # ildiz yer ustida har tomonga yoyiladi
            v = j / 9
            a = a0 + (aim - a0) * min(1, v * 1.6) + math.sin(v * 7 + i) * .10 * v
            r = o0 + span * v ** 1.25
            pts.append((self.cx + math.cos(a) * r, self.base + self.h * (.012 + .035 * v), 0, -self.h * .3 * v, 1.05 - .5 * v, math.sin(a) * r))
        steps = max(6, int((self.base - y_end) / 5))
        for j in range(steps + 1):
            y = self.base + (y_end - self.base) * j / steps
            a, b = az + twist * (y - y_end), i * 6.283 / m + y * .16
            r = orbit(y)
            pts.append((self.cx + math.cos(a) * r + math.cos(b) * inner, y, 0, dist(y), 1.05, math.sin(a) * r + math.sin(b) * inner))
        return pts

    def whole(self, sections):
        tall = self.base - self.top
        for n, (key, name, up, size, lift) in enumerate(LAYOUT):
            sec = sections[key]
            self.info[sec.key] = sec
            items = sorted(sec.kids[:STRANDS[key]], key=lambda i: i.key)
            az, el = n * 2.513 + .5, math.radians(lift)
            y_end = self.base - tall * up
            m = max(1, len(items))
            # bo‘lim shoxi: ma’lumoti ko‘p bo‘lsa uzunroq
            length = self.w * size * (.80 + .028 * math.log2(1 + sum(max(1, i.total) for i in items)))
            spine = [(self.cx + math.cos(az) * self.half * .7, y_end, .02, self.h * .3 * up, 1.0, math.sin(az) * self.half * .7)]
            d, dirs = (math.cos(az) * math.cos(el), -math.sin(el), math.sin(az) * math.cos(el)), []
            for j in range(12):
                dirs.append(d)
                before = len(spine)
                d = self.extend(spine, d, length / 12, 1, .24 * math.sin(j * 1.1 + n * 2), n + j * .5, -.075 if up < 1 else 0)
                if len(spine) == before:
                    break
            for i, it in enumerate(items):
                rnd = seeded(it.key)
                pts = self.cord(it, az, y_end, i, m)
                leave = max(2, round((.22 + .78 * ((i * .618 + .3) % 1)) * (len(spine) - 1)))
                for j in range(1, leave + 1):
                    x, y, f, dist, lum, z = spine[j]
                    o, a = .34 * m ** .5 * (1 - .06 * j), i * 6.283 / m + j * .5
                    pts.append((x + math.cos(a) * o, y + math.sin(a) * o, f, dist, lum, z + math.cos(a * 1.3) * o))
                grown = math.log2(1 + it.total)
                d = self.turn(dirs[min(leave, len(dirs) - 1)], rnd.uniform(.35, 1.0) if up < 1 else rnd.uniform(.5, 1.6), i * 2.4)
                start = len(pts) - 1
                self.extend(pts, d, self.w * (.10 + .017 * grown) * rnd.uniform(.85, 1.2), 8, rnd.uniform(-.7, .7), rnd.uniform(0, 6), .045 if up < 1 else -.02)
                self.add(it, pts, .46 + .26 * rnd.random(), key)
                self.twigs(it, pts, start, self.w * (.065 + .004 * grown), key, 1)
            j = min(len(spine) - 1, 7)
            self.labels.append((spine[j][0], spine[j][1], name, str(sec.total), sec.key, key, 0, 0, spine[j][5]))

    def twigs(self, parent, base, start, length, sec, depth):
        kids = sorted(parent.kids[:amount(parent.total) if depth == 1 else 3], key=lambda k: k.key)
        for i, k in enumerate(kids):
            rnd, last = seeded(k.key), len(base) - 1
            j = min(last, start + 1 + int((last - start) * (i + rnd.random()) / len(kids)))
            if j < 1:
                continue
            a, b = base[j - 1], base[j]
            v = (b[0] - a[0], b[1] - a[1], b[5] - a[5])
            l = math.sqrt(sum(c * c for c in v)) or 1
            pts = [b]
            self.extend(pts, self.turn(tuple(c / l for c in v), rnd.uniform(.4, 1.0), i * 2.4 + rnd.random()), length * rnd.uniform(.6, 1.2), 5,
                        rnd.uniform(-.8, .8), rnd.uniform(0, 6))
            if len(pts) > 1:
                self.add(k, pts, (.36 if depth == 1 else .26) + .16 * rnd.random(), sec)
                if k.kids:
                    self.twigs(k, pts, 1, length * .5, sec, depth + 1)

    def focus(self, sec, items):
        """Bitta bo‘lim: qirqquloqdek, poyaning har balandligidan navbat bilan ikki tomonga shox chiqadi."""
        n = len(items)
        first, last = 3, int(self.base / 4) - 10
        for i, it in enumerate(items):
            sign, r, count = (-1, 1)[i % 2], i // 2, (n + 1 - i % 2) // 2
            u = (r + .5) / max(1, count)
            row = int(first + (last - first) * u) + (1 if sign > 0 and n > 8 else 0)
            y = row * 4 + 2
            tx = self.cx + sign * self.w * (.13 + .075 * math.sin(math.pi * min(1, u * .9 + .15)) + (.02 if r % 2 else 0))
            y_end = min(self.base - 12, max(self.top * .5, y + 20 + 14 * u))
            rnd = seeded(it.key)
            for o in range(3):
                pts = self.cord(it, (0 if sign > 0 else math.pi), y_end, o, 3)
                x0, y0, _, d0, *_ = pts[-1]
                pts[-1] = (self.cx + sign * 1.5, y_end, 0, d0, 1, 0)
                for j in range(1, 13):
                    v = j / 12
                    s = 1.6 * (o - 1) * (1 - v)
                    x = self.cx + (tx - self.cx) * (v ** .8) + math.sin(v * 6 + i) * 1.2 * math.sin(v * 3.14)
                    pts.append((x, y_end + (y - y_end) * v ** 1.7 + s, 0, d0 + v * self.h * .3, 1, None))
                self.add(it, pts, (.42, .66, .42)[o], sec)
                if o == 1:
                    self.fern(it, pts[-12:], rnd, sec, sign)
            self.labels.append((tx + sign * 4, y, it.name, it.note, it.key, sec, 0, -sign, None))

    def fern(self, item, base, rnd, sec, sign):
        kids = sorted(item.kids[:amount(item.total)], key=lambda k: k.key)
        for i, k in enumerate(kids):
            x, y, _, d, _, _ = base[2 + int(8 * (i + .5) / len(kids))]
            side = 1 if i % 2 else -1
            size, pts = 5 + 7 * seeded(k.key).random(), []
            for j in range(5):
                v = j / 4
                pts.append((x + sign * size * .55 * v, y + side * size * (v - .3 * v * v), 0, d + size * v, 1, None))
            self.add(k, pts, .34, sec)

    def frame(self, t, opened, born, picked, live, surge=None, dim=0, source="wifi", vpn=None):
        """surge: internet ulanganidan beri o‘tgan soniya; dim: 0..1 internet yo‘q, daraxt so‘ngan."""
        w, h, cols, n = self.w, self.h, self.cols, self.cols * self.rows
        full, cx, top, half = self.full, self.cx, self.top, self.half
        mask, glow, tint, blend = [0] * n, [0.0] * n, [None] * n, [0] * n
        self.angle = time.monotonic() * SPIN      # kirish animatsiyasi bilan bir xil burchak
        beat = .5 + .5 * math.sin(t * 1.3)        # yurak urishi
        self.owner = owner = [None] * n
        sin, cos, amp = math.sin, math.cos, w * .006
        ca, sa, tilt, wide = cos(self.angle), sin(self.angle), self.TILT, w * .42
        sway = lambda x, y, f: (x + amp * f * (sin(t * .9 + y * .035) + .45 * sin(t * 1.9 + x * .06)), y + amp * .4 * f * sin(t * .8 + x * .05))
        open_to = opened * h * .55 - (h * .3 if t < 4 else -h * .3)
        exp, reach = math.exp, h * 1.15
        front = tail = 0
        if surge is not None:
            front = (surge - .9) / 2.6 * reach          # avval Wi-Fi ildizi, keyin butun daraxt
            tail = max(0, 1 - max(0, surge - 3.2) / 3.3)
        push = w * .030 * tail
        for pts, light, key, sec in self.lines:
            age = t - born.get(key, -99)
            show = len(pts) if age > 2.5 else max(1, int(len(pts) * age / 2.5) + 1)
            item = live.get(key)
            speed = 24
            if item is not None and item.load is not None:   # yuklama oshsa tola yorishadi, nur tezlashadi
                light = .18 + .7 * min(1, item.load)
                speed = 14 + 60 * item.load
            boost = 1.0 if key == picked or age < FRESH else 0
            phase = zlib.crc32(sec.encode()) % 63 * .1 + light * 21
            still = item is not None and item.load == 0
            px = py = None
            for x, y, flex, d, lum, deep in pts[:show]:
                if d > open_to:
                    break
                if deep is not None:                # tik o‘q atrofida aylanish; yaqini yorug‘, uzog‘i xira
                    rx = x - cx
                    x, far = cx + rx * ca + deep * sa, deep * ca - rx * sa
                    y += far * tilt
                    lum *= 1 + .62 * far / (wide if y < self.base else wide * .8) if d > h * .16 or d < 0 else 1 + .075 * far
                if flex:
                    x, y = sway(x, y, flex)
                crest = 0
                if surge is not None:
                    if key == "btn:" + source:          # nur ildizdan tanaga kiradi
                        z = (d + h * .34 - surge / .9 * h * .34) / (h * .07)
                        crest = exp(-z * z) + (.55 * tail if z < 0 else 0)
                    elif front > 0:
                        q = d if d > 0 else -d
                        z = q - front
                        if z < h * .1:
                            for back in (0, .30, .60):     # ketma-ket uchta to‘lqin
                                e = (z + back * h) / (h * .075)
                                if -3 < e < 3:
                                    crest += exp(-e * e) * (1 - back * .75)
                            if d > 0:
                                bow = push * min(1, flex + d / h * .35) * exp(-max(0, -z) / (h * .6))
                                x += bow * sin(z * 6.283 / (h * .30))
                                y += bow * .35 * sin(z * 6.283 / (h * .30) + 1.2)
                if px is not None:
                    wave = 0 if still else sin((d - t * speed) * 6.283 / (h * .7) + phase)
                    v = boost or light * lum + (.42 * wave ** 10 if wave > 0 else 0)
                    near = 1 - abs(d - h * .13) / (h * .46)
                    mixed = int(max(0, near) ** 1.2 * (MIXES - .01)) if near > 0 or sec == "btn" else -int(min(3, (d / h - .62) * 6)) if d > h * .62 else 0
                    if 0 <= d < h * .3 and not boost and abs(x - cx) < half * 3:      # poya ichidagi nur
                        v += (.05 + .12 * beat) * max(0, 1 - abs(d - h * .14) / (h * .15))
                    if dim:
                        v *= 1 - .62 * dim
                    hue = sec
                    if crest > .05:
                        v += crest * .75
                        if crest > .22:
                            hue, mixed = "vpn" if source == "vpn" else "wave", 0 if crest < .8 else 1
                    dx, dy = x - px, y - py
                    m = int(max(abs(dx), abs(dy))) + 1
                    dx /= m
                    dy /= m
                    for _ in range(m):
                        ix, iy = int(px), int(py)
                        if 0 <= ix < w and 0 <= iy < full:
                            c = (iy >> 2) * cols + (ix >> 1)
                            mask[c] |= BIT[iy & 3][ix & 1]
                            if v > glow[c]:
                                glow[c], tint[c], owner[c], blend[c] = v, hue, key, mixed
                        px += dx
                        py += dy
                px, py = x, y
            if px is not None and d > h * .3 and show == len(pts) and d <= open_to:      # tola uchidagi yulduzcha
                ix, iy = int(px), int(py)
                if 0 < ix < w and 0 < iy < full:
                    v = (.62 + .3 * sin(t * 1.7 + phase * 3 + d)) * (1 - .6 * dim) + (.3 if boost else 0)
                    for a, b in ((0, 0), (0, -1)):
                        c = (iy + b >> 2) * cols + (ix + a >> 1)
                        mask[c] |= BIT[iy + b & 3][ix + a & 1]
                        if v > glow[c]:
                            glow[c], tint[c], owner[c], blend[c] = v, sec, key, -3
        # ikki oqim daraxtni aylanib ko‘tariladi: oltin = protsessor, moviy = internet (tezligi haqiqiy yuklamadan)
        for n, (key, hue) in enumerate((("sys:cpu", "ring"), ("sys:net", "wave"))):
            item = live.get(key)
            load = item.load if item is not None and item.load else 0
            if not load or opened < 1.5:
                continue
            self.flow[n] += min(.2, max(0, t - self.flow_t)) * (.035 + .16 * min(1, load))
            for i in range(150):
                f = i / 150
                comet = (f * 3 - self.flow[n] * 3) % 1
                v = (.16 + .84 * max(0, comet - .55) / .45) * math.sin(f * math.pi) ** .5 * (.5 + .5 * min(1, load * 2)) * (1 - .6 * dim)
                a = f * 9.5 + n * math.pi + self.angle
                r = half * 2.2 + w * .40 * math.sin(f * 1.75) ** 1.6
                far = sin(a) * r
                x, y = cx + cos(a) * r, self.base - (self.base - h * .05) * f + far * tilt
                ix, iy = int(x), int(y)
                if 0 <= ix < w and 0 <= iy < h:
                    c = (iy >> 2) * cols + (ix >> 1)
                    if far > 0 or not mask[c]:           # orqadagi qismi daraxt ortida qoladi
                        v *= 1 + .4 * far / wide
                        mask[c] |= BIT[iy & 3][ix & 1]
                        if v > glow[c] or owner[c] is None:
                            glow[c], tint[c], blend[c] = v, hue, 0
        self.flow_t = t
        # yulduz changi va tanadan ko‘tarilayotgan uchqunlar (bular chiziq emas, faqat nur)
        for i in range(46):
            x, y = self.stars[i]
            c = (y >> 2) * cols + (x >> 1)
            if not mask[c]:
                mask[c], glow[c], tint[c], blend[c] = BIT[y & 3][x & 1], .12 + .3 * max(0, sin(t * .8 + i * 1.7)) ** 3, "sys", 2
        if opened > 1.5 or t > 6:
            for i in range(22):
                life = (t * (.035 + i % 5 * .008) + i * .618) % 1
                x = cx + (i * 53 % 100 / 50 - 1) * (half + life * w * .34) + sin(t * .7 + i) * 4
                y = self.base - life * self.base
                if 0 <= x < w and 0 <= y < full:
                    c = (int(y) >> 2) * cols + (int(x) >> 1)
                    mask[c] |= BIT[int(y) & 3][int(x) & 1]
                    v = math.sin(life * math.pi) * (.75 + .25 * sin(t * 3 + i))
                    if v > glow[c]:
                        glow[c], tint[c], blend[c] = v, "file", MIXES - 1
        # havoda tarqalayotgan halqalar
        if surge is not None and surge > 1:
            for i in range(3):
                age = surge - 1 - i * .55
                if 0 < age < 3.6:
                    rad, fade = age / 3.6, (1 - age / 3.6) ** 1.3
                    for a in range(0, 360, 2):
                        x = cx + cos(a * .017453) * rad * w * .56        # yer ustida tarqaladi
                        y = self.base + 5 + sin(a * .017453) * rad * w * .56 * tilt * 1.3
                        if 0 <= x < w and 0 <= y < h * .93:
                            c = (int(y) >> 2) * cols + (int(x) >> 1)
                            if owner[c] is None:
                                mask[c] |= BIT[int(y) & 3][int(x) & 1]
                                glow[c], tint[c], blend[c] = max(glow[c], .62 * fade), "vpn" if source == "vpn" else "wave", 0
        chars = [chr(0x2800 + m) if m else " " for m in mask]
        self.beats = getattr(self, "beats", -1) + 1
        if self.beats % 3 == 0:                          # fon sekin o‘zgaradi, har uchinchi kadrda yetarli
            self.back = self.halo(glow, t, dim)
        color = [SHADE[s][b][max(0, min(LEVELS - 1, int(g * (LEVELS - 1))))] if s else "" for s, g, b in zip(tint, glow, blend)]
        # yozuvlar: chiziqlar orasida o‘ziga joy ochadi
        whole = any(l[4].startswith("bolim:") for l in self.labels)
        for lx, ly, text, note, key, sec, flex, side, deep in self.labels:
            if opened < 1.1:
                break
            item = live.get(key) or self.info.get(key)
            if item:
                note = str(item.total) if whole else item.note
            x, y = (lx if deep is None else cx + (lx - cx) * ca + deep * sa), ly
            limit = cols if whole else int(cols / 2 - abs(lx - cx) / 2 - 1)
            fit = 24 if not side else min(24, cols / 2 - abs(lx - cx) / 2 - 1)
            most = 20 if not side else min(20, limit)
            if len(text) > most and not whole:
                text = text[:most - 1] + "…"
            rows = [(f"{text} {note}", len(text))] if whole or len(text) + len(note) + 1 <= fit else [(text, len(text)), (note[:limit], 0)]
            for i, (s, bold) in enumerate(rows):
                r = int(y / 4) + i - (len(rows) - 1)
                if not 1 <= r < self.rows or not s:
                    continue
                c0 = max(1, min(cols - len(s) - 1, int(x / 2 - len(s) * (side + 1) / 2)))
                for j, ch in enumerate(" " + s + " "):
                    c = r * cols + c0 - 1 + j
                    chars[c] = ch
                    color[c] = "\x1b[1m" + PALE if 0 < j <= bold else "\x1b[22m" + SHADE[sec][0][16]
                    owner[c] = key
        if vpn is not None and "vpn" in self.pads:
            if vpn["hops"] and self.sky:
                self.chain(t, vpn, chars, color)
            elif not vpn["hops"]:
                self.globe(t, vpn, chars, color)
        for key, (left, row, wide) in self.pads.items():
            item = live.get("btn:" + key)
            if item is None:
                continue
            level = .22 + .7 * item.load
            if item.total:                                   # buyruq bajarilmoqda
                level = .55 + .4 * sin(t * 7)
            icon = SHADE["btn"][3 if item.load else 0][int(level * (LEVELS - 1))]
            bits = tugmalar.ICONS[key]
            for y in range(3):
                for x in range(6):
                    m = 0
                    for a in range(4):
                        for b in range(2):
                            if bits[y * 4 + a][x * 2 + b] == "#":
                                m |= BIT[a][b]
                    c = (row + y) * cols + left + x
                    chars[c], color[c], owner[c] = chr(0x2800 + m) if m else " ", icon, None
            for y, (s, col) in enumerate(((item.name, "\x1b[1m" + PALE if item.load else SOFT), (item.note, "\x1b[22m" + SHADE["btn"][0][15 if item.load else 8]))):
                room = min(wide - 8, cols - left - 7)
                s = s if len(s) <= room else s[:room - 1] + "…"
                for x, ch in enumerate(" " + s + " "):
                    c = (row + y) * cols + left + 6 + x
                    chars[c], color[c] = ch, col
        out, half2 = [], (cols + 1) // 2
        for r in range(self.rows):
            line, last, ground, under = [], None, "", self.back[r * half2:(r + 1) * half2]
            for c in range(r * cols, (r + 1) * cols):
                if c - r * cols & 1 == 0 and under[c - r * cols >> 1] != ground:
                    ground = under[c - r * cols >> 1]
                    line.append(ground or "\x1b[49m")
                if chars[c] != " " and color[c] != last:
                    if last and last.startswith("\x1b[1m") and not color[c].startswith("\x1b[22"):
                        line.append("\x1b[22m")
                    last = color[c]
                    line.append(last)
                line.append(chars[c])
            out.append("".join(line) + "\x1b[22;49m")
        return out

    def globe(self, t, vpn, chars, color):
        """O‘ng yuqoridagi yer shari, tagida holat yozuvi va tugmaga tushayotgan signal."""
        cols, state = self.cols, vpn["state"]
        R = min(20, self.w * .115, self.h * .11)
        gx, gy = self.w - R * 1.28 - 3, R * 1.25 + 7
        far, home, age = vpn["far"], vpn["home"], time.monotonic() - vpn["since"]
        bits, best = {}, {}

        def put(x, y, v, hue):
            c = (int(y) >> 2) * cols + (int(x) >> 1)
            if 0 <= int(x) < self.w and 0 <= int(y) < self.full:
                bits[c] = bits.get(c, 0) | BIT[int(y) & 3][int(x) & 1]
                if v > best.get(c, (0,))[0]:
                    best[c] = v, hue

        for r in range(int((gy - R) / 4), int((gy + R) / 4) + 1):          # shar orqasini tozalaydi
            for c in range(int((gx - R) / 2), min(cols, int((gx + R) / 2) + 1)):
                if math.hypot(c * 2 + 1 - gx, r * 4 + 2 - gy) < R + 1:
                    chars[r * cols + c] = " "
        fade = min(1, vpn.get("shown", 9) / .8)
        for x, y, v, hue in globus.dots(t, home, far, state, age):
            put(gx + x * R * fade, gy + y * R * fade, v, hue)
        pad = self.pads["vpn"]
        x1, y1, y0 = pad[0] * 2 + 6, pad[1] * 4 - 3, gy + R + 16
        if state in ("Connected", "Connecting"):                            # signal globusdan tugmaga
            for i in range(90):
                f = i / 90
                run = (f - t * (.5 if state == "Connected" else .9)) % .2 / .2
                if run < .45:
                    x = gx + (x1 - gx) * f * f + math.sin(f * math.pi) * R * .9
                    put(min(self.w - 2, x), y0 + (y1 - y0) * f, .25 + .7 * (run / .45), "vpn")
        for c, m in bits.items():
            v, hue = best[c]
            old = ord(chars[c]) - 0x2800
            chars[c] = chr(0x2800 + (m | (old if 0 < old < 256 else 0)))
            color[c] = SHADE[hue][0][max(0, min(LEVELS - 1, int(v * (LEVELS - 1))))]
        name = far[1] if far else ""
        lines = {"Connected": ("signal: " + name if name else "ulangan", vpn["via"] + " orqali" if vpn["via"] else ""),
                 "Connecting": ("ulanmoqda" + "." * (int(t * 3) % 4), vpn["via"]),
                 "Disconnected": ("VPN uzilgan", home[1] if home else "")}.get(state, ("VPN javob bermayapti" if state == "" and age > 6 else "", ""))
        for i, s in enumerate(lines):
            s = clean(s)[:26]
            c0 = max(1, min(cols - len(s) - 1, int(gx / 2 - len(s) / 2)))
            r = int((gy + R * 1.1) / 4) + 1 + i
            for j, ch in enumerate(" " + s + " " if s else ""):
                c = r * cols + c0 - 1 + j
                chars[c], color[c] = ch, "\x1b[1m" + PALE if i == 0 else "\x1b[22m" + SHADE["vpn"][0][17]

    def halo(self, glow, t, dim):
        """Har katak foni: chiziqlar atrofidagi yumshoq nur va osmondagi shafaq."""
        cols, half = self.cols, (self.cols + 1) // 2
        g = []
        for r in range(self.rows):
            row = glow[r * cols:(r + 1) * cols] + [0]
            g += [a + b for a, b in zip(row[0:half * 2:2], row[1:half * 2:2])]
        n = half * self.rows
        for step in (1, 1, 2, half, half, half * 2):       # ketma-ket yumshatish: avval yon tomonga, keyin tik
            pad = [0] * step
            g = [(a + b + b + c) * .25 for a, b, c in zip((pad + g)[:n], g, g[step:] + pad)]
        lit, high = .95 * (1 - .7 * dim), int(self.h / 4 * .66)
        sky = []
        for x in range(half):
            k = x / half * 6.3
            w = math.sin(k * 1.1 + 1.6 * math.sin(k * .45 + t * .11) + t * .13)
            edge = min(1, (x + .5) / 9, (half - x - .5) / 9)      # oyna chetida silliq so‘nadi
            sky.append((edge * edge * (3 - 2 * edge) * (.12 + .88 * (.5 + .5 * w) ** 2 * (.8 + .2 * math.sin(k * 5 + t * .5))), int(1.5 + 1.49 * math.sin(k * .7 - t * .09)), .40 + .12 * math.sin(k * 1.7 + t * .2)))
        out, last = [], self.rows - 1
        for r in range(self.rows):
            band, base, u = max(0, min(5, int((r * 4 / self.base - .35) * 9))), r * half, r / high
            for x in range(half):
                v = int(11.9 * (1 - math.exp(-g[base + x] * lit)))
                a = 0
                if u < 1:
                    s, violet, peak = sky[x]
                    if s > .06:                             # parda: pasti keskin, tepasi so‘nib boradi
                        z = (u - peak) / (.24 if u > peak else .42)
                        a = int(11.9 * s * math.exp(-z * z) * (1 - .8 * dim))
                out.append(night(band, 11 if v > 11 else v, a, violet if a else 0) if v or a else "")
        return out

    def chain(self, t, vpn, chars, color):
        """Daraxt ustida ketma-ket uchta VPN: signal daraxtdan chiqib, har globusdan navbat bilan o‘tadi."""
        cols, hops, now = self.cols, vpn["hops"], time.monotonic()
        R = min(self.sky * .30, self.w * .105)
        gy = R + 3
        xs = [self.w * (i + .5) / len(hops) for i in range(len(hops))]
        bits, best = {}, {}

        def put(x, y, v, hue):
            if 0 <= int(x) < self.w and 0 <= int(y) < self.full:
                c = (int(y) >> 2) * cols + (int(x) >> 1)
                bits[c] = bits.get(c, 0) | BIT[int(y) & 3][int(x) & 1]
                if v > best.get(c, (0,))[0]:
                    best[c] = v, hue

        def flow(a, b, bend, on):
            """a dan b ga oqayotgan signal; hali ulanmagan qism xira nuqtalar bo‘lib turadi."""
            n = int(math.dist(a, b) * 1.4) + 8
            for i in range(n + 1):
                f = i / n
                run = (f - t * .7) % .34 / .34
                v = .25 + .75 * run ** 2 if on else .22 if i % 5 == 0 else 0
                if v:
                    put(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f - bend * math.sin(f * math.pi), v, "vpn")

        fade = min(1, vpn.get("shown", 9) / .8)
        flow((self.cx - 4, self.sky + 10), (xs[0] + R * .75, gy + R * .85), -3, hops[0]["ok"])
        for i in range(1, len(hops)):
            flow((xs[i - 1] + R + 2, gy), (xs[i] - R - 3, gy), 5, hops[i]["ok"])
        turn, home = True, vpn["home"]
        for i, h in enumerate(hops):
            state = "Connected" if h["ok"] else "Connecting" if turn else "Disconnected"
            for x, y, v, hue in globus.dots(t + i, home, h["far"], state, now - h["since"]):
                put(xs[i] + x * R * fade, gy + y * R * fade, v * (1 if h["ok"] or turn else .55), hue)
            turn, home = turn and h["ok"], h["far"] or home
            name = h["far"][1] if h["far"] else "ulangan" if h["ok"] else "ulanmoqda" + "." * (int(t * 3) % 4) if state == "Connecting" else "navbatda"
            for j, s in enumerate((f"{i + 1}. {h['name']}", clean(name))):
                s = s[:int(cols / len(hops)) - 3]
                c0, r = max(1, int(xs[i] / 2 - len(s) / 2)), int((gy + R) / 4) + 1 + j
                for k, ch in enumerate(" " + s + " "):
                    c = r * cols + c0 - 1 + k
                    chars[c], color[c] = ch, "\x1b[1m" + PALE if j == 0 else "\x1b[22m" + SHADE["vpn" if h["ok"] else "sys"][0][18 if h["ok"] else 11]
        for c, m in bits.items():
            old = ord(chars[c]) - 0x2800
            if chars[c] == " " or 0 < old < 256:
                chars[c] = chr(0x2800 + (m | (old if 0 < old < 256 else 0)))
                v, hue = best[c]
                color[c] = SHADE[hue][0][max(0, min(LEVELS - 1, int(v * (LEVELS - 1))))]

    def at(self, col, row):
        best, near = None, 9
        for r in range(max(0, row - 1), min(self.rows, row + 2)):
            for c in range(max(0, col - 2), min(self.cols, col + 3)):
                k = self.owner[r * self.cols + c]
                dist = (r - row) ** 2 * 4 + (c - col) ** 2
                if k and dist < near:
                    best, near = k, dist
        return best

    def pad(self, col, row):
        for key, (left, r, wide) in self.pads.items():
            if left - 1 <= col < left + wide - 1 and r - 1 <= row <= r + 1:
                return key

    def on_trunk(self, col, row):
        return self.top < row * 4 < self.h and abs(col * 2 - self.cx) < max(12, self.half * 2.2)


def describe(item):
    path = item.kind in ("papka", "fayl")
    name = clean(item.key.replace(HOME, "~", 1)) if path else item.name
    return f"{item.kind}  {name}" + (f"  {item.note}" if item.note else "")


def centre(text, cols, color):
    if len(text) > cols - 2:
        text = "…" + text[-(cols - 3):]
    return " " * ((cols - len(text)) // 2) + color + text


class App:
    def __init__(self):
        self.world, self.buttons = World(), tugmalar.Buttons()
        self.path, self.page, self.pages = [], 0, 1     # yo‘l: [bo‘lim, ichki kalit, ...]
        self.opened = 0
        self.picked, self.picked_at = None, -99
        self.dirty, self.vpn_at, self.last_open = True, -99, (None, -99)

    def toggle_vpn(self, t):
        tugmalar.VPN_OPEN = not tugmalar.VPN_OPEN
        self.vpn_at, self.dirty, self.picked = t, True, None
        self.buttons.wake.set()

    def go(self, path, t):
        self.path, self.page, self.picked, self.opened, self.dirty = path, 0, None, t, True
        folder = path[-1] if len(path) > 1 and path[0] == "file" else None
        self.world.folder = folder
        self.world.wake.set()

    def contents(self, data):
        """Ochilgan joydagi narsalar (None: joy yo‘qolgan)."""
        sections, inside = data
        items = sections[self.path[0]].kids
        if len(self.path) == 1:
            return items
        if self.path[0] == "file":
            if inside and inside[0] == self.path[-1]:
                return inside[1] if os.path.isdir(self.path[-1]) else None
            return []                              # hali o‘qilmoqda
        for key in self.path[1:]:
            found = next((i for i in items if i.key == key), None)
            if found is None:
                return None
            items = found.kids
        return items

    def click(self, tree, col, row, t):
        pad = tree.pad(col, row)
        if pad:
            self.picked, self.picked_at = "btn:" + pad, t
            self.buttons.press(pad)
            return
        key = tree.at(col, row)
        if self.path:
            if row == 0 or tree.on_trunk(col, row):
                self.go(self.path[:-1], t)
                return
            item = tree.info.get(key)
            top = {l[4] for l in tree.labels}
            if item and key in top and (item.kids or item.kind == "papka"):
                self.go(self.path + [key], t)
                return
        elif key and key.startswith("bolim:"):
            self.go([key[6:]], t)
            return
        item = tree.info.get(key)
        if item and item.kind in ("fayl", "ilova") and (self.path and key in top or key == self.picked):
            self.open_item(item, t)                 # nomi yozilgan fayl yoki ilova darhol, ingichka novdadagisi ikkinchi bosishda ochiladi
        elif key:
            self.picked, self.picked_at = key, t

    def open_item(self, item, t):
        path = item.key
        self.picked, self.picked_at = path, t
        if self.last_open[0] == path and t - self.last_open[1] < 2.5:      # ikki marta bosilsa ham bitta oyna ochiladi
            return
        self.last_open = path, t
        self.buttons.note = "ochilmoqda: " + (item.name if item.kind == "ilova" else clean(os.path.basename(path)))
        tell = lambda text: setattr(self.buttons, "note", text)
        if item.kind == "ilova":
            entry = path[len("ilova:"):]
            ochish.launch(next((p for p in (os.path.join(a, entry) for a in APPS[::-1]) if os.path.exists(p)), entry), item.name, tell)
        else:
            ochish.start(path, tell)

    def turn(self, step, t):
        new = max(0, min(self.pages - 1, self.page + step))
        if self.path and new != self.page:
            self.page, self.opened, self.dirty = new, t, True

    def run(self):
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        fd = sys.stdin.fileno()
        saved, write = termios.tcgetattr(fd), sys.stdout.write
        self.world.start()
        self.buttons.start()
        try:
            tty.setcbreak(fd)
            write("\x1b[?25l\x1b[2J\x1b[?1000h\x1b[?1006h")
            sys.stdout.flush()
            while self.world.data is None:
                time.sleep(.05)
            tree, seen, known, born, live, old = None, None, None, {}, {}, []
            start, news, news_at = time.monotonic(), "", -99
            online, net_at, surge_at, first, dim = connected(), 0, None, True, 0.0
            vpn_was, vpn_wave, had_sky = "", None, False
            while True:
                now = time.monotonic()
                t = now - start
                size = os.get_terminal_size()
                cols, rows = max(30, size.columns), max(12, size.lines - 2)
                data = self.world.data
                sky = tugmalar.VPN_OPEN and bool(self.buttons.vpn["hops"])       # uch qavatli VPN uchun daraxt tepasida joy
                if sky != had_sky:
                    had_sky, self.dirty = sky, True
                resized = tree is None or (tree.cols, tree.rows) != (cols, rows)
                if resized or self.dirty or data is not seen:
                    flow = (tree.flow, tree.flow_t) if tree else (None, 0)
                    items = self.contents(data) if self.path else None
                    while self.path and items is None:
                        self.go(self.path[:-1], t)
                        items = self.contents(data) if self.path else None
                    if self.path:
                        per = max(4, int((rows - (8 if rows >= 36 else 4 if rows >= 24 else 0)) * .61 / 2.9) * 2)
                        self.pages = max(1, math.ceil(len(items) / per))
                        self.page = min(self.page, self.pages - 1)
                        part = sorted(items[self.page * per:(self.page + 1) * per], key=lambda i: i.key)
                        tree = Tree(cols, rows, data[0], self.path[0], part, *flow)
                    else:
                        tree = Tree(cols, rows, data[0], None, None, *flow, sky=sky)
                    if data is not seen:
                        # yangi va yo‘qolgan narsalar
                        live = {}
                        stack = [i for s in data[0].values() for i in s.kids] + (data[1][1] if data[1] else [])
                        while stack:
                            i = stack.pop()
                            live[i.key] = i
                            stack += i.kids
                        for s in data[0].values():
                            live[s.key] = s
                        if known is not None:
                            for k, i in live.items():
                                if k not in known and i.kind in ("papka", "fayl", "paket", "ilova", "terminal"):
                                    recent = True
                                    if i.kind in ("papka", "fayl"):       # shunchaki ochilgan papka yangi emas
                                        try:
                                            recent = time.time() - os.lstat(k).st_ctime < 15
                                        except OSError:
                                            recent = False
                                    if recent:
                                        born[k], news, news_at = t, "+ " + describe(i), t
                            for k, i in known.items():
                                gone = i.kind in ("paket", "ilova", "terminal") or i.kind in ("papka", "fayl") and not os.path.lexists(k)
                                if k not in live and gone:
                                    news, news_at = "− " + describe(i), t
                        known = live
                        born = {k: b for k, b in born.items() if t - b < 60}
                    seen, self.dirty = data, False
                    if resized:
                        old = []
                        write("\x1b[2J")
                if self.picked and t - self.picked_at > 12:
                    self.picked = None
                for k, (on, state) in self.buttons.state.items():
                    live["btn:" + k] = Item("btn:" + k, time.strftime("%H:%M") if k == "clock" else tugmalar.NAMES[k], "tugma", total=int(k in self.buttons.busy), load=on, note=clean(state))
                if self.buttons.note:
                    news, news_at, self.buttons.note = clean(self.buttons.note), t, ""
                    self.picked = None
                # internet: ulanganda to‘lqin, uzilganda daraxt so‘nadi
                if t - net_at > .4:
                    net_at, was = t, online
                    online = connected()
                    if online != was:
                        surge_at = t if online else None
                        news, news_at, self.picked = "internet ulandi" if online else "internet uzildi", t, None
                if surge_at is None and first and online and t > 4.5:      # ochilganda bir marta
                    surge_at = t
                first = first and t <= 4.5
                dim += ((0 if online else 1) - dim) * (.10 if not online or surge_at is None or t - surge_at > 1.4 else 0)
                surge, source, vpn = t - surge_at if surge_at is not None and t - surge_at < 6.6 else None, "wifi", None
                if tugmalar.VPN_OPEN:                       # VPN ulanganda o‘z ildizidan binafsha to‘lqin
                    vpn = dict(self.buttons.vpn, shown=t - self.vpn_at)
                    if vpn["state"] != vpn_was:
                        if vpn["state"] == "Connected" and vpn_was == "Connecting":
                            vpn_wave = t
                            news, news_at, self.picked = f"VPN ulandi: {vpn['far'][1] if vpn['far'] else ''} ({vpn['via']})" if not vpn["hops"] else "3 VPN ustma-ust ishlayapti: " + " → ".join(h["far"][1] if h["far"] else h["name"] for h in vpn["hops"]), t, None
                        vpn_was = vpn["state"]
                    if vpn_wave is not None and t - vpn_wave < 6.6:
                        surge, source = t - vpn_wave, "vpn"
                lines = tree.frame(t, t - self.opened, born, self.picked, live, surge, dim if dim > .01 else 0, source, vpn)
                chosen = live.get(self.picked) or tree.info.get(self.picked)
                if self.path:
                    names = ["Daraxt", dict((l[0], l[1].capitalize()) for l in LAYOUT)[self.path[0]]]
                    names += [os.path.basename(k) if self.path[0] == "file" else live[k].name if k in live else k for k in self.path[1:]]
                    lines[0] = centre("‹ " + " › ".join(map(clean, names)), cols, PALE)
                    if vpn and vpn["hops"]:                 # bo‘lim ichida zanjir bitta qatorda ko‘rinadi
                        lines[1] = centre("   →   ".join(f"{h['name']} {h['far'][1] if h['far'] else '✓' if h['ok'] else '...'}" for h in vpn["hops"]), cols, SHADE["vpn"][0][18])
                if chosen:
                    hint = tugmalar.HINT.get(self.picked[4:]) if chosen.kind == "tugma" else None
                    note = centre(f"{chosen.name}  {hint}" if hint else describe(chosen) + ("   yana bosing: ochiladi" if chosen.kind in ("fayl", "ilova") else ""), cols, PALE)
                elif t - news_at < 12:
                    note = centre(news, cols, PALE)
                elif self.path and self.pages > 1:
                    note = centre(f"{self.page + 1}/{self.pages} sahifa: g‘ildirakni aylantiring", cols, SOFT)
                elif self.path:
                    note = centre("bo‘sh" if not tree.labels and t - self.opened > 2 else ({"file": "faylni", "app": "ilovani"}[self.path[0]] + " bosing: ochiladi   tanani bosing: orqaga" if self.path[0] in ("file", "app") else "orqaga: tanani bosing"), cols, SOFT)
                else:
                    note = centre("bo‘limni bosing", cols, SOFT)
                lines += [note, "" if "clock" in tree.pads else centre(time.strftime("%H:%M"), cols, "\x1b[38;2;150;240;160m")]
                write("\x1b[?2026h")
                for i, row in enumerate(lines):
                    if i >= len(old) or old[i] != row:
                        write(f"\x1b[{i + 1};1H\x1b[0m{row}\x1b[K")
                write("\x1b[?2026l")
                old = lines
                sys.stdout.flush()
                if select.select([fd], [], [], max(.01, 1 / FPS - (time.monotonic() - now)))[0]:
                    got = os.read(fd, 4096)
                    if not got:
                        break
                    if got.count(b"\x1b[24~") % 2:           # tmux Ctrl+Shift+Bo‘sh joyni shu belgiga aylantiradi
                        self.toggle_vpn(t)
                    for b, x, y in re.findall(rb"\x1b\[<(\d+);(\d+);(\d+)M", got):
                        if b == b"0":
                            self.click(tree, int(x) - 1, int(y) - 1, t)
                        elif b == b"2":
                            pad = tree.pad(int(x) - 1, int(y) - 1)
                            if pad:
                                self.buttons.press(pad, panel=True)
                        elif b in (b"64", b"65"):
                            pad = tree.pad(int(x) - 1, int(y) - 1)
                            if pad:
                                self.picked, self.picked_at = "btn:" + pad, t
                                self.buttons.press(pad, step=1 if b == b"64" else -1)
                            else:
                                self.turn(1 if b == b"65" else -1, t)
                        if self.dirty:
                            break
        except (BrokenPipeError, OSError):
            pass
        finally:
            try:
                write("\x1b[?1000l\x1b[?1006l\x1b[0m\x1b[?25h")
                sys.stdout.flush()
            except (BrokenPipeError, OSError):
                pass
            termios.tcsetattr(fd, termios.TCSADRAIN, saved)


if __name__ == "__main__":
    App().run()
