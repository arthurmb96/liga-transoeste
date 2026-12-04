import json, urllib.request, os
H={"User-Agent":"Mozilla/5.0 (LigaTransoeste robo)"}
os.makedirs("data/debug",exist_ok=True)
for path,name in [("/time/id/2491024/38","netrikas_r38.json"),("/time/id/1025017/38","gota_r38.json")]:
    with urllib.request.urlopen(urllib.request.Request("https://api.cartola.globo.com"+path,headers=H),timeout=30) as r:
        open("data/debug/"+name,"w").write(r.read().decode())
print("ok")
