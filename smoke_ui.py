from app import App

h = {
    'ip': '10.0.0.10', 'sn': 'DEMO0000000000000001', 'model': 'PR210K', 'vendor': 'DemoVendor',
    'ip_source': 'BMC网口配置', 'sn_source': 'FRU',
    'collected': '2026-01-01 10:00:00', 'time_basis': '合成数据',
    'source': 'demo.zip', 'status': '需复核',
    'findings': [dict(level='近期', component='DIMM120',
                      message='DIMM120 内存可纠正错误超阈值，3条记录；2026-01-01 09:00:00 至 2026-01-01 09:30:00',
                      file='fdm_output', line=1, evidence='demo evidence')],
    'history': [],
    'components': {'CPU': '2个在位', '内存': '16个在位', '电源': '2个在位', '风扇': '4个在位', '存储': '3盘 / 1卷'},
    'texts': {'dump_info/fdm_output': '2026-01-01 09:00:00 UTC: demo event'},
    'disks': [{'controller': '0', 'Device Name': 'Disk0', 'Model': 'DEMO SSD', 'Capacity': '960 GB',
               'Serial Number': 'DEMO0000000001', 'Firmware Version': '1.0', 'Health Status': 'Normal',
               'Firmware State': 'ONLINE', '阵列': 'VD 0 / RAID1 / Optimal', 'Power-On Hours': '100',
               'Remnant Media Wearout': '99%', 'Media Error Count': '0', 'Prefail Error Count': '0'}],
}

app = App()
app.result = {'hosts': [h], 'errors': []}
app.refresh(); app.tree.selection_set('0'); app.select(); app.update()
assert len(app.tree.get_children()) == 1
assert 'DIMM120' in app.summary.get('1.0', 'end')
app.query.set('notfound'); app.update(); assert len(app.tree.get_children()) == 0
app.query.set('10.0.0.10'); app.update(); assert len(app.tree.get_children()) == 1
app.tree.selection_set('0'); app.select(); app.update()
app.destroy()
print('UI SMOKE OK')
