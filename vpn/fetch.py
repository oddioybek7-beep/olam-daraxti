import json,sys,hashlib,urllib.request,re,os
repo,pat,out=sys.argv[1:]
g=lambda u:urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'curl/8'}),timeout=60).read()
d=json.loads(g(f'https://api.github.com/repos/{repo}/releases/latest'))
a=[x for x in d['assets'] if re.search(pat,x['name'])]
if len(a)!=1: sys.exit(f"{repo}: matches={[x['name'] for x in a]} all={[x['name'] for x in d['assets']][:60]}")
a=a[0]; b=g(a['browser_download_url']); h='sha256:'+hashlib.sha256(b).hexdigest()
if h!=a.get('digest'): sys.exit(f"{repo}: DIGEST MISMATCH {h} {a.get('digest')}")
open(os.path.join(out,os.path.basename(a['name'])),'wb').write(b); print('OK',a['name'],len(b),h)
