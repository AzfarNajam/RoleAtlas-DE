from pathlib import Path
import http.client
import json
import datetime as dt
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

import atlas


def fixture(**fields):
    sample = dict(title="Junior Cyber Security Analyst", location="Berlin",
                  company_name="Test Works", remote=True,
                  job_types=["Teilzeit"], url="https://www.arbeitnow.com/jobs/example-123")
    return dict(sample, **fields)


class Checks(unittest.TestCase):
    def test_security_terms_and_false_positives(self):
        for title in ['Praktikum IT-Sicherheit','Intern Digital Forensics','Praxissemester DevSecOps',
                      'Pflichtpraktikum Informationssicherheit','Intern Identity and Access Management']:
            job=atlas.parse(fixture(title=title))
            self.assertEqual(job['field'],'Security')
            self.assertIn('Internship',job['kinds'])
            self.assertEqual(job['level'],'Early career')
        for title in ['Fachkraft für Arbeitssicherheit','Manager Cyber Insurance','Security Guard']:
            self.assertIsNone(atlas.parse(fixture(title=title)))
        self.assertEqual(atlas.parse(fixture(title='Staff Cybersecurity Specialist'))['level'],'Senior')

    def test_remote_signals(self):
        for term,mode in [('Hybrid','Hybrid'),('No remote','On-site'),('Remote nach Absprache','By agreement')]:
            self.assertEqual(atlas.parse(fixture(title='IT Security '+term))['mode'],mode)
        self.assertFalse(atlas.parse(fixture(location='Remote'))['germany'])
        self.assertTrue(atlas.parse(fixture(location='Remote Germany'))['germany'])
        self.assertIsNone(atlas.parse(fixture(location='Switzerland')))

    @patch('atlas.request')
    def test_employer_scope(self,request):
        url='https://jobs.ashbyhq.com/sosafe/00000000-0000-0000-0000-000000000000'
        row=dict(isListed=True,jobUrl=url,location='Barcelona',title='Cyber Security Intern',
                 employmentType='Intern',workplaceType='Remote',secondaryLocations=[dict(location='Berlin')])
        request.return_value={'jobs':[row,dict(row,isListed=False),dict(row,secondaryLocations=[]),
                                      dict(row,jobUrl=url+'/apply'),dict(row,jobUrl=url.replace('sosafe','other'))]}
        jobs=list(atlas.employer_jobs('sosafe'))
        self.assertEqual(len(jobs),1)
        self.assertEqual(jobs[0]['city'],'Berlin')
        self.assertIsNone(jobs[0]['date'])
        with self.assertRaises(ValueError):
            list(atlas.employer_jobs('../private'))

    @patch('atlas.time.sleep')
    @patch('atlas.employer_jobs',side_effect=TimeoutError)
    def test_partial_outage(self,employer_jobs,sleep):
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/'board.json'
            old=dict(atlas.parse(fixture()),provider='sosafe',checked=int(atlas.time.time())-80)
            path.write_text(json.dumps(dict(jobs=[old],updated=old['checked'])))
            atlas.refresh(path,lambda n:([fixture(url='https://www.arbeitnow.com/jobs/next')],False),['sosafe'])
            result=json.loads(path.read_text())
            self.assertEqual(result['failures'],['sosafe'])
            self.assertTrue(result['jobs'][1]['stale'])

    def test_review_expiration_and_duplicate(self):
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/'board.json'
            directory=Path(work)/'reviews.json'
            atlas.refresh(path,lambda n:([fixture()],False))
            rec=dict(reviewed='2030-01-01',url='https://example.org/job',kinds=['Internship'])
            directory.write_text(json.dumps([rec,rec]))
            self.assertEqual(len(json.loads(atlas.snapshot(path,directory,dt.date(2030,1,14)))['jobs']),2)
            self.assertEqual(len(json.loads(atlas.snapshot(path,directory,dt.date(2030,1,15)))['jobs']),1)

    def test_domain_and_mode(self):
        job = atlas.parse(fixture())
        self.assertEqual((job['field'], job['level'], job['mode'], job['kinds']),
                         ('Security', 'Early career', 'Remote', ['Part-time']))

    def test_vocabulary(self):
        for title in ['Praktikum Embedded Linux', 'IT security intern']:
            self.assertIn('Internship', atlas.parse(fixture(title=title))['kinds'])
        self.assertIn('Working student', atlas.parse(fixture(title='Werkstudent IT-Sicherheit'))['kinds'])
        self.assertIsNone(atlas.parse(fixture(title='Security Sales Manager')))
        self.assertIsNone(atlas.parse(fixture(location='Vienna, Austria')))

    def test_unknown_stays_unknown(self):
        job = atlas.parse(fixture(remote=False, job_types=None))
        self.assertIsNone(job['date'])
        self.assertFalse(job['kinds'])
        self.assertEqual(job['mode'], 'Unspecified')

    def test_hostile_fields(self):
        for url in ['javascript:alert(1)', 'https://www.arbeitnow.com.evil.example/jobs/x',
                    'https://www.arbeitnow.com/jobs/../x','https://www.arbeitnow.com/jobs/x?user=1']:
            self.assertIsNone(atlas.parse(fixture(url=url)))
        self.assertIsNone(atlas.parse(fixture(title='Security <img src=x>')))
        self.assertNotIn('description',atlas.parse(fixture(description='untrusted')))

    def test_mixed_dns_fails_closed(self):
        with patch.object(socket,'getaddrinfo',return_value=[
                (2,1,6,'',('8.8.8.8',443)),(2,1,6,'',('127.0.0.1',443))]):
            with self.assertRaises(ValueError):
                atlas.page(1)

    @patch('atlas.time.sleep')
    def test_pages_dedup_and_bound(self, sleep):
        numbers = []
        def feed(n):
            numbers.append(n)
            return [fixture(),fixture()],True
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'jobs.json'
            self.assertEqual(atlas.refresh(path,feed),1)
            self.assertEqual(numbers,[1,2,3,4,5])
            self.assertEqual(len(json.loads(path.read_text())['jobs']),1)

    def test_no_damage_on_failure(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'jobs.json'
            path.write_bytes(b'old')
            with self.assertRaises(ValueError):
                atlas.refresh(path,lambda n: ([],False))
            with patch('atlas.os.replace',side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    atlas.refresh(path,lambda n: ([fixture()],False))
            self.assertEqual(path.read_bytes(),b'old')
            self.assertEqual(list(path.parent.iterdir()),[path])

    def test_server_boundary(self):
        with atlas.ThreadingHTTPServer(('127.0.0.1',0),atlas.Handler) as server:
            server.live=False
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                for url,status in [('/.git/config',404),('/../atlas.py',404),
                                   ('/.cache/board.json',404),('/board.json',200),('/',200)]:
                    c=http.client.HTTPConnection(*server.server_address,timeout=3)
                    c.request('GET',url)
                    res=c.getresponse()
                    self.assertEqual(res.status,status)
                    if url=='/board.json':
                        self.assertTrue(json.loads(res.read())['demo'])
                    if url=='/':
                        self.assertIn("frame-ancestors 'none'",res.getheader('Content-Security-Policy'))
                    c.close()
                c=http.client.HTTPConnection(*server.server_address,timeout=3)
                c.request('GET','/',headers={'Host':'external.example'})
                self.assertEqual(c.getresponse().status,403)
                c.close()
            finally:
                server.shutdown()
