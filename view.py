import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
from inventory_view import GROUPS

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
    s.configure('SidebarTitle.TLabel', background=SIDEBAR, font=(UI_FONT, 15, 'bold'))
    s.configure('Section.TLabel', background=SURFACE, font=(UI_FONT, 12, 'bold'))
    s.configure('TButton', padding=(9, 5), background=SURFACE, bordercolor=LINE, relief='flat')
    s.map('TButton', background=[('pressed', '#DDE5F0'), ('active', '#EDF2FA')], bordercolor=[('focus', ACCENT)])
    s.configure('Primary.TButton', background=ACCENT, foreground=SURFACE, bordercolor=ACCENT)
    s.map('Primary.TButton', background=[('disabled', NEUTRAL[0]), ('pressed', '#12448F'), ('active', '#1453B0')],
          foreground=[('disabled', MUTED)], bordercolor=[('focus', INK)])
    s.configure('Filter.TButton', background=CANVAS, bordercolor=LINE, padding=(10, 4))
    s.configure('Selected.Filter.TButton', background=SELECTION, bordercolor='#B4CEF4', foreground='#174689')
    s.map('Selected.Filter.TButton', background=[('pressed', '#C2DAFC'), ('active', '#D3E4FF')])
    linespace = tkfont.Font(root=app, family=UI_FONT, size=10).metrics('linespace')
    s.configure('Devices.Treeview', background=SIDEBAR, fieldbackground=SIDEBAR,
                rowheight=max(53, 2*linespace+14), borderwidth=0)
    s.configure('Part.TButton', padding=(12, 10), anchor='w', background='#F2F5FA', font=(UI_FONT,10,'bold'))
    s.configure('Selected.Part.TButton', background=SELECTION, foreground='#174689', bordercolor='#81A7E2')
    s.configure('DeviceTitle.TLabel', background=SURFACE, font=(UI_FONT, 22, 'bold'))
    row_height=max(30, linespace+10)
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

    body=ttk.Frame(app)
    app.body=body
    body.columnconfigure(0,weight=0,minsize=354)
    body.columnconfigure(1,weight=1,minsize=560)
    body.rowconfigure(0,weight=1)
    left=ttk.Frame(body,style='Sidebar.TFrame',padding=(12,12))
    right=ttk.Frame(body,style='White.TFrame',padding=(18,12))
    left.grid(row=0,column=0,sticky='nsew')
    right.grid(row=0,column=1,sticky='nsew',padx=(1,0))
    left.pack_propagate(False)
    right.pack_propagate(False)
    app.list_panel=left
    app.detail_panel=right
    top=ttk.Frame(left,style='Sidebar.TFrame')
    top.pack(fill='x',pady=(0,8))
    ttk.Label(top,text='设备',style='SidebarTitle.TLabel').pack(side='left')
    app.visible_count=tk.StringVar(value='尚未导入')
    ttk.Label(top,textvariable=app.visible_count,style='SidebarMuted.TLabel').pack(side='right')
    search=ttk.Frame(left,style='Sidebar.TFrame')
    search.pack(fill='x',pady=(0,8))
    app.query=tk.StringVar()
    app.query.trace_add('write',lambda *_:app.refresh())
    ttk.Label(search,text='搜索',style='Sidebar.TLabel').pack(side='left',padx=(0,8))
    entry=ttk.Entry(search,textvariable=app.query)
    entry.pack(side='left',fill='x',expand=True)
    metrics=ttk.Frame(left,style='Sidebar.TFrame')
    metrics.pack(fill='x',pady=(0,7))
    app.metric_buttons={}
    app.filter=tk.StringVar(value='全部')
    for col, status in enumerate(('全部','故障','警告','数据缺项','未见当前异常')):
        style='Selected.Filter.TButton' if col == 0 else 'Filter.TButton'
        button=ttk.Button(metrics,text=filter_label(status)+' 0',style=style,command=lambda value=status:app.set_filter(value))
        metrics.columnconfigure(col%4,weight=1)
        button.grid(row=col//4,column=col%4,columnspan=4 if col==4 else 1,sticky='ew',padx=2,pady=2)
        app.metric_buttons[status]=button
    grid=ttk.Frame(left,style='Sidebar.TFrame')
    grid.pack(fill='both',expand=True)
    app.tree=ttk.Treeview(grid,columns=('ip','sn','status','problem'),show='tree',selectmode='browse',style='Devices.Treeview')
    app.tree.configure(displaycolumns=())
    app.tree.column('#0',minwidth=220,width=280,stretch=True)
    y=ttk.Scrollbar(grid,orient='vertical',command=app.tree.yview)
    app.tree.configure(yscrollcommand=y.set)
    y.pack(side='right',fill='y')
    app.tree.pack(fill='both',expand=True)
    style_rows(app.tree)
    app.tree.bind('<<TreeviewSelect>>',app.select)
    app.empty=ttk.Label(grid,text='导入目录或采集包后显示设备',style='SidebarMuted.TLabel',justify='center')
    app.empty.place(relx=.5,rely=.4,anchor='center')

    top_right=ttk.Frame(right,style='White.TFrame')
    top_right.pack(fill='x')
    app.device_title=tk.StringVar(value='巡检结果')
    ttk.Label(top_right,textvariable=app.device_title,style='DeviceTitle.TLabel').pack(side='left',fill='x',expand=True)
    ttk.Button(top_right,text='下一台',command=lambda:app.step_host(1)).pack(side='right')
    ttk.Button(top_right,text='上一台',command=lambda:app.step_host(-1)).pack(side='right',padx=5)
    app.identity=tk.StringVar(value='导入采集包后可在此查看巡检结果。')
    identity=ttk.Label(right,textvariable=app.identity,style='Muted.TLabel',justify='left')
    identity.pack(fill='x',pady=(3,8))
    right.bind('<Configure>',lambda e:identity.configure(wraplength=max(300,e.width-44)),add='+')

    app.tabs=ttk.Notebook(right,takefocus=True)
    app.tabs.pack(fill='both',expand=True)
    app.tabs.enable_traversal()
    issues=ttk.Frame(app.tabs,style='White.TFrame',padding=(0,8))
    app.tabs.add(issues,text='巡检概览')
    app.device_heading=tk.Label(issues,text='尚未选择服务器',background=NEUTRAL[0],foreground=NEUTRAL[1],
                                anchor='w',justify='left',padx=12,pady=12,font=(UI_FONT,14,'bold'))
    app.device_heading.pack(fill='x',pady=(0,8))
    app.alert_count=tk.StringVar(value='尚未导入设备')
    app.overview_note=ttk.Label(issues,textvariable=app.alert_count,style='Muted.TLabel')
    app.overview_note.pack(fill='x',pady=(0,6))
    app.overview_body=ttk.Frame(issues,style='White.TFrame')
    app.overview_body.pack(fill='both',expand=True)
    app.clear_overview=ttk.Frame(app.overview_body,style='White.TFrame')
    app.clear_overview.pack(fill='both',expand=True)
    ttk.Label(app.clear_overview,text='部件快照',style='Section.TLabel').pack(anchor='w',pady=(4,7))
    app.snapshot_names={}
    for label in GROUPS:
        value=tk.StringVar(value='未提供')
        row=ttk.Frame(app.clear_overview,padding=(9,3))
        row.pack(fill='x',pady=2)
        ttk.Label(row,text=label,width=7).pack(side='left')
        ttk.Label(row,textvariable=value).pack(side='left',fill='x',expand=True)
        ttk.Button(row,text='查看详情',command=lambda name=label:app.open_hardware(name)).pack(side='right')
        app.snapshot_names[label]=value
    app.alert_panel=ttk.Frame(app.overview_body,style='White.TFrame')
    alertframe=ttk.Frame(app.alert_panel)
    alertframe.pack(fill='x',pady=(0,7))
    app.alert_tree=ttk.Treeview(alertframe,columns=('level','part','message'),show='headings',height=4,selectmode='browse')
    for key,label,width in [('level','级别',85),('part','部件 / 槽位',125),('message','告警内容',315)]:
        app.alert_tree.heading(key,text=label)
        app.alert_tree.column(key,width=width,minwidth=60,stretch=key=='message')
    ay=ttk.Scrollbar(alertframe,orient='vertical',command=app.alert_tree.yview)
    ax=ttk.Scrollbar(alertframe,orient='horizontal',command=app.alert_tree.xview)
    app.alert_tree.configure(yscrollcommand=ay.set,xscrollcommand=ax.set)
    ay.pack(side='right',fill='y')
    ax.pack(side='bottom',fill='x')
    app.alert_tree.pack(fill='x',expand=True)
    style_rows(app.alert_tree)
    app.alert_tree.bind('<<TreeviewSelect>>',app.show_finding)
    controls=ttk.Frame(app.alert_panel,style='White.TFrame')
    controls.pack(fill='x',pady=(1,5))
    ttk.Label(controls,text='日志依据',style='Section.TLabel').pack(side='left')
    app.alert_source=ttk.Button(controls,text='在原文中查看',state='disabled')
    app.alert_source.pack(side='right')
    app.summary=ScrolledText(app.alert_panel,wrap='word',height=4,font=(UI_FONT,10),relief='flat',
                            borderwidth=0,background='#F6F7F9',foreground=INK,padx=10,pady=8,spacing3=3)
    app.summary.pack(fill='both',expand=True)
    build_inventory(app)
    app.past=app.texttab('历史记录')
    raw=ttk.Frame(app.tabs,style='White.TFrame');app.tabs.add(raw,text='日志原文');app.raw_page=raw
    app.rawname=tk.StringVar();app.rawchoose=ttk.Combobox(raw,textvariable=app.rawname,state='readonly');app.rawchoose.pack(fill='x',pady=8);app.rawchoose.bind('<<ComboboxSelected>>',lambda e:app.showraw())
    app.raw=ScrolledText(raw,wrap='none',font=('Consolas',10),relief='flat',borderwidth=0,padx=10,pady=10);app.raw.pack(fill='both',expand=True)
    app.tabs.bind('<<NotebookTabChanged>>',lambda e:app.showraw() if app.tabs.select()==str(app.raw_page) and not app.raw.tag_ranges('source_line') else None,add='+')
    app.put(app.summary,'选择左侧设备，查看具体问题、部件状态和日志依据。')
    app.status=tk.StringVar(value='等待导入日志。所有文件仅在本机读取。')
    app.progress_text=tk.StringVar(value='等待导入日志')
    footer=ttk.Frame(app,padding=(8,3));footer.pack(fill='x')
    ttk.Button(footer,text='读取失败记录',command=app.errors).pack(side='right')
    app.stopbtn=ttk.Button(footer,text='停止解析',command=app.stop.set,state='disabled')
    app.stopbtn.pack(side='right',padx=8)
    progress_frame=ttk.Frame(footer,padding=(5,1))
    progress_frame.pack(side='right',padx=8)
    ttk.Label(progress_frame,textvariable=app.progress_text,foreground=MUTED,font=(UI_FONT,9)).pack(side='left',padx=(0,6))
    app.progress=ttk.Progressbar(progress_frame,length=110)
    app.progress.pack(side='right',ipady=3)
    ttk.Label(footer,textvariable=app.status,wraplength=410).pack(side='left',fill='x',expand=True)
    footer.pack(side='bottom',fill='x')
    body.pack(fill='both',expand=True)
    app.bind('<Control-o>',lambda e:app.folder());app.bind('<Control-f>',lambda e:entry.focus_set())
    app.protocol('WM_DELETE_WINDOW',app.close);app.after(150,app.poll)


def filter_label(status):
    return {'数据缺项':'缺项', '未见当前异常':'未见异常'}.get(status, status)


def build_inventory(app):
    page=ttk.Frame(app.tabs,style='White.TFrame',padding=(0,8))
    app.inventory_page=page
    app.tabs.add(page,text='设备资料')
    identity=ttk.Frame(page,padding=(9,4))
    identity.pack(fill='x')
    labels=('设备型号','序列号','BMC 地址','厂商','采集时间','采集包')
    app.asset={}
    for i, label in enumerate(labels):
        row,col=divmod(i,3)
        identity.columnconfigure(col,weight=1,uniform='asset')
        cell=ttk.Frame(identity,padding=(5,2))
        cell.grid(row=row,column=col,sticky='ew')
        ttk.Label(cell,text=label,foreground=MUTED,font=(UI_FONT,9)).pack(anchor='w')
        app.asset[label]=tk.StringVar(value='未提供')
        field=ttk.Entry(cell,textvariable=app.asset[label],state='readonly',width=16)
        field.pack(fill='x')
    ttk.Label(page,text='硬件明细',style='Section.TLabel').pack(anchor='w',pady=(8,4))
    cards=ttk.Frame(page,style='White.TFrame')
    cards.pack(fill='x')
    app.part_buttons={}
    for i, group in enumerate(GROUPS):
        row,col=divmod(i,3)
        cards.columnconfigure(col,weight=1,uniform='part')
        button=ttk.Button(cards,text=group,style='Part.TButton',command=lambda g=group:app.open_hardware(g))
        button.grid(row=row,column=col,sticky='ew',padx=2,pady=2)
        app.part_buttons[group]=button
    box=ttk.Frame(page,style='White.TFrame')
    box.pack(fill='both',expand=True,pady=(6,0))
    box.columnconfigure(0,minsize=190,weight=2)
    box.columnconfigure(1,minsize=275,weight=3)
    box.rowconfigure(1,weight=1)
    app.part_title=tk.StringVar(value='选择部件类别')
    ttk.Label(box,textvariable=app.part_title,style='Section.TLabel').grid(row=0,column=0,sticky='w',pady=4)
    app.part_source=ttk.Button(box,text='查看来源',state='disabled')
    app.part_source.grid(row=0,column=1,sticky='e',pady=4)
    shell=ttk.Frame(box)
    shell.grid(row=1,column=0,sticky='nsew',padx=(0,7))
    app.parts_tree=ttk.Treeview(shell,columns=('state',),show='tree headings',selectmode='browse',height=4)
    app.parts_tree.heading('#0',text='槽位 / 部件')
    app.parts_tree.column('#0',width=120,minwidth=80)
    app.parts_tree.heading('state',text='记录类型')
    app.parts_tree.column('state',width=110,minwidth=70)
    ys=ttk.Scrollbar(shell,orient='vertical',command=app.parts_tree.yview)
    xs=ttk.Scrollbar(shell,orient='horizontal',command=app.parts_tree.xview)
    app.parts_tree.configure(yscrollcommand=ys.set,xscrollcommand=xs.set)
    ys.pack(side='right',fill='y')
    xs.pack(side='bottom',fill='x')
    app.parts_tree.pack(fill='both',expand=True)
    style_rows(app.parts_tree)
    app.parts_tree.bind('<<TreeviewSelect>>',app.show_part)
    app.part_detail=ScrolledText(box,wrap='word',height=4,font=(UI_FONT,10),relief='flat',
                                 borderwidth=0,background='#F6F7F9',foreground=INK,padx=9,pady=6)
    app.part_detail.grid(row=1,column=1,sticky='nsew')
