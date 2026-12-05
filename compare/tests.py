import tempfile
from pathlib import Path

import docx
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import BatchReport, CompareRecord, ReferenceDoc
from .utils import (
    batch_compare,
    calc_metrics,
    extract_text_from_docx,
    highlight_text,
    hamming_distance,
    is_safe_url,
    merge_texts,
    normalize_text,
    simhash,
    token_similarity,
)

SHARED = '这是一段超过十三个字符的连续重复内容，用于验证检测逻辑。'


class UtilityTests(TestCase):
    def test_normalize_text(self):
        result = normalize_text(' 第一行\r\n第二行\t制表，  \n\n\n\n第三行 ')
        self.assertEqual(result, '第一行\n第二行 制表\n\n第三行')

    def test_ignore_punctuation(self):
        result = normalize_text('你好，世界！测试。')
        self.assertEqual(result, '你好世界测试')

    def test_synonym_normalization(self):
        result = normalize_text('这台电脑很好', ignore_punctuation=True, synonyms=True)
        self.assertIn('计算机', result)

    def test_metrics_only_count_long_blocks(self):
        left = '开头不同' + SHARED + '结尾甲'
        right = '完全不同的起始' + SHARED + '结尾乙'
        metrics = calc_metrics(left, right)
        self.assertEqual(metrics['count'], 1)
        self.assertGreaterEqual(metrics['longest'], len(SHARED))
        self.assertGreater(metrics['rate'], 0)
        self.assertLess(metrics['rate'], 1)

    def test_threshold_option(self):
        text = '甲乙丙丁戊己庚辛壬癸子丑寅卯'
        metrics = calc_metrics(text, text, threshold=5)
        self.assertGreater(metrics['count'], 0)
        metrics = calc_metrics(text, text, threshold=60)
        self.assertEqual(metrics['count'], 0)

    def test_metrics_ignore_short_matches(self):
        metrics = calc_metrics('甲乙丙丁', '戊己庚辛')
        self.assertEqual(metrics['count'], 0)
        self.assertEqual(metrics['rate'], 0)
        self.assertEqual(metrics['longest'], 0)

    def test_token_similarity(self):
        self.assertEqual(token_similarity('学术研究', '学术研究'), 1.0)
        self.assertEqual(token_similarity('甲', '乙'), 0.0)

    def test_simhash(self):
        first = simhash(SHARED)
        second = simhash(SHARED)
        self.assertEqual(hamming_distance(first, second), 0)
        self.assertGreater(hamming_distance(first, simhash('完全不同的内容')), 0)

    def test_highlight_escapes_html(self):
        text = '<script>' + SHARED + '</script>'
        result = highlight_text(text, [(0, len(text))])
        self.assertIn('&lt;script&gt;', result)
        self.assertIn('<span class="mark">', result)
        self.assertNotIn('<script>', result)

    def test_merge_respects_direction(self):
        left = '第一行\n第二行\n第三行'
        right = '第一行\n替换行\n第三行'
        self.assertEqual(merge_texts(left, right, 'right_to_left'), '第一行\n替换行\n第三行')
        self.assertEqual(merge_texts(left, right, 'left_to_right'), '第一行\n第二行\n第三行')

    def test_url_guard(self):
        self.assertFalse(is_safe_url('http://127.0.0.1/admin'))
        self.assertFalse(is_safe_url('file:///etc/passwd'))
        self.assertFalse(is_safe_url('not-a-url'))

    def test_docx_extraction_includes_tables(self):
        document = docx.Document()
        document.add_paragraph('正文段落')
        table = document.add_table(rows=1, cols=2)
        table.cell(0, 0).text = '单元格一'
        table.cell(0, 1).text = '单元格二'
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'sample.docx'
            document.save(str(path))
            text = extract_text_from_docx(path)
        self.assertIn('正文段落', text)
        self.assertIn('单元格一 | 单元格二', text)

    def test_batch_compare_ranks(self):
        user = User.objects.create_user('batchuser', password='pass12345')
        high = ReferenceDoc.objects.create(user=user, title='高相似', text=SHARED * 3)
        low = ReferenceDoc.objects.create(user=user, title='低相似', text='完全不同的内容' * 3)
        results = batch_compare(SHARED * 3, [low, high])
        self.assertEqual(results[0][0].title, '高相似')


class ViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('tester', password='testpass123')
        self.client.login(username='tester', password='testpass123')

    def post_compare(self, **extra):
        data = {
            'kind1': 'text',
            'kind2': 'text',
            'text1': '文本甲' + SHARED,
            'text2': '文本乙' + SHARED,
            'action': 'compare',
            'threshold': 13,
        }
        data.update(extra)
        return self.client.post(reverse('index'), data)

    def test_login_required(self):
        self.client.logout()
        response = self.client.get(reverse('index'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response['Location'])

    def test_index_renders(self):
        response = self.client.get(reverse('index'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '检测工作台')

    def test_register_creates_user(self):
        self.client.logout()
        response = self.client.post(reverse('register'), {
            'username': 'newuser', 'password1': 'ComplexPass123!', 'password2': 'ComplexPass123!',
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username='newuser').exists())

    def test_compare_creates_record(self):
        response = self.post_compare()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(CompareRecord.objects.count(), 1)
        record = CompareRecord.objects.first()
        self.assertEqual(record.user, self.user)
        self.assertEqual(record.repeat_count, 1)
        self.assertContains(response, '检测结果')
        self.assertContains(response, '<span class="mark">')

    def test_user_isolation(self):
        self.post_compare()
        record = CompareRecord.objects.first()
        other = User.objects.create_user('other', password='pass12345')
        self.client.logout()
        self.client.login(username='other', password='pass12345')
        response = self.client.get(reverse('view_report', args=[record.token]))
        self.assertEqual(response.status_code, 404)
        history = self.client.get(reverse('list_reports'))
        self.assertNotContains(history, record.source1_label)

    def test_merge_action_does_not_create_record(self):
        response = self.post_compare(action='merge_right_to_left')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(CompareRecord.objects.count(), 0)
        self.assertContains(response, '合并结果')

    def test_empty_input_shows_error(self):
        response = self.client.post(reverse('index'), {
            'kind1': 'text', 'kind2': 'text', 'text1': '', 'text2': '有效文本', 'action': 'compare',
        })
        self.assertContains(response, '请输入要检测的文本')

    def test_invalid_upload_shows_error(self):
        response = self.client.post(reverse('index'), {
            'kind1': 'file',
            'kind2': 'text',
            'text2': '有效文本内容',
            'file1': SimpleUploadedFile('bad.exe', b'MZ'),
            'action': 'compare',
        })
        self.assertContains(response, '仅支持 txt / md / csv / docx 文件')

    def test_export_formats(self):
        self.post_compare()
        record = CompareRecord.objects.first()
        for name in ('export_diff', 'export_docx', 'export_pdf'):
            response = self.client.get(reverse(name, args=[record.token]))
            self.assertEqual(response.status_code, 200)
            self.assertIn('attachment', response['Content-Disposition'])

    def test_history_and_report_pages(self):
        self.post_compare()
        record = CompareRecord.objects.first()
        history = self.client.get(reverse('list_reports'))
        self.assertContains(history, '历史报告')
        detail = self.client.get(reverse('view_report', args=[record.token]))
        self.assertContains(detail, '检测报告详情')

    def test_invalid_uuid_returns_404(self):
        response = self.client.get('/export/not-a-uuid/')
        self.assertEqual(response.status_code, 404)

    def test_delete_report(self):
        self.post_compare()
        record = CompareRecord.objects.first()
        response = self.client.post(reverse('delete_report', args=[record.token]))
        self.assertRedirects(response, reverse('list_reports'))
        self.assertEqual(CompareRecord.objects.count(), 0)

    def test_corpus_and_batch(self):
        self.client.post(reverse('corpus'), {'action': 'add', 'title': '参考文献一', 'text': SHARED * 3})
        self.assertEqual(ReferenceDoc.objects.count(), 1)
        response = self.client.post(reverse('batch_compare'), {
            'title': '批量任务', 'kind': 'text', 'text': SHARED * 3, 'threshold': 13,
        })
        self.assertEqual(response.status_code, 302)
        report = BatchReport.objects.first()
        self.assertEqual(len(report.results), 1)
        detail = self.client.get(reverse('batch_detail', args=[report.token]))
        self.assertContains(detail, '参考文献一')

    def test_task_status_404(self):
        response = self.client.get('/task/00000000-0000-0000-0000-000000000000/', headers={'X-Requested-With': 'XMLHttpRequest'})
        self.assertEqual(response.status_code, 404)
