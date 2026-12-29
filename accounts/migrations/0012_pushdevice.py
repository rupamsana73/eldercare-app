from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('accounts', '0011_assistantconversation_assistantmessage_auditlog_and_more')]
    operations = [migrations.CreateModel(name='PushDevice', fields=[
        ('id', models.BigAutoField(primary_key=True, auto_created=True, serialize=False, verbose_name='ID')),
        ('user', models.ForeignKey(to='auth.user', on_delete=models.CASCADE)),
        ('fingerprint', models.CharField(max_length=64, unique=True)),
        ('subscription', models.TextField()),
        ('test_at', models.DateTimeField(null=True)),
        ('test_received', models.DateTimeField(null=True)),
        ('last_tick', models.DateTimeField(null=True)),
        ('delivered', models.JSONField(default=list)),
    ])]
