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

    def test_missing_is_not_reported_as_alarm(self):
        self.assertEqual(parse(self.package({}))['status'], '未见当前异常')

    def test_unknown_storage_is_omitted_but_explicit_disk_error_still_exports(self):
        storage = ('RAID Controller #0 Information\nController Name : Demo\nController Health : Unknown\n'
                   'Logical Drive Information\nTarget ID : 0\nState : Unknown\n'
                   'Physical Drives Information\nID : 0\nDevice Name : DiskPlaceholder\n'
                   'Serial Number : N/A\nHealth Status : Normal\nFirmware State : Unknown\n')
        p = self.package({'RAID_Controller_Info.txt': storage})
        result = scan([p])
        h = result['hosts'][0]
        self.assertEqual(h['findings'], [])
        self.assertEqual(h['disks'], [])
        self.assertEqual(h['components']['存储'], '')
        out = p.parent / 'report'
        html = export(result, out).read_text(encoding='utf8')
        self.assertNotIn('数据缺项', html)
        self.assertNotIn('DiskPlaceholder', (out / '硬盘明细.csv').read_text(encoding='utf-8-sig'))
        failed = self.package({'RAID_Controller_Info.txt': storage +
                               'ID : 1\nDevice Name : DiskFailed\nHealth Status : Failed\n'})
        h = parse(failed)
        self.assertEqual(h['status'], '故障')
        self.assertEqual([d['Device Name'] for d in h['disks']], ['DiskFailed'])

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
        self.assertEqual(h['status'], '未见当前异常')
        self.assertTrue(any('不可纠正' in x['message'] for x in h['history']))

    def test_confirmed_disk_failure_red(self):
        h=parse(self.package({'RAID_Controller_Info.txt':'RAID Controller #0 Information\nController Name : Test\nController Health : Normal\nPhysical Drives Information\nID : 0\nDevice Name : Disk0\nHealth Status : Failed\nFirmware State : FAILED'}))
        self.assertEqual(h['status'],'故障')
        self.assertIn('Disk0',h['problem_summary'])

    def test_ce_yellow_not_failure(self):
        h=parse(self.package({'fdm_output':'2026-11-16 06:00:00 UTC: DIMM120 correctable error rate exceeded threshold'}))
        self.assertEqual(h['status'],'警告')
        self.assertTrue(any(x.get('severity')=='警告' for x in h['findings']))

    def test_verified_replacement_splits_slot_events_without_hiding_current_alert(self):
        header = 'slot(col 1),dimm location(col 2),dimm name(col 3),size(col 4),sn(col 5),health(col 6)\n'
        row = 'Memory0,Board,DIMM120,64 GB,0123ABCD,OK\n'
        base = ('2026-11-16T06:42:25+00:00 DEMO0000000000000001 sensor_alarm: '
                '15,2026-11-16 06:42:24,Normal,0x01000041,Asserted,'
                'DIMM120 is replaced from SN(1111000011223344) to SN(222200000123ABCD).')
        ce = '2026-11-16 06:30:00 UTC: DIMM120 correctable error rate exceeded threshold'
        def run(remote=base, mem=row, fdm=ce, active=BASE['current_event.txt']):
            return parse(self.package({'fruinfo.txt': FRU, 'remote_log': remote,
                                       'mem_info': header + mem, 'fdm_output': fdm,
                                       'current_event.txt': active}))
        h = run(base + '\n' + base)
        self.assertEqual(h['status'], '未见当前异常')
        swap, prior = h['history']
        self.assertEqual(swap['level'], '换件记录')
        self.assertIn('1111000011223344 → 222200000123ABCD', swap['message'])
        self.assertIn('14:42:24', swap['message'])
        self.assertEqual(prior['level'], '换件前记录')
        self.assertEqual(prior['evidence'], ce)
        self.assertFalse(any(x['component'] == 'DIMM120' for x in h['findings']))

        other_time = ce.replace('06:30:00', '06:42:24')
        later = ce.replace('06:30:00', '06:50:00')
        other_slot = ce.replace('DIMM120', 'DIMM121')
        h = run(fdm='\n'.join((ce, other_time, later, other_slot)),
                active='Major Warning: DIMM120 uncorrectable ECC')
        self.assertEqual(h['status'], '故障')
        self.assertTrue(any(x['level'] == '当前' and x['component'] == '活动告警' for x in h['findings']))
        self.assertTrue(any(x['component'] == 'DIMM121' and x['evidence'] == other_slot for x in h['findings']))
        item = next(x for x in h['findings'] if x['component'] == 'DIMM120')
        self.assertEqual(item['evidence'], later)
        self.assertIn('2条', item['message'])  # The exact cutoff second is not dropped.

        for label, remote, mem in (
            ('no evidence', '', row),
            ('wrong host', base.replace('DEMO0000000000000001','OTHER0000001'), row),
            ('empty inventory', base, ''),
            ('SN mismatch', base, row.replace('0123ABCD', '0000ABCD')),
            ('duplicate slot', base, row * 2),
            ('same eight digit suffix on both', base.replace('1111000011223344','111100000123ABCD'), row),
            ('old SN may just be shortened', base.replace('1111000011223344','0123ABCD'), row),
            ('invalid clock', base.replace('06:42:25', '06:52:25'), row),
            ('future swap', base.replace('06:42:', '07:42:'), row),
            ('conflicting replacement', base + '\n' + base.replace('1111000011223344','3333000011223344'), row),
            ('later removal', base + '\n' + base.replace('06:42:', '06:54:').replace('222200000123ABCD','NO DIMM'), row),
        ):
            with self.subTest(label=label):
                h = run(remote=remote, mem=mem)
                self.assertTrue(any(x['component'] == 'DIMM120' for x in h['findings']))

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
