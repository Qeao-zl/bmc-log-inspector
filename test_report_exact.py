import csv
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from core import export, fru_fields, ip_from_net_info, parse
from report_xlsx import MAIN

FRU = '''FRU Device Description : PSU1 (ID 5)
Product Name : Power Example
Product Serial Number : NOT-THE-SERVER
FRU Device Description : Builtin FRU Device (ID 0, Mainboard)
Product Name : Demo 0023 Model
Product Serial Number : 000012340000000000001
Product Manufacturer : Demo Manufacturer
FRU Device Description : Builtin FRU Device (ID 17, Adapter)
Product Name : Not a server
Product Serial Number : OTHER
'''

class ReportExactTests(unittest.TestCase):
    def test_multifru_scopes_identity(self):
        self.assertEqual(fru_fields(FRU), {'model':'Demo 0023 Model', 'sn':'000012340000000000001', 'vendor':'Demo Manufacturer'})
        self.assertEqual(fru_fields(FRU.replace('\n','\n\r')), fru_fields(FRU))
        bmc0 = FRU.replace('ID 0, Mainboard', 'FRUID 0, BMC')
        self.assertEqual(fru_fields(bmc0), fru_fields(FRU))
        accessory = FRU.split('FRU Device Description : Builtin')[0]
        self.assertEqual(fru_fields(accessory), {'model':'', 'sn':'', 'vendor':''})
        conflict = FRU + FRU.replace('Demo 0023 Model', 'Different model')
        self.assertEqual(fru_fields(conflict)['model'], '')
        self.assertEqual(fru_fields(conflict)['sn'], '000012340000000000001')

    def test_management_address_not_pcie_or_malformed(self):
        pcie = 'EthGroup ID : 9\nNet Type : PCIE\nIP Address : 192.0.2.10\n'
        self.assertEqual(ip_from_net_info(pcie), '')
        self.assertEqual(ip_from_net_info('IP Address : 192.0.2.1034\n'), '')
        shared = 'EthGroup ID : 1\nNet Type : Shared\nIP Address : 192.0.2.123\n'
        self.assertEqual(ip_from_net_info(pcie + shared), '192.0.2.123')
        self.assertEqual(ip_from_net_info(shared + shared.replace('.123', '.124')), '')

    def test_export_keeps_strings_and_per_slot_pairing(self):
        serials = ['00098541','123456789012345678901','123456789012345678902','1E012345','00098541','', '=1+2']
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'Datacollect_TEST_20261127110000.zip'
            with ZipFile(p, 'w') as z:
                z.writestr('AppDump/FruData/fruinfo.txt', FRU)
                z.writestr('net_info.txt', 'EthGroup ID : 0\nNet Type : Dedicated\nIP Address : 192.0.2.101\n')
                z.writestr('mem_info', 'Slot(col 1), DIMM Name(col 2), Part Number(col 3), SN(col 4), Size(col 5)\n'
                           + ''.join(f'Memory{i},DIMM_{i},000045, {s}, 64 GB\n' for i,s in enumerate(serials)))
            h = parse(p)
            h['disks'] = [{'Model':'00000123', 'Serial Number':'000098765432100000001'}]
            out = Path(d) / 'report'
            export({'hosts':[h], 'errors':[], 'recent_days':7}, out)
            with ZipFile(out / '硬件巡检明细.xlsx') as z:
                def cells(i, col):
                    sheet = ET.fromstring(z.read(f'xl/worksheets/sheet{i}.xml'))
                    found = [x for x in sheet.findall(f'.//{{{MAIN}}}c') if x.get('r', '').rstrip('0123456789') == col][1:]
                    self.assertTrue(all(x.attrib.get('t') == 'inlineStr' and x.find(f'{{{MAIN}}}f') is None for x in found))
                    return [(x.find(f'.//{{{MAIN}}}t').text or '') for x in found]
                self.assertEqual(cells(1,'A'), ['192.0.2.101'])
                self.assertEqual(cells(1,'B'), ['Demo 0023 Model'])
                self.assertEqual(cells(1,'C'), ['000012340000000000001'])
                self.assertEqual(cells(2,'F'), ['00000123'])
                self.assertEqual(cells(2,'H'), ['000098765432100000001'])
                self.assertEqual(cells(3,'F'), [f'DIMM_{i}' for i in range(len(serials))])
                self.assertEqual(cells(3,'N'), serials)
            with (out/'内存明细.csv').open(encoding='utf-8-sig',newline='') as f:
                self.assertEqual([r['内存序列号'] for r in csv.DictReader(f)],serials[:-1]+["'=1+2"])

class HorizontalPrefixTests(unittest.TestCase):
    def test_server_blocks_are_horizontal_and_cross_reference_correct_group(self):
        from memory_sheets import serial_sheets
        from report_xlsx import write_workbook
        groups = [(f'SERVER-{i:02}', '', '', [{'sn':f'000985{i:02}'}]) for i in range(1,12)]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'wide.xlsx'
            write_workbook(path,serial_sheets(groups))
            with ZipFile(path) as z:
                ns = {'m': MAIN}
                entry = ET.fromstring(z.read('xl/worksheets/sheet2.xml'))
                cross = ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
                lookup = lambda xml, ref, suffix: xml.find(f".//m:c[@r='{ref}']/{suffix}",ns).text
                for index, col in [(1, 'C'), (2, 'F'), (3, 'I'), (11, 'AG')]:
                    self.assertEqual(lookup(entry, f'{col}1', 'm:is/m:t'), f'SERVER-{index:02}')
                for col in ['A', 'B', 'D', 'E', 'AE', 'AF']:
                    self.assertIsNone(lookup(entry, f'{col}1', 'm:is/m:t'))
                self.assertIsNone(entry.find('m:mergeCells', ns))
                self.assertEqual(lookup(entry,'E3','m:is/m:t'),'00098502')
                self.assertEqual(lookup(entry,'F3','m:f'),'IF(E3="","",D3&E3)')
                self.assertEqual(lookup(entry,'AG3','m:f'),'IF(AF3="","",AE3&AF3)')
                self.assertIn("'内存序列号补录'!F3", lookup(cross,'B2','m:f'))
                self.assertIn("'内存序列号补录'!AG3", lookup(cross,'K2','m:f'))
