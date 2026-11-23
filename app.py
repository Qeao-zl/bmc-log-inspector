import argparse,json,queue,threading,webbrowser,sys
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from tkinter.scrolledtext import ScrolledText
from core import scan,discover,export,VERSION

class App(tk.Tk):
    def __init__(self):
        super().__init__();self.title('服务器日志巡检工具 '+VERSION);self.geometry('1360x850');self.minsize(1000,650)
        self.result=None;self.q=queue.Queue();self.stop=threading.Event();self.busy=False;self.selected=None
        self.option_add('*Font',('Microsoft YaHei UI',10))
        s=ttk.Style(self);s.theme_use('clam');s.configure('Treeview',rowheight=29);s.configure('Treeview.Heading',font=('Microsoft YaHei UI',10,'bold'));s.configure('TButton',padding=7)
        top=ttk.Frame(self,padding=14);top.pack(fill='x')
        ttk.Label(top,text='服务器日志巡检',font=('Microsoft YaHei UI',19,'bold')).pack(side='left')
        ttk.Label(top,text='   本地离线分析 · LogCollect采集包').pack(side='left')
        bar=ttk.Frame(self,padding=(14,0,14,10));bar.pack(fill='x')
        self.folderbtn=ttk.Button(bar,text='选择日志目录',command=self.folder);self.folderbtn.pack(side='left')
        self.filebtn=ttk.Button(bar,text='选择采集包',command=self.files);self.filebtn.pack(side='left',padx=7)
        ttk.Label(bar,text='近期窗口（天）').pack(side='left',padx=(10,2));self.days=tk.StringVar(value='7');ttk.Spinbox(bar,from_=1,to=365,width=4,textvariable=self.days).pack(side='left')
        ttk.Button(bar,text='停止',command=self.stop.set).pack(side='left',padx=7)
        self.exportbtn=ttk.Button(bar,text='导出报告与Excel明细',command=self.save,state='disabled');self.exportbtn.pack(side='right')
        self.status=tk.StringVar(value='选择LogCollect上级目录，自动遍历所有Datacollect采集包。BMC地址取BMC网口配置，序列号取FRU。')
        ttk.Label(self,textvariable=self.status,padding=(14,5)).pack(fill='x')
        self.progress=ttk.Progressbar(self);self.progress.pack(fill='x',padx=14)
        filters=ttk.Frame(self,padding=14);filters.pack(fill='x')
        ttk.Label(filters,text='查找 IP / 序列号').pack(side='left');self.query=tk.StringVar();self.query.trace_add('write',lambda *a:self.refresh())
        ttk.Entry(filters,textvariable=self.query,width=30).pack(side='left',padx=8)
        self.filter=tk.StringVar(value='全部');combo=ttk.Combobox(filters,textvariable=self.filter,values=['全部','当前异常','需复核','数据缺项','未见当前异常'],state='readonly',width=16);combo.pack(side='left');combo.bind('<<ComboboxSelected>>',lambda e:self.refresh())
        ttk.Button(filters,text='查看读取失败',command=self.errors).pack(side='right')
        pane=ttk.Panedwindow(self,orient='vertical');pane.pack(fill='both',expand=True,padx=14,pady=(0,14))
        upper=ttk.Frame(pane);pane.add(upper,weight=3)
        cols=['ip','model','sn','time','status','cpu','memory','storage','power','fan']
        self.tree=ttk.Treeview(upper,columns=cols,show='headings',selectmode='browse')
        for c,name,w in zip(cols,['BMC地址','型号','服务器序列号','采集时间','检查结论','CPU','内存','存储','电源','风扇'],[125,80,195,165,110,85,85,115,85,85]):self.tree.heading(c,text=name);self.tree.column(c,width=w,minwidth=55)
        sy=ttk.Scrollbar(upper,orient='vertical',command=self.tree.yview);sx=ttk.Scrollbar(upper,orient='horizontal',command=self.tree.xview);self.tree.configure(yscrollcommand=sy.set,xscrollcommand=sx.set);sy.pack(side='right',fill='y');sx.pack(side='bottom',fill='x');self.tree.pack(fill='both',expand=True)
        self.tree.tag_configure('当前异常',foreground='#b42318');self.tree.tag_configure('需复核',foreground='#9a6700');self.tree.tag_configure('数据缺项',foreground='#635a88')
        self.tree.bind('<<TreeviewSelect>>',self.select)
        self.tabs=ttk.Notebook(pane);pane.add(self.tabs,weight=2)
        self.summary=self.texttab('当前检查');self.disk=self.texttab('硬盘与阵列');self.past=self.texttab('历史与累计计数')
        raw=ttk.Frame(self.tabs);self.tabs.add(raw,text='原始日志')
        self.rawname=tk.StringVar();self.rawchoose=ttk.Combobox(raw,textvariable=self.rawname,state='readonly');self.rawchoose.pack(fill='x',padx=4,pady=4);self.rawchoose.bind('<<ComboboxSelected>>',lambda e:self.showraw())
        self.raw=ScrolledText(raw,wrap='none',font=('Consolas',10));self.raw.pack(fill='both',expand=True)
        self.protocol('WM_DELETE_WINDOW',self.close);self.after(150,self.poll)
    def texttab(self,name):
        frame=ttk.Frame(self.tabs);self.tabs.add(frame,text=name);text=ScrolledText(frame,wrap='word',font=('Microsoft YaHei UI',10));text.pack(fill='both',expand=True);return text
    def put(self,widget,text):widget.configure(state='normal');widget.delete('1.0','end');widget.insert('1.0',text);widget.configure(state='disabled')
    def folder(self):
        p=filedialog.askdirectory(title='选择日志目录')
        if p:self.start(p,True)
    def files(self):
        p=filedialog.askopenfilenames(title='选择服务器采集包',filetypes=[('采集包','*.zip *.tar.gz *.tgz *.tar'),('全部文件','*.*')])
        if p:self.start(list(p),False)
    def start(self,paths,isfolder):
        if self.busy:return
        try:days=int(self.days.get());assert 1<=days<=365
        except (ValueError,AssertionError):messagebox.showerror('参数错误','近期窗口请输入1至365天');return
        self.busy=True;self.stop.clear();self.folderbtn.configure(state='disabled');self.filebtn.configure(state='disabled');self.exportbtn.configure(state='disabled');self.status.set('正在查找采集包…')
        def run():
            try:
                ps=discover(paths) if isfolder else paths
                if not ps:raise ValueError('未找到Datacollect采集包，请选择采集目录，或用“选择采集包”直接打开文件。')
                self.q.put(('done',scan(ps,days,lambda i,n,p:self.q.put(('progress',i,n,p)),self.stop.is_set)))
            except Exception as e:self.q.put(('error',str(e)))
        threading.Thread(target=run,daemon=True).start()
    def poll(self):
        try:
            while True:
                event=self.q.get_nowait()
                if event[0]=='progress':self.progress.configure(maximum=event[2],value=event[1]);self.status.set(f'解析 {event[1]+1}/{event[2]}  '+Path(event[3]).name)
                else:
                    self.busy=False;self.folderbtn.configure(state='normal');self.filebtn.configure(state='normal')
                    if event[0]=='error':self.status.set('读取失败');messagebox.showerror('读取失败',event[1]);continue
                    self.result=event[1];self.selected=None;self.exportbtn.configure(state='normal');self.progress.configure(value=self.progress['maximum'])
                    r=self.result;self.status.set(f'{"已停止，部分结果：" if r["cancelled"] else "完成："}{len(r["hosts"])}台服务器 · {len(r["errors"])}个读取失败 · 同序列号保留最新采集；状态对应采集时点')
                    self.refresh()
        except queue.Empty:pass
        self.after(150,self.poll)
    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        if not self.result:return
        for i,h in enumerate(self.result['hosts']):
            if self.query.get().lower() not in (h['ip']+' '+h['sn']+' '+h.get('model','')+' '+h.get('vendor','')).lower():continue
            if self.filter.get() not in ('全部',h['status']):continue
            self.tree.insert('', 'end',iid=str(i),values=[h['ip'],h.get('model',''),h['sn'],h['collected'],h['status']]+[h['components'].get(k,'缺项') for k in ('CPU','内存','存储','电源','风扇')],tags=(h['status'],))
    def select(self,event=None):
        selection=self.tree.selection()
        if not selection or not self.result:return
        h=self.result['hosts'][int(selection[0])];self.selected=h
        def describe(items):return '\n\n'.join(f'【{x["level"]}】{x["message"]}\n依据：{x["file"]} 第{x["line"]}行\n{x["evidence"]}' for x in items)
        self.put(self.summary,f'{h["ip"]}  {h["sn"]}\n型号：{h.get("model") or "未识别"}    厂商：{h.get("vendor") or "未识别"}\nBMC地址来源：{h.get("ip_source","")}    序列号来源：{h.get("sn_source","")}\n采集时间：{h["collected"]}（{h["time_basis"]}）\n采集包：{h["source"]}\n\n'+(describe(h['findings']) or '已识别项目未见当前异常。'))
        self.put(self.past,describe(h['history']) or '未识别到需展示的历史记录。')
        self.put(self.disk,'\n\n'.join('\n'.join(f'{k}：{d.get(k,"未提供")}' for k in ['controller','Device Name','Model','Capacity','Serial Number','Firmware Version','Health Status','Firmware State','阵列','Power-On Hours','Remnant Media Wearout','Media Error Count','Prefail Error Count']) for d in h['disks']) or '未取得物理盘清单。')
        names=sorted(h['texts']);self.rawchoose['values']=names;self.rawname.set(names[0] if names else '');self.showraw()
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
        except Exception as e:messagebox.showerror('导出失败',str(e))
    def close(self):self.stop.set();self.destroy()

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--scan');parser.add_argument('--out');parser.add_argument('--days',type=int,default=7);args=parser.parse_args()
    if args.scan:
        if not args.out:parser.error('--scan需要--out')
        r=scan(discover(args.scan),args.days);export(r,args.out)
        if not getattr(sys,'frozen',False):print(json.dumps({'hosts':len(r['hosts']),'errors':r['errors']},ensure_ascii=False))
        sys.exit(1 if r['errors'] else 0)
    App().mainloop()
