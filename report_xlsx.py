"""Write typed-text Office Open XML reports without a runtime dependency."""
from dataclasses import dataclass
from xml.sax.saxutils import escape
import re
from zipfile import ZIP_DEFLATED, ZipFile

MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PKG_REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
CTYPE = 'http://schemas.openxmlformats.org/package/2006/content-types'
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'

# Style 1: editable text with pale blue fill; 2: source text; 3: headings.
@dataclass(frozen=True)
class Cell:
    value: str
    style: int = 0
    formula: str | None = None


STYLES = f'<styleSheet xmlns="{MAIN}">' + (
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="4"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FFE6F2FF"/><bgColor indexed="64"/></patternFill></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FF234A5F"/><bgColor indexed="64"/></patternFill></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="49" fontId="0" fillId="2" borderId="0" xfId="0" applyNumberFormat="1" applyFill="1"/>'
    '<xf numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    '<xf numFmtId="49" fontId="1" fillId="3" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1"/></cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'
)


def _cell(ref, value):
    c = value if isinstance(value, Cell) else Cell(value)
    style = f' s="{c.style}"' if c.style else ''
    if c.formula is not None:
        return f'<c r="{ref}"{style} t="str"><f>{escape(c.formula)}</f><v>{_text(c.value)}</v></c>'
    return f'<c r="{ref}"{style} t="inlineStr"><is><t xml:space="preserve">{_text(c.value)}</t></is></c>'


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
              '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
              + ''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                        for i in range(1, len(sheets)+1)) + '</Types>')
        write(z, '_rels/.rels', f'<Relationships xmlns="{PKG_REL}"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        write(z, 'xl/_rels/workbook.xml.rels', f'<Relationships xmlns="{PKG_REL}">'
              + ''.join(f'<Relationship Id="rId{i}" Type="{REL}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                        for i in range(1, len(sheets)+1))
              + f'<Relationship Id="rId{len(sheets)+1}" Type="{REL}/styles" Target="styles.xml"/></Relationships>')
        write(z, 'xl/styles.xml', STYLES)
        write(z, 'xl/workbook.xml', f'<workbook xmlns="{MAIN}" xmlns:r="{REL}"><bookViews><workbookView/></bookViews><sheets>'
              + ''.join(f'<sheet name="{escape(name, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>'
                        for i, (name, _) in enumerate(sheets, 1)) + '</sheets><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')
        for i, (name, rows) in enumerate(sheets, 1):
            with z.open(f'xl/worksheets/sheet{i}.xml', 'w') as f:
                def emit(s): f.write(s.encode('utf-8'))
                widths = {1:36, 2:30, 3:34}
                if i == 2:
                    widths.update({6:30, 8:34})
                elif i == 3:
                    widths.update({9:30, 14:36})
                prefix = name == '内存序列号补录'
                cross = name == '服务器内存对应表'
                merges = []
                if prefix:
                    count = len(rows[0]) if rows else 1
                    widths = {k: (20, 29, 36)[(k-1)%3] for k in range(1,count+1)}
                    merges = [f'{_column(k)}1:{_column(k+2)}1' for k in range(1,count-1,3)]
                if cross:
                    widths = {k:31 for k in range(1,22)}
                columns = ''.join(f'<col min="{k}" max="{k}" width="{widths.get(k, 21)}" customWidth="1"/>'
                                  for k in (range(1, count+1) if prefix else range(1,22)))
                frozen = 2 if prefix else 1
                emit(XML + f'<worksheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="{frozen}" topLeftCell="A{frozen+1}" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
                     f'<sheetFormatPr defaultColWidth="{31 if cross else 21}" defaultRowHeight="15"/><cols>{columns}</cols><sheetData>')
                for j, row in enumerate(rows, 1):
                    emit(f'<row r="{j}">' + ''.join(
                        _cell(f'{_column(k)}{j}', v)
                        for k,v in enumerate(row, 1)) + '</row>')
                emit('</sheetData>')
                if merges:
                    emit(f'<mergeCells count="{len(merges)}">' + ''.join(f'<mergeCell ref="{m}"/>' for m in merges) + '</mergeCells>')
                emit('</worksheet>')
