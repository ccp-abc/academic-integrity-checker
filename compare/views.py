import io
import threading

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

from .forms import CompareForm
from .models import BatchReport, CompareRecord, DetectTask, ReferenceDoc
from .utils import (
    DEFAULT_THRESHOLD,
    MAX_THRESHOLD,
    MIN_THRESHOLD,
    batch_compare,
    build_highlights,
    build_report_html,
    calc_metrics,
    display_text,
    extract_text_from_docx,
    generate_diff_html,
    merge_texts,
    read_text_file,
    resolve_source,
    save_upload,
)

pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))


def register_view(request):
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, '注册成功，欢迎使用')
            return redirect('index')
    else:
        form = UserCreationForm()
    return render(request, 'compare/register.html', {'form': form})


def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username', '')
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            messages.success(request, '登录成功')
            return redirect('index')
        messages.error(request, '账号或密码错误')
    return render(request, 'compare/login.html')


def logout_view(request):
    logout(request)
    messages.success(request, '已退出登录')
    return redirect('login')


def parse_options(request):
    try:
        threshold = int(request.POST.get('threshold', DEFAULT_THRESHOLD))
    except (TypeError, ValueError):
        threshold = DEFAULT_THRESHOLD
    threshold = max(MIN_THRESHOLD, min(MAX_THRESHOLD, threshold))
    return {
        'threshold': threshold,
        'ignore_punctuation': request.POST.get('ignore_punctuation', '1') == '1',
        'use_synonyms': request.POST.get('use_synonyms', '') == '1',
    }


def create_compare_record(user, text1, text2, label1, label2, type1, type2, options):
    metrics = calc_metrics(
        text1, text2,
        options['threshold'], options['ignore_punctuation'], options['use_synonyms'],
    )
    return CompareRecord.objects.create(
        user=user,
        source1_label=label1,
        source2_label=label2,
        source1_type=type1,
        source2_type=type2,
        text1=metrics['text1'],
        text2=metrics['text2'],
        threshold=options['threshold'],
        ignore_punctuation=options['ignore_punctuation'],
        use_synonyms=options['use_synonyms'],
        rate=metrics['rate'],
        similarity=metrics['similarity'],
        token_similarity=metrics['token_similarity'],
        repeat_count=metrics['count'],
        max_block=metrics['longest'],
        level=metrics['level'],
    )


def result_context(record, **extra):
    metrics = calc_metrics(
        record.text1, record.text2,
        record.threshold, record.ignore_punctuation, record.use_synonyms,
    )
    highlighted1, highlighted2 = build_highlights(metrics['text1'], metrics['text2'], metrics['blocks'])
    metric_view = {key: value for key, value in metrics.items() if key not in ('blocks', 'text1', 'text2')}
    context = {
        'record': record,
        'metrics': metric_view,
        'rate': f"{metrics['rate']:.1%}",
        'similarity': f"{metrics['similarity']:.1%}",
        'token_similarity': f"{metrics['token_similarity']:.1%}",
        'highlighted_text1': highlighted1,
        'highlighted_text2': highlighted2,
        'diff_html': generate_diff_html(metrics['text1'], metrics['text2'], record.threshold),
        'threshold': record.threshold,
        'label1': record.source1_label,
        'label2': record.source2_label,
    }
    context.update(extra)
    return context


@login_required
def index(request):
    context = {
        'form': CompareForm(),
        'kind1': 'text',
        'kind2': 'text',
        'recent': CompareRecord.objects.filter(user=request.user)[:5],
        'threshold': DEFAULT_THRESHOLD,
        'min_threshold': MIN_THRESHOLD,
        'max_threshold': MAX_THRESHOLD,
    }
    if request.method != 'POST':
        return render(request, 'compare/index.html', context)

    form = CompareForm(request.POST, request.FILES)
    context['form'] = form
    if not form.is_valid():
        context['error'] = '提交内容格式有误，请检查后重试'
        return render(request, 'compare/index.html', context)

    data = form.cleaned_data
    kind1 = data.get('kind1') or 'text'
    kind2 = data.get('kind2') or 'text'
    options = parse_options(request)
    context.update({
        'kind1': kind1,
        'kind2': kind2,
        'prev_text1': data.get('text1', ''),
        'prev_text2': data.get('text2', ''),
        'prev_url1': data.get('url1', ''),
        'prev_url2': data.get('url2', ''),
        'threshold': options['threshold'],
    })

    action = request.POST.get('action', 'compare')
    try:
        text1, label1, type1 = resolve_source(kind1, data.get('text1', ''), data.get('url1', ''), data.get('file1'))
        text2, label2, type2 = resolve_source(kind2, data.get('text2', ''), data.get('url2', ''), data.get('file2'))
    except ValueError as exc:
        context['error'] = str(exc)
        return render(request, 'compare/index.html', context)

    context.update({'text1': text1, 'text2': text2, 'label1': label1, 'label2': label2})

    if action in ('merge_right_to_left', 'merge_left_to_right'):
        direction = 'right_to_left' if action == 'merge_right_to_left' else 'left_to_right'
        context.update({
            'merged_result': merge_texts(text1, text2, direction),
            'merge_direction': '右侧合并到左侧' if direction == 'right_to_left' else '左侧合并到右侧',
        })
        return render(request, 'compare/index.html', context)

    if request.POST.get('async_mode') == '1':
        task = DetectTask.objects.create(user=request.user, total=2, status='running')
        thread = threading.Thread(
            target=run_async_compare,
            args=(task.id, request.user.id, text1, text2, label1, label2, type1, type2, options),
            daemon=True,
        )
        thread.start()
        return redirect('task_status', token=task.token)

    record = create_compare_record(request.user, text1, text2, label1, label2, type1, type2, options)
    return render(request, 'compare/index.html', result_context(
        record,
        recent=CompareRecord.objects.filter(user=request.user)[:5],
    ))


def run_async_compare(task_id, user_id, text1, text2, label1, label2, type1, type2, options):
    from django.contrib.auth.models import User

    task = DetectTask.objects.get(id=task_id)
    try:
        record = create_compare_record(
            User.objects.get(id=user_id), text1, text2, label1, label2, type1, type2, options,
        )
        task.progress = 2
        task.result_token = str(record.token)
        task.status = 'done'
    except Exception as exc:
        task.status = 'failed'
        task.error = str(exc)
    task.save()


@login_required
def task_status(request, token):
    task = get_object_or_404(DetectTask, token=token, user=request.user)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({
            'status': task.status,
            'progress': task.progress,
            'total': task.total,
            'result_token': task.result_token,
            'error': task.error,
        })
    return render(request, 'compare/task.html', {'task': task})


@login_required
def list_reports(request):
    return render(request, 'compare/history.html', {
        'records': CompareRecord.objects.filter(user=request.user),
        'batches': BatchReport.objects.filter(user=request.user),
    })


@login_required
def view_report(request, token):
    record = get_object_or_404(CompareRecord, token=token, user=request.user)
    return render(request, 'compare/report.html', result_context(record))


@login_required
def export_diff(request, token):
    record = get_object_or_404(CompareRecord, token=token, user=request.user)
    response = HttpResponse(build_report_html(record), content_type='text/html; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="report_{token}.html"'
    return response


@login_required
def export_docx(request, token):
    record = get_object_or_404(CompareRecord, token=token, user=request.user)
    metrics = calc_metrics(
        record.text1, record.text2,
        record.threshold, record.ignore_punctuation, record.use_synonyms,
    )
    document = Document()
    document.add_heading('学术规范检测报告', 0)
    document.add_paragraph(f'报告编号：{record.token}')
    document.add_paragraph(f'生成时间：{record.created_at:%Y-%m-%d %H:%M}')
    document.add_paragraph(f'检测来源：{record.source1_label} 与 {record.source2_label}')
    document.add_paragraph(f'检测参数：连续 {record.threshold} 字阈值')
    document.add_heading('核心指标', level=1)
    table = document.add_table(rows=1, cols=2)
    table.style = 'Light Grid Accent 1'
    table.rows[0].cells[0].text = '指标'
    table.rows[0].cells[1].text = '数值'
    rows = [
        ('重复率', f"{metrics['rate']:.1%}"),
        ('综合相似度', f"{metrics['similarity']:.1%}"),
        ('词级相似度', f"{metrics['token_similarity']:.1%}"),
        ('重复片段数', str(metrics['count'])),
        ('最长连续重复', f"{metrics['longest']} 字"),
        ('风险等级', metrics['level_text']),
    ]
    for name, value in rows:
        cells = table.add_row().cells
        cells[0].text = name
        cells[1].text = value
    document.add_heading('内容源 1', level=1)
    document.add_paragraph(metrics['text1'])
    document.add_heading('内容源 2', level=1)
    document.add_paragraph(metrics['text2'])
    buffer = io.BytesIO()
    document.save(buffer)
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    )
    response['Content-Disposition'] = f'attachment; filename="report_{token}.docx"'
    return response


@login_required
def export_pdf(request, token):
    record = get_object_or_404(CompareRecord, token=token, user=request.user)
    metrics = calc_metrics(
        record.text1, record.text2,
        record.threshold, record.ignore_punctuation, record.use_synonyms,
    )
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    pdf.setFont('STSong-Light', 18)
    pdf.drawString(60, height - 70, '学术规范检测报告')
    pdf.setFont('STSong-Light', 10)
    lines = [
        f'报告编号：{record.token}',
        f'生成时间：{record.created_at:%Y-%m-%d %H:%M}',
        f'检测来源：{record.source1_label} 与 {record.source2_label}',
        f'检测参数：连续 {record.threshold} 字阈值',
        '',
        f"重复率：{metrics['rate']:.1%}",
        f"综合相似度：{metrics['similarity']:.1%}",
        f"词级相似度：{metrics['token_similarity']:.1%}",
        f"重复片段数：{metrics['count']}",
        f"最长连续重复：{metrics['longest']} 字",
        f"风险等级：{metrics['level_text']}",
    ]
    y = height - 100
    for line in lines:
        pdf.drawString(60, y, line)
        y -= 20
    y -= 10
    pdf.drawString(60, y, '重复内容预览（内容源 1）：')
    y -= 20
    text = metrics['text1'][:600]
    for start in range(0, len(text), 42):
        if y < 60:
            pdf.showPage()
            pdf.setFont('STSong-Light', 10)
            y = height - 60
        pdf.drawString(60, y, text[start:start + 42])
        y -= 18
    pdf.save()
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="report_{token}.pdf"'
    return response


@require_POST
@login_required
def delete_report(request, token):
    record = get_object_or_404(CompareRecord, token=token, user=request.user)
    record.delete()
    messages.success(request, '记录已删除')
    return redirect('list_reports')


@login_required
def corpus(request):
    context = {'documents': ReferenceDoc.objects.filter(user=request.user)}
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add':
            title = request.POST.get('title', '').strip()
            uploaded = request.FILES.get('file')
            text = request.POST.get('text', '').strip()
            if not title:
                context['error'] = '请输入文献标题'
            elif uploaded:
                path, name = save_upload(uploaded)
                try:
                    content = extract_text_from_docx(path) if path.suffix.lower() == '.docx' else read_text_file(path)
                finally:
                    path.unlink(missing_ok=True)
                ReferenceDoc.objects.create(user=request.user, title=title, text=display_text(content), filename=name)
                messages.success(request, '文献已加入语料库')
                return redirect('corpus')
            elif text:
                ReferenceDoc.objects.create(user=request.user, title=title, text=display_text(text))
                messages.success(request, '文献已加入语料库')
                return redirect('corpus')
            else:
                context['error'] = '请上传文件或粘贴文本'
        elif action == 'delete':
            doc = get_object_or_404(ReferenceDoc, id=request.POST.get('id'), user=request.user)
            doc.delete()
            messages.success(request, '文献已删除')
            return redirect('corpus')
    return render(request, 'compare/corpus.html', context)


@login_required
def batch_compare_view(request):
    context = {
        'documents': ReferenceDoc.objects.filter(user=request.user),
        'threshold': DEFAULT_THRESHOLD,
        'min_threshold': MIN_THRESHOLD,
        'max_threshold': MAX_THRESHOLD,
    }
    if request.method == 'POST':
        options = parse_options(request)
        context.update(options)
        try:
            title = request.POST.get('title', '').strip() or '批量检测'
            text, label, kind = resolve_source(
                request.POST.get('kind', 'text'),
                request.POST.get('text', ''),
                request.POST.get('url', ''),
                request.FILES.get('file'),
            )
            docs = list(ReferenceDoc.objects.filter(user=request.user))
            if not docs:
                raise ValueError('语料库为空，请先添加文献')
            results = batch_compare(
                text, docs,
                options['threshold'], options['ignore_punctuation'], options['use_synonyms'],
            )
            report = BatchReport.objects.create(
                user=request.user,
                title=title,
                threshold=options['threshold'],
                results=[
                    {
                        'title': doc.title,
                        'rate': round(item['rate'], 4),
                        'similarity': round(item['similarity'], 4),
                        'token_similarity': round(item['token_similarity'], 4),
                        'count': item['count'],
                        'longest': item['longest'],
                        'distance': distance,
                    }
                    for doc, item, distance in results
                ],
            )
            return redirect('batch_detail', token=report.token)
        except ValueError as exc:
            context['error'] = str(exc)
    return render(request, 'compare/batch.html', context)


@login_required
def batch_detail(request, token):
    report = get_object_or_404(BatchReport, token=token, user=request.user)
    return render(request, 'compare/batch_detail.html', {'report': report})
