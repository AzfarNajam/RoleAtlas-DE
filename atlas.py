"""Local-only vacancy browser. No profile, sign-in or application integrations."""
import argparse
import datetime as dt
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import tempfile
import threading
import time
from urllib.parse import urlsplit
import webbrowser

ROOT = Path(__file__).resolve().parent
SITE = ROOT / 'site'
CACHE = ROOT / '.cache' / 'board.json'
HOST = 'www.arbeitnow.com'
LIMIT = 8_000_000
INTERVAL = 21600
ASSETS = {'index.html':'text/html','app.js':'text/javascript','style.css':'text/css',
          'terrain.svg':'image/svg+xml','demo.json':'application/json'}
FIELDS = [
    ('Security', r'cyber|informationssicherheit|it.sicherheit|security|pentest|threat intelligence|incident response|\b(?:iam|soc|siem|isms|grc|ciso|pki)\b'),
    ('Embedded', r'embedded|firmware|hardware test|iot\b|ecu.test'),
    ('Support', r'(?:it|application|software|technical|system|linux|desktop|cloud|customer technical).{0,14}support|support engineer|helpdesk|service.desk|anwendungsbetreu'),
    ('Testing', r'testautomat|test engineer|test automation|softwaretest|quality assurance engineer|qa engineer'),
    ('Infrastructure', r'systemadmin|system.admin|devops|site reliability|linux|cloud engineer|it.infrastr|netzwerk|network engineer|it.operations|it.administr|system engineer|platform engineer')]
BLOCK = r'sicherheitsmitarbeiter|objektschutz|guard\b|empfang|sales|marketing|account executive|vertrieb|physical security|doorman|wachschutz|recruiter|business development|brandschutz'
TERMS = [('Internship',r'\bintern\b|internship|praktik'),
         ('Working student',r'werkstudent|working.student|studentische'),
         ('Part-time',r'teilzeit|part.time'),
         ('Full-time',r'vollzeit|full.time'),
         ('Trainee',r'trainee|graduate programme'),
         ('Freelance',r'freelanc|freiberuf'),
         ('Contract',r'\bcontract\b|\bbefristet\b|fixed.term')]

def clean(s, length=160):
    if not isinstance(s, str) or re.search(r'[<>\x00-\x08\u202a-\u202e\u2066-\u2069]', s):
        return ''
    return ' '.join(s.split())[:length]

def parse(row):
    title = clean(row.get('title'))
    company = clean(row.get('company_name'), 100)
    city = clean(row.get('location'), 90)
    url = row.get('url')
    if not title or not company or not city or not isinstance(url,str):
        return
    if not re.fullmatch(r'https://www\.arbeitnow\.com/jobs/[a-zA-Z0-9_/%.-]{1,450}', url):
        return
    if '..' in url or '%' in url or re.search(BLOCK,title,re.I):
        return
    field = next((name for name,pattern in FIELDS if re.search(pattern,title,re.I)),None)
    if not field or re.search(r'\b(austria|vienna|wien|zürich|switzerland|london|poland|uk|new york|paris|amsterdam|spain|usa)\b',city,re.I):
        return
    types = row.get('job_types')
    terms = title + ' ' + ' '.join(clean(v) for v in types[:20] if isinstance(v,str)) if isinstance(types,list) else title
    kinds = [name for name,pattern in TERMS if re.search(pattern,terms,re.I)]
    mode = ('Hybrid' if re.search('hybrid',title,re.I) else
            'Remote' if row.get('remote') is True or re.search(r'\bremote\b',title,re.I) else 'Unspecified')
    date = row.get('created_at')
    observed = dt.datetime.fromtimestamp(date,dt.timezone.utc).date().isoformat() if type(date) is int and 946684800<date<time.time()+86400 else None
    level = ('Senior' if re.search(r'\bsenior\b|\blead\b|principal|head of|leiter|manager|staff engineer',title,re.I) else
             'Early career' if re.search(r'junior|berufseinsteig|graduate|entry.level',title,re.I) or set(kinds)&{'Working student','Internship','Trainee'} else 'Unspecified')
    return dict(id=url,company=company,title=title,city=city,field=field,mode=mode,kinds=kinds,level=level,date=observed,url=url)

def page(number):
    # Fixed origin only. Check every answer and pin the socket to a validated address.
    answers=socket.getaddrinfo(HOST,443,type=socket.SOCK_STREAM)
    if not answers or any(not ipaddress.ip_address(a[4][0]).is_global or ipaddress.ip_address(a[4][0]).is_multicast for a in answers):
        raise ValueError('Unsafe destination')
    ip=sorted(answers,key=lambda a:a[0]!=socket.AF_INET)[0][4][0]
    conn=http.client.HTTPSConnection(HOST,timeout=12)
    conn._create_connection=lambda addr,*args,**kw: socket.create_connection((ip,443),timeout=12)
    try:
        conn.request('GET',f'/api/job-board-api?page={number}',headers={'Accept':'application/json','User-Agent':'RoleAtlasDE/1.0'})
        res=conn.getresponse()
        if res.status!=200 or res.headers.get_content_type()!='application/json':
            raise ValueError('Unexpected response')
        raw=res.read(LIMIT+1)
        if len(raw)>LIMIT:
            raise ValueError('Response too large')
        data=json.loads(raw)
        rows=data['data']
        if not isinstance(rows,list) or not rows or len(rows)>1000 or not all(isinstance(r,dict) for r in rows):
            raise ValueError('Invalid source')
        return rows, bool((data.get('links') or {}).get('next'))
    finally:
        conn.close()

def refresh(path=CACHE,fetch=page):
    seen={}
    for n in range(1,6):
        rows,more=fetch(n)
        for row in rows:
            job=parse(row)
            if job:
                seen.setdefault(job['id'],job)
        if not more:
            break
        if n<5:
            time.sleep(1)
    if not seen:
        raise ValueError('No eligible records')
    data=dict(updated=int(time.time()),jobs=list(seen.values()),demo=False)
    path.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf8') as out:
        json.dump(data,out,ensure_ascii=False)
        out.flush()
        os.fsync(out.fileno())
    try:
        os.replace(out.name,path)
    finally:
        Path(out.name).unlink(missing_ok=True)
    return len(seen)

def update():
    try:
        if CACHE.exists() and time.time()-CACHE.stat().st_mtime<INTERVAL:
            print('Using recent cache.',flush=True)
            return True
        print('Current feed matches:',refresh(),flush=True)
        return True
    except (OSError,ValueError,TypeError,KeyError,AttributeError,http.client.HTTPException):
        print('Feed unavailable or invalid. Last successful snapshot preserved.',flush=True)
        return False

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass
    def do_GET(self):
        if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}':
            return self.send_error(403)
        target=urlsplit(self.path).path[1:] or 'index.html'
        if target=='board.json':
            path=CACHE if self.server.live and CACHE.exists() else SITE/'demo.json'
            mime='application/json'
        elif target in ASSETS:
            path=SITE/target
            mime=ASSETS[target]
        else:
            return self.send_error(404)
        if path.is_symlink() or path.resolve()!=path:
            return self.send_error(403)
        body=path.read_bytes()
        self.send_response(200)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Content-Security-Policy',"default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; object-src 'none'")
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(body)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--live',action='store_true',help='Use public feed on startup and every six hours while running')
    cli.add_argument('--refresh',action='store_true',help='Update the cache once and exit')
    cli.add_argument('--open',action='store_true')
    cli.add_argument('--port',type=int,default=8791)
    args=cli.parse_args()
    if args.refresh:
        raise SystemExit(0 if update() else 1)
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    server.live=args.live
    if args.live:
        def loop():
            while True:
                update()
                time.sleep(INTERVAL)
        threading.Thread(target=loop,daemon=True).start()
    url=f'http://127.0.0.1:{server.server_port}/'
    print(url,flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
