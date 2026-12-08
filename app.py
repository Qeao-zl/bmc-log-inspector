import argparse,json,queue,threading,webbrowser,sys,time
from pathlib import Path
from collections import Counter
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from tkinter.scrolledtext import ScrolledText
from core import scan,discover,export,VERSION
from view import build, NEUTRAL, SEVERITY, UI_FONT, filter_label, filter_status, SoftButton
from inventory_view import GROUPS, MISSING, clean, collect_parts, memory_mib, format_memory_mib

def enable_windows_dpi():
    """Enable native text rendering before Tk creates the first Windows HWND."""
    if sys.platform == 'win32':
        import ctypes
        # For the frozen build the manifest establishes this even earlier.
        ctypes.windll.user32.SetProcessDPIAware()


class App(tk.Tk):
    def __init__(self):
        enable_windows_dpi()
        super().__init__()
        self.result=None;self.q=queue.Queue();self.stop=threading.Event();self.busy=False;self.exporting=False;self.selected=None
        self.part_group='内存';self.parts={};self.part_host=None
        build(self,VERSION)
    def texttab(self,name):
        frame=ttk.Frame(self.tabs);self.tabs.add(frame,text=name);text=ScrolledText(frame,wrap='word',font=(UI_FONT,10),relief='flat',borderwidth=0,padx=7,pady=6,spacing1=1,spacing3=3);text.pack(fill='both',expand=True);return text
    def put(self,widget,text):widget.configure(state='normal');widget.delete('1.0','end');widget.insert('1.0',text);widget.configure(state='disabled')
    def folder(self):
        p=filedialog.askdirectory(title='选择日志目录')
        if p:self.start(p,True)
    def files(self):
        p=filedialog.askopenfilenames(title='选择服务器采集包',filetypes=[('采集包','*.zip *.gz *.tgz *.tar *.7z *.sds *.tzz *.ahs'),('全部文件','*.*')])
        if p:self.start(list(p),False)
    def start(self,paths,isfolder):
        if self.busy or self.exporting:return
        try:days=int(self.days.get());assert 1<=days<=365
        except (ValueError,AssertionError):messagebox.showerror('参数错误','近期窗口请输入1至365天');return
        self.busy=True;self.stop.clear();self.stopbtn.configure(state='normal');self.folderbtn.configure(state='disabled');self.filebtn.configure(state='disabled');self.exportbtn.configure(state='disabled');self.status.set('正在查找采集包…')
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
                if event[0] in ('exported','export_error'):
                    self.finish_export(*event)
                elif event[0]=='found':
                    self.total=event[1];self.progress.stop();self.progress.configure(mode='determinate',maximum=self.total,value=0)
                    self.status.set('正在解析采集包，请稍候…')
                elif event[0]=='progress':
                    self.completed=event[1]+1;self.total=event[2]
                    self.progress.configure(maximum=self.total,value=self.completed)
                    self.status.set('刚完成：'+Path(event[3]).name)
                else:
                    self.progress.stop()
                    self.busy=False;self.stopbtn.configure(state='disabled');self.folderbtn.configure(state='normal');self.filebtn.configure(state='normal')
                    if event[0]=='error':
                        self.exportbtn.configure(state='normal' if self.result else 'disabled')
                        self.progress.configure(mode='determinate',maximum=1,value=0)
                        self.progress_text.set('读取失败');self.status.set('读取失败');messagebox.showerror('读取失败',event[1]);continue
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
        if not self.result:
            return
        hosts=self.result['hosts']
        counts=Counter(filter_status(h['status']) for h in hosts)
        for label,button in self.metric_buttons.items():
            count=len(hosts) if label=='全部' else counts[label]
            button.configure(text=f'{filter_label(label)} {count}',
                             style='Selected.Filter.TButton' if self.filter.get()==label else 'Filter.TButton')
        self.empty.place_forget()
        order=sorted(range(len(hosts)),key=lambda i:{'故障':0,'警告':1}.get(hosts[i]['status'],3))
        for i in order:
            h=hosts[i]
            model=h.get('model') or MISSING
            if self.query.get().casefold() not in ' '.join((h['ip'],h['sn'],model,h.get('vendor',''))).casefold():
                continue
            if self.filter.get() not in ('全部',filter_status(h['status'])):
                continue
            title=model if len(model)<=20 else model[:19]+'…'
            self.tree.insert('', 'end',iid=str(i),text=title+'\n'+model,
                             values=(h['ip'],h['sn'],h['status'],h.get('problem_summary','')),tags=(h['status'],))
        visible=self.tree.get_children()
        self.visible_count.set(f'{len(visible)} / {len(hosts)} 台')
        if not visible:
            self.empty.configure(text='没有符合条件的设备\n调整搜索词或状态筛选')
            self.empty.place(relx=.5,rely=.4,anchor='center')
            self.selected=None
            self.part_host=None
            self.parts={}
            self.device_title.set('巡检结果')
            self.breadcrumb.set('巡检结果')
            self.identity.set('没有符合条件的设备')
            self.device_heading.configure(text='未选择设备',background=NEUTRAL[0],foreground=NEUTRAL[1])
            self.alert_tree.delete(*self.alert_tree.get_children())
            self.alert_count.set('调整搜索或筛选后查看设备。')
            for widget in (self.summary,self.past,self.raw):
                self.put(widget,'没有符合条件的设备。')
            self.rawname.set('')
            self.rawchoose['values']=[]
            self.render_inventory(None)
            self.show_overview(False)
            return
        selected_id=next((str(i) for i,h in enumerate(hosts) if h is self.selected and str(i) in visible),visible[0])
        self.tree.selection_set(selected_id)
        self.tree.focus(selected_id)
        self.tree.see(selected_id)
        self.select()

    def set_filter(self,value):
        self.filter.set(value)
        if self.query.get():
            self.query.set('')  # trace refreshes
        else:
            self.refresh()

    def step_host(self,direction):
        visible=self.tree.get_children()
        if not visible:
            return
        selection=self.tree.selection()
        pos=visible.index(selection[0]) if selection and selection[0] in visible else 0
        target=visible[(pos+direction)%len(visible)]
        self.tree.selection_set(target)
        self.tree.focus(target)
        self.tree.see(target)
        self.select()

    def select(self,event=None):
        selection=self.tree.selection()
        if not selection or not self.result:
            return
        host=self.result['hosts'][int(selection[0])]
        if event is not None and self.selected is host:
            return
        self.selected=host
        model=clean(host.get('model'))
        self.device_title.set(model if model!=MISSING else '设备巡检')
        sn=clean(host.get('sn'))
        ip=clean(host.get('ip'))
        label=f'序列号 {sn}' if sn not in (MISSING,'未识别') else f'BMC {ip}' if ip not in (MISSING,'未识别') else '标识未识别'
        self.breadcrumb.set(f'巡检结果   /   {label}')
        self.part_popup.withdraw()
        self.identity.set(f"BMC {host['ip']}    ·    序列号 {host['sn']}    ·    采集 {host['collected']}")
        bg,fg=SEVERITY.get(host['status'],('#E8F6F0','#16694F'))
        findings=host['findings']
        count=sum(f.get('severity') == host['status'] for f in findings)
        title=f"本机有 {count} 项{host['status']}" if count else '已识别项目未见当前异常'
        self.device_heading.configure(text=title,background=bg,foreground=fg)
        scope=host.get('review_scope')
        self.alert_count.set((f"本机检查事项 {len(findings)} 项"+ (' · '+scope if scope else ' · 选择一项查看原文依据'))
                             if findings else scope or '结论仅适用于采集时点和已识别项目。')
        self.alert_tree.delete(*self.alert_tree.get_children())
        severity_order={'故障':0,'警告':1}
        for index in sorted(range(len(findings)),key=lambda i:severity_order.get(findings[i].get('severity'),3)):
            item=findings[index]
            severity=item.get('severity',item['level'])
            self.alert_tree.insert('','end',iid=str(index),values=(severity,item['component'],item['message'].split('；')[0]),tags=(severity,))
        self.alert_tree.configure(height=min(4,max(1,len(findings))))
        self.show_overview(bool(findings))
        names=sorted(host['texts'])
        self.rawchoose['values']=names
        self.rawname.set(names[0] if names else '')
        if self.tabs.select()==str(self.raw_page):
            self.showraw()
        else:
            self.put(self.raw,'打开日志原文后加载所选文件。')
        if findings:
            self.alert_tree.selection_set(self.alert_tree.get_children()[0])
            self.show_finding()
        else:
            self.put(self.summary,'当前没有需展开的告警依据。')
        history='\n\n'.join(f'【{x["level"]}】{x["message"]}\n依据：{x["file"]} 第{x["line"]}行\n{x["evidence"]}' for x in host['history'])
        self.put(self.past,history or host.get('review_scope') or '未识别到需展示的历史记录。')
        self.render_inventory(host)

    def show_overview(self,has_findings):
        self.clear_overview.pack_forget()
        self.alert_panel.pack_forget()
        target=self.alert_panel if has_findings else self.clear_overview
        target.pack(fill='both',expand=True)

    def render_inventory(self,host):
        keys={'设备型号':'model','序列号':'sn','BMC 地址':'ip','厂商':'vendor','采集时间':'collected','采集包':'source'}
        for label,key in keys.items():
            value=clean(host.get(key)) if host else MISSING
            if key=='source' and value!=MISSING:
                value=value.replace('\\','/').rsplit('/',1)[-1]
            self.asset[label].set(value)
        if self.part_host is not host:
            self.parts=collect_parts(host) if host else {}
            self.part_host=host
        components=host.get('components',{}) if host else {}
        for g in GROUPS:
            n=len(self.parts.get(g,()))
            state=f'可查看 {n} 条记录' if n else '未提供明细'
            summary=components.get('存储' if g=='硬盘' else g) or state
            desc={'CPU':'型号 · 核数 · 插槽','内存':'容量 · DIMM 槽位 · 状态','硬盘':'槽位 · 容量 · RAID / SMART',
                  '风扇':'转速 RPM · 状态','电源':'输入 · 输出 · 状态','温度':'温度读数 · 采集覆盖'}[g]
            if g=='内存' and n:
                capacities=[dict(part.fields).get('容量','') for part in self.parts[g]
                            if part.state not in ('空槽','槽位信息不完整')]
                known=[size for raw in capacities if (size:=memory_mib(raw)) is not None]
                if known:
                    qualifier='已识别 ' if len(known)!=len(capacities) or any(
                        part.state=='槽位信息不完整' for part in self.parts[g]) else ''
                    summary=f'{qualifier}{format_memory_mib(sum(known))} · {summary}'
            self.part_buttons[g].configure(text=f'{g}\n{summary}\n{desc}')
            self.snapshot_names[g].set(summary)
        self.fill_parts()

    def open_hardware(self,group):
        self.part_group=group
        self.tabs.select(self.inventory_page)
        self.fill_parts()

    def fill_parts(self):
        group=self.part_group
        for name,button in self.part_buttons.items():
            button.configure(style='Selected.Card' if name==group else 'Card')
        self.visible_parts=self.parts.get(group,())
        self.part_name_counts=Counter(part.name.casefold() for part in self.visible_parts)
        self.part_title.set({'内存':'内存槽位','硬盘':'硬盘槽位'}.get(group,group+'清单'))
        for child in self.part_content.winfo_children():
            child.destroy()
        self.part_tiles=[]
        for i,part in enumerate(self.visible_parts):
            finding=self.find_part_alert(part)
            severity=finding.get('severity') if finding else None
            label=severity or {'资产已识别':'在位','槽位信息不完整':'缺项'}.get(part.state,part.state)
            preview='—' if part.state in ('槽位信息不完整','空槽') else part.preview
            if group=='内存':
                preview=format_memory_mib(memory_mib(preview)) or preview
            target=SoftButton(self.part_content,text=f'{part.name}\n{preview}\n{label}',
                              style='Tile',severity=severity,height=86,width=184,command=lambda item=i:self.show_part(item))
            target.pack(side='left',padx=(0,10))
            self.part_tiles.append(target)
        if not self.visible_parts:
            ttk.Label(self.part_content,text='采集包未提供可识别的单件明细。' if self.selected else '选择一台设备后查看硬件。',
                      style='Muted.TLabel').pack(anchor='w',pady=12)
        self.part_strip.xview_moveto(0)

    def find_part_alert(self,part):
        if not self.selected:
            return None
        slot=part.name.casefold()
        duplicate=self.part_name_counts[slot]>1
        for item in self.selected.get('findings',()):
            exact_line=bool(part.file and part.line and item['file']==part.file and item['line']==part.line)
            exact_slot=(not duplicate and slot==item['component'].casefold()
                        and slot not in ('未提供', *[g.casefold() for g in GROUPS]))
            if exact_line or exact_slot:
                return item
        return None

    def show_part(self,index):
        if not 0<=index<len(self.visible_parts):
            return
        for i,tile in enumerate(self.part_tiles):
            tile.configure(style='Selected.Tile' if i==index else 'Tile')
        part=self.visible_parts[index]
        self.part_popup.title(f'{self.part_group} · {part.name}')
        self.part_popup_heading.set(part.name)
        source=f'\n\n来源：{part.file} · 第 {part.line} 行' if part.file else ''
        fields='\n'.join(f'{k}：{v}' for k,v in part.fields)
        alert=self.find_part_alert(part)
        severity=alert.get('severity') if alert else None
        status=(f'【{severity or alert["level"]}】{alert["message"]}' if alert else part.state)
        bg,fg=SEVERITY.get(severity,('#EDF2FA','#17243B'))
        self.part_status.configure(text=status,background=bg,foreground=fg)
        self.draw_part_status()
        head=f'{part.name}   ·   {part.state}'
        self.put(self.part_detail,head+'\n\n'+fields+source)
        texts=self.selected.get('texts',{}) if self.selected else {}
        if alert and alert['file'] in texts:
            self.part_source.configure(text='查看告警原文')
            self.set_source_button(self.part_source,alert['file'],alert['line'])
        else:
            self.part_source.configure(text='查看来源')
            self.set_source_button(self.part_source,part.file,part.line)
        self.part_focus_return=self.part_tiles[index]
        dialog=self.part_popup
        if dialog.state()=='withdrawn':
            width=min(640,self.winfo_width())
            height=min(520,self.winfo_height())
            x=self.winfo_rootx()+(self.winfo_width()-width)//2
            y=self.winfo_rooty()+(self.winfo_height()-height)//2
            dialog.geometry(f'{width}x{height}{x:+d}{y:+d}')
        dialog.deiconify()
        dialog.lift()
        # This is a direct response to selecting a tile, not background focus stealing.
        self.part_close.focus_force()

    def close_part(self):
        self.part_popup.withdraw()
        tile=getattr(self,'part_focus_return',None)
        if tile and tile.winfo_exists():
            tile.focus_set()

    def show_finding(self,event=None):
        s=self.alert_tree.selection()
        if not self.selected or not s:
            return
        index=int(s[0])
        if index>=len(self.selected['findings']):
            return
        item=self.selected['findings'][index]
        label=item.get('severity',item['level'])
        file=item['file']
        source=f'依据：{file} 第 {item["line"]} 行' if file else '采集包未提供可跳转的原文。'
        self.put(self.summary,f'【{label}】{item["message"]}\n\n{source}\n\n{item["evidence"]}')
        if label in SEVERITY:
            bg,fg=SEVERITY[label]
            self.summary.tag_configure('severity',background=bg,foreground=fg)
            self.summary.tag_add('severity','1.0','1.end')
        self.set_source_button(self.alert_source,file,item['line'])

    def set_source_button(self,button,file,line):
        match=file in self.selected.get('texts',{}) if self.selected and file else False
        button.configure(state='normal' if match else 'disabled',command=lambda:self.open_source(file,line))

    def open_source(self,file,line):
        if not self.selected or file not in self.selected['texts']:
            return
        self.part_popup.withdraw()
        self.rawname.set(file)
        self.showraw()
        self.tabs.select(self.raw_page)
        if line:
            self.raw.see(f'{line}.0')
            self.raw.tag_configure('source_line',background='#DCEAFF')
            self.raw.tag_add('source_line',f'{line}.0',f'{line}.end')

    def showraw(self):
        if self.selected:
            self.put(self.raw,'\n'.join(f'{i:6}  {l}' for i,l in enumerate(self.selected['texts'].get(self.rawname.get(),'').splitlines(),1)))
    def errors(self):messagebox.showinfo('读取失败',json.dumps(self.result['errors'],ensure_ascii=False,indent=2) if self.result and self.result['errors'] else '没有读取失败记录。')
    def save(self):
        if not self.result or self.busy or self.exporting:
            return
        p=filedialog.askdirectory(title='选择导出位置（将创建带时间的子目录）')
        if not p:
            return
        from datetime import datetime
        result=self.result
        directory=Path(p)/('巡检结果_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
        self.exporting=True
        for button in (self.folderbtn,self.filebtn,self.exportbtn):
            button.configure(state='disabled')
        self.progress.configure(mode='indeterminate',value=0)
        self.progress.start(35)
        self.progress_text.set('正在生成报告…')
        self.status.set('正在导出全部服务器；可继续查看当前巡检结果。')
        def run():
            try:
                self.q.put(('exported',export(result,directory)))
            except Exception as exc:
                self.q.put(('export_error',exc))
        threading.Thread(target=run,daemon=True).start()

    def finish_export(self,kind,value):
        self.exporting=False
        for button in (self.folderbtn,self.filebtn,self.exportbtn):
            button.configure(state='normal')
        done=kind=='exported'
        self.progress.stop()
        self.progress.configure(mode='determinate',maximum=1,value=int(done))
        self.progress_text.set('导出完成' if done else '导出失败')
        self.status.set('已导出全部服务器。' if done else '导出未完成。')
        if done:
            try:
                opened=webbrowser.open(value.as_uri())
            except (OSError, webbrowser.Error):
                opened=False
            hint='' if opened else '\n如浏览器未自动打开，可在下方目录中手动打开 HTML 报告。'
            messagebox.showinfo('导出完成','已导出全部服务器，包含 XLSX 明细、HTML 报告、CSV 和 JSON。Excel/WPS 请优先打开 XLSX，保留序列号原值。'+hint+'\n'+str(value.parent))
        elif isinstance(value,PermissionError):
            messagebox.showerror('导出位置无法写入','系统拒绝写入所选目录。请重新点击“导出报告”，选择有写入权限的文件夹，例如D盘或其他数据盘。\n\n桌面等受保护目录可能受到权限或安全软件限制，不代表整个C盘不能导出。无需修改日志或关闭系统安全防护。\n\n本次导出未完成；目标目录如已生成部分文件，请勿作为完整报告使用。\n\n详细信息：'+str(value))
        else:
            messagebox.showerror('导出失败',str(value))
    def close(self):
        if self.exporting:
            messagebox.showinfo('正在导出','报告正在生成，完成后即可关闭。')
            return
        self.stop.set()
        self.destroy()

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
