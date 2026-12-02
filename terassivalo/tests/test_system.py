import json, tempfile, threading, unittest, urllib.request, urllib.error, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'pico')]
from server import Store, make_server
from control import DEFAULTS, output, validate

class ControlTests(unittest.TestCase):
    def test_dark_bright(self):
        self.assertEqual(output(0,DEFAULTS),(75,True)); self.assertEqual(output(100,DEFAULTS),(0,False))
    def test_hysteresis(self):
        self.assertEqual(output(52,DEFAULTS,True),(15,True)); self.assertEqual(output(52,DEFAULTS,False),(0,False)); self.assertEqual(output(55,DEFAULTS,True),(0,False))
    def test_adaptive_pwm(self):
        self.assertEqual(output(25,DEFAULTS),(38,True)); self.assertGreater(output(10,DEFAULTS)[0],output(40,DEFAULTS)[0])
    def test_manual(self):
        s=dict(DEFAULTS,mode='manual',enabled=True,brightness=40); self.assertEqual(output(None,s),(40,False)); self.assertEqual(output(0,dict(s,enabled=False)),(0,False))
    def test_sensor_failure(self): self.assertEqual(output(None,DEFAULTS,True),(0,False))
    def test_validation(self):
        for bad in [dict(DEFAULTS,brightness=101),dict(DEFAULTS,threshold=0),dict(DEFAULTS,mode='x'),dict(DEFAULTS,enabled=1)]:
            with self.assertRaises(ValueError): validate(bad)

class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'test.db'; self.store=Store(self.path)
        self.server=make_server('127.0.0.1',0,self.store,'test-token'); self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start(); self.url='http://127.0.0.1:'+str(self.server.server_port)
    def tearDown(self): self.server.shutdown(); self.server.server_close(); self.thread.join(); self.tmp.cleanup()
    def req(self,path,body=None,token='test-token'):
        req=urllib.request.Request(self.url+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json','X-Device-Token':token})
        with urllib.request.urlopen(req,timeout=3) as r: return r.read()
    def sample(self,lux=10,duty=60,settings=DEFAULTS): return {'lux':lux,'output':duty,'applied':settings}
    def test_frontend(self):
        self.assertIn(b'Terassivalo',self.req('/')); self.assertIn(b'function draw',self.req('/app.js')); self.assertIn(b'color-scheme',self.req('/style.css'))
    def test_end_to_end(self):
        self.assertFalse(json.loads(self.req('/api/status'))['online']); s=dict(DEFAULTS,mode='manual',enabled=True,brightness=42)
        self.req('/api/settings',s); returned=json.loads(self.req('/api/device',self.sample()))['settings']; self.assertEqual(returned,s)
        duty,_=output(10,returned); self.req('/api/device',self.sample(10,duty,returned)); status=json.loads(self.req('/api/status')); self.assertTrue(status['online']); self.assertEqual(status['last']['output'],42); self.assertEqual(status['last']['applied'],s)
    def test_history_csv(self):
        self.req('/api/device',self.sample(10)); self.req('/api/device',self.sample(30)); self.req('/api/device',self.sample(None,0)); h=json.loads(self.req('/api/history?hours=1')); self.assertEqual(h['stats']['count'],3); self.assertEqual(h['stats']['valid'],2); self.assertEqual(h['stats']['avg'],20); self.assertIn(b'output_percent',self.req('/api/export.csv?hours=1'))
    def test_unauthorized(self):
        with self.assertRaises(urllib.error.HTTPError) as c: self.req('/api/device',self.sample(),token='wrong')
        self.assertEqual(c.exception.code,401)
    def test_bad_payload(self):
        for path, body in [('/api/settings',dict(DEFAULTS,threshold=-1)),('/api/device',self.sample(-5)),('/api/device',self.sample(5,101))]:
            with self.assertRaises(urllib.error.HTTPError) as c: self.req(path,body)
            self.assertEqual(c.exception.code,400)
    def test_persistence(self):
        s=dict(DEFAULTS,threshold=90); self.req('/api/settings',s); self.req('/api/device',self.sample()); other=Store(self.path); self.assertEqual(other.settings(),s); self.assertTrue(other.status()['online'])
    def test_offline_retention(self):
        self.req('/api/device',self.sample());
        with self.store.db() as db: db.execute('UPDATE samples SET ts=?',(int(time.time())-31*86400,))
        self.assertFalse(self.store.status()['online']); self.req('/api/device',self.sample());
        with self.store.db() as db: self.assertEqual(db.execute('SELECT COUNT(*) FROM samples').fetchone()[0],1)

if __name__=='__main__': unittest.main()
