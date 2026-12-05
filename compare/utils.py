import difflib
import hashlib
import html
import ipaddress
import re
import socket
import uuid
from pathlib import Path
from urllib.parse import urljoin, urlparse

import chardet
import docx
import jieba
import requests
from bs4 import BeautifulSoup
from django.conf import settings

DEFAULT_THRESHOLD = 13
MIN_THRESHOLD = 5
MAX_THRESHOLD = 60
MAX_TEXT_CHARS = 120000
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_FETCH_BYTES = 2 * 1024 * 1024
ALLOWED_EXTENSIONS = {'.txt', '.md', '.csv', '.docx'}

PUNCTUATION = set("，。！？、；：（）《》〈〉【】「」『』…—·,.!?;:\\\"'()[]{}<>/~`@#$%^&*+=-_|")
SYNONYMS = {
    '电脑': '计算机', '计算机': '计算机', '笔记本': '计算机',
    '手机': '手机', '移动电话': '手机',
    '人工智能': '人工智能', 'ai': '人工智能', 'AI': '人工智能',
    '算法': '算法', '演算法': '算法',
    '数据库': '数据库', '资料库': '数据库',
    '网络': '网络', '网路': '网络',
    '软件': '软件', '软体': '软件',
    '硬件': '硬件', '硬体': '硬件',
    '研究': '研究', '研发': '研究',
    '方法': '方法', '方式': '方法',
    '结果': '结果', '成果': '结果',
    '分析': '分析', '剖析': '分析',
    '大学生': '大学生', '高校学生': '大学生',
    '学术规范': '学术规范', '学术诚信': '学术规范',
}


def normalize_text(text, ignore_punctuation=True, synonyms=True):
    text = (text or '').replace('\r\n', '\n').replace('\r', '\n')
    text = '\n'.join(line.strip() for line in text.split('\n'))
    text = re.sub(r'[ \t\u3000]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = text.strip()
    if ignore_punctuation:
        text = ''.join(ch for ch in text if ch not in PUNCTUATION)
    if synonyms:
        for source, target in SYNONYMS.items():
            text = text.replace(source, target)
    return text[:MAX_TEXT_CHARS]


def display_text(text):
    return normalize_text(text, ignore_punctuation=False, synonyms=False)


def token_similarity(text1, text2):
    tokens1 = set(jieba.cut(text1)) - {' ', '\n'}
    tokens2 = set(jieba.cut(text2)) - {' ', '\n'}
    if not tokens1 and not tokens2:
        return 1.0
    if not tokens1 or not tokens2:
        return 0.0
    return len(tokens1 & tokens2) / len(tokens1 | tokens2)


def simhash(text):
    grams = [text[i:i + 3] for i in range(max(0, len(text) - 2))] or [text]
    counts = {}
    for gram in grams:
        value = int.from_bytes(hashlib.md5(gram.encode('utf-8')).digest()[:8], 'big')
        for bit in range(64):
            counts[bit] = counts.get(bit, 0) + (1 if value >> bit & 1 else -1)
    result = 0
    for bit, count in counts.items():
        if count > 0:
            result |= 1 << bit
    return result


def hamming_distance(left, right):
    return bin(left ^ right).count('1')


def calc_metrics(text1, text2, threshold=DEFAULT_THRESHOLD, ignore_punctuation=True, synonyms=True):
    prepared1 = normalize_text(text1, ignore_punctuation, synonyms)
    prepared2 = normalize_text(text2, ignore_punctuation, synonyms)
    matcher = difflib.SequenceMatcher(None, prepared1, prepared2, autojunk=False)
    blocks = [b for b in matcher.get_matching_blocks() if b.size >= threshold]
    repeated = sum(b.size for b in blocks)
    total = max(len(prepared1), len(prepared2), 1)
    rate = min(1.0, repeated / total)
    similarity = matcher.ratio()
    tokens = token_similarity(prepared1, prepared2)
    longest = max((b.size for b in blocks), default=0)
    if rate < 0.1:
        level = 'low'
        level_text = '符合学术规范'
    elif rate < 0.2:
        level = 'medium'
        level_text = '建议人工复核'
    else:
        level = 'high'
        level_text = '需要重点修改'
    return {
        'rate': rate,
        'similarity': similarity,
        'token_similarity': tokens,
        'count': len(blocks),
        'longest': longest,
        'repeated_chars': repeated,
        'total_chars': total,
        'level': level,
        'level_text': level_text,
        'blocks': blocks,
        'text1': prepared1,
        'text2': prepared2,
    }


def highlight_text(text, spans):
    parts = []
    pos = 0
    for start, end in sorted(spans):
        if end <= pos:
            continue
        start = max(start, pos)
        if start > pos:
            parts.append(html.escape(text[pos:start]))
        parts.append('<span class="mark">' + html.escape(text[start:end]) + '</span>')
        pos = end
    parts.append(html.escape(text[pos:]))
    return ''.join(parts)


def build_highlights(text1, text2, blocks):
    left = highlight_text(text1, [(b.a, b.a + b.size) for b in blocks])
    right = highlight_text(text2, [(b.b, b.b + b.size) for b in blocks])
    return left, right


def generate_diff_html(text1, text2, threshold=DEFAULT_THRESHOLD):
    lines1 = text1.splitlines() or ['']
    lines2 = text2.splitlines() or ['']
    differ = difflib.HtmlDiff(tabsize=4, wrapcolumn=90, charjunk=lambda ch: ch == ' ')
    raw = differ.make_table(lines1, lines2, fromdesc='内容源 1', todesc='内容源 2', context=True, numlines=2)
    soup = BeautifulSoup(raw, 'html.parser')
    index = 0
    for row in soup.find_all('tr'):
        classes = row.get('class') or []
        if any(name in classes for name in ('diff_add', 'diff_sub', 'diff_chg')):
            row['id'] = f'diff-block-{index}'
            row['class'] = classes + ['diff-row']
            index += 1
        cells = row.find_all('td')
        if len(cells) >= 2:
            left = cells[-2].get_text(strip=True)
            right = cells[-1].get_text(strip=True)
            if left and left == right and len(left) >= threshold:
                cells[-2]['class'] = (cells[-2].get('class') or []) + ['diff-repeat']
                cells[-1]['class'] = (cells[-1].get('class') or []) + ['diff-repeat']
    return str(soup)


def merge_texts(text1, text2, direction='right_to_left'):
    lines1 = display_text(text1).splitlines()
    lines2 = display_text(text2).splitlines()
    matcher = difflib.SequenceMatcher(None, lines1, lines2, autojunk=False)
    merged = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == 'equal':
            merged.extend(lines1[i1:i2])
        elif tag == 'replace':
            merged.extend(lines2[j1:j2] if direction == 'right_to_left' else lines1[i1:i2])
        elif tag == 'delete':
            if direction != 'right_to_left':
                merged.extend(lines1[i1:i2])
        elif tag == 'insert' and direction == 'right_to_left':
            merged.extend(lines2[j1:j2])
    return '\n'.join(merged)


def batch_compare(text, documents, threshold=DEFAULT_THRESHOLD, ignore_punctuation=True, synonyms=True, limit=10):
    prepared = normalize_text(text, ignore_punctuation, synonyms)
    target_hash = simhash(prepared)
    candidates = []
    for doc in documents:
        candidate = normalize_text(doc.text, ignore_punctuation, synonyms)
        distance = hamming_distance(target_hash, simhash(candidate))
        if distance <= 24:
            metrics = calc_metrics(prepared, candidate, threshold, ignore_punctuation, synonyms)
        else:
            metrics = calc_metrics(prepared[:2000], candidate[:2000], threshold, ignore_punctuation, synonyms)
            metrics['rate'] *= 0.3
        candidates.append((doc, metrics, distance))
    candidates.sort(key=lambda item: item[1]['rate'], reverse=True)
    return candidates[:limit]


def extract_text_from_docx(path):
    document = docx.Document(str(path))
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            if any(cells):
                parts.append(' | '.join(cells))
    return '\n'.join(parts)


def read_text_file(path):
    raw = Path(path).read_bytes()
    detected = chardet.detect(raw[:4096]).get('encoding') or 'utf-8'
    candidates = [detected, 'utf-8', 'gb18030', 'gbk', 'big5', 'utf-16']
    for encoding in candidates:
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode('utf-8', errors='replace')


def is_safe_url(url):
    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname:
        return False
    try:
        port = parsed.port or (443 if parsed.scheme == 'https' else 80)
        infos = socket.getaddrinfo(parsed.hostname, port)
    except (socket.gaierror, ValueError, OSError):
        return False
    for info in infos:
        try:
            address = ipaddress.ip_address(info[4][0])
        except ValueError:
            return False
        if address.is_private or address.is_loopback or address.is_link_local or address.is_reserved or address.is_multicast or address.is_unspecified:
            return False
    return True


def fetch_text_from_url(url):
    current = url
    for _ in range(4):
        if not is_safe_url(current):
            raise ValueError('该地址不允许访问')
        try:
            response = requests.get(
                current,
                headers={'User-Agent': 'Mozilla/5.0 Academic-Check/3.0'},
                timeout=8,
                allow_redirects=False,
                stream=True,
            )
        except requests.RequestException as exc:
            raise ValueError(f'无法访问该网址：{exc}') from exc
        if response.status_code in (301, 302, 303, 307, 308):
            location = response.headers.get('Location')
            response.close()
            if not location:
                raise ValueError('重定向地址无效')
            current = urljoin(current, location)
            continue
        if response.status_code != 200:
            response.close()
            raise ValueError(f'页面返回状态码 {response.status_code}')
        content = response.raw.read(MAX_FETCH_BYTES + 1, decode_content=True)
        response.close()
        if len(content) > MAX_FETCH_BYTES:
            raise ValueError('页面内容超过 2MB 限制')
        encoding = response.encoding or chardet.detect(content[:4096]).get('encoding') or 'utf-8'
        try:
            page = content.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            page = content.decode('utf-8', errors='replace')
        soup = BeautifulSoup(page, 'html.parser')
        for tag in soup(['script', 'style', 'noscript', 'svg']):
            tag.decompose()
        lines = [line.strip() for line in soup.get_text('\n').splitlines()]
        return display_text('\n'.join(line for line in lines if line))
    raise ValueError('重定向次数过多')


def save_upload(uploaded):
    name = Path(uploaded.name).name
    extension = Path(name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError('仅支持 txt / md / csv / docx 文件')
    if uploaded.size > MAX_UPLOAD_BYTES:
        raise ValueError('单个文件不能超过 5MB')
    target_dir = Path(settings.MEDIA_ROOT) / 'uploads'
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f'{uuid.uuid4().hex}{extension}'
    with path.open('wb+') as destination:
        for chunk in uploaded.chunks():
            destination.write(chunk)
    return path, name


def resolve_source(kind, text, url, uploaded):
    if kind == 'file':
        if not uploaded:
            raise ValueError('请选择一个文件')
        path, name = save_upload(uploaded)
        try:
            content = extract_text_from_docx(path) if path.suffix.lower() == '.docx' else read_text_file(path)
        finally:
            path.unlink(missing_ok=True)
        result = display_text(content)
        if not result:
            raise ValueError('文件中没有可检测的文本')
        return result, name, 'file'
    if kind == 'url':
        if not url:
            raise ValueError('请输入要抓取的网址')
        result = fetch_text_from_url(url)
        if not result:
            raise ValueError('该页面没有可检测的文本')
        return result, url, 'url'
    result = display_text(text)
    if not result:
        raise ValueError('请输入要检测的文本')
    return result, '手动输入', 'text'


def build_report_html(record):
    metrics = calc_metrics(
        record.text1, record.text2,
        record.threshold, record.ignore_punctuation, record.use_synonyms,
    )
    left, right = build_highlights(metrics['text1'], metrics['text2'], metrics['blocks'])
    diff = generate_diff_html(metrics['text1'], metrics['text2'], record.threshold)
    created = record.created_at.strftime('%Y-%m-%d %H:%M')
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>检测报告 {record.token}</title>
<style>
body{{font-family:"Microsoft YaHei",sans-serif;color:#243044;background:#f4f7fb;margin:0;padding:32px}}
.page{{max-width:1100px;margin:auto;background:#fff;border-radius:18px;padding:36px;box-shadow:0 12px 40px rgba(30,64,120,.08)}}
h1{{font-size:26px;margin:0 0 6px}}h2{{font-size:17px;margin:32px 0 14px}}
.meta{{color:#75839a;font-size:13px;margin-bottom:28px}}
.grid{{display:flex;gap:16px;flex-wrap:wrap}}
.card{{flex:1;min-width:140px;background:#f7f9fd;border:1px solid #e5ebf4;border-radius:12px;padding:18px;text-align:center}}
.value{{font-size:26px;font-weight:700;color:#2f6bff}}
.cols{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}
.panel{{border:1px solid #e5ebf4;border-radius:12px;padding:18px;max-height:420px;overflow:auto;white-space:pre-wrap;line-height:1.9}}
.mark{{background:#ffe9a8;border-bottom:2px solid #ffb020;border-radius:3px}}
table.diff{{width:100%;border-collapse:collapse;font-size:12px;font-family:Consolas,monospace}}
table.diff td{{border:1px solid #e8edf5;padding:4px 6px;vertical-align:top}}
.diff_add{{background:#e9f8ef}}.diff_sub{{background:#fdecec}}.diff_chg{{background:#fff6d9}}.diff-repeat{{box-shadow:inset 0 0 0 1px #ffb020}}
@media(max-width:760px){{.cols{{grid-template-columns:1fr}}}}
</style>
</head>
<body>
<div class="page">
<h1>学术规范检测报告</h1>
<div class="meta">报告编号 {record.token} · 生成时间 {created} · 来源 {html.escape(record.source1_label)} 与 {html.escape(record.source2_label)}</div>
<div class="meta">检测参数：连续 {record.threshold} 字阈值 · {'忽略标点' if record.ignore_punctuation else '保留标点'} · {'同义词归一' if record.use_synonyms else '原词比对'}</div>
<div class="grid">
<div class="card"><div>重复率</div><div class="value">{metrics['rate']:.1%}</div><div>{metrics['level_text']}</div></div>
<div class="card"><div>综合相似度</div><div class="value">{metrics['similarity']:.1%}</div></div>
<div class="card"><div>词级相似度</div><div class="value">{metrics['token_similarity']:.1%}</div></div>
<div class="card"><div>重复片段</div><div class="value">{metrics['count']}</div></div>
<div class="card"><div>最长重复</div><div class="value">{metrics['longest']}</div></div>
</div>
<h2>重复内容标注</h2>
<div class="cols"><div class="panel">{left}</div><div class="panel">{right}</div></div>
<h2>逐行差异</h2>
{diff}
</div>
</body>
</html>'''
