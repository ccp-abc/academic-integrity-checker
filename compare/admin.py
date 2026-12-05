from django.contrib import admin

from .models import BatchReport, CompareRecord, DetectTask, ReferenceDoc

admin.site.register(CompareRecord)
admin.site.register(ReferenceDoc)
admin.site.register(BatchReport)
admin.site.register(DetectTask)
