# 学术规范检测系统

基于 Django 的学术文本查重系统，支持双文本比对、语料库批量比对、重复内容高亮和 HTML / Word / PDF 报告导出。

## 功能

- **三种输入方式**：粘贴文本、上传 TXT / MD / CSV / DOCX、抓取公开网页正文
- **重复检测**：字符级连续匹配，阈值可配置（5–60 字，默认 13 字）
- **多维度指标**：重复率、综合相似度、词级相似度、重复片段数、最长连续重复
- **文本归一化**：可忽略标点符号、启用同义词归一，减少格式差异干扰
- **差异可视化**：双栏并排高亮、逐行差异视图、重复块跳转
- **文本合并**：基于 difflib opcodes，支持左右双向合并
- **语料库批量比对**：SimHash 粗筛 + 精确比对，按重复率降序排名
- **多格式导出**：HTML、Word（.docx）、PDF
- **用户隔离**：注册登录后仅能访问自己的记录与语料库
- **异步检测**：后台线程执行，前端轮询进度并自动跳转

## 技术栈

- Python 3.13 / Django 4.2
- difflib（字符级匹配）、jieba（中文分词）、SimHash（指纹粗筛）
- python-docx（Word 读写）、ReportLab（PDF 导出）
- SQLite（开发环境）

## 快速开始

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

浏览器打开 `http://127.0.0.1:8000/`，先注册账号再使用。

## 项目结构

```
compare/
  utils.py        算法层：归一化、指标、SimHash、高亮、导出 HTML
  views.py        视图层：检测、语料库、批量比对、导出、异步任务
  models.py       CompareRecord / ReferenceDoc / BatchReport / DetectTask
  templates/      页面模板
  static/         CSS 与 JavaScript
  tests.py        27 项自动化测试
docs/             需求分析、用例图、ER 图、流程图、答辩要点
```

## 检测说明

重复率 = 长度达到阈值的连续匹配块字符数 ÷ 较长文本长度。字符级匹配对中文短文本较敏感，因此另提供词级 Jaccard 相似度作为辅助指标。

批量比对先为每篇文献生成 64 位 SimHash 指纹，海明距离超过 24 的文献跳过全量精算，避免对整库做 O(n²) 比对。

## 测试

```bash
python manage.py check
python manage.py test compare
```
