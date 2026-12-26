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
BOARDS = {'eye-security':'Eye Security','sosafe':'SoSafe','filigran':'Filigran','dataguard':'DataGuard','enpal':'Enpal'}
ASHBY = 'api.ashbyhq.com'
REGION = r'\b(?:germany|deutschland|berlin|hamburg|bremen|cologne|köln|düsseldorf|frankfurt am main|munich|münchen|dresden|leipzig|stuttgart|karlsruhe|darmstadt|hannover|bonn|dortmund|aachen|essen|nuremberg|paderborn|nürnberg|mainz|regensburg|rheinbach|ulm|walldorf|saarbrücken|ingolstadt)\b'
LIMIT = 8_000_000
INTERVAL = 21600
ASSETS = {'index.html':'text/html','app.js':'text/javascript','style.css':'text/css',
          'terrain.svg':'image/svg+xml','demo.json':'application/json'}
FIELDS = [
    ('Security', r'cyber|informations.?sicherheit|\bit[ -]?sicherheit|security|pentest|penetration test|threat (?:intelligence|hunting)|incident response|digital forensic|identity (?:and |& )?access|vulnerability management|schwachstellenmanagement|devsecops|sicherheitsanalyst|sicherheitsarchitekt|\b(?:iam|soc|siem|isms|grc|ciso|pki|dfir|appsec|infosec|cert analyst|iso.?27001)\b'),
    ('Embedded', r'embedded|firmware|hardware test|iot\b|ecu.test'),
    ('Support', r'(?:it|application|software|technical|system|linux|desktop|cloud|customer technical).{0,14}support|support engineer|helpdesk|service.desk|anwendungsbetreu'),
    ('Testing', r'testautomat|test engineer|test automation|softwaretest|quality assurance engineer|qa engineer'),
    ('Infrastructure', r'systemadmin|system.admin|devops|site reliability|linux|cloud engineer|it.infrastr|netzwerk|network engineer|it.operations|it.administr|system engineer|platform engineer')]
BLOCK = r'arbeitssicherheit|cyber.?insurance|cyber.?versicherung|sicherheitsmitarbeiter|objektschutz|guard\b|empfang|sales|marketing|account executive|vertrieb|physical security|doorman|wachschutz|recruiter|business development|brandschutz'
TERMS = [('Internship',r'\bintern\b|internship|praktik(?:um|ant|a\b)|praxissemester'),
         ('Thesis',r'thesis|abschlussarbeit|masterarbeit'),
         ('Working student',r'werkstudent|working.student|studentische'),
         ('Part-time',r'teilzeit|part.?time'),
         ('Full-time',r'vollzeit|full.?time'),
         ('Trainee',r'trainee|graduate programme'),
         ('Freelance',r'freelanc|freiberuf'),
         ('Contract',r'\bcontract\b|\bbefristet\b|fixed.term')]

def clean(s, length=160):
    if not isinstance(s, str) or re.search(r'[<>\x00-\x08\u202a-\u202e\u2066-\u2069]', s):
        return ''
    return ' '.join(s.split())[:length]

def parse(row, board=None):
    title = clean(row.get('title'))
    company = clean(row.get('company_name'), 100)
    city = clean(row.get('location'), 90)
    url = row.get('url')
    if not title or not company or not city or not isinstance(url,str):
        return
    if board is not None:
        if board not in BOARDS or not re.fullmatch('https://jobs[.]ashbyhq[.]com/'+re.escape(board)+r'/[a-fA-F0-9-]{36}',url):
            return
    elif not re.fullmatch(r'https://www\.arbeitnow\.com/jobs/[a-zA-Z0-9_/%.-]{1,450}', url):
        return
    if '..' in url or '%' in url or re.search(BLOCK,title,re.I):
        return
    field = next((name for name,pattern in FIELDS if re.search(pattern,title,re.I)),None)
    if not field or re.search(r'\b(austria|vienna|wien|zürich|switzerland|london|poland|uk|new york|paris|amsterdam|spain|usa|united kingdom|swiss|france|italy|netherlands|milton keynes|schweiz|österreich|portugal|madrid|warsaw|canada|pakistan|india|belgium|singapore|australia)\b',city,re.I):
        return
    types = row.get('job_types')
    terms = title + ' ' + ' '.join(clean(v) for v in types[:20] if isinstance(v,str)) if isinstance(types,list) else title
    kinds = [name for name,pattern in TERMS if re.search(pattern,terms,re.I)]
    arrangement = title+' '+city+' '+clean(row.get('workplaceType'))
    mode = ('Hybrid' if re.search(r'hybrid|teilweise remote',arrangement,re.I) else
            'On-site' if re.search(r'on.?site|no remote|vor ort|kein homeoffice',arrangement,re.I) else
            'By agreement' if re.search(r'optional remote|remote (?:possible|möglich|nach absprache)|home.?office möglich',arrangement,re.I) else
            'Remote' if row.get('remote') is True or re.search(r'\bremote\b|100%\s*home.?office',arrangement,re.I) else 'Unspecified')
    date = row.get('created_at')
    observed = dt.datetime.fromtimestamp(date,dt.timezone.utc).date().isoformat() if type(date) is int and 946684800<date<time.time()+86400 else None
    level = ('Senior' if re.search(r'\bsenior\b|\bsr\b|\blead\b|principal|head of|leiter|manager|\bstaff\b|director',title,re.I) else
             'Early career' if re.search(r'junior|berufseinsteig|graduate|entry.level',title,re.I) or set(kinds)&{'Working student','Internship','Trainee','Thesis'} else 'Unspecified')
    return dict(id=url,company=company,title=title,city=city,field=field,mode=mode,kinds=kinds,level=level,date=observed,url=url,
                germany=bool(re.search(REGION,city,re.I)),source='Ashby' if board else 'Arbeitnow')

def request(host, path):
    # Fixed origin only. Check every answer and pin the socket to a validated address.
    if host not in (HOST,ASHBY):
        raise ValueError('Unapproved provider')
    answers=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    if not answers or any(not ipaddress.ip_address(a[4][0]).is_global or ipaddress.ip_address(a[4][0]).is_multicast for a in answers):
        raise ValueError('Unsafe destination')
    ip=sorted(answers,key=lambda a:a[0]!=socket.AF_INET)[0][4][0]
    conn=http.client.HTTPSConnection(host,timeout=12)
    conn._create_connection=lambda addr,*args,**kw: socket.create_connection((ip,443),timeout=12)
    try:
        conn.request('GET',path,headers={'Accept':'application/json','User-Agent':'RoleAtlasDE/1.1'})
        res=conn.getresponse()
        if res.status!=200 or res.headers.get_content_type()!='application/json':
            raise ValueError('Unexpected response')
        raw=res.read(LIMIT+1)
        if len(raw)>LIMIT:
            raise ValueError('Response too large')
        return json.loads(raw)
    finally:
        conn.close()

def page(number):
    data=request(HOST,f'/api/job-board-api?page={number}')
    rows=data['data']
    if not isinstance(rows,list) or not rows or len(rows)>1000 or not all(isinstance(r,dict) for r in rows):
        raise ValueError('Invalid source')
    return rows, bool((data.get('links') or {}).get('next'))

def employer_jobs(board):
    if board not in BOARDS:
        raise ValueError('Unknown board')
    items=request(ASHBY,'/posting-api/job-board/'+board)['jobs']
    if not isinstance(items,list) or len(items)>1500:
        raise ValueError('Invalid employer response')
    for row in items:
        if row.get('isListed') is not True:
            continue
        # A foreign headquarters or a remote EMEA tag alone is insufficient.
        for loc in [row,*(row.get('secondaryLocations') or [])]:
            city=clean(loc.get('location'))
            country=((loc.get('address') or {}).get('postalAddress') or {}).get('addressCountry')
            if country and country not in ('Germany','DE','Deutschland'):
                continue
            if not country and not re.search(REGION,city,re.I):
                continue
            if country and not re.search(REGION,city,re.I):
                city=(city+', ' if city else '')+'Germany'
            job=parse(dict(title=row.get('title'),company_name=BOARDS[board],location=city,
                           url=row.get('jobUrl'),job_types=[row.get('employmentType')],
                           remote=row.get('isRemote'),workplaceType=row.get('workplaceType')),board)
            if job and job['field']=='Security' and job['germany']:
                stamp=clean(row.get('publishedAt'))
                if stamp:
                    job['date']=dt.datetime.fromisoformat(stamp.replace('Z','+00:00')).date().isoformat()
                yield job
                break

ERRORS=(OSError,ValueError,TypeError,KeyError,AttributeError,http.client.HTTPException)

def refresh(path=CACHE,fetch=page,boards=()):
    seen={}
    failures=[]
    now=int(time.time())
    def general():
        for n in range(1,6):
            rows,more=fetch(n)
            for row in rows:
                job=parse(row)
                if job:
                    yield job
            if not more:
                break
            if n<5:
                time.sleep(1)
    def collect(key,loader):
        try:
            batch=list(loader())
            if key=='Arbeitnow' and not batch:
                raise ValueError('Unexpected empty general feed')
        except ERRORS:
            failures.append(key)
            return
        for job in batch:
            seen.setdefault(job['id'],dict(job,provider=key,checked=now))
    collect('Arbeitnow',general)
    for board in boards:
        time.sleep(1)
        collect(board,lambda: employer_jobs(board))
    if not seen:
        raise ValueError('No eligible records')
    if failures and path.exists():
        previous=json.loads(path.read_text(encoding='utf8'))
        for job in previous['jobs']:
            if job.get('provider','Arbeitnow') in failures:
                checked=job.get('checked',previous['updated'])
                if now-checked<86400:
                    seen.setdefault(job['id'],dict(job,stale=True,checked=checked))
    data=dict(updated=now,jobs=list(seen.values()),demo=False,failures=failures,version=2)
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
        if (CACHE.exists() and time.time()-CACHE.stat().st_mtime<INTERVAL
                and json.loads(CACHE.read_text(encoding='utf8')).get('version')==2):
            print('Using recent cache.',flush=True)
            return True
        print('Current feed matches:',refresh(boards=BOARDS),flush=True)
        return True
    except ERRORS:
        print('Feed unavailable or invalid. Last successful snapshot preserved.',flush=True)
        return False

def snapshot(path=CACHE, directory=SITE/'reviewed.json', today=None):
    """Keep dated human reviews separate from automatic feed timestamps."""
    data=json.loads(path.read_text(encoding='utf8'))
    today=today or dt.datetime.now(dt.timezone.utc).date()
    data['day']=today.isoformat()
    existing={j['id'] for j in data['jobs']}
    if directory.is_file() and directory.resolve()==directory:
        for rec in json.loads(directory.read_text(encoding='utf8')):
            age=(today-dt.date.fromisoformat(rec['reviewed'])).days
            if not 0<=age<14:
                continue
            if 'annotate' in rec:
                for job in data['jobs']:
                    if job['url']==rec['annotate']:
                        job.update(language=rec['language'],note=rec['note'])
                continue
            if rec['url'] in existing:
                continue
            existing.add(rec['url'])
            data['jobs'].append(dict(rec,id=rec['url'],source='Employer review',date=None,
                                     field='Security',germany=True,
                                     level='Early career' if rec['kinds'] else 'Unspecified'))
    return json.dumps(data).encode()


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
        body=snapshot() if path==CACHE else path.read_bytes()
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
