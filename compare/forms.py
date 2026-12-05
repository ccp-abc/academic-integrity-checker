from django import forms

KIND_CHOICES = [
    ('text', '粘贴文本'),
    ('file', '上传文件'),
    ('url', '网页链接'),
]


class CompareForm(forms.Form):
    kind1 = forms.ChoiceField(choices=KIND_CHOICES, initial='text', required=False)
    kind2 = forms.ChoiceField(choices=KIND_CHOICES, initial='text', required=False)
    text1 = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 12}))
    text2 = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 12}))
    url1 = forms.CharField(required=False, max_length=500)
    url2 = forms.CharField(required=False, max_length=500)
    file1 = forms.FileField(required=False)
    file2 = forms.FileField(required=False)
