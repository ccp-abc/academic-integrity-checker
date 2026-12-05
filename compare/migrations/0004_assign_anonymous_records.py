from django.conf import settings
from django.db import migrations


def assign_anonymous(apps, schema_editor):
    User = apps.get_model('auth', 'User')
    CompareRecord = apps.get_model('compare', 'CompareRecord')
    BatchReport = apps.get_model('compare', 'BatchReport')
    legacy, _ = User.objects.get_or_create(
        username='legacy_import',
        defaults={'is_active': False},
    )
    CompareRecord.objects.filter(user__isnull=True).update(user=legacy)
    BatchReport.objects.filter(user__isnull=True).update(user=legacy)


class Migration(migrations.Migration):
    dependencies = [
        ('compare', '0003_comparerecord_ignore_punctuation_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(assign_anonymous, migrations.RunPython.noop),
    ]
