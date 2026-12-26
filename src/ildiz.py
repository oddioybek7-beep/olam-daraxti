#!/usr/bin/env python3
"""Root terminaliga kirish ekrani: uchburchak ichida undov belgisi, tagida parol joyi.

Parol faqat tizimning o‘z sudo dasturiga beriladi: faylga, buyruq qatoriga yoki
muhit o‘zgaruvchisiga yozilmaydi va tekshirilgach xotiradagi nusxasi tozalanadi.
"""
import math, os, re, select, signal, subprocess, sys, termios, threading, time, tty

SUDO = "/usr/bin/sudo"      # aniq yo‘l: PATH orqali almashtirib bo‘lmaydi
FPS = 15
BIT = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))
AMBER, RED, GREEN, GREY = (255, 186, 60), (255, 84, 64), (96, 230, 130), (120, 120, 104)
mix = lambda a, b, f: tuple(a[i] + (b[i] - a[i]) * max(0, min(1, f)) for i in range(3))
rgb = lambda c: "\x1b[38;2;%d;%d;%dm" % tuple(max(0, min(255, round(v))) for v in c)


class Gate:
    def __init__(self):
        self.secret, self.count = bytearray(), 0
        self.message, self.message_at, self.wrong_at = "", -99, -99
        self.checking, self.result, self.focused = False, None, True
        self.start, self.open_at, self.tail = time.monotonic(), None, b""

    def wipe(self):
        for i in range(len(self.secret)):
            self.secret[i] = 0
        self.secret, self.count = bytearray(), 0

    def key(self, data, t):
        """Klaviatura. True: parol yuborildi."""
        data, self.tail = self.tail + data, b""
        if b"\x1b[I" in data:
            self.focused = True
        if b"\x1b[O" in data:
            self.focused = False
        data = re.sub(rb"\x1b(\[[0-9;<?]*[ -/]*[@-~]|O.)", b"", data)      # strelka va boshqa maxsus tugmalar
        cut = data.rfind(b"\x1b")
        if cut >= 0 and len(data) - cut < 12 and data[cut:cut + 2] in (b"\x1b", b"\x1b[", b"\x1bO"):
            data, self.tail = data[:cut], data[cut:] if len(data) - cut > 1 else b""
        for b in data:
            if self.checking or self.open_at is not None:
                break
            if b in (10, 13):
                if self.secret:
                    return True
            elif b in (8, 127):
                while self.secret and self.secret[-1] & 0xC0 == 0x80:
                    self.secret.pop()
                if self.secret:
                    self.secret.pop()
            elif b in (3, 21, 27):
                self.wipe()
            elif b >= 32 and len(self.secret) < 512:
                self.secret.append(b)
        self.count = sum(1 for b in self.secret if b & 0xC0 != 0x80)
        return False

    def check(self):
        """sudo parolni tekshiradi; natija shu terminal uchun qisqa vaqt eslab qolinadi."""
        try:
            p = subprocess.Popen([SUDO, "-S", "-v", "-p", ""], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                 env=dict(os.environ, LC_ALL="C"))
            line = self.secret + b"\n"
            try:
                _, err = p.communicate(line, timeout=40)
            except subprocess.TimeoutExpired:
                p.kill()
                p.communicate()
                self.result = "sudo javob bermadi"
                return
            finally:
                for i in range(len(line)):
                    line[i] = 0
            err = err.decode("utf-8", "replace")
            if p.returncode == 0:
                self.result = ""
            elif "not in the sudoers" in err or "may not run" in err:
                self.result = "bu foydalanuvchiga root ruxsati yo‘q"
            elif "try again" in err or "incorrect" in err or "no password" in err:
                self.result = "parol noto‘g‘ri"
            else:
                self.result = "sudo xatosi: " + "".join(c for c in (err.strip().splitlines() or ["noma’lum"])[-1] if c.isprintable())[:40]
        except OSError as e:
            self.result = f"sudo ishga tushmadi: {e.strerror}"
        finally:
            self.wipe()

    def draw(self, cols, rows, t):
        opened = 0 if self.open_at is None else min(1, (t - self.open_at) / .7)
        hurt = max(0, 1 - (t - self.wrong_at) / 1.2)
        base = mix(mix(AMBER, RED, hurt * 1.4), GREEN, opened)
        cells = [[" "] * cols for _ in range(rows)]
        paint = [[""] * cols for _ in range(rows)]
        tall = max(5, min(rows - 9, int(cols * .42), 17))          # uchburchak balandligi, qatorlarda
        total = tall + 7
        y0 = max(0, (rows - total) // 2)
        shake = math.sin(t * 42) * 5 * hurt
        cx, H = cols + shake, tall * 4 - 2
        half = H * .60
        # uchburchak: qirralargacha masofa bo‘yicha, burchaklari yumaloq
        A, B, C = (0, 5), (half - 4, H - 5), (-half + 4, H - 5)

        def dist(px, py):
            best, inside = 1e9, True
            for (ax, ay), (bx, by) in ((A, B), (B, C), (C, A)):
                ex, ey, wx, wy = bx - ax, by - ay, px - ax, py - ay
                k = max(0, min(1, (wx * ex + wy * ey) / (ex * ex + ey * ey)))
                best = min(best, math.hypot(wx - ex * k, wy - ey * k))
                inside = inside and ex * wy - ey * wx >= 0
            return -best if inside else best

        beat = .5 + .5 * math.sin(t * (9 if self.checking else 2.2))
        grow = min(1, t / 1.1)
        bar_w, bar_top, bar_end, dot_y = max(1.6, H * .050), H * .34, H * .66, H * .79
        for r in range(tall):
            for c in range(cols):
                m, level = 0, 0
                for a in range(4):
                    for b in range(2):
                        x, y = c * 2 + b + .5 - cx, r * 4 + a + .5
                        if abs(x) > half + 4:
                            continue
                        d = dist(x, y)
                        v = 0
                        if 1.6 < d < 4.4:                        # yorug‘ hoshiya, ustida nur aylanadi
                            ang = (math.atan2(x, H * .62 - y) / 6.283 - t * (.9 if self.checking else .16)) % 1
                            v = .52 + .16 * beat + .40 * max(0, 1 - ang * 4) if (math.atan2(x, H * .62 - y) / 6.283) % 1 <= grow else 0
                        elif -1.2 < d < -.2 and grow == 1:       # ichki ingichka chiziq
                            v = .24
                        else:
                            f = (y - bar_top) / (bar_end - bar_top)
                            if 0 <= f <= 1 and abs(x) < bar_w * (1.35 - .65 * f) or math.hypot(x, y - dot_y) < bar_w * 1.15:
                                v = (.78 + .22 * beat) * min(1, max(0, t - .7) * 2)
                        if v > 0:
                            m |= BIT[a][b]
                            level = max(level, v)
                if m:
                    cells[y0 + r][c] = chr(0x2800 + m)
                    paint[y0 + r][c] = rgb(mix((10, 14, 8), mix(base, (255, 250, 220), max(0, level - .7)), level * 1.15))

        def text(r, s, color, x=None):
            r += y0 + tall
            x = (cols - len(s)) // 2 if x is None else x
            if 0 <= r < rows:
                for i, ch in enumerate(s):
                    if 0 <= x + i < cols:
                        cells[r][x + i], paint[r][x + i] = ch, color

        text(1, "R O O T", "\x1b[1m" + rgb(mix(base, (255, 255, 255), .45)))
        text(2, "butun tizimga to‘liq ruxsat", "\x1b[22m" + rgb(GREY))
        # parol joyi: burchaklari yumaloq hoshiya, ichida nuqtalar
        wide = max(14, min(34, cols - 6))
        left = (cols - wide) // 2 + round(shake / 2)
        edge = rgb(mix((70, 58, 26), base, .9 if self.focused or hurt or opened else .25))
        text(4, "╭" + "─" * (wide - 2) + "╮", "\x1b[22m" + edge, left)
        text(5, "│" + " " * (wide - 2) + "│", "\x1b[22m" + edge, left)
        text(6, "╰" + "─" * (wide - 2) + "╯", "\x1b[22m" + edge, left)
        room = wide - 6
        if opened:
            text(5, "ruxsat berildi", rgb(GREEN))
        elif self.checking:
            text(5, "".join("●" if (i - int(t * 12)) % 6 < 3 else "·" for i in range(min(room, 12))), rgb(base))
        else:
            if self.count:
                text(5, "●" * min(self.count, room), rgb(mix(base, (255, 255, 255), .3)), left + 3)
            else:
                text(5, "parolni yozing" if self.focused else "bu yerni bosing", rgb(GREY), left + 5)
            if self.focused and t % 1.1 < .65:
                text(5, "▏", rgb((255, 240, 200)), left + 3 + min(self.count, room))
        if t - self.message_at < 5:
            text(7, self.message[:cols - 2], rgb(RED))
        else:
            text(7, "tekshirilmoqda…" if self.checking else "Enter: kirish" if self.count and not opened else "", rgb(GREY))
        out = []
        for r in range(rows):
            line, last = [], None
            for ch, p in zip(cells[r], paint[r]):
                if ch != " " and p != last:
                    line.append(p)
                    last = p
                line.append(ch)
            out.append("".join(line).rstrip())
        return out

    def ask(self, fd):
        """Parol to‘g‘ri kelguncha kirish ekranini ko‘rsatadi."""
        write, old = sys.stdout.write, []
        size0, worker = None, None
        saved = termios.tcgetattr(fd)
        termios.tcflush(fd, termios.TCIFLUSH)
        try:
            tty.setraw(fd, termios.TCSANOW)
            write("\x1b[?25l\x1b[2J\x1b[3J\x1b[?1004h")
            while True:
                now = time.monotonic()
                t = now - self.start
                size = os.get_terminal_size()
                if size != size0:
                    old, size0 = [], size
                    write("\x1b[2J")
                lines = self.draw(max(20, size.columns), max(12, size.lines), t)
                write("\x1b[?2026h")
                for i, row in enumerate(lines[:size.lines]):
                    if i >= len(old) or old[i] != row:
                        write(f"\x1b[{i + 1};1H\x1b[0m{row}\x1b[0m\x1b[K")
                write("\x1b[?2026l")
                sys.stdout.flush()
                old = lines
                if self.open_at is not None and t - self.open_at > .9:
                    return
                if self.checking and self.result is not None and not worker.is_alive():
                    self.checking = False
                    if self.result:
                        self.message, self.message_at, self.wrong_at = self.result, t, t
                    else:
                        self.open_at = t
                    self.result = None
                if select.select([fd], [], [], 1 / FPS)[0]:
                    got = os.read(fd, 1024)
                    if not got:
                        sys.exit(0)
                    if self.key(got, t):
                        self.checking, self.result, self.message_at = True, None, -99
                        worker = threading.Thread(target=self.check, daemon=True)
                        worker.start()
        finally:
            self.wipe()
            write("\x1b[?1004l\x1b[0m\x1b[2J\x1b[H\x1b[?25h")
            sys.stdout.flush()
            termios.tcsetattr(fd, termios.TCSAFLUSH, saved)


def main():
    signal.signal(signal.SIGINT, lambda *_: None)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    fd = sys.stdin.fileno()
    while True:
        subprocess.call([SUDO, "-k"], stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)      # chiqilgach eshik yana qulflanadi
        Gate().ask(fd)
        subprocess.call([SUDO, "-i"])


if __name__ == "__main__":
    try:
        main()
    except (BrokenPipeError, OSError):
        pass
