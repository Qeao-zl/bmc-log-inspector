"""Offline LogCollect parser; raw log members are read as data, never extracted as files."""
from pathlib import Path
import csv, html, io, json, os, re, sys, tarfile, zipfile, gzip, shutil, tempfile
from lcoc import allowed_member, parse_lcoc
from hdm import read_hdm, parse_hdm
from report_xlsx import write_workbook
from memory_sheets import serial_sheets
from fru_identity import product_fields
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from functools import lru_cache

VERSION = '1.4.20'
TARGETS = {'current_event.txt', 'sensor_info.txt', 'fdm_output', 'maintenance_log',
           'RAID_Controller_Info.txt', 'SMARTAttribute', 'cpu_info', 'mem_info',
           'fan_info.txt', 'psu_info.txt', 'dump_log', 'time_zone.txt', 'SAS_Log',
           'SATA_Log', 'fruinfo.txt', 'net_info.txt', 'remote_log'}
SEL_TAR = 'dump_info/AppDump/sensor_alarm/sel.tar'
SEL_CSV = 'eo_sel.csv'
SEL_LIMIT = 8 * 1024 * 1024
MAX_MEMBER = 64 * 1024 * 1024
MAX_TOTAL = 2 * 1024 * 1024 * 1024
DEFAULT_RULES = [
    {'name': '内存不可纠正错误', 'pattern': r'uncorrect(?:able)? error'},
    {'name': '内存可纠正错误超阈值', 'pattern': r'correctable error rate exceeded'},
    {'name': '内存故障预测', 'pattern': r'prediction result of the Memory\('},
    {'name': '电压越限记录', 'pattern': r'(?:voltage|Volt).*?(?:out of range|exceed|threshold)'},
    {'name': 'RAID或硬盘故障记录', 'pattern': r'RAID controller.*(?:failure|communication loss)|Physical drive.*(?:FAILED|FOREIGN|DEGRADED|UNCONFIGURED BAD)|smart attribute error'},
    {'name': '硬件告警记录待复核', 'pattern': r'\[(?:Minor|Major|Critical) Warning\]|\b(?:ERROR|CRITICAL|FATAL)\b'},
]


def install_dir():
    return Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def load_rules():
    path = install_dir() / 'alarm_rules.json'
    rules = json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else DEFAULT_RULES
    if not isinstance(rules, list):
        raise ValueError('alarm_rules.json 必须为规则数组')
    for rule in rules:
        if not isinstance(rule, dict) or not isinstance(rule.get('name'), str) or not isinstance(rule.get('pattern'), str):
            raise ValueError('每条告警规则必须有 name 和 pattern 文本')
        re.compile(rule['pattern'], re.I)
    return rules


def decode(b):
    for enc in ('utf-8-sig', 'gb18030'):
        try:
            return b.decode(enc)
        except UnicodeError:
            pass
    return b.decode('utf-8', 'replace')


def read_archive(path):
    texts = {}
    budget = [0]

    def add_sel(name, stream):
        try:
            with tarfile.open(fileobj=stream, mode='r:') as sel:
                rows = [m for m in sel if m.isfile() and m.name.removeprefix('./') == SEL_CSV]
                if len(rows) == 1 and rows[0].size <= SEL_LIMIT:
                    texts[name + '!' + SEL_CSV] = decode(sel.extractfile(rows[0]).read(SEL_LIMIT + 1))
        except (tarfile.TarError, OSError, EOFError):
            pass  # Optional evidence must not prevent reading the package.

    def read_tar(stream, prefix=''):
        with tarfile.open(fileobj=stream, mode='r|*') as t:
            for m in t:
                if not m.isfile():
                    continue
                budget[0] += m.size
                if budget[0] > MAX_TOTAL:
                    raise ValueError('采集包解压数据超过2GB安全上限')
                name = m.name.replace('\\', '/')
                if name.removeprefix('./') == SEL_TAR and m.size <= SEL_LIMIT:
                    add_sel(prefix + name, io.BytesIO(t.extractfile(m).read(SEL_LIMIT + 1)))
                    continue
                if name.rsplit('/', 1)[-1] not in TARGETS and not allowed_member(name):
                    continue
                if m.size > MAX_MEMBER:
                    if name.rsplit('/', 1)[-1] == 'remote_log':
                        continue  # Optional source: preserve the rest of the inspection.
                    raise ValueError('日志文件超过64MB安全上限: ' + name)
                data = t.extractfile(m).read(MAX_MEMBER + 1)
                if name.endswith('inventory.json.gz'):
                    with gzip.GzipFile(fileobj=io.BytesIO(data)) as gz:
                        data = gz.read(MAX_MEMBER + 1)
                    if len(data) > MAX_MEMBER: raise ValueError('inventory超过64MB')
                texts[prefix + name] = decode(data)

    if str(path).lower().endswith('.zip'):
        with zipfile.ZipFile(path) as z:
            for m in z.infolist():
                if m.is_dir():
                    continue
                name = m.filename.replace('\\', '/')
                if name.endswith(('.tar.gz', '.tgz', '.tar')):
                    if m.file_size > MAX_TOTAL:
                        raise ValueError('内层采集包过大')
                    with z.open(m) as stream:
                        read_tar(stream, name + '!')
                elif name.removeprefix('./') == SEL_TAR and m.file_size <= SEL_LIMIT:
                    budget[0] += m.file_size
                    if budget[0] > MAX_TOTAL:
                        raise ValueError('日志超过安全上限')
                    add_sel(name, io.BytesIO(z.read(m)))
                elif name.rsplit('/', 1)[-1] in TARGETS:
                    if name.rsplit('/', 1)[-1] == 'remote_log' and m.file_size > MAX_MEMBER:
                        continue
                    budget[0] += m.file_size
                    if m.file_size > MAX_MEMBER or budget[0] > MAX_TOTAL:
                        raise ValueError('日志超过安全上限')
                    texts[name] = decode(z.read(m))
    else:
        with open(path, 'rb') as f:
            read_tar(f)
    if not any(k.rsplit('/', 1)[-1] in TARGETS - {'remote_log'} or allowed_member(k.split('!')[-1]) for k in texts):
        raise ValueError('未识别到LogCollect硬件日志，不支持此文件格式')
    return texts


def _valid_ip(value):
    parts = value.split('.')
    return len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)


def ip_from_net_info(text):
    """BMC management IP from NetConfig/net_info.txt, preferred over any path name."""
    if not text:
        return ''
    # The final address token must not be a partial match of a malformed IP.
    address = re.compile(r'^\s*IP Address[ \t]*:[ \t]*((?:[0-9]{1,3}\.){3}[0-9]{1,3})(?=[ \t\r]|$)', re.M | re.I)
    blocks = re.split(r'^\s*EthGroup ID[ \t]*:', text, flags=re.M | re.I)[1:]
    found = defaultdict(list)
    for block in blocks or [text]:
        mtype = re.search(r'^\s*Net Type[ \t]*:[ \t]*([^\r\n]*)', block, re.M | re.I)
        kind = mtype[1].strip().casefold() if mtype else ''
        if 'dedicated' in kind:
            priority = 0
        elif 'shared' in kind:
            priority = 1
        elif any(x in kind for x in ('management', 'bmc')):
            priority = 2
        elif not kind:
            priority = 3
        else:
            continue
        found[priority].extend(ip for ip in address.findall(block)
                               if _valid_ip(ip) and ip != '0.0.0.0')
    for priority in sorted(found):
        ips = list(dict.fromkeys(found[priority]))
        if ips:
            return ips[0] if len(ips) == 1 else ''
    return ''


def ip_from_path(path):
    """Fallback only: nearest parent directory that is exactly an IPv4 address."""
    for parent in (path.parent, *path.parents):
        name = parent.name
        if re.fullmatch(r'(?:\d{1,3}\.){3}\d{1,3}', name) and _valid_ip(name):
            return name
    return ''


def fru_fields(text):
    return product_fields(text or '')


def sn_from_members(keys):
    for key in keys:
        m = re.search(r'dump_info_([^/!]+?)\.(?:tar\.gz|tgz|tar)!', key)
        if m and m[1].strip():
            return m[1].strip()
    return ''


def sn_from_filename(name):
    m = re.search(r'Datacollect_([A-Za-z0-9]+)_\d{14,17}', name, re.I)
    return m[1] if m else ''


def zip_timestamp(name):
    m = re.search(r'_(\d{14})\d{0,3}\.(?:zip|tar\.gz|tgz|tar)$', name, re.I)
    if not m:
        return None
    try:
        return datetime.strptime(m[1], '%Y%m%d%H%M%S')
    except ValueError:
        return None


def dump_timestamp(text):
    m = re.search(r'begin at (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)', text or '')
    if not m:
        return None
    try:
        return datetime.strptime(m[1], '%Y-%m-%d %H:%M:%S')
    except ValueError:
        return None


def beijing_delta_hours(tz_text):
    """Hours to add to a BMC clock reading to reach Beijing time."""
    s = (tz_text or '').replace(' ', '')
    if not s:
        return 0.0
    if re.search(r'UTC\(UTC\)|UTC\(GMT\)|GMT\(UTC\)|GMT\(GMT\)', s):
        return 8.0
    m = re.search(r'UTC([+-])(\d{1,2})(?::?(\d{2}))?', s)
    if m:
        offset = int(m[2]) + (int(m[3]) if m[3] else 0) / 60
        if m[1] == '-':
            offset = -offset
        return 8.0 - offset
    if re.search(r'CST|UTC\+08', s):
        return 0.0
    return 8.0 if 'UTC' in s.upper() else 0.0


_UNKNOWN_VALUES = {'', '-', '--', 'n/a', 'na', 'n.a.', 'not available', 'unknown', 'none',
                   'not supported', 'unavailable', 'not applicable', '未提供', '未识别', '未知'}


def _observed(value):
    return value is not None and str(value).strip().casefold() not in _UNKNOWN_VALUES


def _disk_observed(disk):
    if not disk.get('inventory_incomplete') and any(
            _observed(disk.get(key)) for key in ('Model', 'Serial Number', 'Capacity')):
        return True
    health = disk.get('Health Status', '').strip().casefold()
    state = disk.get('Firmware State', '').strip().casefold()
    return ((_observed(health) and health not in ('normal', 'ok', '未判定（仅槽位记录）'))
            or (_observed(state) and state not in ('normal', 'ok')))


def raid_parse(text):
    result = {k: [] for k in ('controllers', 'vds', 'arrays', 'disks')}
    section = None
    ctrl = ''
    item = None
    keys = {'controllers': 'Controller Name', 'vds': 'Target ID', 'arrays': 'Array ID', 'disks': 'ID'}
    for ln, line in enumerate(text.splitlines(), 1):
        m = re.match(r'^RAID Controller #(\d+) Information', line)
        if m:
            section = 'controllers'
            ctrl = m[1]
            item = None
        elif line.startswith('Logical Drive Information'):
            section = 'vds'
            item = None
        elif line.startswith('Disk Array Information'):
            section = 'arrays'
            item = None
        elif line.startswith('Physical Drives Information'):
            section = 'disks'
            item = None
        elif line.startswith('Pass Through Drives Information'):
            section = 'disks'
            ctrl = '直通'
            item = None
        m = re.match(r'^\s*([^:]+?)\s*:\s*(.*?)\s*$', line)
        if not m or not section:
            continue
        key, val = m.groups()
        if key == keys[section]:
            item = {'controller': ctrl, 'line': ln}
            result[section].append(item)
        if item is not None:
            item[key] = val
    for disk in result['disks']:
        disk['inventory_incomplete']=not any(_observed(disk.get(k)) for k in ('Model','Serial Number','Capacity'))
        if disk['inventory_incomplete'] and disk.get('Health Status')=='Normal':
            disk['Reported Health Status']='Normal'
            disk['Health Status']='未判定（仅槽位记录）'
        members = [v for v in result['vds'] if v['controller'] == disk['controller']
                   and disk.get('ID') in re.split(r'[,\s]+', v.get('PD participating in LD (ID#)', ''))]
        disk['阵列'] = '; '.join('VD ' + v.get('Target ID', '?') + ' / ' + v.get('Type', '?') + ' / ' + v.get('State', '?') for v in members) \
            or ('热备 ' + disk.get('Hot Spare', '') if disk.get('Hot Spare') not in (None, 'None', 'N/A') else disk.get('Firmware State', '未提供'))
    return result


def _component_of(line):
    m = re.search(r'RAID controller card\s*(\d+)', line, re.I)
    if m:
        return 'RAID卡' + m[1]
    m = re.search(r'DIMM\d+|CPU\d+|Disk\d+|PSU\d+|Fan\d+|\d+V_\d+(?:_Volt)?', line, re.I)
    return m[0] if m else '硬件事件'


_DIMM_REPLACEMENT = re.compile(
    r'^(?P<logged>\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d))'
    r'\s+(?P<host>[\w.-]+)\s+sensor_alarm:\s*\d+,'
    r'\s*(?P<occurred>\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),'
    r'\s*Normal,\s*0x01000041,\s*Asserted,\s*(?P<slot>DIMM[0-9]+) is replaced from '
    r'SN\((?P<old>[A-Za-z0-9-]{4,64}|NO DIMM)\) to SN\((?P<new>[A-Za-z0-9-]{4,64}|NO DIMM)\)\.\s*$',
    re.I,
)


def _dimm_replacements(texts, server_sn, sampled_at, snapshots):
    """Preserve replacement evidence; require a matching current identity to use it as a cutoff."""
    groups = defaultdict(list)
    recorded = set()
    if not sampled_at or server_sn == '未识别':
        return groups, {}
    beijing = timezone(timedelta(hours=8))
    for file, raw in texts.items():
        if file.rsplit('/', 1)[-1] != 'remote_log':
            continue
        for line_no, line in enumerate(raw.splitlines(), 1):
            if 'replaced from sn(' not in line.lower():
                continue
            match = _DIMM_REPLACEMENT.fullmatch(line)
            if not match or match['host'].upper() != server_sn.upper():
                continue
            try:
                logged = datetime.fromisoformat(match['logged'].replace('Z', '+00:00'))
                event = datetime.fromisoformat(match['occurred']).replace(tzinfo=logged.tzinfo)
            except ValueError:
                continue
            if abs((logged - event).total_seconds()) > 120:
                continue
            when = event.astimezone(beijing).replace(tzinfo=None)
            slot, old, new = (match[key].upper() for key in ('slot', 'old', 'new'))
            invalid = {'UNKNOWN', 'NONE', 'NULL', 'N-A', '----'}
            if when > sampled_at or old == new or {old, new} & invalid:
                continue
            fingerprint = (slot, when, old, new)
            if fingerprint in recorded:
                continue
            recorded.add(fingerprint)
            groups[slot].append((when, old, new, file, line_no, line))
    cutoffs = {}
    for slot, rows in groups.items():
        rows.sort(key=lambda row: row[0])
        when, old, new, *_ = rows[-1]
        current = snapshots.get(slot, [])
        if len(current) != 1 or inventory_presence(current[0]) != 'present':
            continue
        if len(rows) > 1 and rows[-2][0] == when:
            continue  # Conflicting replacements at the same second.
        sn = current[0].get('sn', '').strip().upper()
        short_match = re.fullmatch(r'[0-9A-F]{8}', sn) and len(new) > 8 and new.endswith(sn)
        if old != 'NO DIMM' and new != 'NO DIMM' and sn and (sn == new or short_match):
            if min(len(old), len(new)) >= 8 and old[-8:] == new[-8:]:
                if min(len(old), len(new)) == 8 or sn != new:
                    continue  # An abbreviated identity cannot distinguish the two parts.
            cutoffs[slot] = when
    return groups, cutoffs


_SEL_REPLACEMENT = re.compile(
    r'(?P<slot>DIMM[0-9]+) is replaced from SN\((?P<old>[A-Za-z0-9-]{4,64}|NO DIMM)\) '
    r'to SN\((?P<new>[A-Za-z0-9-]{4,64}|NO DIMM)\)'
    r'(?: \(SN:[A-Za-z0-9-]{4,64}(?:, BN:[^()\r\n]{1,100})?\))?\.', re.I)


def _supplement_dimm_serials(texts, replacements, sampled_at, timezone_delta):
    """Use the newest on-box replacement only when it matches the sampled inventory."""
    if not sampled_at:
        return {}
    inventories = [(f, t) for f, t in texts.items() if f.rsplit('/', 1)[-1] == 'mem_info']
    if len(inventories) != 1:
        return {}  # Never join multiple inventories/hosts on a DIMM name alone.
    filename, body = inventories[0]
    wrapper = filename.rpartition('!')[0]
    slots = defaultdict(list)
    # Count all physical slots including empty/duplicate rows, before selecting candidates.
    for row in memory_inventory({filename: body}, raw=True, include_empty=True):
        slot = row.get('dimm name', '').upper()
        if re.fullmatch(r'DIMM[0-9]+', slot):
            slots[slot].append(row)
    events = defaultdict(list)
    for slot, rows in replacements.items():
        events[slot].extend((when, old, new, file, ln, 'remote_log')
                            for when, old, new, file, ln, _ in rows
                            if file.rpartition('!')[0] == wrapper)
    for file, body in texts.items():
        if not file.endswith(SEL_TAR + '!' + SEL_CSV) or file.rsplit('!',1)[0].rpartition('!')[0] != wrapper:
            continue
        reader = csv.DictReader(io.StringIO(body))
        if not {'Event Type','Event Description','Generation Time','Status','Event Code'} <= set(reader.fieldnames or ()):
            continue
        for record in reader:
            if (record.get('Event Type'), record.get('Status'), (record.get('Event Code') or '').lower()) != ('Memory','Asserted','0x01000041'):
                continue
            match = _SEL_REPLACEMENT.fullmatch(record.get('Event Description') or '')
            if not match:
                continue
            try:
                when = datetime.strptime(record.get('Generation Time') or '', '%Y-%m-%d %H:%M:%S') + timedelta(hours=timezone_delta)
            except ValueError:
                continue
            if when > sampled_at:
                continue
            slot, old, new = (match[k].upper() for k in ('slot','old','new'))
            if old != new:
                events[slot].append((when, old, new, file, reader.line_num, 'SEL'))
    resolved = {}
    evidence_lines = {}
    for slot, rows in slots.items():
        if len(rows) != 1 or inventory_presence(rows[0]) != 'present' or not events[slot]:
            continue
        row = rows[0]
        short = row.get('sn', '')
        if not re.fullmatch(r'[0-9A-Fa-f]{8}', short) or short.upper() in ('00000000','FFFFFFFF'):
            continue
        latest = max(e[0] for e in events[slot])
        current = [e for e in events[slot] if e[0] == latest]
        # A more recent different module, removal or conflicting event invalidates fallback.
        if len({(e[1], e[2]) for e in current}) != 1:
            continue
        _, old, candidate, *_ = current[0]
        if not re.fullmatch(r'[A-Z0-9-]{9,64}', candidate) or not candidate.endswith(short.upper()):
            continue
        same_tail_ids = {value for event in events[slot] for value in event[1:3]
                         if len(value) > 8 and value.endswith(short.upper())}
        if (old.endswith(short.upper()) or len(same_tail_ids) > 1) and {e[5] for e in current} != {'remote_log','SEL'}:
            continue  # If different IDs share the tail, require agreement from both captured records.
        sources = '；'.join(dict.fromkeys(f'{e[3]}:{e[4]}' for e in sorted(current, key=lambda e: e[5])))
        # Preserve the original case from the evidence, rather than normalizing the displayed value.
        file, line = current[0][3:5]
        if file not in evidence_lines:
            evidence_lines[file] = texts[file].splitlines()
        match = re.search(r'to SN\(('+re.escape(candidate)+r')\)', evidence_lines[file][line-1], re.I)
        if match:
            resolved[(filename, row['line'])] = (match[1], sources)
    return resolved


def displayed_memory_rows(host):
    for row in memory_inventory(host.get('texts', {}), raw=True):
        hit = host.get('dimm_serials', {}).get(f"{row['source']}:{row['line']}")
        row['raw sn'] = row.get('sn', '')
        if hit:
            row['sn'], row['sn source'] = hit
            row['note'] = '；'.join(filter(None, (row['note'], '完整号来自同包 BMC 换件记录')))
        yield row


def parse(path, days=7):
    path = Path(path)
    if path.suffix.lower() in ('.ahs','.tzz'):
        raise ValueError('已识别'+('HPE AHS' if path.suffix.lower()=='.ahs' else 'Lenovo XCC TZZ')+'格式；当前版本尚不支持可靠解码，请提供同设备的文本/CSV/HTML服务日志；未作健康判断')
    if path.suffix.lower() in ('.7z','.sds'):
        h=parse_hdm(read_hdm(path),path,days,observed=_observed);classify(h);return h
    texts = read_archive(path)
    if not texts:raise ValueError('未识别受支持的硬件日志结构，未作健康判断')
    if any(k.endswith("LCOC/FRU_Data") for k in texts):
        h = parse_lcoc(texts, path, days)
        classify(h)
        return h

    def key_for(suffix, prefer=''):
        cands = [k for k in texts if k == suffix or k.endswith('/' + suffix)]
        if prefer:
            for k in cands:
                if prefer in k:
                    return k
        return cands[0] if cands else ''

    def get(suffix, prefer=''):
        return texts.get(key_for(suffix, prefer), '')

    def source(suffix, prefer=''):
        return key_for(suffix, prefer)

    tz = get('time_zone.txt')
    delta = beijing_delta_hours(tz)
    fru = fru_fields(get('fruinfo.txt', 'FruData'))
    ip = ip_from_net_info(get('net_info.txt'))
    ip_source = 'BMC网口配置'
    if not ip:
        ip = ip_from_path(path)
        ip_source = '采集目录名' if ip else '未识别'
    sn = fru['sn'] if fru['sn'] and fru['sn'].upper() not in ('N/A', 'UNKNOWN') else ''
    sn_source = 'FRU'
    if not sn:
        sn = sn_from_members(texts.keys())
        sn_source = '采集包内文件名'
    if not sn:
        sn = sn_from_filename(path.name)
        sn_source = '采集包文件名'
    if not sn:
        sn = '未识别'
        sn_source = '未识别'

    zip_dt = zip_timestamp(path.name)
    dump_dt = dump_timestamp(get('dump_log'))
    bmc_dt = dump_dt + timedelta(hours=delta) if dump_dt else None
    display_dt = zip_dt or bmc_dt
    base_dt = bmc_dt or display_dt
    basis = []
    if zip_dt:
        basis.append('采集包文件名时间')
    elif bmc_dt:
        basis.append('BMC日志时间（已按BMC时区换算）')
    else:
        basis.append('采集时间未识别')
    if zip_dt and bmc_dt:
        skew = (zip_dt - bmc_dt).total_seconds() / 60
        if abs(skew) >= 10:
            basis.append(f'BMC时钟比采集平台{"慢" if skew > 0 else "快"}约{int(abs(skew))}分钟')

    h = {'ip': ip, 'sn': sn, 'model': fru['model'] or '', 'vendor': fru['vendor'] or '',
         'ip_source': ip_source, 'sn_source': sn_source, 'source': str(path),
         'collected': display_dt.strftime('%Y-%m-%d %H:%M:%S') if display_dt else '未识别',
         'collected_bmc': bmc_dt.strftime('%Y-%m-%d %H:%M:%S') if bmc_dt else '',
         'time_basis': '；'.join(basis),
         'texts': texts, 'findings': [], 'history': [], 'components': {}, 'recent_days': days}

    def add(level, component, message, file='', line=0, evidence=''):
        h['findings'].append(dict(level=level, component=component, message=message, file=file, line=line, evidence=evidence))

    current = re.sub(r'\s+', ' ', get('current_event.txt')).strip()
    no_active_alarm = bool(re.fullmatch(r'System in health state\.?', current, re.I))
    if not current:
        add('缺项', '活动告警', '缺少活动告警快照')
    elif no_active_alarm:
        h['components']['活动告警'] = '无活动告警'
    else:
        add('当前', '活动告警', '存在活动告警，请查看原文', source('current_event.txt'), 1, current[:500])
        h['components']['活动告警'] = '需检查'

    raid = raid_parse(get('RAID_Controller_Info.txt'))
    h.update(raid)
    if not raid['controllers'] and not raid['disks']:
        add('缺项', '存储', '未取得控制器或物理盘状态')
    for c in raid['controllers']:
        health = c.get('Controller Health', 'N/A')
        if not _observed(health):
            add('缺项', '存储', '控制器状态不可读', source('RAID_Controller_Info.txt'), c['line'])
        elif health.casefold() not in ('normal','ok'):
            add('当前', '存储', '控制器状态 ' + health, source('RAID_Controller_Info.txt'), c['line'])
        if _observed(c.get('BBU Health')) and c['BBU Health'].casefold() not in ('normal', 'ok'):
            add('当前', '存储', '缓存保护状态 ' + c['BBU Health'], source('RAID_Controller_Info.txt'), c['line'])
    for v in raid['vds']:
        if _observed(v.get('State')) and v['State'].casefold() != 'optimal':
            add('当前', '存储',
                'VD ' + v.get('Target ID', '?') + ' 状态 ' + v.get('State', '未提供'), source('RAID_Controller_Info.txt'), v['line'])
    for d in raid['disks']:
        if d.get('inventory_incomplete'):
            add('缺项','硬盘',d.get('Device Name','')+' 仅有槽位记录，型号、序列号和容量未提供，不能确认在位及健康状态',source('RAID_Controller_Info.txt'),d['line'])
        if _observed(d.get('Health Status')) and d['Health Status'].casefold() not in ('normal', 'ok', '未判定（仅槽位记录）'):
            add('当前', '硬盘', d.get('Device Name', '') + ' 健康状态 ' + d['Health Status'], source('RAID_Controller_Info.txt'), d['line'])
        if d.get('Firmware State', '').upper() in ('FAILED', 'OFFLINE', 'UNCONFIGURED BAD'):
            add('当前', '硬盘', d.get('Device Name', '') + ' ' + d['Firmware State'], source('RAID_Controller_Info.txt'), d['line'])

    dimm_snapshots = defaultdict(list)
    for component, file, sep in [('CPU', 'cpu_info', ','), ('内存', 'mem_info', ','), ('风扇', 'fan_info.txt', '|'), ('电源', 'psu_info.txt', '|')]:
        text = get(file)
        rows = []
        for ln, line in enumerate(text.splitlines(), 1):
            vals = [x.strip() for x in line.split(sep)]
            valid = (component == 'CPU' and line.strip().startswith('Cpu')) \
                or (component == '内存' and line.strip().startswith('Memory') and 'NO DIMM' not in line) \
                or (component == '风扇' and bool(re.match(r'^Fan(?: Module|\d+)',line.strip()))) \
                or (component == '电源' and bool(vals and vals[0].isdigit()))
            if valid:
                rows.append((ln, vals))
        if component == '内存':
            inventory=memory_inventory({file:text})
            for row in inventory:
                slot = row.get('dimm name', '').upper()
                if re.fullmatch(r'DIMM[0-9]+', slot):
                    dimm_snapshots[slot].append(row)
            unknown=[r for r in inventory if inventory_presence(r)=='unknown']
            if unknown:
                add('缺项','内存',f'{len(unknown)}个内存槽位信息不完整，不能确认在位或健康状态',source(file),unknown[0]['line'])
            for r in inventory:
                if inventory_presence(r) == 'empty':
                    continue
                if _observed(r.get('health')) and r['health'].casefold() not in ('ok','normal','未判定'):
                    add('当前','内存',r.get('dimm name',r.get('slot',''))+' '+r['health'],source(file),r['line'])
            known_lines={r['line'] for r in inventory if inventory_presence(r)=='present'}
            rows=[(ln,v) for ln,v in rows if ln in known_lines]
        h['components'][component] = f'{len(rows)}个在位' if rows else ''
        if not rows:
            add('缺项', component, '未取得有效部件清单', source(file))
        for ln, v in rows:
            if component in ('CPU', '电源') and len(v) > 1 and _observed(v[1]) and v[1].casefold() != 'present':
                add('当前', component, v[0] + ' ' + v[1], source(file), ln)
        if component == '风扇':
            speeds = [speed for _,v in rows if len(v)>3 for speed in fan_speeds(v[3])]
            if speeds and not any(speeds):
                add('缺项', '风扇', '全部风扇0转，需确认主机电源状态，不能直接判故障', source(file), rows[0][0])
            elif speeds and min(speeds) == 0:
                add('当前', '风扇', '部分风扇0转，检查模块状态', source(file))

    sensor = get('sensor_info.txt')
    if not sensor:
        add('缺项', '传感器', '缺少温度、电压传感器快照')
    for ln, line in enumerate(sensor.splitlines(), 1):
        v = [x.strip() for x in line.split('|')]
        if len(v) > 4 and v[3] in ('degrees C', 'Volts', 'RPM', 'Watts') and _observed(v[4]) and v[4].casefold() not in ('ok', 'ns'):
            add('当前', '传感器', v[1] + ' ' + v[2] + ' ' + v[3] + ' 状态 ' + v[4], source('sensor_info.txt'), ln, line)

    replacements, cutoffs = _dimm_replacements(texts, sn, base_dt, dimm_snapshots)
    if bmc_dt and re.search(r'\b(?:UTC|GMT|CST)\b', tz, re.I) and sn != '未识别':
        serials = _supplement_dimm_serials(texts, replacements, bmc_dt, delta)
        if serials:
            h['dimm_serials'] = {f'{file}:{line}': pair for (file,line),pair in serials.items()}
    for slot, rows in replacements.items():
        for when, old, new, file, ln, evidence in rows:
            h['history'].append(dict(level='换件记录', component=slot,
                message=f'{slot}，BMC 于 {when} 记录序列号变化：{old} → {new}',
                file=file, line=ln, evidence=evidence))

    events = defaultdict(list)
    rules = load_rules()
    for suffix in ('fdm_output', 'maintenance_log'):
        for ln, line in enumerate(get(suffix).splitlines(), 1):
            if not re.match(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d', line):
                continue  # 只处理带时间戳的事件行，跳过 IERRCODE 等续行
            rule = next((r for r in rules if re.search(r['pattern'], line, re.I)), None)
            if not rule:
                continue
            cleared = bool(re.search(r'\b(?:deasserted|recovered|cleared|recovery)\b', line, re.I))
            date = re.search(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d', line)
            try:
                when = datetime.fromisoformat(date[0]) if date else None
            except ValueError:
                when = None
            if when:
                when += timedelta(hours=8 if re.search(r'\bUTC\b', line, re.I) else delta)
            component = _component_of(line)
            slot = re.search(r'\bDIMM[0-9]+\b', line, re.I)
            cutoff = cutoffs.get(component.upper()) if slot and slot[0].upper() == component.upper() else None
            kind = rule['name'] + ('（恢复记录）' if cleared else '')
            is_memory = rule['name'] in ('内存可纠正错误超阈值', '内存不可纠正错误', '内存故障预测')
            before_swap = bool(is_memory and cutoff and when and when < cutoff)
            recent = bool(not cleared and base_dt and when
                          and -7200 <= (base_dt - when).total_seconds() <= days * 86400)
            level = '换件前记录' if before_swap else '近期' if recent else '历史'
            events[(level, component, kind)].append((when, ln, line, source(suffix)))
    for (level, component, kind), rows in events.items():
        last = max(rows, key=lambda v: v[0] or datetime.min)
        first = min(rows, key=lambda v: v[0] or datetime.min)
        span = f'{first[0]} 至 {last[0]}' if first[0] and last[0] and first[0] != last[0] else str(last[0] or '时间未知')
        message = f'{component} {kind}，{len(rows)}条记录；{span}'
        if level == '换件前记录':
            message += f"；早于该槽位换件识别时间 {cutoffs[component.upper()]}"
        item = dict(level=level, component=component, message=message,
                    file=last[3], line=last[1], evidence=last[2])
        (h['findings'] if level == '近期' else h['history']).append(item)

    h['smart'] = []
    for name, text in texts.items():
        if not name.endswith('SMARTAttribute'):
            continue
        attrs = {}
        for ln, line in enumerate(text.splitlines(), 1):
            v = [x.strip() for x in line.split('|')[1:-1]]
            if len(v) == 10 and v[0].isdigit():
                attrs[v[0]] = {'name': v[1], 'raw': v[-1], 'line': ln, 'failed': v[8]}
        h['smart'].append({'file': name, 'attributes': attrs})
        nonzero = [k + '=' + v['raw'] for k, v in attrs.items() if k in ('5', '187', '197', '198', '199') and re.match(r'[1-9]\d*', v['raw'])]
        if nonzero:
            h['history'].append(dict(level='历史', component='SMART', message='累计计数 ' + ', '.join(nonzero) + '；需核对采样日期及增量', file=name, line=1, evidence=''))

    classify(h)
    return h


def classify(h):
    """Report log-backed findings only; unknown values are not hardware alarms."""
    h['findings'] = [item for item in h['findings'] if item['level'] != '缺项']
    h['disks'] = [disk for disk in h.get('disks', []) if _disk_observed(disk)]
    valid_volumes = sum(_observed(v.get('State')) or _observed(v.get('Type')) for v in h.get('vds', []))
    storage = []
    if h['disks']:
        storage.append(f'{len(h["disks"])} 盘')
    if valid_volumes:
        storage.append(f'{valid_volumes} 卷')
    h['components']['存储'] = ' / '.join(storage)
    for item in h['findings']:
        item['message'] = item['message'].replace('待复核', '').replace('需复核', '')
        item['severity'] = '警告'
        proof = item['message'] if item['component'] != '活动告警' else item.get('evidence', '')
        explicit = re.search(r'\b(?:failed|failure|fault|offline|unconfigured bad|uncorrectable)\b|硬件故障', proof, re.I)
        cleared = re.search(r'\b(?:recovered|deasserted|cleared|no fault|no failure)\b', proof, re.I)
        if item['level'] == '当前' and explicit and not cleared:
            item['severity'] = '故障'
        if item['component'] == '活动告警':
            item['message'] = '活动告警：' + item.get('evidence', '').strip()
    levels = {x['severity'] for x in h['findings']}
    h['status'] = next((s for s in ('故障', '警告') if s in levels),
                       '快照未见异常' if h.get('review_scope') else '未见当前异常')
    priority = {'故障': 0, '警告': 1}
    h['findings'].sort(key=lambda x: priority[x['severity']])
    h['problem_summary'] = '；'.join(dict.fromkeys(x['message'] for x in h['findings'])) or h['status']
    if h.get('review_scope'):
        h['problem_summary'] += '；' + h['review_scope']


def _batch_members(archive):
    """Only recognize the demonstrated LogCollect wrapper, never merge it as one host."""
    members = []
    for member in archive.infolist():
        if member.is_dir():
            continue
        name = member.filename.replace(chr(92), '/')
        base = name.rsplit('/', 1)[-1]
        if base in TARGETS or allowed_member(name) or base.lower().endswith(('.tar.gz', '.tgz', '.tar')):
            return []  # A normal device package has its own raw data.
        if re.fullmatch(r'Datacollect_[A-Za-z0-9_.-]{1,200}\.zip', base, re.I):
            members.append((member, name, base))
    return members


def _parse_input(path, days, cancel):
    path = Path(path)
    if path.suffix.lower() == '.zip':
        with zipfile.ZipFile(path) as archive:
            batch = _batch_members(archive)
            if batch:
                if len(batch) > 256 or sum(member.file_size for member, _, _ in batch) > MAX_TOTAL:
                    raise ValueError('批量采集包超过256个子包或2GB安全上限，请拆分后导入')
                hosts, errors = [], []
                for member, name, base in batch:
                    if cancel():
                        break
                    label = str(path) + '!' + name
                    local = None
                    try:
                        with tempfile.TemporaryDirectory(prefix='bmc-inspector-') as tmp:
                            directory = Path(tmp)
                            # Only carry over an exact IPv4 directory, never archive paths.
                            ip = next((p for p in reversed(name.split('/')[:-1])
                                       if re.fullmatch(r'(?:[0-9]{1,3}\.){3}[0-9]{1,3}', p)
                                       and _valid_ip(p)), '')
                            if ip:
                                directory /= ip
                                directory.mkdir()
                            local = directory / base
                            with archive.open(member) as source, local.open('xb') as dest:
                                shutil.copyfileobj(source, dest, 1024 * 1024)
                            host = parse(local, days)
                        host['source'] = label
                        hosts.append(host)
                    except Exception as e:
                        errors.append({'source': label, 'error': str(e).replace(str(local), label) if local is not None else str(e)})
                return hosts, errors, len(batch)
    return [parse(path, days)], [], 1


def _looks_like_package(path):
    """重命名后的采集包也要能识别：ZIP 看成员结构，TAR 看前几个成员。"""
    name = path.name.lower()
    try:
        if name.endswith('.zip'):
            with zipfile.ZipFile(path) as z:
                if _batch_members(z):
                    return True
                for member in z.namelist()[:300]:
                    member = member.replace('\\', '/')
                    if member.startswith('dump_info/') or '/dump_info/' in member:
                        return True
                    if member.endswith(('.tar.gz', '.tgz', '.tar')):
                        return True
        elif name.endswith(('.gz', '.tgz', '.tar')) or not path.suffix:
            with tarfile.open(path, 'r|*') as t:
                for i, m in enumerate(t):
                    if m.name.replace('\\', '/').startswith('dump_info/') or m.name.endswith('LCOC/FRU_Data'):
                        return True
                    if i > 1024:
                        break
    except (OSError, tarfile.TarError, zipfile.BadZipFile):
        return False
    return False


def discover(folder):
    base = install_dir().resolve()
    skip = {'boot_test', '_test_tmp', '_tmpcases', '__pycache__', '_build'}
    folder = Path(folder)
    if folder.is_file():
        return [folder]
    found = []
    for p in folder.rglob('*'):
        if not p.is_file():
            continue
        if any(part in skip for part in p.parts):
            continue
        name = p.name.lower()
        if p.suffix and not name.endswith(('.zip', '.gz', '.tgz', '.tar', '.7z', '.sds', '.tzz', '.ahs')):
            continue
        try:
            resolved = p.resolve()
            if resolved == base or base in resolved.parents:
                continue
        except OSError:
            pass
        if name.endswith(('.7z','.sds','.tzz','.ahs')) or name.startswith('datacollect_') or _looks_like_package(p):
            found.append(p)
    return sorted(found)


def _time_key(host):
    try:
        return datetime.fromisoformat(host['collected'])
    except ValueError:
        return datetime.min


def _ip_key(host):
    try:
        return (0, tuple(int(x) for x in host['ip'].split('.')))
    except ValueError:
        return (1, ())


def scan(paths, days=7, progress=lambda *a: None, cancel=lambda: False):
    items = list(paths)
    hosts = []
    errors = []
    done = 0
    packages = len(items)
    workers = min(4, max(1, os.cpu_count() or 2))
    executor = ThreadPoolExecutor(max_workers=workers)
    futures = {executor.submit(_parse_input, p, days, cancel): p for p in items}
    try:
        for future in as_completed(futures):
            path = futures[future]
            try:
                rows, failures, count = future.result()
                hosts.extend(rows)
                errors.extend(failures)
                packages += count - 1
            except Exception as e:
                errors.append({'source': str(path), 'error': str(e)})
            done += 1
            progress(done - 1, len(items), str(path))
            if cancel():
                break
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
    latest = {}
    for h in hosts:
        key = h['sn'] if h['sn'] != '未识别' else h['source']
        if key not in latest or _time_key(h) > _time_key(latest[key]):
            latest[key] = h
    hosts = sorted(latest.values(), key=_ip_key)
    return {'version': VERSION, 'hosts': hosts, 'errors': errors, 'packages': packages,
            'parsed': len(latest), 'snapshots': len(hosts), 'recent_days': days,
            'cancelled': bool(cancel())}


def export(result, directory):
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)

    def safe(v):
        s = str(v)
        return "'" + s if s.lstrip().startswith(('=', '+', '-', '@')) else s

    def server_rows():
        yield ['BMC地址', '型号', '服务器序列号', '厂商', '采集时间', '时间依据', '结论', 'CPU', '内存', '电源', '风扇', '存储', '检查事项', '来源', 'BMC地址来源', '服务器序列号来源']
        for h in result['hosts']:
            yield [h['ip'], h.get('model', ''), h['sn'], h.get('vendor', ''), h['collected'],
                   h.get('time_basis', ''), h['status']] + [
                       h['components'].get(k, '') for k in ('CPU', '内存', '电源', '风扇', '存储')
                   ] + [h['problem_summary'] if h.get('review_scope') else '；'.join(x['message'] for x in h['findings']), h['source'], h.get('ip_source',''), h.get('sn_source','')]

    def disk_rows():
        yield ['BMC地址', '服务器型号', '服务器序列号', '控制器', '槽位', '型号', '容量', '硬盘序列号', '固件', '状态', '阵列', '通电小时', '剩余寿命']
        for h in result['hosts']:
            for d in h['disks']:
                yield [h['ip'], h.get('model', ''), h['sn'], d.get('controller', '')] + [
                    d.get(k, '') for k in ('Device Name', 'Model', 'Capacity', 'Serial Number',
                                               'Firmware Version', 'Health Status', '阵列',
                                               'Power-On Hours', 'Remnant Media Wearout')]

    def ram_rows():
        yield ['BMC地址','服务器型号','服务器序列号','采集时间','槽位','DIMM名称','位置','厂商','内存型号','容量','类型','标称速率','当前速率','内存序列号','固件版本','Rank','位宽','健康状态','日志来源','行号','解析备注','日志原始内存序列号','完整号依据']
        keys=('slot','dimm name','dimm location','manufacturer','part number','size','memory type','speed','current speed','sn','firmware version','rank','bit width','health','source','line','note','raw sn','sn source')
        for h in result['hosts']:
            rows=displayed_memory_rows(h)
            for row in rows:
                yield [h['ip'],h.get('model',''),h['sn'],h['collected']]+[row.get(k,'') for k in keys]

    tables = [('服务器巡检明细', server_rows), ('硬盘明细', disk_rows), ('内存明细', ram_rows)]
    for name, rows in tables:
        with (out / (name + '.csv')).open('w', encoding='utf-8-sig', newline='') as f:
            w = csv.writer(f)
            w.writerows(map(safe,row) for row in rows())
    groups = [(h['sn'], h.get('model',''), h['ip'], list(displayed_memory_rows(h)))
              for h in result['hosts']]
    book = [(name, rows()) for name, rows in tables] + serial_sheets(groups)
    sds_history = [['服务器序列号','类型','部件或传感器','原文或说明','来源','解析后行号','依据']]
    for host in result['hosts']:
        for event in host['history']:
            if event['level'] in ('SDS 历史事件','SDS 历史来源'):
                sds_history.append([host['sn'],event['level'],event['component'],event['message'],
                                    event['file'],event['line'],event['evidence']])
    if len(sds_history)>1:
        book.append(('SDS历史记录',sds_history))
    write_workbook(out / '硬件巡检明细.xlsx', book)

    e = lambda v: html.escape(str(v))
    counts = defaultdict(int)
    for h in result['hosts']:
        counts[h['status']] += 1
    parts = ['<!doctype html><meta charset="utf-8"><title>服务器硬件巡检报告</title>',
             '<style>body{font:14px Microsoft YaHei,sans-serif;margin:32px;color:#182634}'
             'table{border-collapse:collapse;width:100%;margin:18px 0}'
             'td,th{border:1px solid #ccd3da;padding:8px;text-align:left;overflow-wrap:anywhere}'
             'th{background:#eef2f5}pre{white-space:pre-wrap;color:#455}h2{margin-top:32px}'
             'details{margin:8px 0 18px}summary{cursor:pointer;color:#245}'
             '.muted{color:#667}.fault{background:#FECACA;color:#991B1B}.warning{background:#FEF08A;color:#713F12}.missing{background:#E5E7EB}@media print{thead{display:table-header-group}tr{break-inside:avoid}}'
             '</style><h1>服务器硬件巡检报告</h1>',
             f'<p class="muted">生成时间 {datetime.now():%Y-%m-%d %H:%M}；设备 {len(result["hosts"])} 台；'
             f'读取失败 {len(result["errors"])} 个包；结论仅适用于采集时点及可识别的日志记录；近期窗口 {result["recent_days"]} 天。</p>']
    if result.get('cancelled'):
        parts.append('<p>扫描已取消，本报告仅包含已完成部分。</p>')
    parts.append('<h2>结论汇总</h2><table><thead><tr><th>结论</th><th>台数</th></tr></thead><tbody>')
    for status in ('故障', '警告', '未见当前异常', '快照未见异常'):
        parts.append(f'<tr><td>{status}</td><td>{counts.get(status, 0)}</td></tr>')
    parts.append('</tbody></table>')
    parts.append('<h2>设备清单</h2><table><thead><tr>'
                 + ''.join('<th>' + v + '</th>' for v in ['BMC地址', '型号', '序列号', '采集时间', 'CPU', '内存', '电源', '风扇', '存储', '结论','具体问题'])
                 + '</tr></thead><tbody>')
    for h in result['hosts']:
        row_class={'故障':'fault','警告':'warning'}.get(h['status'],'')
        parts.append('<tr class="'+row_class+'">' + ''.join('<td>' + e(v) + '</td>' for v in
                                      [h['ip'], h.get('model', ''), h['sn'], h['collected']]
                                      + [h['components'].get(k, '') for k in ('CPU', '内存', '电源', '风扇', '存储')]
                                      + [h['status'],h.get('problem_summary','')]) + '</tr>')
    parts.append('</tbody></table><h2>检查事项及依据</h2>')
    for h in result['hosts']:
        if not h['findings'] and not h['history']:
            continue
        parts.append('<h3>' + e((h.get('model') + '  ' if h.get('model') else '') + h['ip'] + ' / ' + h['sn']) + '</h3>')
        for item in h['findings']:
            cls={'故障':'fault','警告':'warning'}.get(item.get('severity'),'')
            parts.append('<p class="'+cls+'">【' + e(item.get('severity',item['level'])) + ' / '+e(item['level'])+'】' + e(item['message']) + '</p><pre>'
                         + e(item['file'] + ':' + str(item['line']) + '\n' + item['evidence']) + '</pre>')
        if h['history']:
            parts.append('<details><summary>历史记录（' + str(len(h['history'])) + '）</summary>')
            for item in h['history']:
                parts.append('<p class="muted">' + e('【' + item['level'] + '】' + item['message']) + '</p>')
                if item['level'] in ('换件记录','SDS 历史事件','SDS 历史来源'):
                    parts.append('<pre>' + e(f"{item['file']}:{item['line']}\n{item['evidence']}") + '</pre>')
            parts.append('</details>')
    parts.append('<h2>采集包来源</h2>')
    for h in result['hosts']:
        parts.append('<p>' + e(h['ip'] + ' ' + h['source']) + '</p>')
    if result['errors']:
        parts.append('<h2>未完成解析</h2><pre>' + e(json.dumps(result['errors'], ensure_ascii=False, indent=2)) + '</pre>')
    (out / '硬件巡检报告.html').write_text(''.join(parts), encoding='utf-8')
    (out / '分析结果.json').write_text(json.dumps({**result, 'hosts': [{k: v for k, v in h.items() if k != 'texts'} for h in result['hosts']]}, ensure_ascii=False, indent=2), encoding='utf-8')
    return out / '硬件巡检报告.html'


def inventory_presence(row):
    """Unknown inventory is neither a populated healthy DIMM nor a proven empty slot."""
    if any(str(v).strip().upper()=='NO DIMM' for v in row.values()): return 'empty'
    unknown={'', 'unknown', 'n/a', 'na', '未提供'}
    fields=('size','sn','part number','manufacturer')
    if all(str(row.get(k,'')).strip().lower() in unknown for k in fields): return 'unknown'
    return 'present'


def fan_speeds(value):
    return [float(v.strip()) for v in value.split('/') if re.fullmatch(r'\d+(?:\.\d+)?',v.strip())]


def hardware_details(texts, filename):
    """Render header-labelled inventory without guessing undocumented column positions."""
    labels = {'slot':'槽位', 'presence':'在位状态', 'version':'型号', 'processor id':'处理器ID',
              'core count':'核心数', 'thread count':'线程数', 'memory technology':'技术类型',
              'l1 cache':'L1缓存', 'l2 cache':'L2缓存', 'l3 cache':'L3缓存', 'part number':'部件型号',
              'device name':'设备名称', 'location':'位置', 'sn':'序列号', 'dimm location':'位置',
              'dimm name':'DIMM槽位', 'manufacturer':'厂商', 'size':'容量', 'speed':'标称速率',
              'current speed':'当前速率', 'memory type':'内存类型', 'minimum voltage':'最低电压',
              'rank':'Rank', 'bit width':'位宽', 'bom number':'BOM编号', 'remaining service life':'剩余寿命',
              'firmware version':'固件版本', 'medium temp':'介质温度', 'controller temp':'控制器温度',
              'volatile capacity':'易失容量', 'persistent capacity':'持久容量', 'health':'健康状态'}
    sections=[]
    for name,text in texts.items():
        if name.replace('\\','/').rsplit('/',1)[-1] != filename:continue
        header=None;entries=[];empty=[];unknown=[]
        for line_no,line in enumerate(text.splitlines(),1):
            if not line.strip():continue
            row=next(csv.reader([line],skipinitialspace=True));row=[v.strip() for v in row]
            if '(col 1)' in line.lower():
                header=[re.sub(r'\s*\(col\s+\d+\)', '',v,flags=re.I).strip().lower() for v in row];continue
            if not re.match(r'^(?:Cpu|Memory)\d+',row[0],re.I):continue
            if not header or len(header)!=len(row):
                entries.append(f'第{line_no}行（字段格式未识别，保留原文）：\n'+line);continue
            values=dict(zip(header,row))
            if filename=='mem_info' and inventory_presence(values)=='unknown':
                unknown.append((values.get('dimm name') or row[0])+'（原始健康字段：'+values.get('health','未提供')+'）');continue
            if filename=='mem_info' and inventory_presence(values)=='empty':
                empty.append(values.get('dimm name') or row[0]);continue
            entries.append('\n'.join(labels.get(k,k)+'：'+(v or '未提供') for k,v in zip(header,row))+f'\n依据：第{line_no}行')
        detail='\n\n'.join(entries) or '未取得有效部件清单。'
        if unknown:detail+='\n\n信息不完整的槽位（不计入在位数量，不能判定健康）：'+ '、'.join(unknown)
        if empty:detail+='\n\n空槽位（日志标记NO DIMM）：'+ '、'.join(empty)
        sections.append('来源：'+name+'\n\n'+detail)
    return '\n\n'.join(sections) or ('未取得CPU清单。' if filename=='cpu_info' else '未取得内存清单。')


def memory_inventory(texts, *, raw=False, include_empty=False):
    rows=[]
    for name,text in texts.items():
        if name.replace('\\','/').rsplit('/',1)[-1]!='mem_info':continue
        header=None
        for line_no,line in enumerate(text.splitlines(),1):
            if not line.strip():continue
            values=[v.strip() for v in next(csv.reader([line],skipinitialspace=True))]
            if '(col 1)' in line.lower():
                header=[re.sub(r'\s*\(col\s+\d+\)','',v,flags=re.I).strip().lower() for v in values];continue
            if not re.match(r'^Memory\d+',values[0],re.I):continue
            if not include_empty and any(v.upper()=='NO DIMM' for v in values):continue
            row=dict(zip(header,values)) if header and len(header)==len(values) else {'slot':values[0],'note':'字段格式未识别：'+line}
            if inventory_presence(row)=='unknown':
                if not raw and row.get('health','').lower() in ('ok','unknown','n/a',''):row['health']='未判定'
                row['note']=(row.get('note','')+'；槽位信息不完整，不能确认在位；不计入在位内存数量').lstrip('；')
            row.update(source=name,line=line_no);row.setdefault('note','')
            rows.append(row)
    return rows
