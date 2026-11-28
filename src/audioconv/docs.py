# -*- coding: utf-8 -*-
"""文档真提取 + 重排版转换。

段落模型 (dict):
    {'text': str, 'level': int(0=正文, 1..3=标题), 'bold': bool,
     'list': bool, 'table': list[list[str]] | None, 'mono': bool(可选)}

所有转换均为"文字型"输出: PDF 用 pymupdf 内置 CJK/等宽字体逐行排字,
绝不把页面渲染成图片粘贴。docx->pdf 可选走 Word COM 高保真路径,
任何异常都回退纯 Python (paras_to_pdf), 回退输出仍是可提取文字的 PDF。
"""
import csv
import html as _html
import os
import re
import statistics
import subprocess
from html.parser import HTMLParser

import pymupdf as fitz

__all__ = [
    'DocError', 'DOC_EXTS', 'write_docx', 'paras_to_txt', 'paras_to_md',
    'paras_to_html', 'paras_to_pdf', 'docx_paragraphs', 'pdf_paragraphs',
    'xlsx_rows', 'convert_doc',
]


class DocError(Exception):
    """文档转换错误 (不支持的组合 / 解析失败 / COM 失败)。"""


# ---------------------------------------------------------------- 基础工具

def _ensure_dir(dst):
    d = os.path.dirname(os.path.abspath(dst))
    if d:
        os.makedirs(d, exist_ok=True)


def _norm_para(p):
    return {
        'text': p.get('text', '') or '',
        'level': int(p.get('level', 0) or 0),
        'bold': bool(p.get('bold', False)),
        'list': bool(p.get('list', False)),
        'table': p.get('table'),
        'mono': bool(p.get('mono', False)),
    }


def _is_cjk(ch):
    o = ord(ch)
    return (0x2E80 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF
            or 0x3000 <= o <= 0x303F or 0xFF00 <= o <= 0xFFEF
            or 0x20000 <= o <= 0x2FA1F)


# ---------------------------------------------------------------- docx 写

def _set_run_font(run, ascii_font, east_font, size=None, bold=None, mono=False):
    from docx.shared import Pt
    from docx.oxml.ns import qn
    run.font.name = ascii_font
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn('w:rFonts'))
    if rfonts is None:
        rfonts = rpr.makeelement(qn('w:rFonts'), {})
        rpr.append(rfonts)
    rfonts.set(qn('w:ascii'), ascii_font)
    rfonts.set(qn('w:hAnsi'), ascii_font)
    rfonts.set(qn('w:eastAsia'), east_font)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if mono:
        run.font.cs = ascii_font


def write_docx(paras, dst):
    """段落模型 -> docx。mono 段: Consolas 9pt、零段距、'\\n' 用 add_break。"""
    import docx
    from docx.shared import Pt
    _ensure_dir(dst)
    doc = docx.Document()
    for raw in paras:
        p = _norm_para(raw)
        if p['table']:
            rows = [[str(c) if c is not None else '' for c in r]
                    for r in p['table']]
            nrows = len(rows)
            ncols = max((len(r) for r in rows), default=1) or 1
            t = doc.add_table(rows=nrows, cols=ncols)
            try:
                t.style = 'Table Grid'
            except Exception:
                pass
            for i, r in enumerate(rows):
                for j in range(ncols):
                    cell = t.cell(i, j)
                    txt = r[j] if j < len(r) else ''
                    cell.text = txt
                    for pp in cell.paragraphs:
                        for run in pp.runs:
                            _set_run_font(run, 'Calibri', '宋体', size=10)
            continue
        text = p['text']
        if p['mono']:
            para = doc.add_paragraph()
            pf = para.paragraph_format
            pf.space_before = Pt(0)
            pf.space_after = Pt(0)
            pf.line_spacing = 1.0
            run = para.add_run()
            _set_run_font(run, 'Consolas', 'Consolas', size=9, mono=True)
            parts = text.split('\n')
            for k, part in enumerate(parts):
                if k:
                    run.add_break()
                run.add_text(part)
            continue
        level = p['level']
        if level > 0:
            para = doc.add_heading('', level=min(level, 9))
            run = para.add_run(text)
            _set_run_font(run, 'Calibri', '微软雅黑', bold=True)
        else:
            para = doc.add_paragraph()
            run = para.add_run(text)
            _set_run_font(run, 'Calibri', '宋体', size=11,
                          bold=True if p['bold'] else None)
            if p['list']:
                try:
                    para.style = 'List Bullet'
                except Exception:
                    run.text = '• ' + text
    doc.save(dst)


# ---------------------------------------------------------------- 文本型写

def _table_txt(rows):
    return '\n'.join('\t'.join(str(c) for c in r) for r in rows)


def paras_to_txt(paras):
    out = []
    for raw in paras:
        p = _norm_para(raw)
        if p['table']:
            out.append(_table_txt(p['table']))
        elif p['text']:
            out.append(p['text'])
    return '\n\n'.join(out) + ('\n' if out else '')


def _table_md(rows):
    rows = [[str(c) for c in r] for r in rows]
    if not rows:
        return ''
    ncols = max(len(r) for r in rows)
    rows = [r + [''] * (ncols - len(r)) for r in rows]
    lines = ['| ' + ' | '.join(rows[0]) + ' |',
             '|' + '|'.join([' --- '] * ncols) + '|']
    for r in rows[1:]:
        lines.append('| ' + ' | '.join(r) + ' |')
    return '\n'.join(lines)


def paras_to_md(paras):
    out = []
    for raw in paras:
        p = _norm_para(raw)
        if p['table']:
            out.append(_table_md(p['table']))
            continue
        text = p['text']
        if not text:
            continue
        if p['mono']:
            out.append('```\n' + text + '\n```')
        elif p['level'] > 0:
            out.append('#' * min(p['level'], 6) + ' ' + text)
        elif p['list']:
            out.append('- ' + text)
        elif p['bold']:
            out.append('**' + text + '**')
        else:
            out.append(text)
    return '\n\n'.join(out) + ('\n' if out else '')


def _table_html(rows):
    parts = ['<table border="1" cellspacing="0" cellpadding="4">']
    for r in rows:
        parts.append('<tr>' + ''.join(
            '<td>%s</td>' % _html.escape(str(c)) for c in r) + '</tr>')
    parts.append('</table>')
    return ''.join(parts)


def paras_to_html(paras):
    parts = ['<!DOCTYPE html><html><head><meta charset="utf-8">'
             '<style>body{font-family:sans-serif;margin:2em}'
             'pre{font-family:Consolas,monospace;font-size:9pt;'
             'background:#f5f5f5;padding:8px}'
             'table{border-collapse:collapse}'
             'td,th{border:1px solid #888;padding:4px}</style></head><body>']
    for raw in paras:
        p = _norm_para(raw)
        if p['table']:
            parts.append(_table_html(p['table']))
            continue
        text = p['text']
        if not text:
            continue
        esc = _html.escape(text)
        if p['mono']:
            parts.append('<pre>%s</pre>' % esc)
        elif p['level'] > 0:
            lv = min(p['level'], 3)
            parts.append('<h%d>%s</h%d>' % (lv, esc, lv))
        elif p['list']:
            parts.append('<ul><li>%s</li></ul>' % esc)
        elif p['bold']:
            parts.append('<p><b>%s</b></p>' % esc)
        else:
            parts.append('<p>%s</p>' % esc)
    parts.append('</body></html>')
    return '\n'.join(parts) + '\n'


# ---------------------------------------------------------------- PDF 写

_PDF_SIZE = {0: 11.0, 1: 18.0, 2: 15.0, 3: 13.0}
_MONO_SIZE = 9.0
_MARGIN = 50.0
_WIDTH_CACHE = {}


def _char_w(ch, fontname, size):
    key = (fontname, size, ch)
    w = _WIDTH_CACHE.get(key)
    if w is None:
        w = fitz.get_text_length(ch, fontname=fontname, fontsize=size)
        _WIDTH_CACHE[key] = w
    return w


def _text_w(text, fontname, size):
    return sum(_char_w(c, fontname, size) for c in text)


def _wrap(text, fontname, size, width):
    """按宽度折行: CJK 逐字可断, 拉丁按词断。保留显式 '\\n'。"""
    lines = []
    token_re = re.compile(
        r'[\u2E80-\u9FFF\uF900-\uFAFF\u3000-\u303F\uFF00-\uFFEF]'
        r'|[^\s\u2E80-\u9FFF\uF900-\uFAFF\u3000-\u303F\uFF00-\uFFEF]+'
        r'|\s+')
    for raw in text.split('\n'):
        if not raw:
            lines.append('')
            continue
        cur = ''
        cur_w = 0.0
        for tok in token_re.findall(raw):
            tw = _text_w(tok, fontname, size)
            if cur and cur_w + tw > width:
                lines.append(cur.rstrip(' '))
                cur = '' if tok.isspace() else tok
                cur_w = 0.0 if tok.isspace() else tw
            else:
                if not cur and tok.isspace():
                    continue
                cur += tok
                cur_w += tw
        lines.append(cur.rstrip(' '))
    return lines or ['']


def _mono_font(text):
    try:
        text.encode('latin-1')
        return 'cour'
    except UnicodeEncodeError:
        return 'china-s'


class _PdfWriter:
    def __init__(self):
        self.doc = fitz.open()
        self.page = None
        self.y = _MARGIN
        self.pw = 595.0
        self.ph = 842.0
        self._new_page()

    def _new_page(self):
        self.page = self.doc.new_page(width=self.pw, height=self.ph)
        self.y = _MARGIN

    def _ensure(self, h):
        if self.y + h > self.ph - _MARGIN:
            self._new_page()

    def text_para(self, text, size, fontname, bold=False,
                  before=0.0, after=0.0):
        lh = size * 1.45
        self.y += before
        for line in _wrap(text, fontname, size, self.pw - 2 * _MARGIN):
            self._ensure(lh)
            if line:
                self.page.insert_text(
                    (_MARGIN, self.y + size),
                    line, fontname=fontname, fontsize=size,
                    render_mode=2 if bold else 0,
                    border_width=0.3 if bold else None,
                    color=(0, 0, 0))
            self.y += lh
        self.y += after

    def table(self, rows, size=10.0):
        rows = [[str(c) if c is not None else '' for c in r] for r in rows]
        if not rows:
            return
        ncols = max(len(r) for r in rows)
        rows = [r + [''] * (ncols - len(r)) for r in rows]
        pad = 4.0
        avail = self.pw - 2 * _MARGIN
        # 列宽: 按各列最长内容比例分配
        weights = []
        for j in range(ncols):
            wmax = max(_text_w(r[j], 'china-s', size) for r in rows)
            weights.append(max(wmax + 2 * pad, size * 3))
        total = sum(weights)
        colw = [avail * w / total for w in weights]
        lh = size * 1.45
        self.y += size * 0.35
        for r in rows:
            cell_lines = [_wrap(r[j], 'china-s', size, colw[j] - 2 * pad)
                          for j in range(ncols)]
            rh = max(len(ls) for ls in cell_lines) * lh + 2 * pad
            self._ensure(rh)
            x = _MARGIN
            for j in range(ncols):
                rect = fitz.Rect(x, self.y, x + colw[j], self.y + rh)
                self.page.draw_rect(rect, color=(0, 0, 0), width=0.6)
                ty = self.y + pad
                for line in cell_lines[j]:
                    if line:
                        self.page.insert_text(
                            (x + pad, ty + size), line,
                            fontname='china-s', fontsize=size,
                            color=(0, 0, 0))
                    ty += lh
                x += colw[j]
            self.y += rh
        self.y += size * 0.35

    def save(self, dst):
        _ensure_dir(dst)
        self.doc.save(dst, garbage=3, deflate=True)
        self.doc.close()


def paras_to_pdf(paras, dst):
    """段落模型 -> 文字型 PDF (pymupdf 内置 CJK 字体, 自动换页)。"""
    w = _PdfWriter()
    for raw in paras:
        p = _norm_para(raw)
        if p['table']:
            w.table(p['table'])
            continue
        if not p['text']:
            continue
        if p['mono']:
            fn = _mono_font(p['text'])
            w.text_para(p['text'], _MONO_SIZE, fn,
                        before=2.0, after=2.0)
        elif p['level'] > 0:
            size = _PDF_SIZE.get(min(p['level'], 3), 13.0)
            w.text_para(p['text'], size, 'china-s', bold=True,
                        before=size * 0.6, after=size * 0.35)
        else:
            size = _PDF_SIZE[0]
            w.text_para(p['text'], size, 'china-s', bold=p['bold'],
                        before=size * 0.35, after=size * 0.35)
    w.save(dst)


# ---------------------------------------------------------------- docx 读

def docx_paragraphs(path):
    """docx -> 段落模型 (按 body 顺序保留段落/表格交错)。"""
    import docx
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    try:
        doc = docx.Document(path)
    except Exception as e:
        raise DocError('无法读取 docx: %s (%s)' % (path, e))
    out = []
    for child in doc.element.body.iterchildren():
        if child.tag == qn('w:p'):
            p = Paragraph(child, doc)
            style = (p.style.name or '') if p.style is not None else ''
            m = re.search(r'(?:Heading|标题)\s*(\d)', style)
            level = int(m.group(1)) if m else 0
            if level > 3:
                level = 3
            bold = any(r.bold for r in p.runs if r.bold is not None)
            is_list = ('List' in style or '列表' in style
                       or child.find(qn('w:pPr')) is not None
                       and child.find(qn('w:pPr')).find(qn('w:numPr'))
                       is not None)
            text = p.text
            if not text and not is_list:
                continue
            out.append({'text': text, 'level': level, 'bold': bool(bold),
                        'list': bool(is_list), 'table': None, 'mono': False})
        elif child.tag == qn('w:tbl'):
            t = Table(child, doc)
            rows = [[c.text for c in r.cells] for r in t.rows]
            if rows:
                out.append({'text': '', 'level': 0, 'bold': False,
                            'list': False, 'table': rows, 'mono': False})
    return out


# ---------------------------------------------------------------- PDF 读

_MONO_NAMES = ('consolas', 'courier', 'mono', 'menlo')


def _span_mono(span):
    if span.get('flags', 0) & 8:
        return True
    name = (span.get('font', '') or '').lower()
    return any(k in name for k in _MONO_NAMES)


def _pdf_visual_lines(page):
    """视觉行重组: 过滤旋转/出界 span, 按 y 中心聚行, 行内按 x 排序补空格。

    返回 [{'y','text','mono','size','bold'}] (按 y 升序)。
    """
    pr = page.rect
    spans = []
    try:
        dd = page.get_text('dict')
    except Exception:
        return []
    for b in dd.get('blocks', []):
        if b.get('type') != 0:
            continue
        for line in b.get('lines', []):
            d = line.get('dir', (1, 0))
            if abs(d[0] - 1) > 1e-6 or abs(d[1]) > 1e-6:
                continue  # 旋转行 (水印等)
            for s in line.get('spans', []):
                txt = s.get('text', '')
                if not txt or not txt.strip():
                    continue
                bb = fitz.Rect(s['bbox'])
                if bb.is_empty or (bb & pr).is_empty:
                    continue  # 出界 span
                if bb.x0 < pr.x0 - 1 or bb.y0 < pr.y0 - 1 \
                        or bb.x1 > pr.x1 + 1 or bb.y1 > pr.y1 + 1:
                    continue
                spans.append({
                    'yc': (bb.y0 + bb.y1) / 2.0,
                    'y0': bb.y0, 'x0': bb.x0, 'x1': bb.x1,
                    'text': txt, 'size': s.get('size', 10.0),
                    'mono': _span_mono(s),
                    'bold': bool(s.get('flags', 0) & 16)
                    or 'bold' in (s.get('font', '') or '').lower(),
                })
    if not spans:
        return []
    spans.sort(key=lambda s: (s['yc'], s['x0']))
    groups = []
    cur = [spans[0]]
    ref = spans[0]['yc']
    for s in spans[1:]:
        tol = max(2.0, s['size'] * 0.6)
        if abs(s['yc'] - ref) <= tol:
            cur.append(s)
            ref = sum(x['yc'] for x in cur) / len(cur)
        else:
            groups.append(cur)
            cur = [s]
            ref = s['yc']
    groups.append(cur)
    lines = []
    for g in groups:
        g.sort(key=lambda s: s['x0'])
        text = g[0]['text']
        prev = g[0]
        for s in g[1:]:
            gap = s['x0'] - prev['x1']
            avg = (prev['x1'] - prev['x0']) / max(1, len(prev['text']))
            if gap > max(1.0, 0.3 * avg) \
                    and not text.endswith(' ') and not s['text'].startswith(' '):
                text += ' '
            text += s['text']
            prev = s
        lines.append({
            'y': min(s['y0'] for s in g),
            'x0': min(s['x0'] for s in g),
            'x1': max(s['x1'] for s in g),
            'text': text.strip(),
            'mono': all(s['mono'] for s in g),
            'size': max(s['size'] for s in g),
            'bold': any(s['bold'] for s in g),
        })
    lines.sort(key=lambda l: l['y'])
    return [l for l in lines if l['text']]


def _pdf_tables(page):
    """真表格: ncols>=2 且 nrows>=2 (单列代码外框不算)。"""
    out = []
    try:
        tabs = page.find_tables()
    except Exception:
        return out
    for t in getattr(tabs, 'tables', []) or []:
        try:
            nrows = t.row_count
            ncols = t.col_count
        except Exception:
            continue
        if ncols < 2 or nrows < 2:
            continue
        try:
            rows = t.extract()
        except Exception:
            continue
        rows = [[('' if c is None else str(c)).replace('\n', ' ').strip()
                 for c in r] for r in rows if r]
        if len(rows) >= 2 and rows and len(rows[0]) >= 2:
            out.append({'bbox': fitz.Rect(t.bbox), 'rows': rows})
    return out


def _join_prose(a, b):
    if not a:
        return b
    if _is_cjk(a[-1]) and _is_cjk(b[0]):
        return a + b
    return a + ' ' + b


def pdf_paragraphs(path):
    """PDF -> 段落模型: 视觉行重组 + 真表格识别, 按 y 保证阅读顺序。"""
    try:
        doc = fitz.open(path)
    except Exception as e:
        raise DocError('无法读取 PDF: %s (%s)' % (path, e))
    items = []
    try:
        for page in doc:
            tables = _pdf_tables(page)
            lines = _pdf_visual_lines(page)
            # 剔除落在真表格区域内的行 (y 带 + 横向重叠双重确认)
            kept = []
            for l in lines:
                inside = False
                for t in tables:
                    bb = t['bbox'] + (-2, -2, 2, 2)
                    if bb.y0 <= l['y'] <= bb.y1 \
                            and l['x1'] > bb.x0 and l['x0'] < bb.x1:
                        inside = True
                        break
                if not inside:
                    kept.append(l)
            for t in tables:
                items.append({'y': t['bbox'].y0,
                              'para': {'text': '', 'level': 0, 'bold': False,
                                       'list': False, 'table': t['rows'],
                                       'mono': False}})
            # 散文/代码行分段
            prose = [l for l in kept if not l['mono']]
            body_size = statistics.median(
                [l['size'] for l in prose]) if prose else 11.0
            cur_mono = []
            cur_prose = []

            def flush_mono():
                if cur_mono:
                    items.append({
                        'y': cur_mono[0]['y'],
                        'para': {'text': '\n'.join(l['text'] for l in cur_mono),
                                 'level': 0, 'bold': False, 'list': False,
                                 'table': None, 'mono': True}})
                    cur_mono.clear()

            def flush_prose():
                if cur_prose:
                    text = cur_prose[0]['text']
                    for l in cur_prose[1:]:
                        text = _join_prose(text, l['text'])
                    size = max(l['size'] for l in cur_prose)
                    ratio = size / body_size if body_size else 1.0
                    if ratio >= 1.5:
                        level = 1
                    elif ratio >= 1.25:
                        level = 2
                    elif ratio >= 1.1:
                        level = 3
                    else:
                        level = 0
                    bold = any(l['bold'] for l in cur_prose)
                    is_list = bool(re.match(r'^[-•·*]\s', text))
                    if is_list:
                        text = re.sub(r'^[-•·*]\s+', '', text)
                    items.append({
                        'y': cur_prose[0]['y'],
                        'para': {'text': text, 'level': level,
                                 'bold': bool(bold), 'list': is_list,
                                 'table': None, 'mono': False}})
                    cur_prose.clear()

            prev = None
            for l in kept:
                if l['mono']:
                    flush_prose()
                    if prev is not None and prev['mono'] \
                            and l['y'] - prev['y'] > prev['size'] * 2.2:
                        flush_mono()
                    cur_mono.append(l)
                else:
                    flush_mono()
                    if prev is not None and not prev['mono']:
                        gap = l['y'] - prev['y']
                        big = max(prev['size'], l['size'])
                        if gap > big * 1.7 or abs(l['size'] - prev['size']) > 0.6:
                            flush_prose()
                    cur_prose.append(l)
                prev = l
            flush_mono()
            flush_prose()
    finally:
        doc.close()
    items.sort(key=lambda it: it['y'])
    return [it['para'] for it in items]


# ---------------------------------------------------------------- xlsx

def xlsx_rows(path):
    """openpyxl 读首表 -> list[list[str]]。"""
    import openpyxl
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as e:
        raise DocError('无法读取 xlsx: %s (%s)' % (path, e))
    try:
        ws = wb.worksheets[0]
        rows = []
        for row in ws.iter_rows(values_only=True):
            rows.append(['' if c is None else str(c) for c in row])
        return rows
    finally:
        wb.close()


def _rows_to_xlsx(rows, dst):
    import openpyxl
    _ensure_dir(dst)
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in rows:
        ws.append([str(c) if c is not None else '' for c in r])
    wb.save(dst)


def _rows_to_csv(rows, dst):
    _ensure_dir(dst)
    with open(dst, 'w', encoding='utf-8-sig', newline='') as f:
        csv.writer(f).writerows(rows)


# ---------------------------------------------------------------- 源解析

def _txt_paragraphs(path):
    try:
        text = open(path, encoding='utf-8-sig', errors='replace').read()
    except Exception as e:
        raise DocError('无法读取 txt: %s (%s)' % (path, e))
    lines = [l.rstrip() for l in text.splitlines()]
    out = []
    first = True
    for l in lines:
        if not l.strip():
            continue
        if first:
            first = False
            if len(l.strip()) <= 40:
                out.append({'text': l.strip(), 'level': 1, 'bold': False,
                            'list': False, 'table': None, 'mono': False})
                continue
        is_list = bool(re.match(r'^\s*[-•*]\s+', l))
        out.append({'text': re.sub(r'^\s*[-•*]\s+', '', l).strip(),
                    'level': 0, 'bold': False, 'list': is_list,
                    'table': None, 'mono': False})
    return out


def _md_paragraphs(path):
    try:
        text = open(path, encoding='utf-8-sig', errors='replace').read()
    except Exception as e:
        raise DocError('无法读取 md: %s (%s)' % (path, e))
    out = []
    buf = []
    mono = None

    def flush_buf():
        if buf:
            out.append({'text': '\n'.join(buf), 'level': 0, 'bold': False,
                        'list': False, 'table': None, 'mono': False})
            buf.clear()

    for line in text.splitlines():
        if mono is not None:
            if line.strip().startswith('```'):
                out.append({'text': '\n'.join(mono), 'level': 0,
                            'bold': False, 'list': False, 'table': None,
                            'mono': True})
                mono = None
            else:
                mono.append(line)
            continue
        s = line.strip()
        if s.startswith('```'):
            flush_buf()
            mono = []
            continue
        if not s:
            flush_buf()
            continue
        m = re.match(r'^(#{1,6})\s+(.*)$', s)
        if m:
            flush_buf()
            out.append({'text': m.group(2).strip(),
                        'level': min(len(m.group(1)), 3), 'bold': False,
                        'list': False, 'table': None, 'mono': False})
            continue
        m = re.match(r'^[-*+]\s+(.*)$', s)
        if m:
            flush_buf()
            out.append({'text': m.group(1).strip(), 'level': 0,
                        'bold': False, 'list': True, 'table': None,
                        'mono': False})
            continue
        buf.append(s)
    if mono is not None:
        out.append({'text': '\n'.join(mono), 'level': 0, 'bold': False,
                    'list': False, 'table': None, 'mono': True})
    flush_buf()
    return out


class _HtmlParas(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.buf = []
        self.kind = None          # 'p' / 'h1'..'h3' / 'li' / 'pre'
        self.table = None
        self.row = None
        self.cell = None
        self.skip = 0

    def _flush(self):
        if self.kind and self.buf:
            text = ''.join(self.buf).strip()
            if text:
                level = int(self.kind[1]) if self.kind.startswith('h') else 0
                self.out.append({
                    'text': text, 'level': level, 'bold': False,
                    'list': self.kind == 'li', 'table': None,
                    'mono': self.kind == 'pre'})
        self.buf = []
        self.kind = None

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.skip += 1
        elif tag in ('h1', 'h2', 'h3', 'p', 'li', 'pre', 'div'):
            self._flush()
            self.kind = tag if tag != 'div' else 'p'
        elif tag == 'br':
            self.buf.append('\n')
        elif tag == 'table':
            self._flush()
            self.table = []
        elif tag == 'tr' and self.table is not None:
            self.row = []
        elif tag in ('td', 'th') and self.row is not None:
            self.cell = []

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.skip = max(0, self.skip - 1)
        elif tag in ('td', 'th') and self.cell is not None:
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            if self.table is not None:
                self.table.append(self.row)
            self.row = None
        elif tag == 'table' and self.table is not None:
            if self.table:
                self.out.append({'text': '', 'level': 0, 'bold': False,
                                 'list': False, 'table': self.table,
                                 'mono': False})
            self.table = None
        elif tag in ('h1', 'h2', 'h3', 'p', 'li', 'pre', 'div'):
            self._flush()

    def handle_data(self, data):
        if self.skip:
            return
        if self.cell is not None:
            self.cell.append(data)
        elif self.kind:
            self.buf.append(data)

    def close(self):
        super().close()
        self._flush()


def _html_paragraphs(path):
    try:
        text = open(path, encoding='utf-8', errors='replace').read()
    except Exception as e:
        raise DocError('无法读取 html: %s (%s)' % (path, e))
    p = _HtmlParas()
    try:
        p.feed(text)
        p.close()
    except Exception as e:
        raise DocError('html 解析失败: %s' % e)
    return p.out


def _csv_rows(path):
    try:
        with open(path, encoding='utf-8-sig', newline='') as f:
            return [r for r in csv.reader(f)]
    except Exception as e:
        raise DocError('无法读取 csv: %s (%s)' % (path, e))


# ---------------------------------------------------------------- Word COM

def _office_subprocess(prog, src, dst, fmt):
    """可选高保真路径: cscript 驱动 Word COM。失败抛 DocError。"""
    src = os.path.abspath(src)
    dst = os.path.abspath(dst)
    _ensure_dir(dst)
    if prog != 'Word':
        raise DocError('不支持的 Office 程序: %s' % prog)
    if fmt == 'pdf':
        save = 'doc.ExportAsFixedFormat "%s", 17' % dst.replace('"', '""')
    elif fmt == 'docx':
        save = 'doc.SaveAs2 "%s", 16' % dst.replace('"', '""')
    else:
        raise DocError('不支持的 COM 输出格式: %s' % fmt)
    vbs = '\n'.join([
        'On Error Resume Next',
        'Set app = CreateObject("%s.Application")' % prog,
        'If Err.Number <> 0 Then',
        '  WScript.Echo "ERR create: " & Err.Description',
        '  WScript.Quit 1',
        'End If',
        'app.Visible = False',
        'app.DisplayAlerts = 0',
        'Set doc = app.Documents.Open("%s", False, True)' % src.replace('"', '""'),
        'If Err.Number <> 0 Then',
        '  WScript.Echo "ERR open: " & Err.Description',
        '  app.Quit',
        '  WScript.Quit 1',
        'End If',
        save,
        'If Err.Number <> 0 Then',
        '  WScript.Echo "ERR save: " & Err.Description',
        '  doc.Close False',
        '  app.Quit',
        '  WScript.Quit 1',
        'End If',
        'doc.Close False',
        'app.Quit',
        'If Err.Number <> 0 Then',
        '  WScript.Echo "ERR quit: " & Err.Description',
        '  WScript.Quit 1',
        'End If',
        'WScript.Echo "OK"',
    ]) + '\n'
    vbs_path = dst + '.vbs'
    with open(vbs_path, 'w', encoding='mbcs') as f:
        f.write(vbs)
    try:
        r = subprocess.run(['cscript', '//nologo', vbs_path],
                           capture_output=True, timeout=600,
                           creationflags=0x08000000)
        out = (r.stdout or b'').decode('mbcs', 'replace').strip()
        if r.returncode != 0 or not out.endswith('OK'):
            raise DocError('Word COM 失败: %s %s' % (out, (r.stderr or b'')[:200]))
        if not os.path.exists(dst) or os.path.getsize(dst) == 0:
            raise DocError('Word COM 未生成输出: %s' % dst)
    finally:
        try:
            os.remove(vbs_path)
        except OSError:
            pass


# ---------------------------------------------------------------- 总入口

_MATRIX = {
    'pdf': {'docx', 'txt', 'md', 'html'},
    'docx': {'txt', 'md', 'html', 'pdf'},
    'txt': {'docx', 'pdf', 'md', 'html'},
    'md': {'docx', 'txt', 'html', 'pdf'},
    'csv': {'xlsx', 'html'},
    'xlsx': {'csv'},
    'html': {'txt', 'docx', 'md'},
}

#: 支持的源扩展名 (小写带点), 供 converter/gui 判定文档类型。
DOC_EXTS = frozenset('.' + k for k in _MATRIX)


def convert_doc(src, dst, out_fmt):
    """按 src 扩展名分派转换; 不支持组合抛 DocError。"""
    if not os.path.exists(src):
        raise DocError('源文件不存在: %s' % src)
    ext = os.path.splitext(src)[1].lower().lstrip('.')
    fmt = (out_fmt or '').lower().lstrip('.')
    if ext not in _MATRIX or fmt not in _MATRIX[ext]:
        raise DocError('不支持的转换: %s -> %s' % (ext or '?', fmt or '?'))
    _ensure_dir(dst)

    if ext == 'csv':
        rows = _csv_rows(src)
        if fmt == 'xlsx':
            _rows_to_xlsx(rows, dst)
        else:
            open(dst, 'w', encoding='utf-8').write(paras_to_html(
                [{'text': '', 'level': 0, 'bold': False, 'list': False,
                  'table': rows, 'mono': False}]))
        return dst

    if ext == 'xlsx':
        _rows_to_csv(xlsx_rows(src), dst)
        return dst

    if ext == 'pdf':
        paras = pdf_paragraphs(src)
    elif ext == 'docx':
        if fmt == 'pdf':
            try:
                _office_subprocess('Word', src, dst, 'pdf')
                return dst
            except Exception:
                pass  # COM 不可靠 -> 回退纯 Python 文字型 PDF
        paras = docx_paragraphs(src)
    elif ext == 'txt':
        paras = _txt_paragraphs(src)
    elif ext == 'md':
        paras = _md_paragraphs(src)
    else:  # html
        paras = _html_paragraphs(src)

    if fmt == 'docx':
        write_docx(paras, dst)
    elif fmt == 'pdf':
        paras_to_pdf(paras, dst)
    elif fmt == 'txt':
        open(dst, 'w', encoding='utf-8').write(paras_to_txt(paras))
    elif fmt == 'md':
        open(dst, 'w', encoding='utf-8').write(paras_to_md(paras))
    elif fmt == 'html':
        open(dst, 'w', encoding='utf-8').write(paras_to_html(paras))
    else:
        raise DocError('不支持的输出格式: %s' % fmt)
    return dst
