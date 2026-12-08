import sys
from bisect import bisect_right
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
from inventory_view import GROUPS

# Keep native Windows window controls. Accent is reserved for actions/selection;
# severity has its own quieter palette and is always written out in the UI.
UI_FONT = 'Microsoft YaHei UI' if sys.platform == 'win32' else 'Noto Sans CJK SC'
CANVAS = '#E8EDF5'
SURFACE = '#FFFFFF'
SIDEBAR = '#EEF2F8'
INK = '#17243B'
MUTED = '#4E5C71'
LINE = '#D3DEED'
ACCENT = '#175BDD'
SELECTION = '#DCEAFF'
NEUTRAL = ('#EEF1F5', INK)
SEVERITY = {
    '快照未见异常': NEUTRAL,
    '故障': ('#FFF1F0', '#972524'),
    '警告': ('#FFF5E2', '#74490C'),
}


def rounded(canvas, x1, y1, x2, y2, radius, **kwargs):
    radius=max(1,min(radius,(x2-x1)/2,(y2-y1)/2))
    return canvas.create_polygon(
        x1+radius,y1,x2-radius,y1,x2,y1,x2,y1+radius,
        x2,y2-radius,x2,y2,x2-radius,y2,x1+radius,y2,
        x1,y2,x1,y2-radius,x1,y1+radius,x1,y1,
        smooth=True,splinesteps=14,**kwargs)


def format_fit(widget, text, font, width):
    from tkinter.font import Font
    if width<=0:
        return ''
    f=Font(root=widget,font=font)
    if f.measure(text)<=width:
        return text
    lo,hi=0,len(text)
    while lo<hi:
        mid=(lo+hi+1)//2
        if f.measure(text[:mid]+'…')<=width:lo=mid
        else:hi=mid-1
    return text[:lo]+'…'


class SoftButton(tk.Canvas):
    """Rounded, focusable button with mouse and keyboard activation."""
    def __init__(self, parent, *, text='', command=None, style='Soft', state='normal',
                 height=36, width=86, background=SURFACE, severity=None):
        super().__init__(parent,width=width,height=height,highlightthickness=0,
                         background=background,takefocus=1)
        self.opts={'text':text,'style':style,'state':state,'command':command,'severity':severity}
        self.hover=False
        self.bind('<Configure>',self.paint)
        self.bind('<Enter>',lambda e:self.set_hover(True))
        self.bind('<Leave>',lambda e:self.set_hover(False))
        self.bind('<FocusIn>',self.paint)
        self.bind('<FocusOut>',self.paint)
        self.bind('<Button-1>',lambda e:self.focus_set() if self.opts['state']!='disabled' else None)
        self.bind('<ButtonRelease-1>',lambda e:self.invoke() if 0<=e.x<self.winfo_width() and 0<=e.y<self.winfo_height() else None)
        self.bind('<Return>',lambda e:self.invoke())
        self.bind('<space>',lambda e:self.invoke())

    def set_hover(self,on):
        self.hover=on
        self.paint()

    def configure(self, cnf=None, **kw):
        cnf=dict(cnf or {},**kw)
        opts=self.opts if hasattr(self,'opts') else {}
        for k in tuple(cnf):
            if k in opts:opts[k]=cnf.pop(k)
        if cnf:super().configure(**cnf)
        if opts:
            super().configure(takefocus=int(opts['state']!='disabled'),
                              cursor='hand2' if opts['state']!='disabled' else '')
            self.paint()

    config=configure

    def cget(self,k):
        return self.opts[k] if hasattr(self,'opts') and k in self.opts else super().cget(k)

    __getitem__=cget

    def invoke(self):
        if self.opts['state']!='disabled' and self.opts['command']:
            return self.opts['command']()

    def paint(self,event=None):
        w,h=self.winfo_width(),self.winfo_height()
        if w<6 or h<6:return
        self.delete('all')
        style=self.opts['style']; kind='Filter' if 'Filter.' in style else style.split('.')[-1]
        selected=style.startswith('Selected.')
        primary=style=='Primary.TButton'
        card=kind in ('Card','Tile')
        disabled=self.opts['state']=='disabled'
        if primary and not disabled:
            bg,fg,border=('#124AB9' if self.hover else ACCENT),'white',ACCENT
        elif disabled:
            bg,fg,border='#F0F3F7','#64748B','#D7DFE9'
        elif card:
            bg,fg,border=('#EAF2FF' if selected else '#F5F7FB' if not self.hover else '#EFF4FB'),INK,('#6D9FF9' if selected else '#D8E1EE')
        elif kind=='Filter':
            bg,fg,border=(SELECTION,ACCENT,SELECTION) if selected else ('#E4EAF3',MUTED,'#E4EAF3')
        else:
            bg,fg,border=('#F0F5FE' if self.hover else SURFACE),INK,LINE
        severity=self.opts['severity']
        if kind=='Tile' and severity in SEVERITY and not disabled:
            bg,unused=SEVERITY[severity]
            border={'故障':'#E5A5AE','警告':'#EBD1A0'}[severity]
        if self.focus_get() is self and not disabled:border=ACCENT
        rounded(self,1,1,w-2,h-2,14 if card else 12,fill=bg,outline=border,width=1)
        labels=self.opts['text'].split('\n',2)
        if card:
            x=12
            if kind=='Tile':
                fonts=((UI_FONT,11,'bold'),(UI_FONT,10),(UI_FONT,9))
                if labels:self.create_text(x,21,text=format_fit(self,labels[0],fonts[0],w-22),anchor='w',font=fonts[0],fill=fg)
                if len(labels)>1:self.create_text(x,49,text=format_fit(self,labels[1],fonts[1],w*.48-9),anchor='w',font=fonts[1],fill=fg)
                if len(labels)>2:
                    line=labels[2]
                    color={'在位':'#14654F','警告':'#8A5208','故障':'#972524'}.get(line,MUTED)
                    label=format_fit(self,line,fonts[2],w*.5-16)
                    fw=tkfont.Font(root=self,font=fonts[2]).measure(label)
                    right=w-11
                    if severity in SEVERITY:
                        rounded(self,right-fw-14,37,right,61,10,fill={
                            '故障':'#F9D5D9','警告':'#F9E5B6'}[severity],outline='')
                        right-=7
                    self.create_text(right,49,text=label,anchor='e',font=fonts[2],fill=color)
                return
            if kind=='Card' and w>62:
                self.create_text(w-15,22,text='›',fill=ACCENT if selected else MUTED,font=(UI_FONT,13),anchor='e')
            fonts=[(UI_FONT,11,'bold'),(UI_FONT,11,'bold' if kind=='Card' else 'normal'),(UI_FONT,9)]
            ys=(19,41,62) if kind=='Card' else (19,42,60)
            for i,(line,y,font) in enumerate(zip(labels,ys,fonts)):
                color=ACCENT if selected and i==0 else MUTED if i==2 else fg
                self.create_text(x,y,text=format_fit(self,line,font,w-29),anchor='w',font=font,fill=color)
        elif kind=='Filter':
            # Keep the complete category and count visible at narrow widths/high DPI.
            font=(UI_FONT,10,'bold' if selected else 'normal')
            measure=tkfont.Font(root=self,font=font)
            if measure.measure(labels[0]) > w-12:
                size=max(1,round(10*float(self.tk.call('tk','scaling'))))
                while size>1:
                    font=(UI_FONT,-size,font[2])
                    measure.configure(size=-size)
                    if measure.measure(labels[0])<=w-12:
                        break
                    size-=1
            self.create_text(w/2,h/2,text=labels[0],fill=fg,font=font,tags=('filter-label',))
        else:
            font=(UI_FONT,10,'bold' if primary or selected else 'normal')
            self.create_text(w/2,h/2,text=format_fit(self,labels[0],font,w-14),fill=fg,font=font)


class SoftProgress(tk.Canvas):
    """Thin animated progress indicator with a determinate count when available."""
    def __init__(self,parent):
        super().__init__(parent,background=SIDEBAR,height=8,highlightthickness=0)
        self.options={'mode':'determinate','maximum':100,'value':0}
        self.ticket=None
        self.phase=0
        self.bind('<Configure>',self.draw)

    def configure(self,**kw):
        for k in tuple(kw):
            if k in self.options:self.options[k]=kw.pop(k)
        if kw:super().configure(**kw)
        self.draw()

    config=configure

    def __getitem__(self,key):
        return self.options[key] if key in self.options else super().__getitem__(key)

    def start(self,interval=35):
        self.stop()
        def tick():
            self.phase+=.026
            self.draw()
            self.ticket=self.after(interval,tick)
        tick()

    def stop(self):
        if self.ticket:
            self.after_cancel(self.ticket)
            self.ticket=None

    def destroy(self):
        self.stop()
        super().destroy()

    def draw(self,event=None):
        w,h=self.winfo_width(),self.winfo_height()
        if w<2 or h<2:return
        self.delete('all')
        rounded(self,0,1,w-1,h-1,3,fill='#DCE6F6',outline='')
        if self.options['mode']=='indeterminate':
            width=w*.26
            x=int((self.phase%1.26)*w-width)
            left,right=max(0,x),min(w-1,x+width)
        else:
            left=0
            rate=float(self.options['value'])/max(1,float(self.options['maximum']))
            right=int((w-1)*min(1,max(0,rate)))
        if right>left:
            rounded(self,left,1,right,h-1,3,fill='#A8C7FF',outline='')


def shell_corners(shell):
    """Keep the desktop frame native and round the workspace inset."""
    radius=20
    images=[]
    for left,top in ((True,True),(False,True),(True,False),(False,False)):
        pixels=[]
        for y in range(radius):
            dy=(radius-1-y) if top else y
            row=[]
            for x in range(radius):
                dx=(radius-1-x) if left else x
                distance=dx*dx+dy*dy
                row.append(CANVAS if distance>=radius*radius else
                           '#C3D0E2' if distance>=(radius-1)**2 else '#F5F7FB')
            pixels.append(row)
        image=tk.PhotoImage(master=shell,width=radius,height=radius)
        image.put(' '.join('{'+' '.join(row)+'}' for row in pixels))
        layer=tk.Label(shell,image=image,bg=CANVAS,borderwidth=0,highlightthickness=0)
        layer.place(relx=0 if left else 1,rely=0 if top else 1,
                    x=-1 if left else 1,y=-1 if top else 1,
                    anchor=('n' if top else 's')+('w' if left else 'e'))
        layer.lift()
        images.append(image)
    shell.corner_images=images


class DeviceList(tk.Frame):
    """Redraws only visible cards, keeping the list usable for large batches."""
    stride=88
    columns=('ip','sn','status','problem')
    def __init__(self,parent):
        super().__init__(parent,bg=SIDEBAR)
        self.cards=tk.Canvas(self,bg=SIDEBAR,highlightthickness=0,takefocus=1)
        self.scroll=ttk.Scrollbar(self,orient='vertical',command=self.scroll_to)
        self.cards.pack(fill='both',expand=True)
        self.cards.configure(yscrollcommand=self.scroll.set)
        self.rows={}
        self.offsets=[0]
        self.layout_key=None
        self.ids=[]
        self.current=None
        self.scheduled=None
        self.cards.bind('<Configure>',lambda e:self.redraw())
        self.cards.bind('<Button-1>',self.pick)
        self.cards.bind('<MouseWheel>',self.wheel)
        self.cards.bind('<Button-4>',lambda e:self.scroll_to('scroll',-1,'units'))
        self.cards.bind('<Button-5>',lambda e:self.scroll_to('scroll',1,'units'))
        self.cards.bind('<Up>',lambda e:self.move(-1))
        self.cards.bind('<Down>',lambda e:self.move(1))
        self.cards.bind('<FocusIn>',lambda e:self.redraw())
        self.cards.bind('<FocusOut>',lambda e:self.redraw())

    def queue(self):
        if self.scheduled is None:self.scheduled=self.after_idle(self.draw)

    def delete(self,*ids):
        if not ids:return
        for ident in ids:self.rows.pop(ident,None)
        self.ids=list(self.rows)
        self.layout_key=None
        if self.current not in self.rows:self.current=None
        self.queue()

    def insert(self,parent,index,*,iid,text,values,tags=()):
        self.rows[iid]=(text,tuple(values))
        self.ids.append(iid)
        self.layout_key=None
        self.queue()

    def get_children(self):
        return tuple(self.ids)

    def item(self,iid,field):
        return self.rows[iid][0 if field=='text' else 1]

    def set(self,iid,field):
        return self.rows[iid][1][self.columns.index(field)]

    def selection(self):
        return (self.current,) if self.current in self.rows else ()

    def selection_set(self,iid):
        if iid not in self.rows:return
        if self.current!=iid:
            self.current=iid
            self.queue()
            self.event_generate('<<TreeviewSelect>>',when='tail')

    def focus(self,iid):
        pass

    def see(self,iid):
        if iid not in self.rows:return
        self.redraw()
        index=self.ids.index(iid)
        top=self.cards.canvasy(0)
        if self.offsets[index]<top or self.offsets[index+1]>top+self.cards.winfo_height():
            self.cards.yview_moveto(self.offsets[index]/max(1,self.offsets[-1]))
        self.queue()

    def pick(self,event):
        self.cards.focus_set()
        index=bisect_right(self.offsets,self.cards.canvasy(event.y))-1
        if 0<=index<len(self.ids):self.selection_set(self.ids[index])

    def move(self,direction):
        if not self.ids:return 'break'
        index=self.ids.index(self.current) if self.current in self.rows else 0
        target=self.ids[max(0,min(len(self.ids)-1,index+direction))]
        self.selection_set(target);self.see(target)
        return 'break'

    def wheel(self,event):
        self.scroll_to('scroll',-1 if event.delta>0 else 1,'units')
        return 'break'

    def scroll_to(self,*args):
        self.cards.yview(*args);self.redraw()

    def draw(self):
        self.scheduled=None
        self.redraw()

    @staticmethod
    def wrap_identifier(text,font,width):
        """Break visually, never replace ID characters with a truncation marker."""
        text=' '.join(text.split())
        lines=[]
        while text:
            if font.measure(text)<=width:
                lines.append(text)
                break
            lo,hi=1,len(text)
            while lo<hi:
                mid=(lo+hi+1)//2
                if font.measure(text[:mid])<=width:lo=mid
                else:hi=mid-1
            lines.append(text[:lo])
            text=text[lo:]
        return lines or ['']

    def redraw(self):
        c=self.cards
        w,h=c.winfo_width(),c.winfo_height()
        if w<55 or h<6:
            # Initial layout can precede the first window mapping.
            self.offsets=list(range(0,(len(self.ids)+1)*88,88))
            return
        base=15
        # Same family and size for both lines, with emphasis on the serial only.
        id_family='Segoe UI' if sys.platform=='win32' else UI_FONT
        id_font=(id_family,9)
        compact_font=(id_family,8)
        regular=tkfont.Font(root=c,font=id_font)
        compact=tkfont.Font(root=c,font=compact_font)
        serial_regular=tkfont.Font(root=c,font=(*id_font,'bold'))
        serial_compact=tkfont.Font(root=c,font=(*compact_font,'bold'))
        state_font=(UI_FONT,9,'bold')
        state=tkfont.Font(root=c,font=state_font)
        line_step=regular.metrics('linespace')+2
        badge_height=state.metrics('linespace')+5
        current_layout=(w,line_step,serial_regular.measure('SN 0123456789'),badge_height)
        if current_layout!=self.layout_key:
            self.layout_key=current_layout
            self.offsets=[0]
            self.wrapped={}
            for iid in self.ids:
                _,(ip,sn,status,problem)=self.rows[iid]
                serial=sn if sn and sn not in ('未识别','未提供') else '序列号未识别'
                addr='BMC '+(ip if ip and ip not in ('未识别','未提供') else '未识别')
                usable=w-base-12
                normal=status in ('未见当前异常','快照未见异常')
                badge_left=w-13-state.measure(filter_label(status))-15
                addr_width=max(30,badge_left-base-7 if normal else usable)
                # A one-point fallback, when useful, applies to both lines.
                use_compact=(serial_regular.measure(serial)>usable>=serial_compact.measure(serial)
                             or regular.measure(addr)>addr_width>=compact.measure(addr))
                face=compact if use_compact else regular
                font=compact_font if use_compact else id_font
                serial_face=serial_compact if use_compact else serial_regular
                sl=self.wrap_identifier(serial,serial_face,usable)
                il=self.wrap_identifier(addr,face,addr_width)
                step=max(face.metrics('linespace'),serial_face.metrics('linespace'))+2
                self.wrapped[iid]=(sl,il,font,step)
                content_height=(len(sl)+len(il))*step
                if normal:
                    height=max(62,content_height+18)
                else:
                    height=max(88,content_height+badge_height+21)
                self.offsets.append(self.offsets[-1]+height)
        c.delete('all')
        total=self.offsets[-1]
        c.configure(scrollregion=(0,0,w,total),yscrollincrement=25)
        if total>h and not self.scroll.winfo_manager():self.scroll.pack(side='right',before=c,fill='y')
        if total<=h and self.scroll.winfo_manager():self.scroll.pack_forget()
        top=max(0,bisect_right(self.offsets,c.canvasy(0))-1)
        stop=min(len(self.ids),bisect_right(self.offsets,c.canvasy(h))+1)
        for i in range(top,stop):
            iid=self.ids[i]
            y,end=self.offsets[i:i+2]
            _,(_,_,status,problem)=self.rows[iid]
            active=iid==self.current
            if active:
                focused=c.focus_get() is c
                rounded(c,2,y+4,w-2,end-6,14,fill=SELECTION,outline=ACCENT if focused else '#CBDBF8')
                rounded(c,2,y+16,6,end-17,2,fill=ACCENT,outline='')
            else:
                c.create_line(14,end-3,w-14,end-3,fill='#D8E1EE')
            serial,addr,font,step=self.wrapped[iid]
            text_y=y+11
            for line in serial:
                c.create_text(base,text_y,anchor='nw',text=line,
                              font=(*font,'bold'),fill=INK,tags=(f'{iid}:serial',))
                text_y+=step
            for line in addr:
                c.create_text(base,text_y,anchor='nw',text=line,font=font,fill=INK,tags=(f'{iid}:bmc',))
                text_y+=step
            status_label=filter_label(status)
            badge_right=w-13
            badge_left=badge_right-state.measure(status_label)-15
            summary_y=text_y+badge_height/2+1
            if status in ('未见当前异常','快照未见异常'):
                first_address=c.find_withtag(f'{iid}:bmc')[0]
                _,line_top,_,line_bottom=c.bbox(first_address)
                status_y=(line_top+line_bottom)/2
            else:
                status_y=summary_y
            bg,fg=SEVERITY.get(status,('#E3F3EC','#14654F'))
            rounded(c,badge_left,status_y-badge_height/2,badge_right,status_y+badge_height/2,9,fill=bg,outline='')
            c.create_text((badge_left+badge_right)/2,status_y,text=status_label,font=state_font,
                          fill=fg,tags=(f'{iid}:status',))
            if status not in ('未见当前异常','快照未见异常') and problem:
                summary=problem.split('；',1)[0]
                caption_font=(UI_FONT,9)
                c.create_text(base,summary_y,anchor='w',
                              text=format_fit(c,summary,caption_font,badge_left-base-6),
                              font=caption_font,fill=fg,tags=(f'{iid}:summary',))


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
    app.tab_idle=tk.PhotoImage(master=app,width=8,height=6)
    app.tab_selected=tk.PhotoImage(master=app,width=8,height=6)
    for image in (app.tab_idle,app.tab_selected):image.put(SURFACE,to=(0,0,8,6))
    app.tab_idle.put(LINE,to=(0,5,8,6))
    app.tab_selected.put(ACCENT,to=(0,3,8,6))
    s.element_create('FlatTab','image',app.tab_idle,('selected',app.tab_selected),border=(1,1,1,3),sticky='nswe')
    s.layout('TNotebook.Tab',[('FlatTab',{'sticky':'nswe','children':[
        ('Notebook.padding',{'side':'top','sticky':'nswe','children':[
            ('Notebook.focus',{'side':'top','sticky':'nswe','children':[
                ('Notebook.label',{'side':'top','sticky':''})]})]})]})])
    s.configure('TNotebook', background=SURFACE,borderwidth=0,tabmargins=0,padding=0,
                bordercolor=SURFACE,lightcolor=SURFACE,darkcolor=SURFACE)
    s.configure('TNotebook.Tab',padding=(15,7,15,9),background=SURFACE,foreground=MUTED,font=(UI_FONT,11))
    s.map('TNotebook.Tab',foreground=[('selected',ACCENT),('active',ACCENT)])
    for widget in ('TEntry', 'TCombobox', 'TSpinbox'):
        s.configure(widget, padding=4, fieldbackground=SURFACE, bordercolor=LINE)
        s.map(widget, bordercolor=[('focus', ACCENT)])
    for axis in ('Horizontal', 'Vertical'):
        name = axis+'.TScrollbar'
        s.configure(name, background='#CFD6E0', troughcolor='#EEF1F5', bordercolor='#EEF1F5',
                    lightcolor='#CFD6E0', darkcolor='#CFD6E0', arrowcolor=MUTED, arrowsize=11)
        s.map(name, background=[('active', '#AAB6C8')])
    s.configure('Horizontal.TProgressbar', background=ACCENT, troughcolor='#E2E7EF', borderwidth=0)
    s.configure('Soft.Horizontal.TProgressbar', background='#95B6FF', troughcolor='#DCE6F6',
                borderwidth=0, thickness=6, lightcolor='#95B6FF', darkcolor='#95B6FF')


def style_rows(tree):
    for status, (background, foreground) in SEVERITY.items():
        tree.tag_configure(status, background=background, foreground=foreground)


def build(app,version):
    app.title('服务器日志巡检工具 '+version)
    app.geometry('1440x900')
    app.minsize(1080,700)
    app.configure(background=CANVAS)
    configure_styles(app)

    shell=tk.Frame(app,bg=SURFACE,highlightbackground='#C3D0E2',highlightthickness=1)
    shell.pack(fill='both',expand=True,padx=29,pady=(24,36))
    header=tk.Frame(shell,bg='#F5F7FB',height=62)
    header.pack(fill='x')
    header.pack_propagate(False)
    badge=tk.Canvas(header,width=31,height=31,background='#F5F7FB',highlightthickness=0)
    badge.pack(side='left',padx=(22,9))
    rounded(badge,0,0,30,30,9,fill=ACCENT,outline='')
    for y in (8,15,22):badge.create_line(7,y,23,y,fill='white',width=2)
    tk.Label(header,text='服务器巡检',bg='#F5F7FB',fg=INK,font=(UI_FONT,14,'bold')).pack(side='left')
    tk.Label(header,text='仅本机处理',bg='#F5F7FB',fg=MUTED,font=(UI_FONT,9)).pack(side='left',padx=26)
    app.exportbtn=SoftButton(header,text='导出报告',command=app.save,state='disabled',width=115,background='#F5F7FB')
    app.filebtn=SoftButton(header,text='导入采集包',command=app.files,width=115,background='#F5F7FB')
    app.folderbtn=SoftButton(header,text='导入目录',command=app.folder,style='Primary.TButton',width=111,background='#F5F7FB')
    for i,button in enumerate((app.exportbtn,app.filebtn,app.folderbtn)):
        button.pack(side='right',padx=(4,23 if i==0 else 3))
    tk.Frame(shell,bg=LINE,height=1).pack(fill='x')
    body=ttk.Frame(shell)
    app.body=body
    body.columnconfigure(0,weight=0,minsize=353)
    body.columnconfigure(1,weight=1,minsize=560)
    body.rowconfigure(0,weight=1)
    left=ttk.Frame(body,style='Sidebar.TFrame',padding=(21,20))
    right=ttk.Frame(body,style='White.TFrame',padding=(35,19,25,14))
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
    search_bg=tk.Canvas(search,height=41,bg=SIDEBAR,highlightthickness=0)
    search_bg.pack(fill='x')
    def draw_search(event):
        search_bg.delete('all')
        rounded(search_bg,1,1,event.width-2,39,11,fill=SURFACE,outline=LINE)
    search_bg.bind('<Configure>',draw_search)
    entry=tk.Entry(search,textvariable=app.query,relief='flat',background=SURFACE,fg=INK,
                   insertbackground=ACCENT,font=(UI_FONT,10),highlightthickness=0)
    entry.place(x=10,relwidth=1,width=-20,rely=.5,anchor='w')
    hint=tk.Label(search,text='搜索 IP、型号或序列号',bg=SURFACE,fg=MUTED,font=(UI_FONT,9))
    hint.place(x=11,rely=.5,anchor='w')
    hint.bind('<Button-1>',lambda e:entry.focus_set())
    def hint_state(event=None):
        if not app.query.get() and entry.focus_get() is not entry:hint.place(x=11,rely=.5,anchor='w')
        else:hint.place_forget()
    entry.bind('<FocusIn>',hint_state)
    entry.bind('<FocusOut>',hint_state)
    app.query.trace_add('write',lambda *_:hint_state())
    metrics=ttk.Frame(left,style='Sidebar.TFrame')
    metrics.pack(fill='x',pady=(3,17))
    app.metric_buttons={}
    app.filter=tk.StringVar(value='全部')
    for col,status in enumerate(('全部','故障','警告','未见当前异常')):
        style='Selected.Filter.TButton' if col==0 else 'Filter.TButton'
        button=SoftButton(metrics,text=filter_label(status)+' 0',style=style,height=32,width=1,
                          background=SIDEBAR,command=lambda value=status:app.set_filter(value))
        metrics.columnconfigure(col,weight=2 if col==3 else 1,minsize=104 if col==3 else 55)
        button.grid(row=0,column=col,sticky='ew',padx=(0,3))
        app.metric_buttons[status]=button
    progress_frame=ttk.Frame(left,style='Sidebar.TFrame',padding=(3,6))
    progress_frame.pack(side='bottom',fill='x')
    app.progress_text=tk.StringVar(value='等待导入日志')
    ttk.Label(progress_frame,textvariable=app.progress_text,style='SidebarMuted.TLabel').pack(anchor='w',fill='x')
    app.progress=SoftProgress(progress_frame)
    app.progress.pack(fill='x',pady=(7,0))
    grid=ttk.Frame(left,style='Sidebar.TFrame')
    grid.pack(fill='both',expand=True)
    app.tree=DeviceList(grid)
    app.tree.pack(fill='both',expand=True)
    app.tree.bind('<<TreeviewSelect>>',app.select)
    app.empty=ttk.Label(grid,text='导入目录或采集包后显示设备',style='SidebarMuted.TLabel',justify='center')
    app.empty.place(relx=.5,rely=.4,anchor='center')

    app.device_title=tk.StringVar(value='巡检结果')
    app.breadcrumb=tk.StringVar(value='巡检结果')
    ttk.Label(right,textvariable=app.breadcrumb,style='Muted.TLabel').pack(anchor='w',pady=(0,6))
    app.page_title=tk.StringVar(value='巡检概览')
    ttk.Label(right,textvariable=app.page_title,style='DeviceTitle.TLabel').pack(anchor='w',pady=(0,4))
    app.identity=tk.StringVar(value='导入采集包后可在此查看巡检结果。')
    app.tabs=ttk.Notebook(right,takefocus=True)
    app.tabs.pack(fill='both',expand=True)
    app.tabs.enable_traversal()
    issues=ttk.Frame(app.tabs,style='White.TFrame',padding=(0,8))
    app.tabs.add(issues,text='巡检概览')
    ttk.Label(issues,textvariable=app.identity,style='Muted.TLabel').pack(anchor='w',pady=(0,8))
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
    app.alert_source=SoftButton(controls,text='在原文中查看',state='disabled',width=132,height=32)
    app.alert_source.pack(side='right')
    app.summary=ScrolledText(app.alert_panel,wrap='word',height=4,font=(UI_FONT,10),relief='flat',
                            borderwidth=0,background='#F6F7F9',foreground=INK,padx=10,pady=8,spacing3=3)
    app.summary.pack(fill='both',expand=True)
    build_inventory(app)
    app.past=app.texttab('历史记录')
    raw=ttk.Frame(app.tabs,style='White.TFrame');app.tabs.add(raw,text='日志原文');app.raw_page=raw
    app.rawname=tk.StringVar();app.rawchoose=ttk.Combobox(raw,textvariable=app.rawname,state='readonly');app.rawchoose.pack(fill='x',pady=8);app.rawchoose.bind('<<ComboboxSelected>>',lambda e:app.showraw())
    app.raw=ScrolledText(raw,wrap='none',font=('Consolas',10),relief='flat',borderwidth=0,padx=10,pady=10);app.raw.pack(fill='both',expand=True)
    def change_tab(event=None):
        tab=app.tabs.select()
        if not tab:return
        app.page_title.set(app.tabs.tab(tab,'text'))
        if tab==str(app.raw_page) and not app.raw.tag_ranges('source_line'):app.showraw()
    app.tabs.bind('<<NotebookTabChanged>>',change_tab,add='+')
    app.put(app.summary,'选择左侧设备，查看具体问题、部件状态和日志依据。')
    app.status=tk.StringVar(value='等待导入日志。所有文件仅在本机读取。')
    footer=tk.Frame(shell,bg='#F5F7FB',height=38)
    footer.pack(side='bottom',fill='x')
    footer.pack_propagate(False)
    app.days=tk.StringVar(value='7')
    ttk.Spinbox(footer,from_=1,to=365,width=4,textvariable=app.days).pack(side='right',padx=(0,16))
    tk.Label(footer,text='近期记录（天）',bg='#F5F7FB',fg=MUTED,font=(UI_FONT,9)).pack(side='right',padx=(8,4))
    SoftButton(footer,text='读取失败记录',command=app.errors,width=113,height=29,background='#F5F7FB').pack(side='right')
    app.stopbtn=SoftButton(footer,text='停止解析',command=app.stop.set,state='disabled',height=29,background='#F5F7FB')
    app.stopbtn.pack(side='right',padx=(2,6))
    tk.Label(footer,textvariable=app.status,bg='#F5F7FB',fg=MUTED,font=(UI_FONT,9),anchor='w').pack(side='left',fill='x',expand=True,padx=18)
    tk.Frame(shell,bg=LINE,height=1).pack(side='bottom',fill='x')
    body.pack(fill='both',expand=True)
    shell_corners(shell)
    app.bind('<Control-o>',lambda e:app.folder());app.bind('<Control-f>',lambda e:entry.focus_set())
    app.protocol('WM_DELETE_WINDOW',app.close);app.after(150,app.poll)


def filter_status(status):
    return '未见当前异常' if status == '快照未见异常' else status


def filter_label(status):
    return '未见异常' if filter_status(status) == '未见当前异常' else status


def build_inventory(app):
    page=ttk.Frame(app.tabs,style='White.TFrame')
    app.inventory_page=page
    app.tabs.add(page,text='设备资料')
    viewport=tk.Canvas(page,bg=SURFACE,highlightthickness=0)
    scroll=ttk.Scrollbar(page,orient='vertical',command=viewport.yview)
    viewport.configure(yscrollcommand=scroll.set,yscrollincrement=25)
    viewport.pack(side='left',fill='both',expand=True)
    inner=ttk.Frame(viewport,style='White.TFrame',padding=(0,8))
    window=viewport.create_window(0,0,anchor='nw',window=inner)
    def size_assets(event=None):
        width=viewport.winfo_width()
        needed=inner.winfo_reqheight()>viewport.winfo_height()+1
        target=max(1,width-(13 if needed else 0))
        if int(viewport.itemcget(window,'width'))!=target:
            viewport.itemconfigure(window,width=target)
        viewport.configure(scrollregion=viewport.bbox('all'))
        if needed and not scroll.winfo_manager():scroll.place(relx=1,anchor='ne',relheight=1,width=13)
        if not needed and scroll.winfo_manager():scroll.place_forget()
    inner.bind('<Configure>',size_assets)
    viewport.bind('<Configure>',size_assets)
    def wheel_assets(event):
        if app.tabs.select()==str(app.inventory_page) and scroll.winfo_manager():
            viewport.yview_scroll(-1 if getattr(event,'delta',0)>0 or event.num==4 else 1,'units')
    for sequence in ('<MouseWheel>','<Button-4>','<Button-5>'):
        page.bind_all(sequence,wheel_assets,add='+')
    page=inner
    identity=tk.Canvas(page,background=SURFACE,highlightthickness=0,height=131)
    identity.pack(fill='x',pady=(7,10))
    labels=('设备型号','序列号','BMC 地址','厂商','采集时间','采集包')
    app.asset={label:tk.StringVar(value='未提供') for label in labels}
    def draw_identity(event=None):
        w=identity.winfo_width()
        if w<6:return
        identity.delete('all')
        rounded(identity,0,0,w-1,130,16,fill='#F2F5FA',outline='')
        for i,label in enumerate(labels):
            row,col=divmod(i,3)
            x=20+col*(w-22)/3
            y=26+row*53
            identity.create_text(x,y,text=label,font=(UI_FONT,9),fill=MUTED,anchor='w')
            font=(UI_FONT,11,'bold')
            val=app.asset[label].get()
            item=identity.create_text(x,y+21,text=format_fit(identity,val,font,(w-22)/3-19),
                                      font=font,fill=INK,anchor='w')
            def copy(event,value=val):
                app.clipboard_clear();app.clipboard_append(value)
            identity.tag_bind(item,'<Button-3>',copy)
    identity.bind('<Configure>',draw_identity)
    for v in app.asset.values():v.trace_add('write',lambda *_:draw_identity())
    title=ttk.Frame(page,style='White.TFrame')
    title.pack(fill='x',pady=(1,8))
    ttk.Label(title,text='硬件明细',style='Section.TLabel').pack(side='left')
    ttk.Label(title,text='仅显示日志中可确认的字段',style='Muted.TLabel').pack(side='right',padx=2)
    cards=ttk.Frame(page,style='White.TFrame')
    cards.pack(fill='x')
    app.part_buttons={}
    for i,group in enumerate(GROUPS):
        row,col=divmod(i,3)
        cards.columnconfigure(col,weight=1,uniform='part')
        button=SoftButton(cards,text=group,style='Card',height=82,width=124,command=lambda g=group:app.open_hardware(g))
        button.grid(row=row,column=col,sticky='ew',padx=(0,8 if col<2 else 0),pady=(0,8))
        app.part_buttons[group]=button

    caption=ttk.Frame(page,style='White.TFrame')
    caption.pack(fill='x',pady=(3,9))
    app.part_title=tk.StringVar(value='选择部件类别')
    ttk.Label(caption,textvariable=app.part_title,style='Section.TLabel').pack(side='left')
    ttk.Label(caption,text='点击单件查看详情',style='Muted.TLabel').pack(side='right')
    strip_shell=ttk.Frame(page,style='White.TFrame',height=97)
    strip_shell.pack(fill='x')
    app.part_strip=tk.Canvas(strip_shell,bg=SURFACE,highlightthickness=0,height=86)
    app.part_scroll=ttk.Scrollbar(strip_shell,orient='horizontal',command=app.part_strip.xview)
    app.part_content=ttk.Frame(app.part_strip,style='White.TFrame')
    app.part_strip.create_window(0,0,window=app.part_content,anchor='nw')
    app.part_strip.configure(xscrollcommand=app.part_scroll.set)
    app.part_strip.place(relwidth=1,height=86)
    def fit_strip(event=None):
        width=app.part_strip.winfo_width()
        tiles=getattr(app,'part_tiles',())
        size=max(124,(width-51)//5)
        for tile in tiles:
            if int(tile.cget('width'))!=size:tile.configure(width=size)
        app.part_strip.configure(scrollregion=app.part_strip.bbox('all'))
        if app.part_content.winfo_reqwidth()>width and not app.part_scroll.winfo_manager():
            app.part_scroll.place(relwidth=1,y=86,height=11)
        elif app.part_content.winfo_reqwidth()<=width and app.part_scroll.winfo_manager():
            app.part_scroll.place_forget()
    app.part_content.bind('<Configure>',fit_strip)
    app.part_strip.bind('<Configure>',fit_strip)
    def wheel(event):
        app.part_strip.xview_scroll(-2 if event.delta>0 else 2,'units')
        return 'break'
    app.part_strip.bind('<Shift-MouseWheel>',wheel)
    ttk.Label(page,text='仅展示采集包中的资产记录，不代表未采集部件的状态。',style='Muted.TLabel').pack(anchor='w',pady=(14,0))
    build_part_dialog(app)


def build_part_dialog(app):
    """One visibly rounded dialog for every hardware category."""
    popup=tk.Toplevel(app)
    app.part_popup=popup
    popup.withdraw()
    popup.title('硬件单件详情')
    popup.transient(app)
    popup.geometry('640x520')
    popup.minsize(460,340)
    popup.protocol('WM_DELETE_WINDOW',app.close_part)
    popup.bind('<Escape>',lambda e:app.close_part())

    # Tk's Win32 color key removes the corner pixels from the actual window.
    # Other platforms keep their native frame around the same rounded panel.
    mask=CANVAS
    popup.part_borderless=False
    if popup.tk.call('tk','windowingsystem')=='win32':
        key_color='#F500ED'
        try:
            popup.attributes('-transparentcolor',key_color)
            popup.overrideredirect(True)
        except tk.TclError:
            pass
        else:
            mask=key_color
            popup.part_borderless=True

    shell=tk.Canvas(popup,bg=mask,highlightthickness=0,relief='flat',borderwidth=0)
    shell.pack(fill='both',expand=True)
    inset=0 if popup.part_borderless else 10
    pane=ttk.Frame(shell,style='White.TFrame')
    pane.place(x=inset+18,y=inset+15,relwidth=1,relheight=1,
               width=-2*inset-36,height=-2*inset-34)
    def paint_shell(event):
        shell.delete('shape')
        rounded(shell,inset+1,inset+1,event.width-inset-2,event.height-inset-2,24,
                fill=SURFACE,outline='#C4D0E1',width=1,tags='shape')
    shell.bind('<Configure>',paint_shell)

    toolbar=ttk.Frame(pane,style='White.TFrame')
    toolbar.pack(fill='x',pady=(0,12))
    heading=ttk.Frame(toolbar,style='White.TFrame')
    heading.pack(side='left',fill='x',expand=True)
    eyebrow=ttk.Label(heading,text='硬件详情',style='Muted.TLabel')
    eyebrow.pack(anchor='w')
    app.part_popup_heading=tk.StringVar(value='未选择部件')
    heading_label=ttk.Label(heading,textvariable=app.part_popup_heading,style='DeviceTitle.TLabel')
    heading_label.pack(anchor='w')
    app.part_close=SoftButton(toolbar,text='关闭',command=app.close_part,width=58,height=33)
    app.part_close.pack(side='right',padx=(6,0))
    app.part_source=SoftButton(toolbar,text='查看来源',state='disabled',width=108,height=33)
    app.part_source.pack(side='right')

    if popup.part_borderless:
        def start_drag(event):
            popup.part_drag=(event.x_root-popup.winfo_x(),event.y_root-popup.winfo_y())
        def drag(event):
            x,y=popup.part_drag
            popup.geometry(f'{event.x_root-x:+d}{event.y_root-y:+d}')
        for area in (toolbar,heading,eyebrow,heading_label):
            area.bind('<ButtonPress-1>',start_drag)
            area.bind('<B1-Motion>',drag)

    # Keep text selectable; the status and the detail surface both use rounded panels.
    badge=tk.Canvas(pane,bg=SURFACE,highlightthickness=0,height=45)
    badge.pack(fill='x',pady=(0,11))
    app.part_status=tk.Label(badge,bg='#EFF3FA',fg=INK,font=(UI_FONT,10,'bold'),padx=0,pady=4,
                             anchor='w',justify='left',wraplength=500)
    app.part_status.place(x=11,rely=.5,anchor='w',relwidth=1,width=-22)
    def draw_badge(event=None):
        w=badge.winfo_width()
        if w<10:return
        app.part_status.configure(wraplength=max(50,w-28))
        badge.configure(height=max(39,app.part_status.winfo_reqheight()+12))
        badge.delete('shape')
        rounded(badge,1,1,w-2,badge.winfo_height()-2,13,
                fill=app.part_status.cget('background'),outline='',tags='shape')
    app.draw_part_status=draw_badge
    badge.bind('<Configure>',draw_badge)

    detail_shell=tk.Canvas(pane,bg=SURFACE,highlightthickness=0)
    detail_shell.pack(fill='both',expand=True)
    detail_bg='#F5F7FB'
    def draw_detail(event):
        detail_shell.delete('shape')
        rounded(detail_shell,1,1,event.width-2,event.height-2,16,
                fill=detail_bg,outline='#E0E8F4',tags='shape')
    detail_shell.bind('<Configure>',draw_detail)
    app.part_detail=ScrolledText(detail_shell,wrap='word',font=(UI_FONT,11),relief='flat',
                                 borderwidth=0,highlightthickness=0,background=detail_bg,foreground=INK,
                                 padx=2,pady=2)
    app.part_detail.frame.place(x=13,y=13,relwidth=1,relheight=1,width=-26,height=-26)
