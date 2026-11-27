import io,json,tarfile,tempfile,unittest,gzip
from pathlib import Path
from lcoc import parse_lcoc
from core import classify,read_archive,discover,scan,memory_inventory

class LcocTests(unittest.TestCase):
 def host(self,sensor='',sel='',raw=''):
  texts={'tmp/LCOC/FRU_Data':'Product Serial : DEMO\nProduct Name : P6220','tmp/LCOC/Sensor_Data':sensor,'tmp/LCOC/SEL_List':sel,'tmp/LCOC/SEL_RawData':raw}
  h=parse_lcoc(texts,Path('P6220_DEMO_20260527-1436.gz'));classify(h);return h
 def test_normal_presence_not_alarm(self):
  h=self.host('MEM_STATUS_01 | 0 | discrete | 0x4080\nCPU_STATUS_01 | 0 | discrete | 0x8080\nPSU_STATUS_01 | 0 | discrete | 0x0180\nFAN_STATUS_01 | 0 | discrete | 0x0280')
  self.assertFalse(any(x['level']=='当前' for x in h['findings']))
 def test_ce_yellow_ue_red(self):
  self.assertEqual(self.host('MEM_STATUS_01 | 0 | discrete | 0x4180')['status'],'警告')
  self.assertEqual(self.host('MEM_STATUS_01 | 0 | discrete | 0x4280')['status'],'故障')
 def test_power_input_not_module_failure(self):
  self.assertEqual(self.host('PSU_STATUS_01 | 0 | discrete | 0x1180')['status'],'警告')
  self.assertEqual(self.host('PSU_STATUS_01 | 0 | discrete | 0x0380')['status'],'故障')
 def test_off_not_fault(self):
  h=self.host('ACPI_PWR_STATUS | 0 | discrete | 0x2080')
  self.assertEqual(h['status'],'未见当前异常');self.assertEqual(h['findings'], [])
 def test_alias_recovery(self):
  sel='1 | 05/27/2026 | 14:00:00 | Memory #0x7a | Correctable ECC | Asserted\n2 | 05/27/2026 | 14:01:00 | Memory MEM_STATUS_27 | Correctable ECC | Deasserted'
  raw='SEL Record ID : 0001\n Sensor Number : 7a\nSEL Record ID : 0002\n Sensor Number : 7a'
  h=self.host('',sel,raw);self.assertEqual(len(h['history']),1);self.assertIn('恢复',h['history'][0]['message']);self.assertEqual(h['status'],'未见当前异常')
 def test_old_clock_never_recent(self):
  h=self.host('', '1 | 01/01/2000 | 00:00:00 | Memory #0x7a | Uncorrectable ECC | Asserted')
  self.assertEqual(h['status'],'未见当前异常');self.assertIn('时钟',h['history'][0]['message'])
 def test_cached_inventory_not_health(self):
  texts={'tmp/LCOC/FRU_Data':'Product Serial : DEMO','conf/redfish/bios/inventory.json.gz':json.dumps({'Memory':[{'Id':'01','CapacityMiB':32768,'SerialNumber':'RAM1','Status':{'Health':'OK'}}]})}
  h=parse_lcoc(texts,Path('demo'));rows=memory_inventory(h['texts']);self.assertEqual(rows[0]['sn'],'RAM1');self.assertIn('缓存',rows[0]['health'])
 def test_archives_and_secrets(self):
  with tempfile.TemporaryDirectory() as d:
   for name in ['P6220_DEMO_20260527-1436.gz','P6220_DEMO_20260526-1436']:
    with tarfile.open(Path(d)/name,'w') as t:
     for n,b in {'tmp/LCOC/FRU_Data':b'Product Serial : DEMO','conf/private.key':b'SECRET','conf/redfish/bios/inventory.json.gz':gzip.compress(b'{}')}.items():
      m=tarfile.TarInfo(n);m.size=len(b);t.addfile(m,io.BytesIO(b))
   files=discover(d);self.assertEqual(len(files),2);self.assertNotIn('conf/private.key',read_archive(files[0]));r=scan(files);self.assertFalse(r['errors']);self.assertEqual(len(r['hosts']),1);self.assertEqual(r['hosts'][0]['collected'],'2026-05-27 14:36:00')
if __name__=='__main__':unittest.main()
