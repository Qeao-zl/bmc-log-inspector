import io,tarfile,tempfile,unittest
from pathlib import Path
from hdm import parse_hdm,read_hdm
from core import classify,discover,parse,_observed

FRU='[BaseBoard]\nProduct Product Name=Demo Server\nProduct Serial Number=DEMO-SERVER\nProduct Manufacturer=Demo\n'
RAID='''Logical Device Number 0
Logical Device Name :
Logical Device Status : Optimal
RAID Level : RAID1
Logical Device Member Information
Device0 : Capacity 1TB, Number Under BIOS 1, Status Online, Serial Number DISK001
Physical Device Information
Device ID : 1
Slot : Rear 3
Status : Online
ProductID : Test Drive
Serial Number : DISK001
Capacity : 1TB
'''
class HdmTests(unittest.TestCase):
 def host(self,raid=RAID):
  h=parse_hdm({'static/FruInfo.ini':FRU,'static/LSI_demo_raid_conf[3].txt':raid},Path('HDM_DEMO_20260312.sds'),observed=_observed);classify(h);return h
 def test_identity_and_volume_empty_name(self):
  h=self.host();self.assertEqual(h['sn'],'DEMO-SERVER');self.assertEqual(h['model'],'Demo Server');self.assertEqual(h['vds'][0]['State'],'Optimal');self.assertEqual(h['disks'][0]['阵列'],'VD 0 / RAID1');self.assertEqual(h['status'],'未见当前异常')
 def test_actual_fault_red(self):
  h=self.host(RAID.replace('Status : Online','Status : Failed'));self.assertEqual(h['status'],'故障')
 def test_no_raid_zero_alarm(self):
  self.assertEqual(self.host(RAID.replace('RAID1','RAID0'))['status'],'未见当前异常')
 def test_unparsed_events_are_not_alarms(self):
  self.assertEqual(self.host()['findings'], [])
 def test_7z_sds_and_whitelist(self):
  import py7zr
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);tar=p/'demo.sds'
   with tarfile.open(tar,'w') as t:
    for name,b in {'static/FruInfo.ini':FRU.encode(),'private.key':b'SECRET'}.items():
     m=tarfile.TarInfo(name);m.size=len(b);t.addfile(m,io.BytesIO(b))
   with py7zr.SevenZipFile(p/'demo.7z','w') as z:z.write(tar,'demo.sds')
   self.assertEqual(read_hdm(p/'demo.7z'),{'static/FruInfo.ini':FRU})
 def test_unsupported_not_silent(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)
   for ext in ['ahs','tzz']:
    f=p/('sample.'+ext);f.write_bytes(b'not decoded')
    with self.assertRaisesRegex(ValueError,'未作健康判断'):parse(f)
   self.assertEqual(len(discover(p)),2)
