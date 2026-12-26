from pathlib import Path
import http.client
import json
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
