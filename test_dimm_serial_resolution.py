import csv
import io
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

from core import displayed_memory_rows, export, parse
from inventory_view import collect_parts
from test_core import BASE, FRU


HEADER = 'slot(col 1),dimm location(col 2),dimm name(col 3),size(col 4),sn(col 5),health(col 6)\n'
ROW = 'Memory0,Board,DIMM120,64 GB,0123abcd,OK\n'
FULL = 'ABCD99880123abcd'
DATE = '2026-11-16 06:42:24'


def tar(entries):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode='w:') as archive:
        for name, data in entries.items():
            data = data.encode() if isinstance(data, str) else data
            item = tarfile.TarInfo(name)
            item.size = len(data)
            archive.addfile(item, io.BytesIO(data))
    return out.getvalue()


def sel(*changes):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(['ID','Severity','Event Type','Event Description','Generation Time','Status','Event Code','Suggestion'])
    for i, (slot, old, new, when) in enumerate(changes):
        w.writerow([i,'Normal','Memory',f'{slot} is replaced from SN({old}) to SN({new}).',
                    when,'Asserted','0x01000041',''])
    return tar({'eo_sel.csv': out.getvalue()})


def remote(old, new, when=DATE, host='DEMO0000000000000001'):
    return (when.replace(' ', 'T')+f'+00:00 {host} sensor_alarm: 15,{when},Normal,'
            f'0x01000041,Asserted,DIMM120 is replaced from SN({old}) to SN({new}).')


class DimmSerialResolution(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def run_sample(self, evidence=None, log='', mem=ROW, tz='UTC(UTC)'):
        path = self.root / 'capture.tar'
        path.write_bytes(tar({**BASE,'fruinfo.txt':FRU,'mem_info':HEADER+mem,
                              'dump_log':'begin at 2026-11-16 07:00:00',
                              'time_zone.txt':tz,'remote_log':log,
                              **({'dump_info/AppDump/sensor_alarm/sel.tar':evidence} if evidence is not None else {})}))
        return parse(path)

    def test_sel_only_ui_csv_and_workbook(self):
        h = self.run_sample(sel(('DIMM120','NO DIMM',FULL,DATE)))
        row = next(displayed_memory_rows(h))
        self.assertEqual((row['raw sn'],row['sn']),('0123abcd',FULL))
        self.assertTrue(row['sn source'].endswith('!eo_sel.csv:2'))
        part = collect_parts(h)['内存'][0]
        self.assertEqual(dict(part.fields)['序列号'],FULL)
        self.assertEqual(dict(part.fields)['日志原始序列号'],'0123abcd')
        export({'hosts':[h],'errors':[],'recent_days':7}, self.root)
        data = list(csv.DictReader(io.StringIO((self.root/'内存明细.csv').read_text(encoding='utf-8-sig'))))[0]
        self.assertEqual(data['内存序列号'], FULL)
        self.assertEqual(data['日志原始内存序列号'], '0123abcd')
        with zipfile.ZipFile(self.root/'硬件巡检明细.xlsx') as book:
            xml = book.read('xl/worksheets/sheet5.xml').decode()
            self.assertIn('0123abcd', xml)
            self.assertIn(FULL, xml)

    def test_remote_keeps_source_case(self):
        self.assertEqual(next(displayed_memory_rows(self.run_sample(log=remote('NO DIMM',FULL))))['sn'],FULL)

    def test_conservative_fallbacks(self):
        normal = ('DIMM120','NO DIMM',FULL,DATE)
        cases = [
            ('different slot',sel(('DIMM121','NO DIMM',FULL,DATE)),'',ROW,'UTC(UTC)'),
            ('later nonmatch',sel(normal,('DIMM120',FULL,'BBBB0000FFFFFFFF','2026-11-16 06:43:24')),'',ROW,'UTC(UTC)'),
            ('later removal',sel(normal,('DIMM120',FULL,'NO DIMM','2026-11-16 06:43:24')),'',ROW,'UTC(UTC)'),
            ('same-second conflict',sel(normal,('DIMM120','NO DIMM','EEEE00000123abcd',DATE)),'',ROW,'UTC(UTC)'),
            ('future only',sel(('DIMM120','NO DIMM',FULL,'2026-11-16 07:01:00')),'',ROW,'UTC(UTC)'),
            ('different host',None,remote('NO DIMM',FULL,host='OTHER001'),ROW,'UTC(UTC)'),
            ('no clock',sel(normal),'',ROW,''),
            ('duplicate slot',sel(normal),'',ROW+ROW,'UTC(UTC)'),
            ('duplicate marked empty',sel(normal),'',ROW+ROW.replace('0123abcd','NO DIMM'),'UTC(UTC)'),
            ('bad tar',b'broken','',ROW,'UTC(UTC)'),
            ('both same tail with one source',sel(('DIMM120','EEEE00000123abcd',FULL,DATE)),'',ROW,'UTC(UTC)'),
        ]
        for label,data,log,mem,tz in cases:
            with self.subTest(label=label):
                h = self.run_sample(data,log,mem,tz)
                self.assertEqual(next(displayed_memory_rows(h))['sn'],'0123abcd')
                self.assertFalse(h.get('dimm_serials'))

    def test_complete_inventory_is_never_overwritten(self):
        h = self.run_sample(sel(('DIMM120','NO DIMM',FULL,DATE)),mem=ROW.replace('0123abcd','OLD-A123BCD'))
        self.assertEqual(next(displayed_memory_rows(h))['sn'],'OLD-A123BCD')
