"""AMI LCOC adapter. Sensor snapshots take precedence over cached BIOS health."""
import csv
import io
import json
import re
from datetime import datetime
from fru_identity import DEVICE, product_fields


def allowed_member(name):
    name = name.lstrip('./')
    return name in {'tmp/LCOC/' + s for s in ('FRU_Data','SEL_List','SEL_RawData','Sensor_Data','network_info_status','FirmwareInfo')} or name == 'conf/redfish/bios/inventory.json.gz'


def parse_lcoc(texts, path, days=7):
    def source(s): return next((k for k in texts if k.endswith('/'+s)), '')
    def get(s): return texts.get(source(s), '')
    def field(label):
        m=re.search(r'^\s*'+re.escape(label)+r'\s*:\s*(.*)$',get('FRU_Data'),re.M)
        return m[1].strip() if m else ''
    identity = product_fields(get('FRU_Data'))
    chassis_sn = field('Chassis Serial') if not DEVICE.search(get('FRU_Data')) else ''
    ips=[]
    for block in re.split(r'\n(?=\S)', get('network_info_status')):
        if re.match(r'(?:eth\d+|en\w+)\s',block):
            m=re.search(r'inet (?:addr:)?(\d+\.\d+\.\d+\.\d+)',block)
            if m and not m[1].startswith(('127.','169.254.')): ips.append(m[1])
    stamp=re.search(r'_(\d{8}-\d{4})(?:\D|$)',path.name)
    collected='未提供'
    if stamp:
        try: collected=datetime.strptime(stamp[1],'%Y%m%d-%H%M').strftime('%Y-%m-%d %H:%M:%S')
        except ValueError: pass
    h=dict(ip=' / '.join(dict.fromkeys(ips)) or '未提供',sn=identity['sn'] or chassis_sn or '未识别',
           model=identity['model'],vendor=identity['vendor'],ip_source='LCOC network_info_status 物理网口',sn_source='FRU Product Serial' if identity['sn'] else 'FRU Chassis Serial' if chassis_sn else '未识别',
           source=str(path),collected=collected,collected_bmc='',time_basis='采集包文件名；时区未核验，SEL保留原始时间',
           texts=texts,findings=[],history=[],components={},recent_days=days,controllers=[],vds=[],arrays=[],disks=[],smart=[])
    def item(level,component,message,filename,line,evidence):
        return dict(level=level,component=component,message=message,file=source(filename),line=line,evidence=evidence)
    def add(component,message,filename='Sensor_Data',line=1,evidence='',level='当前'):
        h['findings'].append(item(level,component,message,filename,line,evidence))
    sensors={}
    for n,line in enumerate(get('Sensor_Data').splitlines(),1):
        cols=[c.strip() for c in line.split('|')]
        if len(cols)<4:continue
        sensors[cols[0]]=(cols,n,line)
    off=False
    for name,(c,n,line) in sensors.items():
        if c[2]=='discrete' and re.fullmatch(r'0x[0-9a-fA-F]{4}',c[3]):
            # ipmitool prints s_data2 then s_data3; the latter's bit 7 is reserved.
            bits=int(c[3][2:4],16) | ((int(c[3][4:6],16)&0x7f)<<8)
            issues=[]
            if name.startswith('MEM_STATUS_'):
                for bit,label in {0:'内存可纠正ECC告警',1:'内存不可纠正ECC（uncorrectable）',2:'内存奇偶校验错误',3:'内存Scrub失败（failure）',4:'内存被禁用',5:'可纠正ECC记录达到上限',7:'内存配置错误',8:'内存备用切换',9:'内存自动降速',10:'内存严重过温'}.items():
                    if bits & (1<<bit):issues.append(label)
            elif name.startswith('PSU_STATUS_'):
                for bit,label in {1:'电源硬件故障（failure）',2:'电源预测性告警',3:'电源交流输入丢失',4:'电源输入丢失或超范围',5:'电源输入超范围',6:'电源配置错误'}.items():
                    if bits & (1<<bit):issues.append(label)
            elif name.startswith('CPU_STATUS_'):
                for bit,label in {0:'CPU内部错误（IERR）',1:'CPU热保护触发',2:'CPU自检失败（failure）',3:'CPU POST失败（failure）',4:'CPU初始化失败（failure）',5:'CPU配置错误',6:'CPU不可纠正错误（uncorrectable）',8:'CPU被禁用',10:'CPU降频',11:'CPU不可纠正机器检查（uncorrectable）',12:'CPU可纠正机器检查'}.items():
                    if bits & (1<<bit):issues.append(label)
            elif name=='ACPI_PWR_STATUS':off=bool(bits & (1<<5))
            for label in issues:add(name,f'{name}：{label}',line=n,evidence=line)
        elif c[3].lower() in {'lnc','lcr','lnr','unc','ucr','unr','nc','cr','nr'}:
            add(name,f'{name}：传感器越限，读数 {c[1]} {c[2]}，状态 {c[3]}',line=n,evidence=line)
    if off:add('电源状态','采集时主机处于S5关机状态；CPU、内存运行状态不可判定',level='缺项')
    if not sensors:add('传感器','未取得实时传感器状态',level='缺项')
    # Resolve numeric SEL sensor aliases only through matching record IDs in raw/list.
    raw={}
    for block in re.split(r'(?=SEL Record ID\s*:)',get('SEL_RawData')):
        a=re.search(r'SEL Record ID\s*:\s*([0-9a-f]+)',block,re.I)
        b=re.search(r'Sensor Number\s*:\s*([0-9a-f]+)',block,re.I)
        if a and b:raw[int(a[1],16)]=b[1].lower().zfill(2)
    events=[]; aliases={}
    for n,line in enumerate(get('SEL_List').splitlines(),1):
        c=[v.strip() for v in line.split('|')]
        if len(c)<6:continue
        try:rid=int(c[0],16)
        except ValueError:continue
        sensor=c[3].split()[-1]
        if rid in raw and not sensor.startswith('#'):aliases[raw[rid]]=sensor
        events.append((c,n,line,rid,sensor))
    groups={}
    for c,n,line,rid,sensor in events:
        if sensor.startswith('#0x'):sensor=aliases.get(sensor[3:].lower().zfill(2),sensor)
        if not re.search(r'ECC|disabled|failure|fault|AC lost|out-of-range|threshold|overheat|IERR|Thermal Trip',c[4],re.I):continue
        key=(sensor,c[4]);groups.setdefault(key,[]).append((c,n,line))
    for (sensor,desc),rows in groups.items():
        last,n,line=rows[-1];cleared=last[5].lower()=='deasserted'
        count=sum(r[0][5].lower()=='asserted' for r in rows)
        dates=[r[0][1]+' '+r[0][2] for r in rows]
        message=f'{sensor}：{desc}；触发{count}条；{dates[0]} 至 {dates[-1]}；'+('末条为恢复记录' if cleared else '末条为触发记录，当前状态以传感器为准')
        if any('/2000' in d for d in dates):message+='；含时钟未校准记录'
        h['history'].append(item('历史',sensor,message,'SEL_List',n,line))
        for finding in h['findings']:
            if finding['component']==sensor and (('可纠正ECC告警' in finding['message'] and desc=='Correctable ECC') or ('不可纠正ECC' in finding['message'] and desc=='Uncorrectable ECC')):
                finding['message'] += f'；SEL同类触发{count}条，末条 {dates[-1]}'
                finding['evidence'] += '\nSEL：'+line
        # No reliable current sensor: preserve recent unresolved evidence as yellow, never red.
        if not cleared and (sensor not in sensors or sensors[sensor][0][3].lower()=='na') and collected!='未提供':
            try:
                dt=datetime.strptime(dates[-1],'%m/%d/%Y %H:%M:%S');age=datetime.strptime(collected,'%Y-%m-%d %H:%M:%S')-dt
                if 0<=age.total_seconds()<=days*86400:add(sensor,message,'SEL_List',n,line,'近期')
            except ValueError:pass
    # Cached inventory is explicitly labelled and never overrides current sensors.
    try:inventory=json.loads(get('inventory.json.gz') or '{}', parse_float=str)
    except (ValueError,TypeError):inventory={}
    def find_lists(obj,key):
        if isinstance(obj,dict):
            for k,v in obj.items():
                if k==key and isinstance(v,list):yield from v
                else:yield from find_lists(v,key)
        elif isinstance(obj,list):
            for v in obj:yield from find_lists(v,key)
    cpus=list(find_lists(inventory,'Processors'));mem=list(find_lists(inventory,'Memory'))
    def table(filename,headers,rows):
        out=io.StringIO();w=csv.writer(out);w.writerow([f'{k}(col {i})' for i,k in enumerate(headers,1)]);w.writerows(rows)
        texts['派生清单（来源 conf/redfish/bios/inventory.json.gz，BIOS缓存）/'+filename]=out.getvalue()
    table('cpu_info',['slot','version','core count','thread count','manufacturer','sn','health'],[
        [f'Cpu{i}',c.get('Model',''),c.get('TotalCores',''),c.get('TotalThreads',''),c.get('Manufacturer',''),c.get('SerialNumber',''),'BIOS缓存；不代表当前健康状态'] for i,c in enumerate(cpus)])
    table('mem_info',['slot','dimm name','dimm location','manufacturer','part number','size','memory type','speed','current speed','sn','firmware version','rank','bit width','health'],[
        [f'Memory{i}',m.get('Id',''),m.get('DeviceLocator',''),m.get('Manufacturer',''),m.get('PartNumber',''),str(m.get('CapacityMiB',''))+' MiB',m.get('MemoryDeviceType',''),'/'.join(map(str,m.get('AllowedSpeedsMHz',[]))),m.get('OperatingSpeedMhz',''),m.get('SerialNumber',''),m.get('FirmwareRevision',''),m.get('RankCount',''),m.get('BusWidthBits',''),'BIOS缓存；当前状态见告警，槽位映射未核验'] for i,m in enumerate(mem)])
    h['components'].update({'CPU':f'{len(cpus)}个（BIOS缓存）','内存':f'{len(mem)}条（BIOS缓存）','电源':f"{sum(k.startswith('PSU_STATUS_') for k in sensors)}个传感器",'风扇':'见传感器原文','存储':'物理盘及阵列状态缺失','活动告警':f"{sum(x['level']=='当前' for x in h['findings'])}项采集时告警"})
    add('存储','未提供RAID物理盘及阵列运行状态，不能判定存储健康','inventory.json.gz',level='缺项')
    if not cpus:add('CPU','未取得CPU清单','inventory.json.gz',level='缺项')
    if not mem:add('内存','未取得内存清单','inventory.json.gz',level='缺项')
    return h
