"""Synthetic device for a demo without hardware. Never run with real Pico simultaneously."""
import argparse, json, math, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pico'))
from control import DEFAULTS, output, validate
p=argparse.ArgumentParser(); p.add_argument('--url',default='http://127.0.0.1:8080'); p.add_argument('--token',required=True); p.add_argument('--interval',type=float,default=5); args=p.parse_args(); settings=dict(DEFAULTS); active=False; start=time.monotonic()
print('SIMULAATIO — synteettistä dataa, ei fyysinen Pico',flush=True)
while True:
    lux=round(60+59*math.sin((time.monotonic()-start)/30),1); duty,active=output(lux,settings,active)
    req=urllib.request.Request(args.url.rstrip('/')+'/api/device',data=json.dumps({'lux':lux,'output':duty,'applied':settings}).encode(),headers={'X-Device-Token':args.token,'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=3) as r: settings=validate(json.load(r)['settings'])
        print('sim',lux,'lx',duty,'%',flush=True)
    except (OSError,ValueError) as exc: print(exc,flush=True)
    time.sleep(args.interval)
