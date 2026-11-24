import argparse,json,queue,threading,webbrowser,sys,time
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from tkinter.scrolledtext import ScrolledText
from core import scan,discover,export,VERSION,hardware_details

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.result=None;self.q=queue.Queue();self.stop=threading.Event();self.busy=False;self.selected=None
        from view import build
        build(self,VERSION)
    def texttab(self,name):
        frame=ttk.Frame(self.tabs);self.tabs.add(frame,text=name);text=ScrolledText(frame,wrap='word',font=('Microsoft YaHei UI',10),relief='flat',borderwidth=0,padx=7,pady=6,spacing1=1,spacing3=3);text.pack(fill='both',expand=True);return text
    def put(self,widget,text):widget.configure(state='normal');widget.delete('1.0','end');widget.insert('1.0',text);widget.configure(state='disabled')
    def folder(self):
        p=filedialog.askdirectory(title='选择日志目录')
        if p:self.start(p,True)
    def files(self):
        p=filedialog.askopenfilenames(title='选择服务器采集包',filetypes=[('采集包','*.zip *.gz *.tgz *.tar *.7z *.sds *.tzz *.ahs'),('全部文件','*.*')])
        if p:self.start(list(p),False)
    def start(self,paths,isfolder):
        if self.busy:return
        try:days=int(self.days.get());assert 1<=days<=365
        except (ValueError,AssertionError):messagebox.showerror('参数错误','近期窗口请输入1至365天');return
        self.busy=True;self.stop.clear();self.folderbtn.configure(state='disabled');self.filebtn.configure(state='disabled');self.exportbtn.configure(state='disabled');self.status.set('正在查找采集包…')
        self.started_at=time.monotonic();self.completed=0;self.total=0
        self.progress.configure(mode='indeterminate',value=0);self.progress.start(35)
        self.progress_text.set('正在查找采集包…')
        def run():
            try:
                ps=discover(paths) if isfolder else paths
                if not ps:raise ValueError('未找到支持识别的服务器日志文件，请选择采集目录，或用“选择采集包”直接打开文件。')
                self.q.put(('found',len(ps)))
                self.q.put(('done',scan(ps,days,lambda i,n,p:self.q.put(('progress',i,n,p)),self.stop.is_set)))
            except Exception as e:self.q.put(('error',str(e)))
        threading.Thread(target=run,daemon=True).start()
    def poll(self):
        try:
            while True:
                event=self.q.get_nowait()
                if event[0]=='found':
                    self.total=event[1];self.progress.stop();self.progress.configure(mode='determinate',maximum=self.total,value=0)
                    self.status.set('正在解析采集包，请稍候…')
                elif event[0]=='progress':
                    self.completed=event[1]+1;self.total=event[2]
                    self.progress.configure(maximum=self.total,value=self.completed)
                    self.status.set('刚完成：'+Path(event[3]).name)
                else:
                    self.progress.stop()
                    self.busy=False;self.folderbtn.configure(state='normal');self.filebtn.configure(state='normal')
                    if event[0]=='error':self.progress_text.set('读取失败');self.status.set('读取失败');messagebox.showerror('读取失败',event[1]);continue
                    self.result=event[1];self.selected=None;self.exportbtn.configure(state='normal');self.progress.configure(value=self.completed)
                    self.progress_text.set(f'{"已停止" if self.result["cancelled"] else "完成"} · {self.completed}/{self.total} 个采集包')
                    r=self.result;self.status.set(f'{"已停止，部分结果：" if r["cancelled"] else "完成："}{len(r["hosts"])}台服务器 · {len(r["errors"])}个读取失败 · 同序列号保留最新采集；状态对应采集时点')
                    self.refresh()
        except queue.Empty:pass
        if self.busy:
            elapsed=int(time.monotonic()-self.started_at)
            pulse='·'*(int(time.monotonic()*2)%3+1)
            detail=f'{self.completed}/{self.total} 个 · {self.completed/self.total:.0%}' if self.total else '查找采集包'
            self.progress_text.set(f'处理中{pulse} {detail} · 已用时 {elapsed//60:02}:{elapsed%60:02}')
        self.after(150,self.poll)
    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        if not self.result:return
        from collections import Counter
        counts=Counter(h['status'] for h in self.result['hosts'])
        for label,button in self.metric_buttons.items():
            button.configure(text=label+'  '+str(len(self.result['hosts']) if label=='全部' else counts[label]),style='Primary.TButton' if self.filter.get()==label else 'TButton')
        self.empty.place_forget()
        self.host_picker['values']=[h['ip']+'  |  '+h['sn']+'  |  '+h['status'] for h in self.result['hosts']]
        order=sorted(range(len(self.result['hosts'])),key=lambda i: {'故障':0,'警告':1,'数据缺项':2}.get(self.result['hosts'][i]['status'],3))
        for i in order:
            h=self.result['hosts'][i]
            if self.query.get().lower() not in (h['ip']+' '+h['sn']+' '+h.get('model','')+' '+h.get('vendor','')).lower():continue
            if self.filter.get() not in ('全部',h['status']):continue
            self.tree.insert('', 'end',iid=str(i),values=[h['ip'],h['sn'],h['status'],h.get('problem_summary','')],tags=(h['status'],))
        visible=self.tree.get_children()
        self.visible_count.set(str(len(visible))+' / '+str(len(self.result['hosts']))+' 台')
        if not visible:
            self.empty.configure(text='没有符合条件的设备\n\n调整搜索词或状态筛选');self.empty.place(relx=.5,rely=.4,anchor='center')
            self.selected=None;self.host_choice.set('');self.device_heading.configure(text='没有符合条件的设备',background='#EDF1F5',foreground='#233247')
            self.identity.set('未选择设备');self.alert_count.set('没有符合条件的设备');self.alert_tree.delete(*self.alert_tree.get_children())
            for widget in (self.summary,self.info,self.disk,self.cpu,self.memory,self.past,self.raw):self.put(widget,'没有符合条件的设备。')
            self.rawname.set('');self.rawchoose['values']=[]
        else:
            selected_id=next((str(i) for i,h in enumerate(self.result['hosts']) if h is self.selected and str(i) in visible),visible[0])
            self.tree.selection_set(selected_id);self.tree.see(selected_id);self.select()
    def set_filter(self,value):
        self.filter.set(value);self.query.set('');self.refresh()
    def choose_host(self,event=None):
        if not self.result:return
        index=self.host_picker.current()
        if index<0:return
        self.selected=self.result['hosts'][index]
        self.filter.set('全部');self.query.set('');self.refresh()
    def step_host(self,direction):
        if not self.result or not self.result['hosts']:return
        hosts=self.result['hosts']
        pos=next((i for i,h in enumerate(hosts) if h is self.selected),0)
        self.host_picker.current((pos+direction)%len(hosts));self.choose_host()
    def select(self,event=None):
        selection=self.tree.selection()
        if not selection or not self.result:return
        h=self.result['hosts'][int(selection[0])];self.selected=h
        self.host_picker.current(int(selection[0]))
        bg,fg={'故障':('#FECACA','#991B1B'),'警告':('#FEF08A','#713F12'),'数据缺项':('#E5E7EB','#374151')}.get(h['status'],('#EDF1F5','#233247'))
        self.device_heading.configure(text=h['ip']+'    本机结论：'+h['status'],background=bg,foreground=fg)
        self.identity.set('型号：'+(h.get('model') or '未识别')+'    序列号：'+h['sn']+'\n采集时间：'+h['collected'])
        def describe(items):return '\n\n'.join(f'【{x.get("severity",x["level"])} / {x["level"]}】{x["message"]}\n依据：{x["file"]} 第{x["line"]}行\n{x["evidence"]}' for x in items)
        issue=describe(h['findings']) or '当前服务器 '+h['ip']+'：已识别项目未见当前异常。'
        other=sum(x is not h and x['status'] in ('警告','故障') for x in self.result['hosts'])
        if not h['findings'] and other:issue+='\n本批次另有 '+str(other)+' 台设备存在故障或警告。点击顶部对应统计可切换查看。'
        self.put(self.info,f'设备资料\nBMC地址：{h["ip"]}\n序列号：{h["sn"]}\n型号：{h.get("model") or "未识别"}    厂商：{h.get("vendor") or "未识别"}\nBMC地址来源：{h.get("ip_source","")}    序列号来源：{h.get("sn_source","")}\n采集时间：{h["collected"]}（{h["time_basis"]}）\n采集包：{h["source"]}\n\n部件快照（独立于近期日志记录）\n'+ '\n'.join(k+'：'+v for k,v in h['components'].items()))
        self.alert_tree.delete(*self.alert_tree.get_children())
        self.alert_count.set('本机检查事项 '+str(len(h['findings']))+' 项；点击一行查看完整依据' if h['findings'] else '本机未发现当前异常记录')
        for index,item in enumerate(h['findings']):
            severity=item.get('severity',item['level'])
            self.alert_tree.insert('','end',iid=str(index),values=[severity,item['component'],item['message'].split('；')[0]],tags=(severity,))
        if h['findings']:
            self.alert_tree.selection_set('0');self.show_finding()
        else:self.put(self.summary,issue)
        self.put(self.past,describe(h['history']) or '未识别到需展示的历史记录。')
        self.put(self.disk,'\n\n'.join('\n'.join(f'{k}：{d.get(k,"未提供")}' for k in ['controller','Device Name','Model','Capacity','Serial Number','Firmware Version','Health Status','Firmware State','阵列','Power-On Hours','Remnant Media Wearout','Media Error Count','Prefail Error Count']) for d in h['disks']) or '未取得物理盘清单。')
        self.put(self.cpu,hardware_details(h['texts'],'cpu_info'))
        self.put(self.memory,hardware_details(h['texts'],'mem_info'))
        names=sorted(h['texts']);self.rawchoose['values']=names;self.rawname.set(names[0] if names else '');self.showraw()
    def show_finding(self,event=None):
        if not self.selected:return
        selection=self.alert_tree.selection()
        if not selection:return
        index=int(selection[0])
        if index>=len(self.selected['findings']):return
        item=self.selected['findings'][index]
        self.put(self.summary,f'【{item.get("severity",item["level"])} / {item["level"]}】{item["message"]}\n\n依据：{item["file"]} 第{item["line"]}行\n\n{item["evidence"]}')
        for label,bg,fg in [('故障','#FECACA','#991B1B'),('警告','#FEF08A','#713F12')]:
            self.summary.tag_configure(label,background=bg,foreground=fg)
            start='1.0'
            while True:
                found=self.summary.search('【'+label,start,stopindex='end')
                if not found:break
                self.summary.tag_add(label,found,found+' lineend');start=found+' +1line'
    def showraw(self):
        if self.selected:self.put(self.raw,'\n'.join(f'{i:6}  {l}' for i,l in enumerate(self.selected['texts'].get(self.rawname.get(),'').splitlines(),1)))
    def errors(self):messagebox.showinfo('读取失败',json.dumps(self.result['errors'],ensure_ascii=False,indent=2) if self.result and self.result['errors'] else '没有读取失败记录。')
    def save(self):
        if not self.result:return
        p=filedialog.askdirectory(title='选择导出位置（将创建带时间的子目录）')
        if not p:return
        from datetime import datetime
        try:
            target=export(self.result,Path(p)/('巡检结果_'+datetime.now().strftime('%Y%m%d_%H%M%S')))
            webbrowser.open(target.as_uri());messagebox.showinfo('导出完成','已导出全部服务器，包含HTML报告、CSV明细和JSON。\n'+str(target.parent))
        except PermissionError as e:
            messagebox.showerror('导出位置无法写入','系统拒绝写入所选目录。请重新点击“导出报告”，选择有写入权限的文件夹，例如D盘或其他数据盘。\n\n桌面等受保护目录可能受到权限或安全软件限制，不代表整个C盘不能导出。无需修改日志或关闭系统安全防护。\n\n本次导出未完成；目标目录如已生成部分文件，请勿作为完整报告使用。\n\n详细信息：'+str(e))
        except Exception as e:messagebox.showerror('导出失败',str(e))
    def close(self):self.stop.set();self.destroy()

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--scan');parser.add_argument('--out');parser.add_argument('--days',type=int,default=7);parser.add_argument('--self-test-ui',metavar='RESULT_JSON');args=parser.parse_args()
    if args.self_test_ui:
        from smoke_ui import run
        run(App)
        Path(args.self_test_ui).write_text(json.dumps({'version':VERSION,'gui':'passed','selection':'passed','layout':'passed','alerts':'passed'}),encoding='utf8')
        sys.exit(0)
    if args.scan:
        if not args.out:parser.error('--scan需要--out')
        r=scan(discover(args.scan),args.days);export(r,args.out)
        if not getattr(sys,'frozen',False):print(json.dumps({'hosts':len(r['hosts']),'errors':r['errors']},ensure_ascii=False))
        sys.exit(1 if r['errors'] else 0)
    App().mainloop()
