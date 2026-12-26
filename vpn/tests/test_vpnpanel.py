import importlib.util, json, os, subprocess, tempfile, unittest
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
s=importlib.util.spec_from_file_location("vp",R+"/src/vpnpanel.py"); vp=importlib.util.module_from_spec(s); s.loader.exec_module(vp)
class Done(Exception): pass
class T(unittest.TestCase):
    def test_modes_have_everything(self):
        for m in vp.MODES[1:]:
            self.assertEqual(vp.order_for(m),[m]); self.assertIn(vp.base(m),vp.READY_TIMEOUT)
        loc=json.load(open(R+"/etc/riseup-locations.json")); self.assertEqual(set(loc),set(vp.COUNTRIES)); self.assertTrue(all(loc.values()))
    def test_chain_is_nested(self):
        c=vp.singbox_config(vp.CHAIN,vp.tun_inbound()); o={x["tag"]:x for x in c["outbounds"]}
        self.assertEqual(o["vpn"]["server_port"],vp.SOCKS_PORT["tor"]); self.assertEqual(o["riseup"]["bind_interface"],vp.RISEUP_DEV); self.assertEqual(c["route"]["rules"][0]["inbound"],"hop")
        self.assertIn("Socks5Proxy 127.0.0.1:9252",vp.torrc("/x",[],via_warp=True,via="riseup")); self.assertNotIn("Snowflake",vp.torrc("/x",[],via_warp=True,via="riseup"))
        self.assertEqual([h["ok"] for h in vp.layers({"warp":"UZ"})],[True,False,False])
    def test_order(self):
        self.assertEqual(vp.order_for("auto"),["warp","tor","riseup"]); self.assertEqual(vp.order_for("tor"),["tor"])
        for bad in ("","../x","warp;id"): self.assertRaises(ValueError,vp.order_for,bad)
    @unittest.skipUnless(os.path.exists(R+"/dl/sing-box/x/sing-box"),"avval tayyorlash.sh")
    def test_singbox_accepts_every_config(self):
        for k in vp.ORDER:
            with tempfile.NamedTemporaryFile("w",suffix=".json") as f:
                json.dump(vp.singbox_config(k,vp.tun_inbound(["1.2.3.4"],[110])),f); f.flush()
                r=subprocess.run([R+"/dl/sing-box/x/sing-box","check","-c",f.name],capture_output=True,text=True)
                self.assertEqual(r.returncode,0,k+r.stderr); self.assertNotIn("deprecated",r.stderr)
    def test_ipv6_blocked_when_vpn_has_none(self):
        for k in ("riseup","tor"): self.assertIn({"ip_version":6,"action":"reject"},vp.singbox_config(k,{})["route"]["rules"])
    def test_tor_paths(self):
        a=vp.torrc("/d",["Bridge snowflake x",""],"u",True); b=vp.torrc("/d",["Bridge snowflake x",""],"u")
        self.assertIn("Socks5Proxy 127.0.0.1:9251",a); self.assertNotIn("Bridge",a)
        self.assertIn("UseBridges 1",b); self.assertEqual(b.count("Bridge snowflake"),1); self.assertNotIn("Socks5Proxy",b)
    def test_status(self):
        with tempfile.TemporaryDirectory() as d:
            vp.write_status("connected","warp","1.1.1.1","UZ",mode="auto",path=d+"/s"); self.assertEqual(json.load(open(d+"/s"))["vpn"],"warp"); self.assertEqual(os.stat(d+"/s").st_mode&0o777,0o644)
    def run_sup(self,mode,works,steps=40):
        seen=[];live=[0]
        class S:
            def __init__(s,k): s.k=k
            def __enter__(s): live[0]+=1; assert live[0]==1; return s
            def __exit__(s,*a): live[0]-=1
            def alive(s): return True
            def wait_for(s,c,t,m):
                r=c()
                if not r: raise RuntimeError(m)
                return r
        n=[0]
        def sl(_):
            n[0]+=1
            if n[0]>steps: raise Done
        with self.assertRaises(Done): vp.supervise(mode,S,lambda k:works(k,n[0]),lambda st,v,*a,**k:seen.append((st,v)),sl)
        self.assertEqual(live[0],0); return seen
    def test_auto_failover_after_drop(self):
        ok={"ip":"9.9.9.9","loc":"X"}
        seen=self.run_sup("auto",lambda k,n: ok if (k=="tor" or n<5) else None)
        self.assertEqual(seen[1],("connected","warp")); self.assertEqual(seen[-1],("connected","tor"))
    def test_explicit_choice_never_switches(self):
        self.assertEqual({v for _,v in self.run_sup("tor",lambda k,n:None)},{"tor"})
    def test_brief_glitch_is_tolerated(self):
        seen=self.run_sup("auto",lambda k,n: None if n in (3,4) else {"ip":"1","loc":""}); self.assertEqual({v for _,v in seen},{"warp"})
unittest.main()
