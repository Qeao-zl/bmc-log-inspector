import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

# Keep native Windows window controls. Accent is reserved for actions/selection;
# severity has its own quieter palette and is always written out in the UI.
UI_FONT = 'Microsoft YaHei UI' if sys.platform == 'win32' else 'Noto Sans CJK SC'
CANVAS = '#F4F5F7'
SURFACE = '#FFFFFF'
SIDEBAR = '#EEF0F3'
INK = '#20242C'
MUTED = '#555F6E'
LINE = '#D6DBE3'
ACCENT = '#165DC5'
SELECTION = '#DCEAFF'
NEUTRAL = ('#EEF1F5', INK)
SEVERITY = {
    '故障': ('#FFF1F0', '#972524'),
    '警告': ('#FFF5E2', '#74490C'),
    '数据缺项': ('#EDF0F5', '#455165'),
}


def configure_styles(app):
    s = ttk.Style(app)
    s.theme_use('clam')
    s.configure('.', font=(UI_FONT, 10), background=CANVAS, foreground=INK)
    for name, background in [('White', SURFACE), ('Sidebar', SIDEBAR)]:
        s.configure(name+'.TFrame', background=background)
        s.configure(name+'.TLabel', background=background)
    s.configure('Masthead.TLabel', background=SURFACE, font=(UI_FONT, 14, 'bold'))
    s.configure('Version.TLabel', background=SURFACE, foreground=MUTED, font=(UI_FONT, 9))
    s.configure('Muted.TLabel', background=SURFACE, foreground=MUTED, font=(UI_FONT, 9))
    s.configure('SidebarMuted.TLabel', background=SIDEBAR, foreground=MUTED, font=(UI_FONT, 9))
    s.configure('SidebarTitle.TLabel', background=SIDEBAR, font=(UI_FONT, 12, 'bold'))
    s.configure('Section.TLabel', background=SURFACE, font=(UI_FONT, 10, 'bold'))
    s.configure('TButton', padding=(9, 5), background=SURFACE, bordercolor=LINE, relief='flat')
    s.map('TButton', background=[('pressed', '#DDE5F0'), ('active', '#EDF2FA')], bordercolor=[('focus', ACCENT)])
    s.configure('Primary.TButton', background=ACCENT, foreground=SURFACE, bordercolor=ACCENT)
    s.map('Primary.TButton', background=[('disabled', NEUTRAL[0]), ('pressed', '#12448F'), ('active', '#1453B0')],
          foreground=[('disabled', MUTED)], bordercolor=[('focus', INK)])
    s.configure('Filter.TButton', background=CANVAS, bordercolor=LINE, padding=(10, 4))
    s.configure('Selected.Filter.TButton', background=SELECTION, bordercolor='#B4CEF4', foreground='#174689')
    s.map('Selected.Filter.TButton', background=[('pressed', '#C2DAFC'), ('active', '#D3E4FF')])
    row_height=max(30, tkfont.Font(root=app, family=UI_FONT, size=10).metrics('linespace')+10)
    s.configure('Treeview', background=SURFACE, fieldbackground=SURFACE, rowheight=row_height, borderwidth=0)
    s.configure('Treeview.Heading', background='#F0F2F5', foreground=MUTED,
                font=(UI_FONT, 9, 'bold'), padding=(6, 6), relief='flat')
    s.map('Treeview', background=[('selected', SELECTION)], foreground=[('selected', '#17365E')])
    s.configure('TNotebook', background=SURFACE, borderwidth=0, tabmargins=0)
    s.configure('TNotebook.Tab', padding=(10, 6), background='#F0F2F5', foreground=MUTED)
    s.map('TNotebook.Tab', background=[('selected', SELECTION), ('active', '#E6ECF6')],
          foreground=[('selected', '#174689')])
    for widget in ('TEntry', 'TCombobox', 'TSpinbox'):
        s.configure(widget, padding=4, fieldbackground=SURFACE, bordercolor=LINE)
        s.map(widget, bordercolor=[('focus', ACCENT)])
    for axis in ('Horizontal', 'Vertical'):
        name = axis+'.TScrollbar'
        s.configure(name, background='#CFD6E0', troughcolor='#EEF1F5', bordercolor='#EEF1F5',
                    lightcolor='#CFD6E0', darkcolor='#CFD6E0', arrowcolor=MUTED, arrowsize=11)
        s.map(name, background=[('active', '#AAB6C8')])
    s.configure('Horizontal.TProgressbar', background=ACCENT, troughcolor='#E2E7EF', borderwidth=0)


def style_rows(tree):
    for status, (background, foreground) in SEVERITY.items():
        tree.tag_configure(status, background=background, foreground=foreground)


def build(app,version):
    app.title('服务器日志巡检工具 '+version)
    app.geometry('1440x900')
    app.minsize(1080,700)
    app.configure(background=CANVAS)
    app.option_add('*Font', (UI_FONT,10))
    configure_styles(app)

    header=ttk.Frame(app,style='White.TFrame',padding=(16,9));header.pack(fill='x')
    ttk.Label(header,text='服务器日志巡检工具',style='Masthead.TLabel').pack(side='left')
    ttk.Label(header,text=version,style='Version.TLabel').pack(side='left',padx=(8,18))
    app.folderbtn=ttk.Button(header,text='导入目录',command=app.folder,style='Primary.TButton');app.folderbtn.pack(side='left')
    app.filebtn=ttk.Button(header,text='导入采集包',command=app.files);app.filebtn.pack(side='left',padx=6)
    app.exportbtn=ttk.Button(header,text='导出报告',command=app.save,state='disabled');app.exportbtn.pack(side='left')
    app.days=tk.StringVar(value='7')
    ttk.Spinbox(header,from_=1,to=365,width=4,textvariable=app.days).pack(side='right')
    ttk.Label(header,text='近期记录（天）',style='Muted.TLabel').pack(side='right',padx=(0,6))
    ttk.Separator(app).pack(fill='x')

    metrics=ttk.Frame(app,padding=(16,8));metrics.pack(fill='x');app.metric_buttons={}
    app.filter=tk.StringVar(value='全部')
    for status in ['全部','故障','警告','数据缺项','未见当前异常']:
        style='Selected.Filter.TButton' if status=='全部' else 'Filter.TButton'
        button=ttk.Button(metrics,text=status+'  0',style=style,command=lambda value=status:app.set_filter(value))
        button.pack(side='left',padx=(0,6));app.metric_buttons[status]=button
    app.progress_text=tk.StringVar(value='等待导入日志')
    progress_frame=ttk.Frame(metrics)
    progress_frame.pack(side='right',padx=(8,0))
    ttk.Label(progress_frame,textvariable=app.progress_text,foreground=MUTED,font=(UI_FONT,9)).pack(side='left',padx=(0,8))
    app.progress=ttk.Progressbar(progress_frame,length=104)
    app.progress.pack(side='right',ipady=3)
    body=ttk.Frame(app);app.body=body
    body.columnconfigure(0,weight=38,uniform='panels',minsize=390)
    body.columnconfigure(1,weight=62,uniform='panels',minsize=560)
    body.rowconfigure(0,weight=1)
    left=ttk.Frame(body,style='Sidebar.TFrame',padding=10);right=ttk.Frame(body,style='White.TFrame',padding=12)
    left.grid(row=0,column=0,sticky='nsew',padx=(0,8));right.grid(row=0,column=1,sticky='nsew')
    left.pack_propagate(False);right.pack_propagate(False);app.list_panel=left;app.detail_panel=right
    top=ttk.Frame(left,style='Sidebar.TFrame');top.pack(fill='x',pady=(0,5))
    ttk.Label(top,text='设备列表',style='SidebarTitle.TLabel').pack(side='left')
    app.visible_count=tk.StringVar(value='尚未导入');ttk.Label(top,textvariable=app.visible_count,style='SidebarMuted.TLabel').pack(side='right')
    search=ttk.Frame(left,style='Sidebar.TFrame');search.pack(fill='x',pady=(0,5))
    app.query=tk.StringVar();app.query.trace_add('write',lambda *a:app.refresh())
    ttk.Label(search,text='搜索',style='Sidebar.TLabel').pack(side='left',padx=(0,8))
    entry=ttk.Entry(search,textvariable=app.query);entry.pack(side='left',fill='x',expand=True)
    grid=ttk.Frame(left,style='Sidebar.TFrame');grid.pack(fill='both',expand=True)
    app.tree=ttk.Treeview(grid,columns=['ip','sn','status','problem'],show='headings',selectmode='browse',displaycolumns=('status','ip','problem','sn'))
    for c,title,width in [('ip','BMC 地址',115),('sn','序列号',145),('status','本机结论',95),('problem','具体问题',150)]:
        app.tree.heading(c,text=title);app.tree.column(c,width=width,minwidth=60,stretch=c=='problem')
    y=ttk.Scrollbar(grid,orient='vertical',command=app.tree.yview);x=ttk.Scrollbar(grid,orient='horizontal',command=app.tree.xview)
    app.tree.configure(yscrollcommand=y.set,xscrollcommand=x.set);y.pack(side='right',fill='y');x.pack(side='bottom',fill='x');app.tree.pack(fill='both',expand=True)
    style_rows(app.tree)
    app.tree.bind('<<TreeviewSelect>>',app.select)
    app.empty=ttk.Label(grid,text='导入日志目录或采集包\n\n解析后，这里显示设备和具体问题',style='Muted.TLabel',justify='center',anchor='center');app.empty.place(relx=.5,rely=.4,anchor='center')
    nav=ttk.Frame(right,style='White.TFrame')
    ttk.Button(nav,text='下一台',command=lambda:app.step_host(1)).pack(side='right')
    ttk.Button(nav,text='上一台',command=lambda:app.step_host(-1)).pack(side='right',padx=4)
    app.host_choice=tk.StringVar();app.host_picker=ttk.Combobox(nav,textvariable=app.host_choice,state='readonly')
    app.host_picker.pack(side='left',fill='x',expand=True);app.host_picker.bind('<<ComboboxSelected>>',app.choose_host)
    app.device_heading=tk.Label(right,text='尚未选择服务器',background=NEUTRAL[0],foreground=NEUTRAL[1],anchor='w',justify='left',padx=10,pady=7,font=(UI_FONT,12,'bold'))
    app.device_heading.pack(fill='x',pady=(0,4))
    app.identity=tk.StringVar(value='型号、序列号和采集时间将在选择设备后显示')
    ttk.Label(right,textvariable=app.identity,style='Muted.TLabel',justify='left').pack(fill='x',pady=(0,6))
    nav.pack(fill='x',pady=(0,8))
    app.tabs=ttk.Notebook(right);app.tabs.pack(fill='both',expand=True)
    issues=ttk.Frame(app.tabs,style='White.TFrame');app.tabs.add(issues,text='告警信息')
    issues.rowconfigure(1,weight=2);issues.rowconfigure(3,weight=3);issues.columnconfigure(0,weight=1)
    app.alert_count=tk.StringVar(value='尚未导入设备');ttk.Label(issues,textvariable=app.alert_count,style='Muted.TLabel').grid(row=0,column=0,sticky='w',pady=4)
    alertframe=ttk.Frame(issues);alertframe.grid(row=1,column=0,sticky='nsew')
    app.alert_tree=ttk.Treeview(alertframe,columns=['level','part','message'],show='headings',height=4,selectmode='browse')
    for key,label,width in [('level','级别',75),('part','部件 / 槽位',105),('message','告警内容',325)]:
        app.alert_tree.heading(key,text=label);app.alert_tree.column(key,width=width,minwidth=60,stretch=key=='message')
    ay=ttk.Scrollbar(alertframe,orient='vertical',command=app.alert_tree.yview);ax=ttk.Scrollbar(alertframe,orient='horizontal',command=app.alert_tree.xview)
    app.alert_tree.configure(yscrollcommand=ay.set,xscrollcommand=ax.set);ay.pack(side='right',fill='y');ax.pack(side='bottom',fill='x');app.alert_tree.pack(fill='both',expand=True)
    style_rows(app.alert_tree)
    app.alert_tree.bind('<<TreeviewSelect>>',app.show_finding)
    ttk.Label(issues,text='日志依据',style='Section.TLabel').grid(row=2,column=0,sticky='w',pady=4)
    app.summary=ScrolledText(issues,wrap='word',height=5,font=(UI_FONT,10),relief='flat',borderwidth=0,background='#F6F7F9',foreground=INK,padx=10,pady=8,spacing3=3);app.summary.grid(row=3,column=0,sticky='nsew')
    app.info=app.texttab('设备资料');app.disk=app.texttab('硬盘');app.cpu=app.texttab('CPU');app.memory=app.texttab('内存');app.past=app.texttab('历史记录')
    raw=ttk.Frame(app.tabs,style='White.TFrame');app.tabs.add(raw,text='日志原文')
    app.rawname=tk.StringVar();app.rawchoose=ttk.Combobox(raw,textvariable=app.rawname,state='readonly');app.rawchoose.pack(fill='x',pady=8);app.rawchoose.bind('<<ComboboxSelected>>',lambda e:app.showraw())
    app.raw=ScrolledText(raw,wrap='none',font=('Consolas',10),relief='flat',borderwidth=0,padx=10,pady=10);app.raw.pack(fill='both',expand=True)
    app.put(app.summary,'选择左侧设备，查看具体问题、部件状态和日志依据。')
    app.status=tk.StringVar(value='等待导入日志。所有文件仅在本机读取。')
    footer=ttk.Frame(app,padding=(8,3));footer.pack(fill='x')
    ttk.Button(footer,text='读取失败记录',command=app.errors).pack(side='right')
    ttk.Button(footer,text='停止解析',command=app.stop.set).pack(side='right',padx=8)
    ttk.Label(footer,textvariable=app.status,wraplength=560).pack(side='left',fill='x',expand=True)
    footer.pack(side='bottom',fill='x')
    body.pack(fill='both',expand=True,padx=12)
    app.bind('<Control-o>',lambda e:app.folder());app.bind('<Control-f>',lambda e:entry.focus_set())
    app.protocol('WM_DELETE_WINDOW',app.close);app.after(150,app.poll)
