"""LAN-only HTTP backend. Python 3.10+, standard library only."""
import csv, hmac, io, json, math, os, sqlite3, time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pico'))
from control import DEFAULTS, validate

class Store:
    def __init__(self, path):
        self.path = str(path)
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS samples (id INTEGER PRIMARY KEY, ts INTEGER NOT NULL, lux REAL, output INTEGER NOT NULL, applied TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS ix_samples_ts ON samples(ts);''')
            db.execute('INSERT OR IGNORE INTO settings VALUES (1,?)', (json.dumps(DEFAULTS),))
    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db: yield db
        finally: db.close()
    def settings(self):
        with self.db() as db: return json.loads(db.execute('SELECT body FROM settings WHERE id=1').fetchone()[0])
    def update(self, body):
        settings = validate(body)
        with self.db() as db: db.execute('UPDATE settings SET body=? WHERE id=1', (json.dumps(settings),))
        return settings
    def record(self, body):
        if not isinstance(body, dict) or set(body) != {'lux','output','applied'}: raise ValueError('Invalid sample fields')
        lux, duty = body['lux'], body['output']
        if lux is not None and (type(lux) not in (int,float) or not math.isfinite(lux) or not 0 <= lux <= 100000): raise ValueError('Invalid lux')
        if type(duty) is not int or not 0 <= duty <= 100: raise ValueError('Invalid output')
        applied = validate(body['applied']); now = int(time.time())
        with self.db() as db:
            db.execute('INSERT INTO samples(ts,lux,output,applied) VALUES (?,?,?,?)', (now,lux,duty,json.dumps(applied)))
            db.execute('DELETE FROM samples WHERE ts < ?', (now-30*86400,))
            return json.loads(db.execute('SELECT body FROM settings WHERE id=1').fetchone()[0])
    def status(self):
        with self.db() as db:
            row = db.execute('SELECT ts,lux,output,applied FROM samples ORDER BY id DESC LIMIT 1').fetchone()
            settings = json.loads(db.execute('SELECT body FROM settings WHERE id=1').fetchone()[0])
        last = dict(row) if row else None
        if last: last['applied'] = json.loads(last['applied'])
        return {'settings':settings,'last':last,'online':bool(last and time.time()-last['ts']<=20)}
    def history(self, hours):
        cutoff = int(time.time())-hours*3600
        bucket = max(5, hours*3600//360)
        with self.db() as db:
            rows = db.execute('SELECT (ts / ?) * ? AS ts, AVG(lux) AS lux, AVG(output) AS output, COUNT(*) AS n FROM samples WHERE ts>=? GROUP BY 1 ORDER BY 1', (bucket,bucket,cutoff)).fetchall()
            stats = db.execute('SELECT COUNT(*) AS count, COUNT(lux) AS valid, AVG(lux) AS avg, MIN(lux) AS min, MAX(lux) AS max FROM samples WHERE ts>=?', (cutoff,)).fetchone()
        return {'points':[dict(r) for r in rows], 'stats':dict(stats), 'bucket_seconds':bucket}
    def export(self, hours):
        stream = io.StringIO(); w = csv.writer(stream); w.writerow(['timestamp_unix_utc','lux','output_percent','mode','enabled','brightness','threshold'])
        with self.db() as db:
            for row in db.execute('SELECT ts,lux,output,applied FROM samples WHERE ts>=? ORDER BY id', (int(time.time())-hours*3600,)):
                a=json.loads(row['applied']); w.writerow([row['ts'],row['lux'],row['output'],a['mode'],a['enabled'],a['brightness'],a['threshold']])
        return stream.getvalue().encode('utf-8-sig')

def make_server(host, port, store, token):
    if not token or token == 'VAIHDA_SAMA_AVAIN_PALVELIMELLE': raise ValueError('Set a unique DEVICE_TOKEN')
    class Handler(BaseHTTPRequestHandler):
        def send(self, code, body, content_type='application/json; charset=utf-8', extra=None):
            self.send_response(code); self.send_header('Content-Type', content_type); self.send_header('Content-Length', str(len(body))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff')
            for key, value in (extra or {}).items(): self.send_header(key,value)
            self.end_headers(); self.wfile.write(body)
        def reply(self, body, code=200): self.send(code,json.dumps(body,allow_nan=False).encode())
        def read_json(self):
            if self.headers.get_content_type() != 'application/json': raise ValueError('Content-Type must be application/json')
            size=int(self.headers.get('Content-Length','0'))
            if not 0 < size <= 4096: raise ValueError('Invalid body length')
            return json.loads(self.rfile.read(size))
        def do_GET(self):
            route=urlsplit(self.path)
            try:
                if route.path=='/api/status': self.reply(store.status())
                elif route.path=='/api/settings': self.reply(store.settings())
                elif route.path in ('/api/history','/api/export.csv'):
                    hours=int(parse_qs(route.query).get('hours',['24'])[0])
                    if hours not in (1,6,24,168,720): raise ValueError('Invalid range')
                    if route.path.endswith('.csv'): self.send(200,store.export(hours),'text/csv; charset=utf-8',{'Content-Disposition':'attachment; filename="terassivalo.csv"'})
                    else: self.reply(store.history(hours))
                elif route.path in ('/','/app.js','/style.css'):
                    file, mime={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css')}[route.path]
                    self.send(200,(ROOT/'frontend'/file).read_bytes(),mime+'; charset=utf-8')
                else: self.reply({'error':'Not found'},404)
            except (ValueError,TypeError) as exc: self.reply({'error':str(exc)},400)
        def do_POST(self):
            route=urlsplit(self.path).path
            try:
                if route=='/api/device':
                    supplied=self.headers.get('X-Device-Token','')
                    if not hmac.compare_digest(supplied.encode(),token.encode()): self.reply({'error':'Unauthorized'},401); return
                    self.reply({'settings':store.record(self.read_json())})
                elif route=='/api/settings': self.reply(store.update(self.read_json()))
                else: self.reply({'error':'Not found'},404)
            except (ValueError,TypeError,KeyError,OverflowError) as exc: self.reply({'error':str(exc)},400)
        def setup(self):
            super().setup(); self.connection.settimeout(10)
    return ThreadingHTTPServer((host,port),Handler)

if __name__=='__main__':
    data=Path(os.environ.get('DB_PATH', ROOT/'data'/'lighting.db')); data.parent.mkdir(parents=True,exist_ok=True)
    server=make_server(os.environ.get('HOST','127.0.0.1'),int(os.environ.get('PORT','8080')),Store(data),os.environ.get('DEVICE_TOKEN',''))
    print('Listening:',server.server_address,flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
