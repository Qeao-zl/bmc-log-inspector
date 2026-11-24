import io
import shutil
import tarfile
import unittest
import uuid
import zipfile
from pathlib import Path

TEST_TMP = Path(__file__).resolve().parent.parent / '_cases_tmp'


def case_dir():
    TEST_TMP.mkdir(exist_ok=True)
    d = TEST_TMP / ('t_' + uuid.uuid4().hex[:8])
    d.mkdir()
    return d

from core import parse, scan, export, raid_parse, discover

BASE = {'current_event.txt': 'System in health state.', 'time_zone.txt': 'Timezone : UTC(UTC)',
        'dump_log': 'begin at 2026-11-16 07:00:00', 'sensor_info.txt': 'sensor header'}
FRU = ('FRU Device Description : Builtin FRU Device (ID 0, Mainboard)\n'
       ' Product Manufacturer  : PowerLeader\n'
       ' Product Name          : PR210K\n'
       ' Product Serial Number : DEMO0000000000000001\n')
NET = ('EthGroup ID               :  1\n'
       'Net Type                  :  Dedicated\n'
       'IP Address                :  10.9.8.7\n'
       'Backup IP Address         :  192.168.2.100 (Deactivated)\n'
       '\n'
       'EthGroup ID               :  3\n'
       'Net Type                  :  PCIE\n'
       'IP Address                :  1.2.3.4\n')


class ParserTests(unittest.TestCase):
    def package(self, extra, name='Datacollect_SN123_20261116150000.zip', folder='10.1.2.3'):
        d = case_dir() / folder
        self.addCleanup(shutil.rmtree, d.parent, ignore_errors=True)
        d.mkdir(parents=True)
        p = d / name
        with zipfile.ZipFile(p, 'w') as z:
            for n, s in (BASE | extra).items():
                z.writestr('dump_info/' + n, s)
        return p

    def test_recent_and_history(self):
        p = self.package({'fdm_output': '2026-11-16 06:34:46 UTC: DIMM120 correctable error rate exceeded threshold\n'
                                        '2026-07-23 17:21:48 UTC: DIMM140 uncorrect error'})
        h = parse(p)
        self.assertEqual(h['collected'], '2026-11-16 15:00:00')
        self.assertTrue(any(x['level'] == '近期' for x in h['findings']))
        self.assertEqual(len(h['history']), 1)

    def test_missing_is_not_healthy(self):
        self.assertEqual(parse(self.package({}))['status'], '数据缺项')

    def test_raid0_not_fault(self):
        r = raid_parse('RAID Controller #0 Information\nController Name : Test\nController Health : Normal\n'
                       'Logical Drive Information\nTarget ID : 0\nType : RAID0\nState : Optimal\n'
                       'PD participating in LD (ID#) : 0,1\nPhysical Drives Information\nID : 0\n'
                       'Device Name : Disk0\nHealth Status : Normal')
        self.assertIn('RAID0', r['disks'][0]['阵列'])
        h = parse(self.package({'RAID_Controller_Info.txt': 'RAID Controller #0 Information\nController Name : Test\n'
                                                           'Controller Health : Normal\nLogical Drive Information\n'
                                                           'Target ID : 0\nType : RAID0\nState : Optimal'}))
        self.assertFalse(any('RAID0' in x['message'] for x in h['findings']))

    def test_corrupt_and_export_escape(self):
        p = self.package({})
        bad = p.parent / 'bad.zip'
        bad.write_bytes(b'broken')
        result = scan([p, bad])
        self.assertEqual(len(result['errors']), 1)
        result['hosts'][0]['sn'] = '<script>alert(1)</script>'
        target = export(result, p.parent / 'out')
        self.assertNotIn('<script>', target.read_text(encoding='utf8'))

    def test_duplicate_latest(self):
        p = self.package({})
        r = scan([p, p])
        self.assertEqual(len(r['hosts']), 1)

    def test_no_path_traversal(self):
        p = self.package({})
        with zipfile.ZipFile(p, 'a') as z:
            z.writestr('../../escape.txt', 'x')
        parse(p)
        self.assertFalse((p.parent.parent / 'escape.txt').exists())

    def test_other_alarm_and_recovery(self):
        h = parse(self.package({'fdm_output': '2026-11-16 06:00:00 UTC: [Major Warning] CPU2 fault\n'
                                             '2026-11-16 06:01:00 UTC: [Major Warning] CPU2 recovered'}))
        self.assertTrue(any(x['component'] == 'CPU2' and x['level'] == '近期' for x in h['findings']))
        self.assertTrue(any('恢复记录' in x['message'] for x in h['history']))

    def test_identity_from_archive_content(self):
        # 目录名和文件名都不含地址/序列号时，仍应从 BMC 网口配置和 FRU 取得身份。
        p = self.package({'AppDump/FruData/fruinfo.txt': FRU, 'AppDump/NetConfig/net_info.txt': NET},
                         name='server-log.zip', folder='downloads')
        h = parse(p)
        self.assertEqual(h['ip'], '10.9.8.7')          # 优先 Dedicated，忽略 PCIE 口地址
        self.assertEqual(h['ip_source'], 'BMC网口配置')
        self.assertEqual(h['sn'], 'DEMO0000000000000001')
        self.assertEqual(h['sn_source'], 'FRU')
        self.assertEqual(h['model'], 'PR210K')
        self.assertEqual(h['vendor'], 'PowerLeader')

    def test_fru_sn_wins_over_filename(self):
        p = self.package({'AppDump/FruData/fruinfo.txt': FRU}, name='Datacollect_WRONGSN_20261116150000.zip')
        h = parse(p)
        self.assertEqual(h['sn'], 'DEMO0000000000000001')

    def test_inner_tar_sn_fallback(self):
        d = case_dir() / 'downloads'
        self.addCleanup(shutil.rmtree, d.parent, ignore_errors=True)
        d.mkdir()
        p = d / 'backup.zip'
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode='w:gz') as t:
            data = b'System in health state.'
            info = tarfile.TarInfo('dump_info/dump_info_DEMO0000000000000002.tar.gz')
            info.size = 0
            t.addfile(info, io.BytesIO(b''))
            info2 = tarfile.TarInfo('dump_info/current_event.txt')
            info2.size = len(data)
            t.addfile(info2, io.BytesIO(data))
        with zipfile.ZipFile(p, 'w') as z:
            z.writestr('dump_info_DEMO0000000000000002.tar.gz', buf.getvalue())
        h = parse(p)
        self.assertEqual(h['sn'], 'DEMO0000000000000002')
        self.assertEqual(h['sn_source'], '采集包内文件名')

    def test_discover_renamed_archive(self):
        p = self.package({'AppDump/FruData/fruinfo.txt': FRU}, name='server-log.zip', folder='downloads')
        other = p.parent / 'other.zip'
        with zipfile.ZipFile(other, 'w') as z:
            z.writestr('readme.txt', 'x')
        found = [str(x) for x in discover(p.parent)]
        self.assertIn(str(p), found)
        self.assertNotIn(str(other), found)

    def test_ip_from_folder_only(self):
        h = parse(self.package({}))
        self.assertEqual(h['ip'], '10.1.2.3')
        self.assertEqual(h['ip_source'], '采集目录名')

    def test_old_uce_not_current_failure(self):
        h = parse(self.package({'fdm_output': '2026-07-23 03:59:42 UTC: [Major Warning],DIMM140 uncorrect error'}))
        self.assertEqual(h['status'], '数据缺项')
        self.assertTrue(any('不可纠正' in x['message'] for x in h['history']))

    def test_confirmed_disk_failure_red(self):
        h=parse(self.package({'RAID_Controller_Info.txt':'RAID Controller #0 Information\nController Name : Test\nController Health : Normal\nPhysical Drives Information\nID : 0\nDevice Name : Disk0\nHealth Status : Failed\nFirmware State : FAILED'}))
        self.assertEqual(h['status'],'故障')
        self.assertIn('Disk0',h['problem_summary'])

    def test_ce_yellow_not_failure(self):
        h=parse(self.package({'fdm_output':'2026-11-16 06:00:00 UTC: DIMM120 correctable error rate exceeded threshold'}))
        self.assertEqual(h['status'],'警告')
        self.assertTrue(any(x.get('severity')=='警告' for x in h['findings']))

    def test_active_warning_not_red(self):
        h=parse(self.package({'current_event.txt':'Minor Warning: CPU1 temperature high'}))
        self.assertEqual(h['status'],'警告')
        self.assertIn('temperature high',h['problem_summary'])

    def test_html_colors_and_details(self):
        p=self.package({'current_event.txt':'Disk0 FAILED'})
        h=parse(p);result=scan([p]);f=export(result,p.parent/'export')
        text=f.read_text(encoding='utf8')
        self.assertIn('class="fault"',text)
        self.assertIn('具体问题',text)
        self.assertNotIn('需复核',text)

    def test_voltage_out_of_range_is_a_finding(self):
        h = parse(self.package({'maintenance_log': '2026-11-16 02:39:20 ERROR: SVR-0072001,'
                                                   'the voltage of 12V_4_Volt  is 13.541000  out of range[8.710000, 13.530000]'}))
        self.assertTrue(any('电压越限' in x['message'] for x in h['findings']))

    def test_cst_timezone_not_shifted_twice(self):
        p = self.package({'time_zone.txt': 'Timezone  :  CST(UTC+08:00)',
                          'dump_log': 'begin at 2026-11-16 15:00:00',
                          'maintenance_log': '2026-11-16 14:00:00 ERROR: SVR-0072001,the voltage of 12V_4_Volt is 13.55 out of range'},
                         name='Datacollect_SN123_20261116150000.zip')
        h = parse(p)
        self.assertEqual(h['collected'], '2026-11-16 15:00:00')
        self.assertTrue(any('电压越限' in x['message'] for x in h['findings']))


class MemoryInventoryTests(unittest.TestCase):
    def test_header_mapping_empty_and_malformed(self):
        from core import memory_inventory
        rows=memory_inventory({'dump/mem_info':'slot(col 1), SN(col 2), size(col 3), dimm name(col 4)\nMemory000, DEMO-RAM, 32768 MB, DIMM000\nMemory001, NO DIMM, Unknown, DIMM001\nMemory002, short'})
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]['sn'],'DEMO-RAM')
        self.assertEqual(rows[0]['dimm name'],'DIMM000')
        self.assertEqual(rows[0]['size'],'32768 MB')
        self.assertIn('字段格式未识别',rows[1]['note'])


if __name__ == '__main__':
    unittest.main()
