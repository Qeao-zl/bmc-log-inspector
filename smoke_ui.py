"""Synthetic UI regression; no customer logs or desktop screenshots."""
from core import classify
from view import SEVERITY


def run(app_factory=None):
    if app_factory is None:
        from app import App
        app_factory = App
    app = app_factory()
    hosts = []
    for number, level, message in [(10, None, ''), (11, '近期', 'DIMM120 可纠正错误超阈值'), (12, '当前', 'Disk0 FAILED')]:
        host = dict(ip='192.0.2.10', sn=f'DEMO-{number}', model='Demo', vendor='Demo',
                    collected='2026-01-01 10:00:00', time_basis='合成数据', source='demo.zip',
                    history=[], disks=[], texts={'demo.txt': message, 'cpu_info': f'slot(col 1), version(col 2), SN(col 3)\nCpu1, Demo CPU, CPU-{number}', 'mem_info': f'slot(col 1), dimm name(col 2), size(col 3), SN(col 4), health(col 5)\nMemory000, DIMM000, 32768 MB, RAM-{number}, OK\nMemory001, DIMM001, Unknown, NO DIMM, OK'}, components={'CPU': '2个在位'}, findings=[])
        if level:
            host['findings'] = [dict(level=level, component='硬盘' if level == '当前' else 'DIMM120',
                                     message=message, file='demo.txt', line=1, evidence=message)]
        classify(host)
        hosts.append(host)
    try:
        app.result = {'hosts': hosts, 'errors': []}
        app.refresh(); app.update()
        assert app.selected is hosts[2]
        assert len(app.alert_tree.get_children()) == 1
        app.alert_tree.selection_set('0'); app.show_finding(); app.update()
        assert 'Disk0 FAILED' in app.summary.get('1.0', 'end')
        for size in ('1080x700', '1440x900', '1600x900', '1080x700'):
            app.geometry(size); app.update()
            assert app.list_panel.winfo_width() >= 300
            assert app.detail_panel.winfo_width() >= 560
            assert app.tree.winfo_ismapped()
        for index, host in enumerate(hosts):
            app.host_picker.current(index); app.choose_host(); app.update()
            assert app.selected is host
            assert app.tree.set(str(index),'sn') == host['sn']
            assert f'CPU-{index+10}' in app.cpu.get('1.0','end')
            assert f'RAM-{index+10}' in app.memory.get('1.0','end')
            assert '空槽位' in app.memory.get('1.0','end')
            assert host['ip'] in app.device_heading.cget('text')
            assert host['sn'] in app.info.get('1.0', 'end') and host['sn'] in app.identity.get()
        app.set_filter('警告'); app.update()
        assert len(app.tree.get_children()) == 1 and app.selected is hosts[1]
        assert '未见当前异常' not in app.summary.get('1.0', 'end')
        app.step_host(1); app.update()
        assert app.selected is hosts[2] and app.filter.get() == '全部'
        app.query.set('notfound'); app.update()
        assert not app.tree.get_children() and app.selected is None
        assert app.rawchoose['values'] == ''
        assert '没有符合条件' in app.cpu.get('1.0','end')
        assert '没有符合条件' in app.memory.get('1.0','end')
        app.set_filter('全部'); app.update()
        assert len(app.tree.get_children()) == 3
        assert app.metric_buttons['全部'].cget('style') == 'Selected.Filter.TButton'
        assert app.metric_buttons['故障'].cget('style') == 'Filter.TButton'
        assert app.tree['displaycolumns'][0] == 'status'
        for status, (background, foreground) in SEVERITY.items():
            for tree in (app.tree, app.alert_tree):
                assert tree.tag_configure(status)['background'] == background
                assert tree.tag_configure(status)['foreground'] == foreground
        import time
        app.busy=True;app.started_at=time.monotonic();app.completed=0;app.total=0
        app.progress.configure(mode='indeterminate');app.progress.start(35)
        app.q.put(('found',4));app.q.put(('progress',1,4,'demo.zip'));app.poll();app.update()
        assert app.progress.winfo_ismapped() and app.progress.winfo_height() >= 18
        assert app.progress.winfo_rooty() < app.tree.winfo_rooty()
        assert app.completed == 2 and float(app.progress['value']) == 2
        assert '50%' in app.progress_text.get() and '2/4' in app.progress_text.get()
        app.q.put(('done',{'hosts':hosts,'errors':[],'cancelled':True}));app.poll();app.update()
        assert not app.busy and float(app.progress['value']) == 2
        assert '已停止' in app.progress_text.get()
    finally:
        for timer in app.tk.call('after', 'info'):
            app.after_cancel(timer)
        app.destroy()
    print('UI SMOKE OK: selection, warning/fault detail, empty state, layout and colors')


if __name__ == '__main__':
    run()
