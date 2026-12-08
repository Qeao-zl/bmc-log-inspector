"""Memory serial cross-reference and editable prefix worksheet."""
from report_xlsx import Cell, _column

CROSS = '服务器内存对应表'
ENTRY = '内存序列号补录'
ENTRY_HEADERS = ('手填前缀', '日志内存序列号', '完整序列号')

def serial_sheets(groups):
    """One server per column in the map and per three-column block in the entry sheet."""
    groups = list(groups)
    if not groups:
        empty = [['未取得服务器和内存清单']]
        return [(CROSS, empty), (ENTRY, empty)]
    height = max(len(dimms) for _, _, _, dimms in groups)
    matrix = [[] for _ in range(height+1)]
    detail = [[] for _ in range(height+2)]
    for idx, (sn, model, ip, dimms) in enumerate(groups):
        title = sn or '未识别'
        matrix[0].append(Cell(title, style=3))
        detail[0].extend(['', '', Cell(title, style=3)])
        detail[1].extend(Cell(label, style=3) for label in ENTRY_HEADERS)
        a,b,c = (_column(idx*3+offset) for offset in (1,2,3))
        for j in range(height):
            if j >= len(dimms):
                matrix[j+1].append('')
                detail[j+2].extend(['','',''])
                continue
            resolved = dimms[j].get('sn') or ''
            raw = dimms[j].get('raw sn', resolved)
            n = j+3
            # The validated complete ID is materialized as text; a manual prefix still overrides it.
            value = f'IF(AND({a}{n}="",EXACT({b}{n},"{raw}")),"{resolved}",{a}{n}&{b}{n})' if raw != resolved else f'{a}{n}&{b}{n}'
            detail[j+2].extend([Cell('', style=1), Cell(raw, style=2),
                                Cell(resolved, formula=f'IF({b}{n}="","",{value})')])
            matrix[j+1].append(Cell(resolved, formula=f'IF(\'{ENTRY}\'!{c}{n}="","",\'{ENTRY}\'!{c}{n})'))
    return [(CROSS, matrix), (ENTRY, detail)]
