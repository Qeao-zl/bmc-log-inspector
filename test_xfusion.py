import unittest
from core import inventory_presence,memory_inventory,hardware_details,fan_speeds,raid_parse
class XfusionFormats(unittest.TestCase):
 def test_unknown_memory_not_healthy(self):
  t={'mem_info':'slot(col 1),dimm name(col 2),size(col 3),manufacturer(col 4),sn(col 5),part number(col 6),health(col 7)\nMemory030,DIMM030,Unknown,Unknown,Unknown,Unknown,OK'}
  r=memory_inventory(t)[0]
  self.assertEqual(inventory_presence(r),'unknown');self.assertEqual(r['health'],'未判定')
  self.assertIn('信息不完整的槽位',hardware_details(t,'mem_info'))
 def test_populated_memory_with_partial_identity(self):
  self.assertEqual(inventory_presence({'size':'32768 MB','sn':'Unknown'}),'present')
 def test_dual_rotor(self):
  self.assertEqual(fan_speeds('4080 /4080'),[4080,4080]);self.assertEqual(fan_speeds('0 / 4000'),[0,4000])
  self.assertEqual(fan_speeds('na / 4000'),[4000])
 def test_placeholder_drive(self):
  d=raid_parse('Pass Through Drives Information\nID : 0\nDevice Name : Disk0\nModel : N/A\nSerial Number : N/A\nCapacity : N/A\nHealth Status : Normal')['disks'][0]
  self.assertTrue(d['inventory_incomplete']);self.assertNotEqual(d['Health Status'],'Normal')
 def test_drive_fault_not_hidden(self):
  d=raid_parse('Pass Through Drives Information\nID : 0\nHealth Status : Failed')['disks'][0]
  self.assertEqual(d['Health Status'],'Failed')
