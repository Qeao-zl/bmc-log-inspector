"""Synthetic end-to-end export check for the source or the packaged Windows EXE."""
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile

NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
SERIALS = ['00098541', '012345678901234501', '012345678901234502']

def verify_export(command, work):
    inputs = work / 'synthetic-input'
    folder = inputs / '192.0.2.101'
    folder.mkdir(parents=True)
    fru = ('FRU Device Description : Builtin FRU Device (FRUID 3, PSU2)\n'
           ' Product Name : SYNTHETIC-PSU\n Product Serial Number : PSU0\n'
           'FRU Device Description : Builtin FRU Device (FRUID 0, BMC)\n'
           ' Product Name : SYNTHETIC-SERVER\n Product Serial Number : 0000012345\n')
    memory = 'Slot(col 1),DIMM Name(col 2),Part Number(col 3),SN(col 4),Size(col 5)\n'
    for n,sn in enumerate(SERIALS, 1):
        memory += f'Memory{n},DIMM_{n},0000123,{sn},64 GB\n'
    with ZipFile(folder / 'Datacollect_SYNTHETIC_20261127120000.zip', 'w') as z:
        z.writestr('dump_info/AppDump/FruData/fruinfo.txt', fru)
        z.writestr('dump_info/mem_info', memory)
    out = work / 'synthetic-output'
    subprocess.run([*command, '--scan', str(inputs), '--out', str(out)], cwd=work, check=True, timeout=45)
    with ZipFile(out / '硬件巡检明细.xlsx') as z:
        def cells(i, refs):
            xml = ET.fromstring(z.read(f'xl/worksheets/sheet{i}.xml'))
            values = []
            for ref in refs:
                cell = xml.find(f".//m:c[@r='{ref}']", NS)
                if cell is None or cell.attrib.get('t') != 'inlineStr' or cell.find('m:f', NS) is not None:
                    raise RuntimeError(f'Expected a text cell: sheet {i} {ref}')
                values.append(cell.find('m:is/m:t', NS).text)
            return values
        if cells(1, ['A2', 'B2', 'C2', 'O2']) != ['192.0.2.101', 'SYNTHETIC-SERVER', '0000012345', '采集目录名']:
            raise RuntimeError('Packaged export did not preserve system identity and BMC source')
        if cells(3, ['N2', 'N3', 'N4']) != SERIALS:
            raise RuntimeError('Packaged export did not preserve DIMM serials')

if __name__ == '__main__':
    from tempfile import TemporaryDirectory
    with TemporaryDirectory(prefix='inspector-export-smoke-') as tmp:
        verify_export([sys.executable, str(Path(__file__).with_name('app.py').resolve())], Path(tmp))
        print('XLSX end-to-end export passed')
