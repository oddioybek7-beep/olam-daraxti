"""VPN globusi: tizimdagi haqiqiy shahar koordinatalaridan chizilgan yer shari."""
import math, os, re

ZONES, NAMES = "/usr/share/zoneinfo/zone.tab", "/usr/share/zoneinfo/iso3166.tab"
UZ = dict(AL="Albaniya", AR="Argentina", AT="Avstriya", AU="Avstraliya", BE="Belgiya", BG="Bolgariya", BR="Braziliya", CA="Kanada", CH="Shveysariya",
          CL="Chili", CO="Kolumbiya", CY="Kipr", CZ="Chexiya", DE="Germaniya", DK="Daniya", EE="Estoniya", ES="Ispaniya", FI="Finlyandiya", FR="Fransiya",
          GB="Buyuk Britaniya", GR="Gretsiya", HK="Gonkong", HR="Xorvatiya", HU="Vengriya", ID="Indoneziya", IE="Irlandiya", IL="Isroil", IT="Italiya",
          JP="Yaponiya", KZ="Qozog‘iston", LV="Latviya", MX="Meksika", MY="Malayziya", NG="Nigeriya", NL="Niderlandiya", NO="Norvegiya", NZ="Yangi Zelandiya",
          PE="Peru", PH="Filippin", PL="Polsha", PT="Portugaliya", RO="Ruminiya", RS="Serbiya", RU="Rossiya", SE="Shvetsiya", SG="Singapur", SI="Sloveniya",
          SK="Slovakiya", TH="Tailand", TR="Turkiya", UA="Ukraina", US="AQSH", UZ="O‘zbekiston", ZA="Janubiy Afrika")
ENGLISH = {}     # kod -> inglizcha nom (o‘zbekchasi yo‘q davlatlar uchun)


def load():
    cities, spots = [], {}

    def degrees(s):
        d = s[1:]
        k = 2 if len(d) in (4, 6) else 3
        v = int(d[:k]) + int(d[k:k + 2]) / 60
        return math.radians(-v if s[0] == "-" else v)

    try:
        with open(ZONES, encoding="utf-8") as f:
            for line in f:
                if not line.startswith("#"):
                    code, pos, zone = line.rstrip("\n").split("\t")[:3]
                    m = re.fullmatch(r"([+-]\d+)([+-]\d+)", pos)
                    p = degrees(m[1]), degrees(m[2])
                    cities.append(p)
                    spots.setdefault(code, []).append((zone.split("/")[-1].replace("_", " ").lower(), p))
        with open(NAMES, encoding="utf-8") as f:
            for line in f:
                if not line.startswith("#"):
                    code, name = line.rstrip("\n").split("\t")[:2]
                    ENGLISH[code] = name
    except (OSError, ValueError, TypeError):
        pass
    return cities, spots


CITIES, SPOTS = load()


def named(text):
    """mullvad status matnidagi "Uzbekistan, Tashkent" dan joyni topadi (VPN o‘chiqligida haqiqiy joy)."""
    seen = re.search(r"Visible location:\s*([^,.\n]+)(?:, ([^.\n]+))?", text)
    code = next((c for c, n in ENGLISH.items() if seen and n.lower() == seen[1].strip().lower()), None)
    return spot(code, (seen[2] or "").strip()) if code else None


def spot(code, city="", country=""):
    if code == "T1":                       # Cloudflare Tor chiqish tugunini shunday belgilaydi
        return code, "Tor tarmog‘i", "", None
    here = SPOTS.get(code)
    pos = next((p for n, p in here if n == city.lower()), here[-1 if code == "UZ" else 0][1]) if here else None
    return code, UZ.get(code) or country or ENGLISH.get(code, code or ""), city, pos


def here():
    """Turgan joy soat mintaqasidan olinadi (internetga so‘rov yuborilmaydi)."""
    try:
        zone = os.path.realpath("/etc/localtime").split("zoneinfo/")[1]
        with open(ZONES, encoding="utf-8") as f:
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) > 2 and p[2] == zone:
                    return spot(p[0], zone.split("/")[-1].replace("_", " "))
    except (OSError, IndexError):
        pass


def vector(p):
    la, lo = p
    return math.cos(la) * math.sin(lo), math.sin(la), math.cos(la) * math.cos(lo)


def slerp(a, b, f):
    dot = max(-1, min(1, sum(x * y for x, y in zip(a, b))))
    w = math.acos(dot)
    if w < .01:
        return a
    s = math.sin(w)
    return tuple((x * math.sin((1 - f) * w) + y * math.sin(f * w)) / s for x, y in zip(a, b))


def dots(t, home, far, state, age):
    """Nuqtalar: (x, y, yorug‘lik, rang), birlik shar ichida; y pastga qaragan."""
    a = vector(home[3]) if home and home[3] else None
    b = vector(far[3]) if far and far[3] else None
    if a and b:
        m = slerp(a, b, .5)
        lat, lon = math.asin(max(-1, min(1, m[1]))) * .8, math.atan2(m[0], m[2])
        lon += .22 * math.sin(t * .5)
        apart = math.acos(max(-1, min(1, sum(x * y for x, y in zip(a, b)))))
        near = 1 + (max(1, min(2.1, 1.25 / max(.1, math.sin(min(1.57, apart / 2)) * 2))) - 1) * min(1, age / 1.5)      # yaqin davlatlar kattalashadi
    else:
        lat, lon, near = .35, t * .35, 1
        if a and state == "Connecting":
            lat, lon = home[3][0] * .8, home[3][1] + .3 * math.sin(t * .6)
    sl, cl, sp, cp = math.sin(lon), math.cos(lon), math.sin(lat), math.cos(lat)

    def view(v, r=1.0):
        x, y, z = v
        x, z = x * cl - z * sl, x * sl + z * cl
        y, z = y * cp - z * sp, y * sp + z * cp
        r *= near
        return (x * r, -y * r, z) if math.hypot(x, y) * r < (1.16 if r > near else .97) else (0, 0, -9)

    for i in range(120):                            # shar cheti
        k = i / 120 * 6.283
        yield math.cos(k), math.sin(k), .34, "vpn"
    for step in range(-2, 3):                       # kengliklar
        la = step * .5236
        for i in range(72):
            x, y, z = view(vector((la, i / 72 * 6.283)))
            if z > 0:
                yield x, y, .08 + .05 * z, "sys"
    for p in CITIES:
        x, y, z = view(vector(p))
        if z > 0:
            yield x, y, (.20 if b else .34) + (.16 if b else .34) * z, "app"
    if a:
        x, y, z = view(a)
        if z > -.1:
            for dx, dy in ((0, 0), (.05, 0), (0, .05), (.05, .05)):
                yield x + dx, y + dy, .95, "file"
            if state == "Connecting" and not b:     # davlat hali noma’lum: atrofga signal yuboriladi
                for ring in range(3):
                    r = (t * .5 + ring / 3) % 1
                    for i in range(36):
                        k = i / 36 * 6.283
                        if math.hypot(x + math.cos(k) * r * .8, y + math.sin(k) * r * .8) < .97:
                            yield x + math.cos(k) * r * .8, y + math.sin(k) * r * .8, (1 - r) * .9, "vpn"
    if a and b:
        live = state == "Connected"
        for i in range(61):                         # yoy va undagi signal
            f = i / 60
            if not live and f > (age * .7) % 1.25:
                break
            x, y, z = view(slerp(a, b, f), 1 + .22 * math.sin(f * math.pi))
            if z > -.15:
                run = (f + t * .55) % .25 / .25 if live else (f - t * .8) % .25 / .25      # ulangach: davlatdan bizga
                yield x, y, .35 + .65 * (1 - min(run, 1 - run) * 2) ** 3, "vpn"
        x, y, z = view(b)
        if z > -.1:
            for ring in range(2):                   # signal halqasi
                r = ((t * .6 + ring * .5) % 1)
                for i in range(20):
                    k = i / 20 * 6.283
                    yield x + math.cos(k) * r * .34, y + math.sin(k) * r * .34, (1 - r) * .9, "vpn"
            for dx, dy in ((0, 0), (.05, 0), (0, .05), (.05, .05)):
                yield x + dx, y + dy, 1, "vpn"
