"""H3C HDM SDS: bounded archive reader and explicit hardware snapshots."""
import io,re,csv,tarfile
from pathlib import Path
from datetime import datetime

LIMIT=256*1024*1024
MEMBER=16*1024*1024

def read_hdm(path):
    def read_tar(stream):
        texts={};total=0
        with tarfile.open(fileobj=stream,mode='r|*') as t:
            for m in t:
                total+=m.size
                if total>512*1024*1024:raise ValueError('SDS展开数据超过512MB上限')
                name=m.name.removeprefix('./')
                allowed=name in {'static/FruInfo.ini','static/hardware_info.ini','static/sensor_info.ini','static/net_cfg.ini'} or re.fullmatch(r'static/LSI_[^/]+_raid_conf\[\d+\]\.txt',name)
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


def parse_hdm(texts,path,days=7):
    fru=next((s for s in list(sections(texts.get('static/FruInfo.ini',''))) if s['title']=='BaseBoard'),{})
    stamp=re.search(r'_(\d{8})(?:\D|$)',path.name)
    date='未提供'
    if stamp:
        try:date=datetime.strptime(stamp[1],'%Y%m%d').strftime('%Y-%m-%d 00:00:00')
        except ValueError:pass
    ips=re.findall(r'inet addr:((?!127\.|169\.254\.)\d+\.\d+\.\d+\.\d+)',texts.get('static/net_cfg.ini',''))
    h=dict(ip=' / '.join(dict.fromkeys(ips)) or '未提供',sn=fru.get('Product Serial Number') or '未识别',model=fru.get('Product Product Name',''),vendor=fru.get('Product Manufacturer','H3C'),source=str(path),ip_source='HDM网口快照',sn_source='BaseBoard FRU',collected=date,collected_bmc='',time_basis='文件名仅提供日期；00:00为占位，非准确采集时刻，时区未核验',texts=texts,findings=[],history=[],components={},recent_days=days,controllers=[],vds=[],arrays=[],disks=[],smart=[])
    def add(component,message,file,line=1,level='当前',evidence=''):
        h['findings'].append(dict(level=level,component=component,message=message,file=file,line=line,evidence=evidence or message))
    hw=list(sections(texts.get('static/hardware_info.ini','')))
    cpus=[s for s in hw if s['title'].startswith('Processors:')];mem=[s for s in hw if s['title'].startswith('Memory Details:')]
    fans=[s for s in hw if re.fullmatch(r'Fan\d+',s['title'])];psus=[s for s in hw if re.fullmatch(r'Power \d+',s['title'])]
    def table(name,headers,rows):
        out=io.StringIO();w=csv.writer(out);w.writerow([f'{k}(col {i})' for i,k in enumerate(headers,1)]);w.writerows(rows);texts['派生清单（来源static/hardware_info.ini）/'+name]=out.getvalue()
    table('cpu_info',['slot','version','core count','thread count','processor id','health'],[[f'Cpu{i}',s.get('Model',''),s.get('Cores',''),s.get('Threads',''),s.get('Processor ID',''),s.get('Status','未提供')] for i,s in enumerate(cpus)])
    table('mem_info',['slot','dimm name','dimm location','size','manufacturer','part number','sn','speed','memory type','health'],[[f'Memory{i}',s.get('Socket ID',''),s.get('Location',''),s.get('Size',''),s.get('Manufacture',''),s.get('Part Number',''),s.get('Serial Number',''),s.get('Maximum Frequency',''),s.get('Type',''),s.get('Status','未提供')] for i,s in enumerate(mem)])
    for group,rows in [('CPU',cpus),('内存',mem),('风扇',fans),('电源',psus)]:
        h['components'][group]=f'{len(rows)}项清单'
        if not rows:add(group,'未取得部件清单','static/hardware_info.ini',level='缺项')
        for s in rows:
            for field in ('Status','Present Status','Redundant Status','Power Status'):
                value=s.get(field)
                if value and value.lower() not in ('normal','present','redundant normal','input normal, output normal'):
                    add(group,s['title']+' '+field+'：'+value,'static/hardware_info.ini',s['line'])
    for n,line in enumerate(texts.get('static/sensor_info.ini','').splitlines(),1):
        c=[v.strip() for v in line.split('|')]
        if len(c)>3 and c[2] in ('degrees C','Volts','RPM','Watts') and c[3].lower() not in ('ok','na','ns',''):
            add('传感器',c[0]+' '+c[1]+' '+c[2]+' 状态 '+c[3],'static/sensor_info.ini',n,evidence=line)
    if 'static/sensor_info.ini' not in texts:add('传感器','缺少传感器快照','',level='缺项')
    for file,text in list(texts.items()):
        if not re.search(r'LSI_.*_raid_conf\[\d+\]\.txt$',file):continue
        controller=re.search(r'\[(\d+)\]',file)[1];volumes=[]
        for m in re.finditer(r'Logical Device Number (\d+)\s*\n(.*?)(?=Logical Device Number |Physical Device Information|Physical Drive Information|Device ID\s*:|\Z)',text,re.S):
            block=m[2];fields={k.strip():v.strip() for line in block.splitlines() if ':' in line for k,v in [line.split(':',1)]}
            v={'controller':controller,'Target ID':m[1],'State':fields.get('Logical Device Status','未提供'),'Type':fields.get('RAID Level','未提供'),'line':text[:m.start()].count('\n')+1}
            h['vds'].append(v);volumes.append((v,set(re.findall(r'Serial Number\s+(\S+)',block))))
            if v['State'].lower()!='optimal':add('存储','VD '+v['Target ID']+' 状态 '+v['State'],file,v['line'],level='缺项' if v['State']=='未提供' else '当前')
        for m in re.finditer(r'^Device ID\s*:\s*(\S+)\s*\n(.*?)(?=^Device ID\s*:|\Z)',text,re.S|re.M):
            fields={k.strip():v.strip() for line in m[2].splitlines() if ':' in line for k,v in [line.split(':',1)]}
            status=fields.get('Status','未提供');sn=fields.get('Serial Number','')
            d={'controller':controller,'ID':m[1],'Device Name':fields.get('Slot','未提供'),'Serial Number':sn,'Model':fields.get('ProductID','未提供'),'Capacity':fields.get('Capacity','未提供'),'Firmware Version':fields.get('Firmware Version','未提供'),'Firmware State':status,'Health Status':status,'line':text[:m.start()].count('\n')+1}
            matches=[v for v,serials in volumes if sn and sn in serials]
            d['阵列']='; '.join('VD '+v['Target ID']+' / '+v['Type'] for v in matches) or ('JBOD' if status.upper()=='JBOD' else '未提供关联')
            h['disks'].append(d)
            if status.lower() not in ('online','jbod','hot spare','unconfigured good'):add('硬盘',d['Device Name']+' 状态 '+status,file,d['line'],level='缺项' if status=='未提供' else '当前')
    h['components']['存储']=f"{len(h['disks'])}盘 / {len(h['vds'])}卷"
    if not h['disks']:add('存储','未取得受支持的物理盘状态','',level='缺项')
    add('事件日志','SDS二进制事件记录尚未解码；当前仅检查硬件、传感器及存储快照','',level='缺项')
    h['components']['活动告警']='事件记录未完整解析'
    return h
