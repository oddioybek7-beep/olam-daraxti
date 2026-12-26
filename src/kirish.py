#!/usr/bin/env python3
"""-a34 kirish animatsiyasi: shu terminalning o‘zida daraxt ildizdan o‘sadi, keyin oynalar ikki yonga ochiladi.

Oynalar tmux ichida shu payt tayyorlanadi; istalgan tugma animatsiyani o‘tkazib yuboradi.
"""
import math, os, random, re, select, subprocess, sys, termios, threading, time, tty

import daraxt as D

HERE = os.path.dirname(os.path.abspath(__file__))
TMUX = ["tmux", "-L", "olam-daraxti", "-f", HERE + "/tmux.conf"]
WINDOWS = "/org/gnome/Terminal/window"
GROW, OPEN = 2.6, .75        # o‘sish va oynalar ochilishi, soniya
TITLE = "O L A M   D A R A X T I"
BACK = "\x1b[48;2;4;10;7m"


def gdbus(path, method, *args):
    try:
        return subprocess.run(["gdbus", "call", "--session", "-d", "org.gnome.Terminal", "-o", path, "-m", "org.gtk.Actions." + method, *args],
                              capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def fullscreen():
    """GNOME Terminal oynasini to‘liq ekran qiladi; o‘zgartirilgan oyna manzilini qaytaradi (chiqishda asliga qaytadi)."""
    if not os.environ.get("GNOME_TERMINAL_SCREEN"):
        return None
    try:
        tree = subprocess.run(["gdbus", "introspect", "--session", "-d", "org.gnome.Terminal", "-o", WINDOWS], capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    before = os.get_terminal_size(1)
    for n in sorted(map(int, re.findall(r"node (\d+)", tree)), reverse=True):
        path = f"{WINDOWS}/{n}"
        if "<false>" not in gdbus(path, "Describe", "fullscreen"):      # allaqachon to‘liq ekranda
            continue
        gdbus(path, "Activate", "enter-fullscreen", "[]", "{}")
        end = time.monotonic() + 2      # oyna kattalashishi bir soniyadan oshishi mumkin
        while time.monotonic() < end:
            time.sleep(.04)
            if os.get_terminal_size(1) != before:                      # aynan shu oyna kattalashdi
                time.sleep(.12)
                return path
        gdbus(path, "Activate", "leave-fullscreen", "[]", "{}")
    return None


def place(cols):
    """Daraxt oynasining kengligi va chap cheti: animatsiya aynan o‘sha joyda chiziladi."""
    try:
        out = subprocess.run([*TMUX, "list-panes", "-t", "=daraxt", "-F", "#{pane_left} #{pane_width} #{window_width} #{pane_start_command}"],
                             capture_output=True, text=True, timeout=2).stdout
        left, width, whole = next(map(int, l.split()[:3]) for l in out.splitlines() if "daraxt.py" in l)
        return round(left * cols / whole), round(width * cols / whole)
    except (OSError, StopIteration, ValueError, subprocess.TimeoutExpired):
        return round(cols * .32), round(cols * .37)


def ease(v):
    v = max(0, min(1, v))
    return v * v * (3 - 2 * v)


def play():
    cols, rows = os.get_terminal_size(1)
    if cols < 60 or rows < 24:
        return
    left, width = place(cols)
    files, _ = D.scan_dir(D.HOME, 2, 200)
    kids = dict(term=D.scan_terminals(), file=files, app=D.scan_apps(), pack=D.scan_packages(), sys=D.System().scan())
    sections = {k: D.Item("bolim:" + k, name, "bo‘lim", kids[k]) for k, name, *_ in D.LAYOUT}
    tree = D.Tree(width, rows - 3, sections)
    tree.labels = []
    dust = random.Random(3)
    dust = [(dust.randrange(cols), dust.randrange(rows), dust.random() * 6) for _ in range(cols // 3)]
    fd, old = sys.stdin.fileno(), termios.tcgetattr(sys.stdin)
    write = sys.stdout.write
    try:
        tty.setcbreak(fd)
        write("\x1b[?1049h\x1b[?25l" + BACK + "\x1b[2J")
        start = time.monotonic()
        while True:
            t = time.monotonic() - start
            if t > GROW + OPEN or select.select([fd], [], [], 0)[0]:
                break
            grown = ease(t / GROW)
            # frame(): ochilish chegarasi balandlikning .55 qismi bilan o‘lchanadi, ildiz -.3 dan boshlanadi
            lines = tree.frame(t, (grown * 1.5) / .55, {}, None, {}, None, 0)
            wing = ease((t - GROW) / OPEN)
            shown = int(len(TITLE) * ease((t - .7) / 1.3))
            bars = {}
            if wing > 0:                                   # oynalar daraxtdan ikki yonga ochiladi
                bars[max(0, left - 1)] = bars[min(cols - 1, left + width)] = 1
            screen = ["\x1b[?2026h"]
            for r in range(rows):
                body = lines[r - 1] if 1 <= r <= len(lines) else ""
                screen.append(f"\x1b[{r + 1};1H\x1b[0m{BACK}\x1b[K\x1b[{r + 1};{left + 1}H{body.replace(chr(27) + '[49m', BACK).replace(chr(27) + '[22;49m', BACK)}")
            for x, y, p in dust:
                if not left - 1 <= x <= left + width:
                    v = .10 + .34 * max(0, math.sin(t * 2 + p)) ** 2 * grown
                    screen.append(f"\x1b[{y + 1};{x + 1}H{BACK}\x1b[38;2;{int(120 * v + 4)};{int(235 * v + 10)};{int(190 * v + 7)}m·")
            tall = int(rows * wing / 2 + .5)
            for x in bars:
                for y in range(max(0, rows // 2 - tall), min(rows, rows // 2 + tall)):
                    screen.append(f"\x1b[{y + 1};{x + 1}H{BACK}\x1b[38;2;40;130;75m│")
            for a, b, sign in ((0, left - 1, -1), (left + width + 1, cols, 1)):    # yon terminallar orasidagi chiziq
                n = int((b - a) * wing)
                if n > 0:
                    screen.append(f"\x1b[{rows // 2 + 1};{(b - n if sign < 0 else a) + 1}H{BACK}\x1b[38;2;40;130;75m" + "─" * n)
            if shown:
                fade = 1 - wing
                c = [int(p + (q - p) * fade) for p, q in zip((4, 10, 7), (222, 255, 206))]
                screen.append(f"\x1b[{rows - 1};{left + (width - len(TITLE)) // 2 + 1}H{BACK}\x1b[1;38;2;{c[0]};{c[1]};{c[2]}m{TITLE[:shown]}\x1b[22m")
            screen.append("\x1b[?2026l")
            write("".join(screen))
            sys.stdout.flush()
            time.sleep(max(.005, .045 - (time.monotonic() - start - t)))
    finally:
        termios.tcsetattr(fd, termios.TCSAFLUSH, old)


def main():
    window = fullscreen()
    ready = threading.Thread(target=lambda: subprocess.run([HERE + "/daraxt", "--faqat-tayyorla"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL))
    ready.start()
    try:
        play()
    except KeyboardInterrupt:
        pass
    except Exception as e:                       # animatsiya chiqmasa ham terminal ochilishi kerak
        sys.stderr.write(f"animatsiya: {e}\n")
    ready.join()
    try:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("TMUX", "CLAUDE"))}
        subprocess.run([*TMUX, "attach", "-t", "=daraxt"], env=env)
    finally:
        sys.stdout.write("\x1b[0m\x1b[?1049l\x1b[?25h")
        sys.stdout.flush()
        if window:
            gdbus(window, "Activate", "leave-fullscreen", "[]", "{}")


if __name__ == "__main__":
    main()
