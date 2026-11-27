"""Write typed-text Office Open XML reports without a runtime dependency."""
from xml.sax.saxutils import escape
import re
from zipfile import ZIP_DEFLATED, ZipFile

MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PKG_REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
CTYPE = 'http://schemas.openxmlformats.org/package/2006/content-types'
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'

def _column(n):
    s = ''
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s

def _text(value):
    # Escape literal OOXML control-character notation before escaping actual
    # XML-incompatible characters. Keep fields as text, never as formulas.
    value = re.sub(r'_x[0-9a-fA-F]{4}_', lambda m: '_x005F_' + m[0][1:], str(value))
    value = re.sub(r'[\x00-\x08\x0b-\x0d\x0e-\x1f\ud800-\udfff\ufffe\uffff]',
                   lambda m: '_x%04X_' % ord(m[0]), value)
    return escape(value)

def write_workbook(path, sheets):
    def write(z, name, data):
        z.writestr(name, XML + data)
    with ZipFile(path, 'w', compression=ZIP_DEFLATED) as z:
        write(z, '[Content_Types].xml', f'<Types xmlns="{CTYPE}">'
              '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
              '<Default Extension="xml" ContentType="application/xml"/>'
              '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
              + ''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                        for i in range(1, len(sheets)+1)) + '</Types>')
        write(z, '_rels/.rels', f'<Relationships xmlns="{PKG_REL}"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        write(z, 'xl/_rels/workbook.xml.rels', f'<Relationships xmlns="{PKG_REL}">'
              + ''.join(f'<Relationship Id="rId{i}" Type="{REL}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                        for i in range(1, len(sheets)+1)) + '</Relationships>')
        write(z, 'xl/workbook.xml', f'<workbook xmlns="{MAIN}" xmlns:r="{REL}"><bookViews><workbookView/></bookViews><sheets>'
              + ''.join(f'<sheet name="{escape(name, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>'
                        for i, (name, _) in enumerate(sheets, 1)) + '</sheets></workbook>')
        for i, (_, rows) in enumerate(sheets, 1):
            with z.open(f'xl/worksheets/sheet{i}.xml', 'w') as f:
                def emit(s): f.write(s.encode('utf-8'))
                widths = {1:36, 2:30, 3:34}
                if i == 2:
                    widths.update({6:30, 8:34})
                elif i == 3:
                    widths.update({9:30, 14:36})
                columns = ''.join(f'<col min="{k}" max="{k}" width="{widths.get(k, 21)}" customWidth="1"/>'
                                  for k in range(1, 22))
                emit(XML + f'<worksheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
                     f'<cols>{columns}</cols><sheetData>')
                for j, row in enumerate(rows, 1):
                    emit(f'<row r="{j}">' + ''.join(
                        f'<c r="{_column(k)}{j}" t="inlineStr"><is><t xml:space="preserve">{_text(v)}</t></is></c>'
                        for k,v in enumerate(row, 1)) + '</row>')
                emit('</sheetData></worksheet>')
