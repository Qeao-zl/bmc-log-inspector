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
  h=self.host();self.assertEqual(h['sn'],'DEMO-SERVER');self.assertEqual(h['model'],'Demo Server');self.assertEqual(h['vds'][0]['State'],'Optimal');self.assertEqual(h['disks'][0]['阵列'],'VD 0 / RAID1');self.assertEqual(h['status'],'快照未见异常')
 def test_actual_fault_red(self):
  h=self.host(RAID.replace('Status : Online','Status : Failed'));self.assertEqual(h['status'],'故障')
 def test_no_raid_zero_alarm(self):
  self.assertEqual(self.host(RAID.replace('RAID1','RAID0'))['status'],'快照未见异常')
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

class HdmSnapshotTests(unittest.TestCase):
 def test_nvme_slot_status_and_original_line(self):
  from inventory_view import collect_parts
  sample='''[NVME: NVMe #1]
Phy Slot : Front slot 20
Pd Status : Normal
SN : 00001234
Model Number : EXAMPLE
Capacity : 3.84TB
SMART Warnings : 0xff
[NVME: NVMe #2]
Phy Slot : Front slot 21
Pd Status : Failed
[NVME: NVMe #3]
Phy Slot : Front slot 22
Pd Status : Not Present
Model Number : Unknown
'''
  h=parse_hdm({'static/FruInfo.ini':FRU,'static/nvme_info.ini':sample},Path('HDM_DEMO_20260312.sds'),observed=_observed)
  classify(h)
  self.assertEqual(h['status'],'故障')
  self.assertIn('HDM 内部事件未解码',h['problem_summary'])
  self.assertEqual(h['collected'],'2026-03-12')
  self.assertEqual([d['Device Name'] for d in h['disks']],['Front slot 20','Front slot 21'])
  self.assertEqual(h['disks'][0]['Serial Number'],'00001234')
  self.assertEqual([(x['file'],x['line']) for x in h['findings']],[('static/nvme_info.ini',8)])
  parts=collect_parts(h)['硬盘']
  self.assertEqual([x.file for x in parts],['static/nvme_info.ini']*2)
  self.assertEqual([x.line for x in parts],[1,8])

 def test_same_dimm_slot_on_different_cpus(self):
  from core import memory_inventory
  sample='''[Memory Details: Dimm Index 0]
Location : Processor 1
Socket ID : A0
Status : Normal
Size : 32768 MB
Serial Number : 00000111
Maximum Frequency : 3200 MHz
Ranks : 2R DIMM
[Memory Details: Dimm Index 16]
Location : Processor 2
Socket ID : A0
Status : Failed
Size : 32768 MB
Serial Number : 00000112
'''
  h=parse_hdm({'static/FruInfo.ini':FRU,'static/hardware_info.ini':sample},Path('HDM_DEMO_20260312.sds'),observed=_observed)
  classify(h)
  rows=memory_inventory(h['texts'])
  self.assertEqual([r['dimm name'] for r in rows],['Processor 1 / A0','Processor 2 / A0'])
  self.assertEqual([r['sn'] for r in rows],['00000111','00000112'])
  self.assertEqual(rows[0]['current speed'],'')
  self.assertIn('Processor 2 / A0',h['findings'][0]['message'])
  self.assertEqual(h['status'],'故障')


class HdmHistoryTests(unittest.TestCase):
 def test_checked_sel_history_never_becomes_current_fault(self):
  from hdm import _sbe_text, SBE_PREFIX
  from core import export
  r=bytearray(50)
  r[0]=0xA8
  r[6:12]=bytes.fromhex('03 00 01 00 00 00')
  r[19]=2
  r[26]=4
  r[33:40]=b'CPU1_A0'
  r.extend(b'Uncorrectable ECC error')
  r[1:3]=len(r).to_bytes(2,'little')
  non_sel=bytearray(r)
  non_sel[19]=0xc0
  older=_sbe_text(r+non_sel)
  self.assertIn('识别 1 条 SEL 文本，共 2 个记录帧',older)
  self.assertNotIn('1970',older)
  with self.assertRaisesRegex(ValueError,'长度'):
   _sbe_text(r+r[:-4])
  name=SBE_PREFIX+'synthetic.sbe'
  h=parse_hdm({'static/FruInfo.ini':FRU,name:older},Path('HDM_DEMO_20260312.sds'),observed=_observed)
  classify(h)
  self.assertEqual(h['status'],'快照未见异常')
  self.assertEqual(h['findings'],[])
  self.assertEqual(h['history'][-1]['message'],'CPU1_A0：Uncorrectable ECC error')
  with tempfile.TemporaryDirectory() as tmp:
   from zipfile import ZipFile
   result={'hosts':[h],'errors':[],'recent_days':7}
   self.assertIn('原始字节偏移 0x00000000',export(result,tmp).read_text(encoding='utf-8'))
   with ZipFile(Path(tmp)/'硬件巡检明细.xlsx') as book:
    self.assertIn('SDS历史记录',book.read('xl/workbook.xml').decode('utf-8'))
