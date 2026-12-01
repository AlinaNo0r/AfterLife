from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('FYP_app', '0016_nomineerole_consent_status_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='userprofile',
            name='timeout_seconds',
            field=models.PositiveSmallIntegerField(
                blank=True,
                help_text='Development-only inactivity timeout for release-flow testing',
                null=True,
            ),
        ),
    ]
