#!/usr/bin/python3 -I
"""VPN panel supervisor: runs exactly one VPN and watches that it really works."""
import json, os, pwd, re, signal, subprocess, sys, time, urllib.request

# Riseup travels inside WARP, so it cannot replace a dead WARP: Tor comes first.
ORDER = ["warp", "tor", "riseup"]
# Three VPNs at once, each inside the previous one: WARP, then Riseup, then Tor.
CHAIN = "uchlik"
LAYERS = ["warp", "riseup", "tor"]
COUNTRIES = ["fr", "nl", "ca", "us"]
MODES = ["auto", *ORDER, *(f"riseup-{c}" for c in COUNTRIES), CHAIN]
LIB = "/usr/local/lib/vpn-panel"
ETC = "/etc/vpn-panel"
STATE = "/var/lib/vpn-panel"
RUN = "/run/vpn-panel"
TUN = "vpnpanel0"
RISEUP_DEV = "vpnriseup0"
SOCKS_PORT = {"warp": 9251, "tor": 9250, "riseup": 9252}
WARP_SERVER = "162.159.198.2"
PROBE_URL = "https://www.cloudflare.com/cdn-cgi/trace"
# By address: the name would have to be resolved through the layer that is still starting.
HOP_URL = "https://1.1.1.1/cdn-cgi/trace"
GEOIP = "/usr/share/tor/geoip"
READY_TIMEOUT = {"warp": 40, "riseup": 45, "tor": 240, CHAIN: 240}
PROBE_EVERY, MAX_FAILS = 15, 3


def order_for(mode):
    """Auto may switch VPNs; an explicit choice is never silently replaced."""
    if mode == "auto":
        return list(ORDER)
    if mode in MODES:
        return [mode]
    raise ValueError(f"unknown VPN: {mode}")


def base(kind):
    """riseup-nl is Riseup with a fixed country."""
    return kind.split("-")[0]


def exit_country(ip, path=None):
    """Country of a Tor exit from Tor's own offline table; "" when unknown."""
    try:
        a, b, c, d = map(int, ip.split("."))
        n = a << 24 | b << 16 | c << 8 | d
        with open(path or GEOIP) as f:
            for line in f:
                if line[0] == "#":
                    continue
                lo, hi, cc = line.strip().split(",")
                if int(lo) <= n <= int(hi):
                    return cc if cc.isalpha() else ""
    except (OSError, ValueError):
        pass
    return ""


def parse_trace(text):
    d = dict(l.split("=", 1) for l in text.splitlines() if "=" in l)
    return {"ip": d["ip"], "loc": d.get("loc", ""), "warp": d.get("warp", "off")} if d.get("ip") else None


def singbox_config(kind, inbound):
    cfg = {
        "log": {"level": "warn", "timestamp": False},
        "dns": {"servers": [{"type": "https", "tag": "dns", "server": "1.1.1.1", "detour": "vpn"}],
                "final": "dns", "strategy": "prefer_ipv4" if kind == "warp" else "ipv4_only"},
        "inbounds": [inbound],
        "outbounds": [],
        "route": {"auto_detect_interface": True, "default_domain_resolver": "dns", "final": "vpn",
                  "rules": [{"action": "sniff"}, {"protocol": "dns", "action": "hijack-dns"},
                            {"port": 53, "action": "hijack-dns"}]},
    }
    rules = cfg["route"]["rules"]
    if kind == CHAIN:      # Tor enters here and leaves through Riseup
        cfg["inbounds"].append({"type": "socks", "tag": "hop", "listen": "127.0.0.1", "listen_port": SOCKS_PORT["riseup"]})
        cfg["outbounds"].append({"type": "direct", "tag": "riseup", "bind_interface": RISEUP_DEV})
        rules.insert(0, {"inbound": "hop", "action": "route", "outbound": "riseup"})
    kind = "tor" if kind == CHAIN else base(kind)
    if kind != "warp":
        rules.append({"ip_version": 6, "action": "reject"})
    if kind == "riseup":
        cfg["outbounds"].append({"type": "direct", "tag": "vpn", "bind_interface": RISEUP_DEV})
    else:
        if kind == "tor":
            rules.append({"network": "udp", "action": "reject"})
        cfg["outbounds"].append({"type": "socks", "tag": "vpn", "server": "127.0.0.1",
                                 "server_port": SOCKS_PORT[kind], "version": "5"})
    return cfg


def tun_inbound(exclude_ips=(), exclude_uids=()):
    t = {"type": "tun", "tag": "in", "interface_name": TUN, "mtu": 1280,
         "address": ["172.31.250.1/30", "fdfe:dcba:9877::1/126"],
         "auto_route": True, "strict_route": True, "stack": "mixed"}
    if exclude_ips:
        t["route_exclude_address"] = [f"{ip}/32" for ip in exclude_ips]
    if exclude_uids:
        t["exclude_uid"] = list(exclude_uids)
    return t


def usque_args(binary, config):
    # HTTP/2 over TCP: networks that throttle WireGuard and QUIC still let it through.
    return [binary, "-c", config, "socks", "-b", "127.0.0.1", "-p", str(SOCKS_PORT["warp"]),
            "--http2", "--sni-address", "www.cloudflare.com", "--always-reconnect"]


def openvpn_args(gateways, ca, pem, dev_args):
    a = ["/usr/sbin/openvpn", "--client", "--nobind", "--persist-key", "--remote-cert-tls", "server",
         "--ca", ca, "--cert", pem, "--key", pem, "--auth", "SHA512", "--data-ciphers", "AES-256-GCM",
         "--cipher", "AES-256-GCM", "--tls-version-min", "1.2", "--keepalive", "10", "30",
         "--connect-timeout", "12", "--socks-proxy", "127.0.0.1", str(SOCKS_PORT["warp"]), "--connect-retry", "1", "2", "--route-nopull",
         # High metric: only sockets bound to this device use it.
         "--route", "0.0.0.0", "0.0.0.0", "vpn_gateway", "9999",
         "--script-security", "1", "--verb", "3"]
    for ip in gateways:
        for port, proto in (("1194", "tcp-client"), ("80", "tcp-client")):
            a += ["--remote", ip, port, proto]
    return a + dev_args


def torrc(data_dir, bridges, user=None, via_warp=False, via="warp"):
    out = [f"SocksPort 127.0.0.1:{SOCKS_PORT['tor']}", f"DataDirectory {data_dir}", "ClientOnly 1",
           "Log notice stdout"]
    if user:
        out.append(f"User {user}")
    if via_warp:
        out.append(f"Socks5Proxy 127.0.0.1:{SOCKS_PORT[via]}")
    else:
        # Several proxies at once: a single volunteer proxy often drops mid-bootstrap.
        out += ["UseBridges 1", "ClientTransportPlugin snowflake exec /usr/bin/snowflake-client -max 3"]
        out += [b if b.startswith("Bridge ") else "Bridge " + b for b in bridges if b.strip()]
    return "\n".join(out) + "\n"


def write_status(state, vpn="", ip="", loc="", error="", mode="", path=None, hops=None):
    path = path or f"{RUN}/status.json"
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"state": state, "mode": mode, "vpn": vpn, "ip": ip, "loc": loc, "error": error,
                   **({"hops": hops} if hops else {})}, f)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def probe(kind, extra=("--interface", TUN), timeout=12, url=None):
    """Fetch our visible address strictly through the tunnel; None when it does not work."""
    r = subprocess.run(["curl", "-q", "-4", "-sS", "-m", str(timeout), *extra, url or PROBE_URL],
                       capture_output=True, text=True)
    t = parse_trace(r.stdout) if r.returncode == 0 else None
    if t and kind in ("tor", CHAIN):
        t["loc"] = exit_country(t["ip"]) or t["loc"]
    return None if t and kind == "warp" and t["warp"] == "off" else t


def probe_layer(name):
    """One layer of the chain, seen from its own exit."""
    return probe(name, ("--proxy", f"socks5h://127.0.0.1:{SOCKS_PORT[name]}"), 8, HOP_URL if name == "riseup" else None)


def layers(done):
    """done: {vpn: country or None} for the layers that answered."""
    return [{"vpn": n, "ok": n in done, "loc": done.get(n) or ""} for n in LAYERS]


def warp_ready(tries=3):
    proxy = ("--proxy", f"socks5h://127.0.0.1:{SOCKS_PORT['warp']}")
    for _ in range(tries):
        time.sleep(1)
        if probe("warp", proxy, 6):
            return True
    return False


def refresh_riseup_cert(pem, ca):
    ok = subprocess.run(["openssl", "x509", "-in", pem, "-noout", "-checkend", "604800"],
                        capture_output=True).returncode == 0
    if ok:
        return
    try:
        data = urllib.request.urlopen("https://api.black.riseup.net/3/cert", timeout=15).read()
        if b"PRIVATE KEY" not in data or b"BEGIN CERTIFICATE" not in data:
            raise ValueError("unexpected certificate reply")
        fd = os.open(pem + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(pem + ".new", pem)
    except (OSError, ValueError) as e:
        print("riseup certificate refresh failed:", e, flush=True)


class Session:
    def __init__(self, kind):
        self.kind, self.procs = kind, []
        self.done, self.report = {}, lambda hops: None

    def spawn(self, args):
        self.procs.append(subprocess.Popen(args))

    def alive(self):
        return all(p.poll() is None for p in self.procs)

    def __enter__(self):
        try:
            self.start()
        except BaseException:
            self.__exit__()
            raise
        return self

    def passed(self, name, seen):
        self.done[name] = seen["loc"]
        print(name, "ready", flush=True)
        self.report(layers(self.done))

    def recheck(self, last):
        """Which layers still answer; the last one was just probed through the tunnel."""
        seen = {n: probe_layer(n) for n in LAYERS[:-1]}
        self.done = {n: t["loc"] for n, t in {**seen, LAYERS[-1]: last}.items() if t}
        return layers(self.done)

    def start(self):
        chain = self.kind == CHAIN
        uids = []
        # Networks that detect OpenVPN or Tor cut them off; inside WARP they stay hidden.
        ips = [WARP_SERVER]
        self.spawn(usque_args(f"{LIB}/usque", f"{ETC}/usque.json"))
        if chain:
            self.passed("warp", self.wait_for(lambda: probe_layer("warp"), 40, "WARP javob bermadi"))
        if chain or base(self.kind) == "riseup":
            if "-" in self.kind:
                gateways = json.load(open(f"{ETC}/riseup-locations.json"))[self.kind.split("-")[1]]
            else:
                gateways = json.load(open(f"{ETC}/riseup-gateways.json"))
            refresh_riseup_cert(f"{STATE}/riseup.pem", f"{ETC}/riseup-ca.crt")
            self.spawn(openvpn_args(gateways, f"{ETC}/riseup-ca.crt", f"{STATE}/riseup.pem",
                                    ["--dev", RISEUP_DEV, "--dev-type", "tun"]))
            self.wait_for(lambda: has_ipv4(RISEUP_DEV), 40, "Riseup server javob bermadi")
        if chain:
            self.tunnel(ips, uids)
            self.passed("riseup", self.wait_for(lambda: probe_layer("riseup"), 30, "Riseup orqali aloqa yo'q"))
        if chain or self.kind == "tor":
            u = pwd.getpwnam("debian-tor")
            uids = [u.pw_uid]
            data = f"{STATE}/tor"
            os.makedirs(data, 0o700, exist_ok=True)
            os.chown(data, u.pw_uid, u.pw_gid)
            via_warp = chain or warp_ready()
            print("tor: via", "Riseup" if chain else "WARP" if via_warp else "Snowflake", flush=True)
            rc = f"{RUN}/torrc"
            with open(rc, "w") as f:
                f.write(torrc(data, open(f"{ETC}/tor-bridges").read().splitlines(), "debian-tor", via_warp, "riseup" if chain else "warp"))
            os.chmod(rc, 0o644)
            self.spawn(["/usr/bin/tor", "--defaults-torrc", "/dev/null", "-f", rc])
        if not chain:
            self.tunnel(ips, uids)

    def tunnel(self, ips, uids):
        conf = f"{RUN}/sing-box.json"
        fd = os.open(conf, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(singbox_config(self.kind, tun_inbound(ips, uids)), f)
        self.spawn([f"{LIB}/sing-box", "run", "-c", conf])

    def wait_for(self, cond, seconds, msg):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if not self.alive():
                raise RuntimeError("VPN dasturi to'xtab qoldi")
            r = cond()
            if r:
                return r
            time.sleep(1)
        raise RuntimeError(msg)

    def __exit__(self, *_):
        for p in reversed(self.procs):
            if p.poll() is None:
                p.terminate()
        for p in reversed(self.procs):
            try:
                p.wait(8)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


def has_ipv4(dev):
    r = subprocess.run(["ip", "-4", "-o", "addr", "show", "dev", dev], capture_output=True, text=True)
    return " inet " in r.stdout


def supervise(mode, session=Session, probe=probe, status=write_status, sleep=time.sleep):
    order, i, error = order_for(mode), 0, ""
    while True:
        kind = order[i % len(order)]
        status("connecting", kind, error=error, mode=mode)
        try:
            s = session(kind)
            s.report = lambda hops: status("connecting", kind, error=error, mode=mode, hops=hops)
            with s:
                t = s.wait_for(lambda: probe(kind), READY_TIMEOUT[base(kind)], "ulanib bo'lmadi")
                error, fails = "", 0
                while fails < MAX_FAILS and s.alive():
                    if t and kind == CHAIN:
                        status("connected", kind, t["ip"], t["loc"], mode=mode, hops=s.recheck(t))
                    elif t:
                        status("connected", kind, t["ip"], t["loc"], mode=mode)
                    sleep(PROBE_EVERY if t else 2)
                    t = probe(kind)
                    fails = 0 if t else fails + 1
                error = f"{kind}: aloqa uzildi"
        except (OSError, RuntimeError, KeyError, ValueError) as e:
            error = f"{kind}: {e}"
        print(error, flush=True)
        i += 1
        sleep(10 if i % len(order) == 0 else 1)


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: vpnpanel.py " + "|".join(MODES))
    order_for(sys.argv[1])
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    supervise(sys.argv[1])


if __name__ == "__main__":
    main()
