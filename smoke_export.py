"""Synthetic end-to-end export check for the source or the packaged Windows EXE."""
import io
import json
import tarfile
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile

NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
SERIALS = ['00098541', '012345678901234501', '012345678901234502']
FULL_SERIAL = '1234567800098541'

def verify_export(command, work):
    inputs = work / 'synthetic-input'
    folder = inputs / '192.0.2.101'
    folder.mkdir(parents=True)
    fru = ('FRU Device Description : Builtin FRU Device (FRUID 3, PSU2)\n'
           ' Product Name : SYNTHETIC-PSU\n Product Serial Number : PSU0\n'
           'FRU Device Description : Builtin FRU Device (FRUID 0, BMC)\n'
           ' Product Name : SYNTHETIC-SERVER\n Product Serial Number : 0000012345\n')
    memory = 'Slot(col 1),DIMM Name(col 2),Part Number(col 3),SN(col 4),Size(col 5),Health(col 6)\n'
    for n,sn in enumerate(SERIALS, 1):
        memory += f'Memory{n},DIMM{n:03d},0000123,{sn},64 GB,OK\n'
    with ZipFile(folder / 'Datacollect_SYNTHETIC_20261127120000.zip', 'w') as z:
        z.writestr('dump_info/AppDump/FruData/fruinfo.txt', fru)
        z.writestr('dump_info/mem_info', memory)
        z.writestr('dump_info/current_event.txt', 'System in health state.')
        z.writestr('dump_info/dump_log', 'begin at 2026-11-27 04:00:00')
        z.writestr('dump_info/AppDump/BMC/time_zone.txt', 'UTC(UTC)')
        z.writestr('dump_info/LogDump/remote_log',
                   '2026-11-27T03:55:01+00:00 0000012345 sensor_alarm: '
                   '1,2026-11-27 03:55:00,Normal,0x01000041,Asserted,'
                   'DIMM001 is replaced from SN(0000000011223344) to SN(1234567800098541).')
        z.writestr('dump_info/fdm_output',
                   '2026-11-27 03:30:00 UTC: DIMM001 correctable error rate exceeded threshold')
        z.writestr('dump_info/RAID_Controller_Info.txt',
                   'Physical Drives Information\nID : 0\nDevice Name : Placeholder\n'
                   'Model : N/A\nSerial Number : N/A\nCapacity : N/A\nHealth Status : Normal')
    out = work / 'synthetic-output'
    subprocess.run([*command, '--scan', str(inputs), '--out', str(out)], cwd=work, check=True, timeout=45)
    analysis = json.loads((out / '分析结果.json').read_text(encoding='utf-8'))
    host, = analysis['hosts']
    if analysis['errors'] or host['findings'] or host['disks'] or host['status'] != '未见当前异常':
        raise RuntimeError('Packaged review should omit old alerts and unobserved disks')
    if {x['level'] for x in host['history']} != {'换件记录', '换件前记录'}:
        raise RuntimeError('Packaged review should preserve replacement and old ECC evidence')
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
        if cells(3, ['N2', 'N3', 'N4']) != [FULL_SERIAL, *SERIALS[1:]] or cells(3, ['V2']) != [SERIALS[0]]:
            raise RuntimeError('Packaged export did not preserve resolved and original DIMM serials')
        styles = ET.fromstring(z.read('xl/styles.xml'))
        text_styles = styles.find('m:cellXfs', NS)
        worksheet = ET.fromstring(z.read('xl/worksheets/sheet5.xml'))
        if worksheet.find('m:mergeCells', NS) is not None or cells(5, ['C1']) != ['0000012345']:
            raise RuntimeError('Server serial must occupy only the third column')
        for n, raw in enumerate(SERIALS, 3):
            a = worksheet.find(f".//m:c[@r='A{n}']", NS)
            b = worksheet.find(f".//m:c[@r='B{n}']", NS)
            c = worksheet.find(f".//m:c[@r='C{n}']", NS)
            if text_styles[int(a.get('s'))].get('numFmtId') != '49':
                raise RuntimeError('Prefix input must be formatted as Text')
            if b.find('m:is/m:t', NS).text != raw:
                raise RuntimeError('Incorrect unedited DIMM suffix')
            expected = FULL_SERIAL if n == 3 else raw
            formula = f'IF(B{n}="","",A{n}&B{n})'
            if n == 3:
                formula = f'IF(B{n}="","",IF(AND(A{n}="",EXACT(B{n},"{raw}")),"{expected}",A{n}&B{n}))'
            if c.find('m:f', NS).text != formula or c.find('m:v', NS).text != expected:
                raise RuntimeError('Incorrect prefix formula or initial display')
        cross = ET.fromstring(z.read('xl/worksheets/sheet4.xml'))
        if cross.find(".//m:c[@r='A1']/m:is/m:t", NS).text != '0000012345':
            raise RuntimeError('Cross-reference column must start with server serial')
        formula = cross.find(".//m:c[@r='A2']/m:f", NS).text
        if "'内存序列号补录'!C3" not in formula:
            raise RuntimeError('Cross-reference must follow its matching DIMM prefix entry')

    # The release must also exercise an SDS file through the finished Windows ZIP.
    hdm_inputs = work / 'synthetic-hdm'
    hdm_inputs.mkdir()
    with tarfile.open(hdm_inputs / 'HDM_SYNTHETIC_20260312.sds', 'w') as t:
        files = {
            'static/FruInfo.ini': '[BaseBoard]\nProduct Product Name=SYNTHETIC-HDM\nProduct Serial Number=0000000123',
            'static/hardware_info.ini': ''.join(
                f'[Memory Details: Dimm Index {i}]\nLocation=Processor {i}\nSocket ID=A0\n'
                f'Status=Normal\nSize=32768 MB\nSerial Number={serial}\n'
                for i, serial in enumerate(('00000111','00000112'),1)),
            'static/nvme_info.ini': '[NVME: NVMe #1]\nPhy Slot=Front slot 20\nPd Status=Normal\n'
                'Model Number=SYNTHETIC-NVME\nSN=00000456\nCapacity=3.84TB\nSMART Warnings=0xff',
        }
        frame = bytearray(50)
        frame[0]=0xA8
        frame[6:12]=bytes.fromhex('03 00 01 00 00 00')
        frame[19]=2
        frame[26]=4
        frame[33:40]=b'CPU1_A0'
        frame.extend(b'Uncorrectable ECC error')
        frame[1:3]=len(frame).to_bytes(2,'little')
        stream=io.BytesIO()
        with tarfile.open(fileobj=stream,mode='w:gz') as events:
            entry=tarfile.TarInfo('00000001_20260312_20260312.sbe')
            entry.size=len(frame)
            events.addfile(entry,io.BytesIO(frame))
        pack=stream.getvalue()
        entry=tarfile.TarInfo('./event/00000001_20260312_20260312.tar.gz')
        entry.size=len(pack)
        t.addfile(entry,io.BytesIO(pack))
        for name, value in files.items():
            data = value.encode('utf-8')
            member = tarfile.TarInfo(name)
            member.size = len(data)
            t.addfile(member, io.BytesIO(data))
    out = work / 'synthetic-hdm-output'
    subprocess.run([*command, '--scan', str(hdm_inputs), '--out', str(out)], cwd=work, check=True, timeout=45)
    result = json.loads((out / '分析结果.json').read_text(encoding='utf-8'))
    host, = result['hosts']
    disk, = host['disks']
    if result['errors'] or host['findings'] or host['status'] != '快照未见异常' \
            or disk['Device Name'] != 'Front slot 20' or disk['Serial Number'] != '00000456':
        raise RuntimeError('Unexpected SDS drive or snapshot result')
    events=[row['message'] for row in host['history'] if row['level']=='SDS 历史事件']
    if events!=['CPU1_A0：Uncorrectable ECC error']:
        raise RuntimeError('SDS historical ECC must be retained only in history')
    with ZipFile(out / '硬件巡检明细.xlsx') as z:
        xml = ET.fromstring(z.read('xl/worksheets/sheet3.xml'))
        for ref, expect in {'F2':'Processor 1 / A0','F3':'Processor 2 / A0',
                            'N2':'00000111','N3':'00000112'}.items():
            if xml.find(f".//m:c[@r='{ref}']/m:is/m:t", NS).text != expect:
                raise RuntimeError(f'SDS worksheet lost original DIMM identity in {ref}')

if __name__ == '__main__':
    from tempfile import TemporaryDirectory
    with TemporaryDirectory(prefix='inspector-export-smoke-') as tmp:
        verify_export([sys.executable, str(Path(__file__).with_name('app.py').resolve())], Path(tmp))
        print('XLSX end-to-end export passed')
