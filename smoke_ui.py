"""Synthetic UI regression; no customer logs or desktop screenshots."""
from core import classify
from tkinter.font import Font
from view import SEVERITY


def run(app_factory=None):
    if app_factory is None:
        from app import App
        app_factory = App
    app = app_factory()
    if app.tk.call('tk','windowingsystem')=='win32':
        import ctypes
        assert ctypes.windll.user32.IsProcessDPIAware(), 'Windows is bitmap-scaling the UI'
        assert app.part_popup.part_borderless and app.part_popup.overrideredirect()
        assert str(app.part_popup.attributes('-transparentcolor')).casefold()=='#f500ed'
    hosts = []
    for number, level, message in [(10, None, ''), (11, '近期', 'DIMM120 可纠正错误超阈值'), (12, '当前', 'Disk0 FAILED')]:
        host = dict(ip='192.168.111.111', sn=f'PR210K260430DEMO{number:06}', model='Demo', vendor='Demo',
                    collected='2026-01-01 10:00:00', time_basis='合成数据', source='demo.zip',
                    history=[], disks=[{'Device Name':'Slot 04','controller':'0','Model':'Demo HDD','Serial Number':f'DISK-{number}','Capacity':'2 TB'}],
                    texts={'demo.txt': message, 'fan_info.txt':'Fan1 | present | ok | 4200 / 4300',
                           'psu_info.txt':'ID | Presence | Input Voltage | Output Power\n1 | present | 220 V | 230 W',
                           'sensor_info.txt':'1 | CPU Temp | 34 | degrees C | ok', 'cpu_info': f'slot(col 1), version(col 2), SN(col 3)\nCpu1, Demo CPU, CPU-{number}', 'mem_info': f'slot(col 1), dimm name(col 2), size(col 3), SN(col 4), health(col 5), speed(col 6), current speed(col 7), production date(col 8)\nMemory000, DIMM000, 32768 MB, RAM-{number}, OK, 5600 MT/s, 4800 MT/s, 2025-W35\nMemory001, DIMM001, Unknown, NO DIMM, OK, -, -, -'}, components={'CPU': '2个在位'}, findings=[])
        if level:
            host['findings'] = [dict(level=level, component='硬盘' if level == '当前' else 'DIMM120',
                                     message=message, file='demo.txt', line=1, evidence=message)]
        classify(host)
        hosts.append(host)
    try:
        app.result = {'hosts': hosts, 'errors': []}
        app.refresh(); app.update()
        assert app.selected is hosts[2]
        assert app.breadcrumb.get().endswith(hosts[2]['sn'])
        canvas=app.tree.cards
        def shown(tag):
            return tuple(canvas.itemcget(item,'text') for item in canvas.find_withtag(tag))
        assert list(app.metric_buttons)==['全部','故障','警告','未见当前异常']
        snapshot=dict(hosts[0], sn='SNAPSHOT-ONLY', status='快照未见异常',
                      review_scope='当前结论仅依据硬件快照')
        app.result={'hosts':[*hosts,snapshot],'errors':[]}
        app.set_filter('未见当前异常'); app.update()
        assert app.tree.get_children()==('0','3')
        assert app.metric_buttons['未见当前异常'].cget('text')=='未见异常 2'
        assert shown('3:status')==('未见异常',)
        app.result={'hosts':hosts,'errors':[]}
        app.set_filter('全部');app.update()
        app.tree.selection_set('2');app.select();app.update()
        original_scale=float(app.tk.call('tk','scaling'))
        for size in ('1080x700','1440x900'):
            app.geometry(size);app.update()
            for ratio in (1.0,1.25,1.5,1.75,2.0):
                app.tk.call('tk','scaling',96*ratio/72)
                for key,label in zip(app.metric_buttons,('全部','故障','警告','未见异常')):
                    button=app.metric_buttons[key]
                    button.configure(text=label+' 256')
                    assert button.itemcget('filter-label','text')==label+' 256'
                    bounds=button.bbox('filter-label')
                    assert 0<=bounds[0]<bounds[2]<=button.winfo_width(), (label,ratio,size,bounds)
                    assert 0<=bounds[1]<bounds[3]<=button.winfo_height(), (label,ratio,size,bounds)
        app.tk.call('tk','scaling',original_scale)
        app.refresh();app.update()
        for ratio in (1.0,1.25,1.5):
            app.tk.call('tk','scaling',96*ratio/72)
            app.tree.redraw()
            assert ''.join(shown('2:serial'))==hosts[2]['sn']
            assert ''.join(shown('2:bmc'))=='BMC 192.168.111.111'
            assert shown('2:status')==('故障',) and shown('0:status')==('未见异常',)
            assert len(shown('2:serial'))==1 and len(shown('0:serial'))==1
            assert canvas.bbox('2:bmc')[3]<canvas.bbox('2:status')[1]
            assert canvas.bbox('0:bmc')[2]<canvas.bbox('0:status')[0]
            assert shown('0:bmc')==('BMC 192.168.111.111',)
            norm_ip=canvas.bbox(canvas.find_withtag('0:bmc')[0])
            norm_label=canvas.bbox('0:status')
            assert abs((norm_ip[1]+norm_ip[3])-(norm_label[1]+norm_label[3]))<=4, (norm_ip,norm_label)
            assert not shown('0:summary') and 'Disk0 FAILED' in shown('2:summary')
            for iid in ('0','2'):
                serial_item=canvas.find_withtag(f'{iid}:serial')[0]
                bmc_item=canvas.find_withtag(f'{iid}:bmc')[0]
                serial_font=Font(root=app,font=canvas.itemcget(serial_item,'font')).actual()
                bmc_font=Font(root=app,font=canvas.itemcget(bmc_item,'font')).actual()
                assert serial_font['family']==bmc_font['family'] and serial_font['size']==bmc_font['size']
                assert serial_font['weight']=='bold' and bmc_font['weight']=='normal'
            order=app.tree.get_children()
            def height(iid):
                index=order.index(iid)
                return app.tree.offsets[index+1]-app.tree.offsets[index]
            assert height('2')-height('0')>=18
        font=Font(root=app,font=('TkDefaultFont',10))
        value='SN-'+('0123456789'*12)
        lines=app.tree.wrap_identifier(value,font,160)
        assert len(lines)>1 and ''.join(lines)==value and all(font.measure(l)<=160 for l in lines)
        app.tk.call('tk','scaling',original_scale)
        app.tree.redraw()

        assert len(app.alert_tree.get_children()) == 1
        app.alert_tree.selection_set('0'); app.show_finding(); app.update()
        assert 'Disk0 FAILED' in app.summary.get('1.0', 'end')
        for size in ('1080x700', '1440x900', '1600x900', '1080x700'):
            app.geometry(size); app.update()
            assert app.list_panel.winfo_width() >= 300
            assert app.detail_panel.winfo_width() >= 560
            assert app.tree.winfo_ismapped()
        app.alert_source.invoke();app.update()
        assert app.tabs.select() == str(app.raw_page) and app.rawname.get() == 'demo.txt'
        assert app.raw.tag_ranges('source_line')
        for index, host in enumerate(hosts):
            app.tree.selection_set(str(index)); app.select(); app.update()
            assert app.selected is host
            assert app.tree.set(str(index),'sn') == host['sn']
            assert '\n' in app.tree.item(str(index),'text')
            assert host['ip'] in app.identity.get() and app.asset['序列号'].get() == host['sn']
            for group, expected in [('CPU',f'CPU-{index+10}'),('内存',f'RAM-{index+10}'),
                                    ('硬盘',f'DISK-{index+10}'),('风扇','4200 / 4300 RPM'),
                                    ('电源','220 V'),('温度','degrees C')]:
                app.part_buttons[group].invoke()
                app.update()
                assert app.tabs.select() == str(app.inventory_page)
                assert app.part_strip.winfo_ismapped()
                assert app.part_tiles
                app.part_tiles[0].invoke(); app.update()
                assert app.part_popup.winfo_ismapped()
                assert expected in app.part_detail.get('1.0','end'), (group, expected)
                app.part_popup.withdraw()
            app.open_hardware('内存')
            app.part_tiles[0].invoke()
            detail=app.part_detail.get('1.0','end')
            assert '额定 / 支持速率：5600 MT/s' in detail and '实际运行速率：4800 MT/s' in detail
            assert '2025-W35' in detail and '空槽' in app.part_tiles[1].cget('text')
            assert '32 GiB' in app.part_tiles[0].cget('text')
            app.part_tiles[1].invoke(); app.update()
            assert '空槽' in app.part_detail.get('1.0','end')
            app.part_popup.withdraw()
        app.set_filter('警告'); app.update()
        assert len(app.tree.get_children()) == 1 and app.selected is hosts[1]
        app.set_filter('全部'); app.update()
        app.step_host(-1); app.update()
        assert app.selected is hosts[2]
        app.query.set('notfound'); app.update()
        assert not app.tree.get_children() and app.selected is None
        assert app.rawchoose['values'] == ''
        assert not app.part_tiles and app.asset['序列号'].get()=='未提供'
        app.set_filter('全部'); app.update()
        assert len(app.tree.get_children()) == 3
        assert app.metric_buttons['全部'].cget('style') == 'Selected.Filter.TButton'
        assert app.metric_buttons['故障'].cget('style') == 'Filter.TButton'
        for status, (background, foreground) in SEVERITY.items():
            for tree in (app.alert_tree,):
                assert tree.tag_configure(status)['background'] == background
                assert tree.tag_configure(status)['foreground'] == foreground
        import time
        app.busy=True;app.started_at=time.monotonic();app.completed=0;app.total=0
        app.progress.configure(mode='indeterminate');app.progress.start(35)
        app.q.put(('found',4));app.q.put(('progress',1,4,'demo.zip'));app.poll();app.update()
        assert app.progress.winfo_ismapped() and app.progress.winfo_height() >= 6
        assert app.progress_text.get() and app.stopbtn.winfo_ismapped()
        assert app.completed == 2 and float(app.progress['value']) == 2
        assert '50%' in app.progress_text.get() and '2/4' in app.progress_text.get()
        app.q.put(('done',{'hosts':hosts,'errors':[],'cancelled':True}));app.poll();app.update()
        assert not app.busy and float(app.progress['value']) == 2
        assert '已停止' in app.progress_text.get()
        # Exercise the real background export via the GUI without opening a browser.
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        import app as entry
        result = app.result
        with TemporaryDirectory() as tmp:
            target = Path(tmp)/'硬件巡检报告.html'
            def simulate(data, destination):
                assert data is result and destination.parent == Path(tmp)
                time.sleep(.08)
                target.write_text('mock')
                return target
            with patch.object(entry.filedialog,'askdirectory',return_value=tmp), \
                 patch.object(entry.webbrowser,'open') as open_browser, \
                 patch.object(entry.messagebox,'showinfo'), \
                 patch.dict(app.save.__func__.__globals__,{'export':simulate}):
                app.save()
                assert app.exporting and str(app.progress['mode'])=='indeterminate'
                assert str(app.exportbtn['state'])=='disabled'
                stop=time.monotonic()+5
                while app.exporting and time.monotonic()<stop:
                    app.update(); time.sleep(.02)
                assert not app.exporting and '导出完成' in app.progress_text.get()
                open_browser.assert_called_once_with(target.as_uri())
        # An HDM alarm can use the physical source line rather than the derived DIMM CSV line.
        host=hosts[2]
        host['texts'].update({
            'static/hardware_info.ini':'[Memory Details: 0]\nSocket ID=DIMM A1\nSize=32768 MB\nStatus=Failed\n[Memory Details: 1]\nSocket ID=DIMM A2\nSize=32768 MB\nStatus=Normal\n[Power 1]\nPower Status=Power failure',
            '派生清单（来源static/hardware_info.ini）/mem_info':'slot(col 1), dimm name(col 2), size(col 3), health(col 4)\nMemory0, DIMM A1, 32768 MB, Failed\nMemory1, DIMM A2, 32768 MB, Normal',
            'RAID_Controller_Info.txt':'Physical drives\nID: 0\nFirmware State: Failed',
        })
        del host['texts']['mem_info']
        del host['texts']['psu_info.txt']
        host['disks'][0]['line']=2
        host['findings']=[
            dict(level='当前',component='内存',message='Memory failure',file='static/hardware_info.ini',line=1,evidence='Status=Failed'),
            dict(level='当前',component='硬盘',message='Disk failed',file='RAID_Controller_Info.txt',line=2,evidence='Firmware State: Failed'),
            dict(level='当前',component='电源',message='Power failure',file='static/hardware_info.ini',line=9,evidence='Power Status=Power failure'),
        ]
        classify(host)
        app.part_host=None
        app.tree.selection_set('2')
        app.select()
        for group,name in [('内存','DIMM A1'),('硬盘','Slot 04'),('电源','Power 1')]:
            app.open_hardware(group)
            assert app.part_tiles[0].cget('severity')=='故障'
            if group=='内存':
                assert app.part_tiles[1].cget('severity') is None
                assert '在位' in app.part_tiles[1].cget('text')
            app.part_tiles[0].invoke(); app.update()
            assert app.part_popup.winfo_ismapped() and app.part_popup_heading.get().startswith(name)
            assert '故障' in app.part_status.cget('text')
            app.part_close.invoke(); app.update()
            assert not app.part_popup.winfo_ismapped()
            app.part_tiles[0].invoke(); app.update()
            assert app.part_source.cget('text')=='查看告警原文'
            app.part_source.invoke();app.update()
            assert not app.part_popup.winfo_ismapped()
            assert app.tabs.select()==str(app.raw_page) and app.raw.tag_ranges('source_line')
    finally:
        app.progress.stop()
        for timer in app.tk.splitlist(app.tk.call('after', 'info')):
            app.after_cancel(timer)
        app.destroy()
    print('UI SMOKE OK: selection, warning/fault detail, empty state, layout and colors')


if __name__ == '__main__':
    run()
