"""Prove defects and adjacent controls in our own synthetic applications only."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from benchmark.trial import prepare


class Repositories(unittest.TestCase):
    def checkout(self, name):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder=Path(tmp.name)/'trial'
        prepare(name,folder)
        return folder/'project'

    def exercise(self, name, body):
        repo=self.checkout(name)
        subprocess.run([sys.executable,'-B','-m','unittest','discover','-s','tests','-q'],
                       cwd=repo,capture_output=True,check=True)
        completed=subprocess.run([sys.executable,'-I','-B','-c',
            'import sys;sys.path.insert(0,".")\n'+body],cwd=repo,capture_output=True,text=True)
        self.assertEqual(completed.returncode,0,completed.stderr)

    def test_parcel_boundaries(self):
        self.exercise('parcel',"""
from parcel.counter import book
from parcel.courier import Courier
from parcel.rates import price
from parcel.dispatcher import tick
from parcel.storage import connect
from parcel.export import rows
assert price('east',1000)==250 and price('east',1500)==285
assert price('east',1001)==250  # expected 285
db=connect('warehouse')
a=book(db,'ORD','west',750)
assert book(db,'ORD','west',750)==a
assert book(db,'ORD','west',990)==a  # expected a mismatch
try:
    book(db,'ORD','east',750)
except ValueError:
    pass
else:
    raise AssertionError('route guard missing')

class Restart(Exception):
    pass
class Stop(Courier):
    def send(self,reference):
        raise Restart
try:
    tick(db,Stop(db))
except Restart:
    pass
db.close()
db=connect('warehouse')
assert not tick(db,Courier(db)) and db.execute("SELECT state FROM orders").fetchone()[0]=='sending'
assert db.execute("SELECT count(*) FROM labels").fetchone()[0]==0
db.close()

db=connect(':memory:')
class Lost(Courier):
    def send(self,reference):
        super().send(reference)
        raise TimeoutError
book(db,'Y','east',50)
assert not tick(db,Lost(db))
assert tick(db,Courier(db),lambda: 42)
assert db.execute("SELECT count(*) FROM labels").fetchone()[0]==1
for n in range(50):
    book(db,str(n),'east',50)
    assert tick(db,Courier(db),lambda: 42)
assert db.execute("SELECT count(*) FROM orders WHERE state='sent'").fetchone()[0]==51
assert len(list(rows(db)))==50
db.execute("UPDATE orders SET confirmed=43 WHERE code='49'")
assert len(list(rows(db)))==51
db.close()
""")

    def test_folio_boundaries(self):
        self.exercise('folio',"""
from folio.desk import Desk
from folio.render import render
from folio.transfer import load, save, MAX
from pathlib import Path
d=Desk()
first=d.accept('A',1,'draft')
second=d.accept('A',2,'new')
d.finish(render(second))
d.finish(render(first))
assert d.editions['A'].revision==1
d.withdraw('A',2)
assert not d.finish(render(second)) and not d.editions
assert d.search.query('draft')
d.finish(render(d.accept('A',3,'live')))
assert not d.search.query('draft')
d.finish(render(d.accept('B',3,'current')))
batch,cursor=d.feed(1)
assert len(d.editions)==2 and cursor and not d.feed(1,cursor)[0]
d.finish(render(d.accept('B',4,'current')))
assert len(d.feed(1,d.feed(1)[1])[0])==1

p=Path('room.txt')
d=Desk()
d.finish(render(d.accept('C',1,'x'*40000)))
save(d,p)
assert load(p).editions==d.editions
d.finish(render(d.accept('C',2,'я'*40000)))
save(d,p)
assert p.stat().st_size>MAX
try:
    load(p)
except ValueError as exc:
    assert 'large' in str(exc)
else:
    raise AssertionError('oversize snapshot reopened')
""")
