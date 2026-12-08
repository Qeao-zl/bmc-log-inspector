"""Read-only per-part presentation of inventory already in a scanned result."""
import csv
import re
from dataclasses import dataclass
from decimal import Decimal

from core import inventory_presence
from hdm import sections

MISSING = '未提供'
GROUPS = ('CPU', '内存', '硬盘', '风扇', '电源', '温度')
EMPTY = {'', '-', 'n/a', 'na', 'unknown', '未提供', 'null', 'none'}
COMMON = (
    ('厂商', ('manufacturer', 'manufacture', 'vendor')),
    ('型号 / 料号', ('part number', 'part no', 'partnumber', 'model', 'product name')),
    ('序列号', ('sn', 'serial number', 'serialnumber')),
    ('生产日期 / 周', ('manufacturing date', 'manufacture date', 'production date', 'manufacturing week', 'manufacture week', 'date of manufacture', 'manufacturingdate', 'production week')),
)
FIELDS = {
    'CPU': (('处理器型号', ('version', 'model')), ('核心数', ('core count', 'cores')),
            ('线程数', ('thread count', 'threads')), ('在位状态', ('presence', 'present status')),
            ('处理器 ID', ('processor id',)), ('状态（原始字段）', ('health', 'status'))),
    '内存': (('容量', ('size', 'capacity')), ('内存类型', ('memory type', 'type')),
             ('额定 / 支持速率', ('speed', 'maximum frequency', 'rated speed', 'allowed speeds')),
             ('实际运行速率', ('current speed', 'operating speed', 'configured speed', 'configured memory speed')),
             ('位置', ('dimm location', 'location')), ('健康状态（原始字段）', ('health', 'status'))),
    '硬盘': (('控制器', ('controller',)), ('容量', ('capacity',)), ('固件版本', ('firmware version',)),
             ('阵列', ('阵列',)), ('固件状态', ('firmware state',)), ('健康状态（原始字段）', ('health status',)),
             ('通电时间', ('power-on hours',)), ('剩余寿命', ('remnant media wearout',)),
             ('介质错误', ('media error count',)), ('预故障计数', ('prefail error count',))),
    '风扇': (('转速', ('speed', 'fan speed', 'speed (rpm)', 'fan speed (rpm)', 'rpm', 'current speed', 'reading')),
               ('状态（原始字段）', ('status', 'health')), ('在位状态', ('presence', 'present status'))),
    '电源': (('输入', ('input', 'input voltage', 'input voltage (v)', 'input power', 'input power (w)')),
             ('输出', ('output', 'output voltage', 'output voltage (v)', 'output power', 'output power (w)')),
             ('供电状态', ('power status',)), ('冗余状态', ('redundant status',)),
             ('状态（原始字段）', ('status', 'health')), ('在位状态', ('presence', 'present status'))),
    '温度': (('读数', ('reading',)), ('单位', ('unit',)), ('状态（原始字段）', ('status',))),
}


@dataclass(frozen=True)
class Part:
    name: str
    state: str
    preview: str
    fields: tuple
    file: str
    line: int


def clean(value):
    if value is None:
        return MISSING
    value = str(value).strip()
    return MISSING if value.casefold() in EMPTY else value


# The supported BMC DIMM inventory formats use MB/GB for binary memory sizes.
# Keep the raw reported value in the single-part detail.
def memory_mib(value):
    m=re.fullmatch(r'(\d+(?:\.\d+)?)\s*(MB|MiB|GB|GiB|TB|TiB)',str(value).strip(),re.I)
    if not m:
        return None
    size=Decimal(m[1])
    return size * {'m':1,'g':1024,'t':1024**2}[m[2][0].lower()] if size>0 else None


def format_memory_mib(size):
    if not size:
        return ''
    for divisor,unit in ((1024**2,'TiB'),(1024,'GiB'),(1,'MiB')):
        if size>=divisor or divisor==1:
            shown=f'{size/divisor:.2f}'.rstrip('0').rstrip('.')
            return f'{shown or "0"} {unit}'


def key(value):
    return re.sub(r'\s+', ' ', str(value).strip().casefold().replace('_', ' '))


def make_part(group, name, row, file='', line=0, state='见原始字段', preview_keys=()):
    row = {key(k): clean(v) for k, v in row.items()}
    fields = []
    used = {'line', 'title', 'source', 'inventory incomplete'}
    for label, aliases in (*COMMON, *FIELDS[group]):
        used.update(aliases)
        if state in ('槽位信息不完整', '空槽') and (label.startswith('健康状态') or label.startswith('状态（')):
            if row.get('health', row.get('health status', '未提供')).casefold() in ('ok', 'normal', '未提供'):
                fields.append((label, '未判定'))
                continue
        fields.append((label, next((row[a] for a in aliases if row.get(a, MISSING) != MISSING), MISSING)))
    fields.extend((k, v) for k, v in row.items() if k not in used and v != MISSING)
    preview = next((row[k] for k in preview_keys if row.get(k, MISSING) != MISSING), '查看明细')
    if state in ('槽位信息不完整', '空槽'):
        preview = '不计入在位数量'
    return Part(name, state, preview, tuple(fields), file, line)


def named_files(texts, *basenames):
    for name, text in texts.items():
        if name.replace('\\', '/').rsplit('/', 1)[-1] in basenames:
            yield name, text


def csv_inventory(texts, group, basename, serials=None):
    pattern = r'^Cpu\d+' if group == 'CPU' else r'^Memory\d+'
    hdm_source='static/hardware_info.ini'
    hdm_prefix='Processors:' if group=='CPU' else 'Memory Details:'
    hdm_rows=[r for r in sections(texts.get(hdm_source,'')) if r['title'].startswith(hdm_prefix)]
    for file, text in named_files(texts, basename):
        header = []
        for n, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                values = [v.strip() for v in next(csv.reader([line], skipinitialspace=True))]
            except csv.Error:
                continue
            if '(col 1)' in line.casefold():
                header = [key(re.sub(r'\s*\(col\s+\d+\)', '', v, flags=re.I)) for v in values]
                continue
            if not values or not re.match(pattern, values[0], re.I):
                continue
            verified = bool(header) and len(header) == len(values)
            row = dict(zip(header, values)) if verified else {'原始记录': line}
            name = row.get('dimm name') or row.get('dimm location') or row.get('slot') or values[0]
            if group == '内存':
                presence = inventory_presence({k:clean(v) for k,v in row.items()}) if verified else 'unknown'
                state = {'unknown': '槽位信息不完整', 'empty': '空槽', 'present': '资产已识别'}[presence]
            else:
                state = '资产字段已读取' if verified else '字段待确认'
            if 'BIOS缓存' in file:
                state = 'BIOS 缓存 · ' + state if state == '资产字段已读取' else 'BIOS 缓存' if state == '资产已识别' else state
            if group == '内存' and (hit := (serials or {}).get(f'{file}:{n}')):
                row['日志原始序列号'] = row.get('sn', '')
                row['sn'], row['完整号依据'] = hit
            original,original_line=file,n
            if verified and file.startswith('派生清单（来源static/hardware_info.ini）/'):
                match=re.fullmatch(pattern,values[0],flags=re.I)
                if match:
                    ordinal=int(re.search(r'\d+$',values[0])[0])
                    if ordinal<len(hdm_rows):
                        original,original_line=hdm_source,hdm_rows[ordinal]['line']
            yield make_part(group, name, row, original, original_line, state, ('size', 'version', 'model'))


def pipe_inventory(texts, group, basename):
    for file, text in named_files(texts, basename):
        header = []
        for n, line in enumerate(text.splitlines(), 1):
            cols = [v.strip() for v in line.strip().strip('|').split('|')]
            if len(cols) < 2:
                continue
            is_data = bool(re.match(r'^Fan(?:\s+Module|\s*\d+)', cols[0], re.I)) if group == '风扇' else cols[0].isdigit()
            if not is_data:
                if any(re.search(r'status|speed|voltage|power|speed|rpm|转速|状态', v, re.I) for v in cols):
                    header = [key(v) for v in cols]
                continue
            row = dict(zip(header, cols)) if len(header) == len(cols) else {}
            if not row:
                row['原始记录'] = line
            if group == '风扇' and len(cols) > 3 and re.fullmatch(r'\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)*', cols[3]):
                row.setdefault('speed', cols[3] + ' RPM')
            elif group == '电源' and cols[1].casefold() in ('present', 'absent', 'not present'):
                row.setdefault('presence', cols[1])
            name = cols[0] if group == '风扇' else 'PSU ' + cols[0]
            yield make_part(group, name, row, file, n, '快照记录', ('speed', 'power status', 'presence'))


def sensor_inventory(texts):
    for file, text in named_files(texts, 'sensor_info.txt', 'sensor_info.ini', 'Sensor_Data'):
        for n, line in enumerate(text.splitlines(), 1):
            cols = [v.strip() for v in line.strip().strip('|').split('|')]
            offset = int(file.endswith('sensor_info.txt'))
            if len(cols) < offset + 4:
                continue
            name, value, unit, state = cols[offset:offset + 4]
            if unit.casefold() in ('degrees c', '°c'):
                group = '温度'
            elif unit.casefold() == 'rpm' or name.upper().startswith('FAN'):
                group = '风扇'
            elif name.upper().startswith(('PSU', 'POWER SUPPLY')):
                group = '电源'
            else:
                continue
            yield group, make_part(group, name, {'reading': value, 'unit': unit, 'status': state, '原始记录': line},
                                   file, n, '传感器读数', ('reading',))


def collect_parts(host):
    result = {group: [] for group in GROUPS}
    texts = host.get('texts', {})
    result['CPU'].extend(csv_inventory(texts, 'CPU', 'cpu_info'))
    result['内存'].extend(csv_inventory(texts, '内存', 'mem_info', host.get('dimm_serials')))
    for disk in host.get('disks', []):
        slot = disk.get('Device Name') or disk.get('ID') or MISSING
        ctrl = clean(disk.get('controller'))
        name = f'{slot} · NVMe' if ctrl == 'NVMe' else f'{slot} · 控制器 {ctrl}' if ctrl != MISSING else slot
        file = disk.get('source_file','') or next((f for f, _ in named_files(texts, 'RAID_Controller_Info.txt')), '')
        if not file and ctrl != MISSING:
            matches = [f for f in texts if f.endswith(f'_raid_conf[{ctrl}].txt')]
            file = matches[0] if len(matches) == 1 else ''
        state = '槽位信息不完整' if disk.get('inventory_incomplete') else '存储快照'
        result['硬盘'].append(make_part('硬盘', name, disk, file, disk.get('line', 0), state, ('capacity', 'model')))
    for smart in host.get('smart', []):
        # This parser does not identify the physical disk for every SMART file.
        # Keep unbound attributes in their own item rather than guessing a slot.
        file = smart.get('file', '')
        attrs = tuple((f"{i} · {a.get('name', '')}", clean(a.get('raw'))) for i, a in smart.get('attributes', {}).items())
        if attrs:
            result['硬盘'].append(Part('SMART 原始记录', '未核验磁盘关联', f'{len(attrs)} 项属性', attrs, file, 1))
    for group, filename in (('风扇', 'fan_info.txt'), ('电源', 'psu_info.txt')):
        result[group].extend(pipe_inventory(texts, group, filename))
    for file, text in named_files(texts, 'hardware_info.ini'):
        for entry in list(sections(text)):
            name = entry['title']
            group = '风扇' if re.fullmatch(r'Fan\d+', name, re.I) else '电源' if re.fullmatch(r'Power\s+\d+', name, re.I) else None
            if group:
                result[group].append(make_part(group, name, entry, file, entry['line'], 'HDM 硬件快照', ('speed', 'power status')))
    have_hardware = {g for g in ('风扇', '电源') if result[g]}
    for group, part in sensor_inventory(texts):
        if group not in have_hardware:
            result[group].append(part)
    return result
