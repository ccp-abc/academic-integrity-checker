import uuid

from django.contrib.auth.models import User
from django.db import models


class CompareRecord(models.Model):
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    source1_label = models.CharField(max_length=255, default='')
    source2_label = models.CharField(max_length=255, default='')
    source1_type = models.CharField(max_length=16, default='text')
    source2_type = models.CharField(max_length=16, default='text')
    text1 = models.TextField(default='')
    text2 = models.TextField(default='')
    threshold = models.PositiveIntegerField(default=13)
    ignore_punctuation = models.BooleanField(default=True)
    use_synonyms = models.BooleanField(default=False)
    rate = models.FloatField(default=0)
    similarity = models.FloatField(default=0)
    token_similarity = models.FloatField(default=0)
    repeat_count = models.PositiveIntegerField(default=0)
    max_block = models.PositiveIntegerField(default=0)
    level = models.CharField(max_length=16, default='low')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.token} {self.rate:.1%}'


class ReferenceDoc(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reference_docs')
    title = models.CharField(max_length=255)
    text = models.TextField(default='')
    filename = models.CharField(max_length=255, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class BatchReport(models.Model):
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    title = models.CharField(max_length=255, default='批量检测')
    threshold = models.PositiveIntegerField(default=13)
    results = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.title} {self.created_at:%Y-%m-%d}'


class DetectTask(models.Model):
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    status = models.CharField(max_length=16, default='pending')
    progress = models.PositiveIntegerField(default=0)
    total = models.PositiveIntegerField(default=0)
    result_token = models.CharField(max_length=64, default='')
    error = models.TextField(default='')
    created_at = models.DateTimeField(auto_now_add=True)
