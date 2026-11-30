"""H3C HDM SDS: bounded archive reader and explicit hardware snapshots."""
import io,re,csv,tarfile
from pathlib import Path
from datetime import datetime

LIMIT=256*1024*1024
MEMBER=16*1024*1024
SBE_PREFIX="SDS历史（SEL）/"
SBE_LIMIT=8*1024*1024

def _sbe_text(raw):
    """Observed 0xA8 framing; emit only structurally checked IPMI SEL text."""
    found=[]; offset=0; frames=0
    while offset < len(raw):
        if len(raw)-offset<17 or raw[offset]!=0xA8:
            raise ValueError('SBE记录边界不匹配')
        n=int.from_bytes(raw[offset+1:offset+3],'little')
        if n<17 or offset+n>len(raw):
            raise ValueError('SBE记录长度无效或截断')
        frame=raw[offset:offset+n]
        frames+=1
        if frames>30000:
            raise ValueError('SBE记录量超过安全上限')
        if (len(frame)>50 and frame[6:12]==b'\x03\x00\x01\x00\x00\x00'
                and frame[19]==2 and frame[26]==4):
            sensor=frame[33:50]
            label,_,padding=sensor.partition(b'\x00')
            try:
                msg=frame[50:].decode('utf-8').strip()
            except UnicodeError:
                msg=''
            if (re.fullmatch(rb'[A-Za-z0-9_ .:-]{1,17}',label) and not any(padding)
                    and msg and msg.isprintable()):
                found.append(f'{offset:08X}\t{label.decode("ascii")}\t{msg}')
        offset+=n
    return f'识别 {len(found)} 条 SEL 文本，共 {frames} 个记录帧；未校验逐条时间或级别。\n'+'\n'.join(found)


def _read_event_archive(stream, pack_name, out):
    remaining=SBE_LIMIT
    with tarfile.open(fileobj=stream,mode='r|gz') as t:
        for index, m in enumerate(t):
            remaining-=m.size
            if index>=128 or remaining<0:
                raise ValueError('SDS事件记录超过安全上限')
            name=m.name.rsplit('/',1)[-1]
            if m.isfile() and re.fullmatch(r'[0-9]{8}_[0-9]{8}_[0-9]{8}\.sbe',name):
                label=SBE_PREFIX+pack_name+'!'+name
                try:
                    out[label]=_sbe_text(t.extractfile(m).read(SBE_LIMIT+1))
                except ValueError as exc:
                    out[label]='SBE 未解析：'+str(exc)


def read_hdm(path):
    def read_tar(stream):
        texts={};total=0; event_archives=0
        with tarfile.open(fileobj=stream,mode='r|*') as t:
            for m in t:
                total+=m.size
                if total>512*1024*1024:raise ValueError('SDS展开数据超过512MB上限')
                name=m.name.removeprefix('./')
                if m.isfile() and re.fullmatch(r'event/[0-9]{8}_[0-9]{8}_[0-9]{8}\.tar\.gz',name):
                    event_archives+=1
                    if event_archives>4 or m.size>SBE_LIMIT:
                        texts.setdefault(SBE_PREFIX+'范围限制','SBE 未解析：额外事件归档或过大的归档未展开。')
                        continue
                    try:
                        _read_event_archive(t.extractfile(m),name,texts)
                    except (ValueError,OSError,EOFError,tarfile.TarError):
                        texts[SBE_PREFIX+name]='SBE 未解析：事件归档损坏或超过安全上限。'
                    continue
                allowed=name in {'static/FruInfo.ini','static/hardware_info.ini','static/sensor_info.ini','static/net_cfg.ini','static/nvme_info.ini'} or re.fullmatch(r'static/LSI_[^/]+_raid_conf\[\d+\]\.txt',name)
                if not allowed or not m.isfile():continue
                if m.size>MEMBER:raise ValueError('SDS硬件文件超过16MB上限')
                b=t.extractfile(m).read(MEMBER+1)
                try:texts[name]=b.decode('utf-8-sig')
                except UnicodeError:texts[name]=b.decode('gb18030',errors='replace')
        if 'static/FruInfo.ini' not in texts:raise ValueError('未识别SDS硬件结构')
        return texts
    if Path(path).suffix.lower()=='.sds':
        with open(path,'rb') as stream:return read_tar(stream)
    import py7zr
    from py7zr.io import BytesIOFactory,Py7zBytesIO
    class BoundedIO(Py7zBytesIO):
        def write(self,data):
            if self.size()+len(data)>LIMIT:raise ValueError('SDS超过256MB上限')
            return super().write(data)
    class Factory(BytesIOFactory):
        def create(self,name):
            product=BoundedIO(name,LIMIT);self.products[name]=product;return product
    with py7zr.SevenZipFile(path) as z:
        files=z.list()
        if sum(x.uncompressed or 0 for x in files)>LIMIT:raise ValueError('7z展开数据超过256MB上限')
        names=[x.filename for x in files if x.filename.lower().endswith('.sds')]
        if len(names)!=1:raise ValueError('HDM 7z应包含一个SDS文件')
        factory=Factory(LIMIT);z.extract(targets=names,factory=factory)
        stream=factory.get(names[0]);stream.seek(0);return read_tar(stream)


def sections(text):
    current=None
    for n,line in enumerate(text.splitlines(),1):
        m=re.fullmatch(r'\[(.+)\]',line.strip())
        if m:
            current={'title':m[1],'line':n};yield current
        elif current is not None:
            m=re.match(r'\s*([^:=]+?)\s*[:=]\s*(.*)',line)
            if m:current[m[1].strip()]=m[2].strip()


def parse_hdm(texts,path,days=7,*, observed):
    fru=next((s for s in list(sections(texts.get('static/FruInfo.ini',''))) if s['title']=='BaseBoard'),{})
    stamp=re.search(r'_(\d{8})(?:\D|$)',path.name)
    date='未提供'
    if stamp:
        try:date=datetime.strptime(stamp[1],'%Y%m%d').date().isoformat()
        except ValueError:pass
    ips=re.findall(r'inet addr:((?!127\.|169\.254\.)\d+\.\d+\.\d+\.\d+)',texts.get('static/net_cfg.ini',''))
    h=dict(ip=' / '.join(dict.fromkeys(ips)) or '未提供',sn=fru.get('Product Serial Number') or '未识别',model=fru.get('Product Product Name',''),vendor=fru.get('Product Manufacturer','H3C'),source=str(path),ip_source='HDM网口快照',sn_source='BaseBoard FRU',collected=date,collected_bmc='',time_basis='文件名仅提供日期，无采集时刻；时区未核验' if date!='未提供' else '采集日期未识别',review_scope='仅检查已识别的硬件快照；HDM 内部事件未解码',texts=texts,findings=[],history=[],components={},recent_days=days,controllers=[],vds=[],arrays=[],disks=[],smart=[])
    def add(component,message,file,line=1,level='当前',evidence=''):
        h['findings'].append(dict(level=level,component=component,message=message,file=file,line=line,evidence=evidence or message))
    hw=list(sections(texts.get('static/hardware_info.ini','')))
    cpus=[s for s in hw if s['title'].startswith('Processors:')];mem=[s for s in hw if s['title'].startswith('Memory Details:')]
    fans=[s for s in hw if re.fullmatch(r'Fan\d+',s['title'])];psus=[s for s in hw if re.fullmatch(r'Power \d+',s['title'])]
    def table(name,headers,rows):
        out=io.StringIO();w=csv.writer(out);w.writerow([f'{k}(col {i})' for i,k in enumerate(headers,1)]);w.writerows(rows);texts['派生清单（来源static/hardware_info.ini）/'+name]=out.getvalue()
    table('cpu_info',['slot','version','core count','thread count','processor id','health'],[[f'Cpu{i}',s.get('Model',''),s.get('Cores',''),s.get('Threads',''),s.get('Processor ID',''),s.get('Status','未提供')] for i,s in enumerate(cpus)])
    def dimm_name(s):
        location, slot = s.get('Location',''), s.get('Socket ID','')
        if (observed(location) and observed(slot)
                and slot.upper() != 'NO DIMM'
                and not re.search(r'\b'+re.escape(location)+r'\b', slot, re.I)):
            return location + ' / ' + slot
        return slot
    table('mem_info',['slot','dimm name','dimm location','size','manufacturer','part number','sn','speed','current speed','memory type','rank','health'],[
        [f'Memory{i}',dimm_name(s),s.get('Location',''),s.get('Size',''),s.get('Manufacture',''),s.get('Part Number',''),
         s.get('Serial Number',''),s.get('Maximum Frequency',''),s.get('Current Frequency',''),s.get('Type',''),s.get('Ranks',''),
         s.get('Status','未提供')] for i,s in enumerate(mem)])
    for group,rows in [('CPU',cpus),('内存',mem),('风扇',fans),('电源',psus)]:
        h['components'][group]=f'{len(rows)}项清单'
        if not rows:add(group,'未取得部件清单','static/hardware_info.ini',level='缺项')
        for s in rows:
            for field in ('Status','Present Status','Redundant Status','Power Status'):
                value=s.get(field)
                if observed(value) and value.lower() not in ('normal','present','redundant normal','input normal, output normal'):
                    add(group,(dimm_name(s) or s['title'] if group=='内存' else s['title'])+' '+field+'：'+value,'static/hardware_info.ini',s['line'])
    for n,line in enumerate(texts.get('static/sensor_info.ini','').splitlines(),1):
        c=[v.strip() for v in line.split('|')]
        if len(c)>3 and c[2] in ('degrees C','Volts','RPM','Watts') and observed(c[3]) and c[3].lower() not in ('ok','ns'):
            add('传感器',c[0]+' '+c[1]+' '+c[2]+' 状态 '+c[3],'static/sensor_info.ini',n,evidence=line)
    if 'static/sensor_info.ini' not in texts:add('传感器','缺少传感器快照','',level='缺项')
    for file,text in list(texts.items()):
        if not re.search(r'LSI_.*_raid_conf\[\d+\]\.txt$',file):continue
        controller=re.search(r'\[(\d+)\]',file)[1];volumes=[]
        for m in re.finditer(r'Logical Device Number (\d+)\s*\n(.*?)(?=Logical Device Number |Physical Device Information|Physical Drive Information|Device ID\s*:|\Z)',text,re.S):
            block=m[2];fields={k.strip():v.strip() for line in block.splitlines() if ':' in line for k,v in [line.split(':',1)]}
            v={'controller':controller,'Target ID':m[1],'State':fields.get('Logical Device Status','未提供'),'Type':fields.get('RAID Level','未提供'),'line':text[:m.start()].count('\n')+1}
            h['vds'].append(v);volumes.append((v,set(re.findall(r'Serial Number\s+(\S+)',block))))
            if observed(v['State']) and v['State'].lower()!='optimal':add('存储','VD '+v['Target ID']+' 状态 '+v['State'],file,v['line'])
        for m in re.finditer(r'^Device ID\s*:\s*(\S+)\s*\n(.*?)(?=^Device ID\s*:|\Z)',text,re.S|re.M):
            fields={k.strip():v.strip() for line in m[2].splitlines() if ':' in line for k,v in [line.split(':',1)]}
            status=fields.get('Status','未提供');sn=fields.get('Serial Number','')
            d={'controller':controller,'ID':m[1],'Device Name':fields.get('Slot','未提供'),'Serial Number':sn,'Model':fields.get('ProductID','未提供'),'Capacity':fields.get('Capacity','未提供'),'Firmware Version':fields.get('Firmware Version','未提供'),'Firmware State':status,'Health Status':status,'line':text[:m.start()].count('\n')+1}
            matches=[v for v,serials in volumes if sn and sn in serials]
            d['阵列']='; '.join('VD '+v['Target ID']+' / '+v['Type'] for v in matches) or ('JBOD' if status.upper()=='JBOD' else '未提供关联')
            h['disks'].append(d)
            if observed(status) and status.lower() not in ('online','jbod','hot spare','unconfigured good'):add('硬盘',d['Device Name']+' 状态 '+status,file,d['line'])
    nvme_file='static/nvme_info.ini'
    # HDM presents an explicit WEB status; sideband bytes alone are not a health verdict.
    for entry in list(sections(texts.get(nvme_file,''))):
        title = entry['title']
        if not re.fullmatch(r'NVME:\s*NVMe #\d+', title, re.I):
            continue
        status = entry.get('Pd Status','')
        model = next((entry[k] for k in ('Model Number','Product Name') if observed(entry.get(k))), '')
        serial, capacity = entry.get('SN',''), entry.get('Capacity','')
        slot = next((entry[k] for k in ('Phy Slot','PCIe Slot') if observed(entry.get(k))), title)
        abnormal = observed(status) and status.casefold() not in ('normal','ok','online','present','not present','absent','empty','no device')
        if status.casefold() in ('not present','absent','empty','no device') or (not abnormal and not any(map(observed,(serial,model,capacity)))):
            continue
        h['disks'].append({'controller':'NVMe','ID':title.split('#')[-1],'Device Name':slot,
                           'Serial Number':serial,'Model':model,'Capacity':capacity,
                           'Firmware Version':entry.get('Firmware Version',''),'Health Status':status,
                           '阵列':'未提供关联','line':entry['line'],'source_file':nvme_file})
        if abnormal:
            add('硬盘', slot+' 状态 '+status,nvme_file,entry['line'])
    h['components']['存储']=f"{len(h['disks'])}盘 / {len(h['vds'])}卷"
    if not h['disks']:add('存储','未取得受支持的物理盘状态','',level='缺项')
    add('事件日志','SDS二进制事件记录尚未解码；当前仅检查硬件、传感器及存储快照','',level='缺项')
    h['components']['活动告警']='事件记录未完整解析'
    historical=0
    for name,text in texts.items():
        if not name.startswith(SBE_PREFIX):
            continue
        lines=text.splitlines()
        if not lines:
            continue
        h['history'].append(dict(level='SDS 历史来源',component='HDM SEL',message=lines[0],
                                 file=name,line=1,evidence=''))
        for n,line in enumerate(lines[1:],2):
            offset,label,msg=line.split('\t',2)
            h['history'].append(dict(level='SDS 历史事件',component=label,message=label+'：'+msg,
                                     file=name,line=n,evidence='原始字节偏移 0x'+offset+'；'+msg))
            historical+=1
    if historical:
        h['review_scope']='当前结论仅依据硬件快照；历史保留已识别的 HDM SEL 文本，其余内部事件未解码'
    return h
