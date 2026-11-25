import unittest
from inventory_view import collect_parts, format_memory_mib, memory_mib

class InventoryViewTests(unittest.TestCase):
    def test_memory_capacity_uses_readable_binary_units(self):
        self.assertEqual(format_memory_mib(sum(memory_mib('65536 MB') for _ in range(16))), '1 TiB')
        self.assertEqual(format_memory_mib(memory_mib('65536 MB')), '64 GiB')
        self.assertEqual(format_memory_mib(memory_mib('32768 MiB') + memory_mib('64 GB')), '96 GiB')
        self.assertEqual(format_memory_mib(memory_mib('1.5 TiB')), '1.5 TiB')
        self.assertIsNone(memory_mib('未提供'))
        self.assertIsNone(memory_mib('0 MB'))

    def test_malformed_inventory_stays_unconfirmed(self):
        result=collect_parts({'texts':{'mem_info':'slot(col 1), size(col 2), health(col 3)\nMemory1, Unknown, OK\nMemory2, NO DIMM, OK\nMemory3, 40 GB'}})
        rows=result['内存']
        self.assertEqual([r.state for r in rows],['槽位信息不完整','空槽','槽位信息不完整'])
        self.assertEqual(dict(rows[0].fields)['健康状态（原始字段）'],'未判定')
        self.assertEqual(dict(rows[2].fields)['容量'],'未提供')

    def test_speed_and_source_are_not_inferred(self):
        result=collect_parts({'texts':{'派生清单（BIOS缓存）/mem_info':'slot(col 1), size(col 2), speed(col 3), sn(col 4)\nMemory1, 32 GB, 5600 MT/s, DEMO',
                                       'static/hardware_info.ini':'[Fan1]\nSpeed=5100 RPM\n[Power 1]\nPower Status=Input normal, output normal',
                                       'static/sensor_info.ini':'Board Temp | 41 | degrees C | ok'},
                              'disks':[{'Device Name':'Slot 0','controller':'0','Model':'Demo'}],
                              'smart':[{'file':'disk-not-mapped/SMARTAttribute','attributes':{'5':{'name':'Reallocated','raw':'0'}}}]})
        ram=result['内存'][0]
        self.assertEqual(ram.state,'BIOS 缓存')
        self.assertEqual(dict(ram.fields)['实际运行速率'],'未提供')
        self.assertEqual(dict(ram.fields)['额定 / 支持速率'],'5600 MT/s')
        self.assertEqual(result['风扇'][0].line,1)
        self.assertEqual(result['电源'][0].line,3)
        self.assertIn('未核验磁盘关联',result['硬盘'][1].state)
        self.assertEqual(dict(result['温度'][0].fields)['读数'],'41')

if __name__=='__main__':
    unittest.main()
