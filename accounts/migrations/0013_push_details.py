from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('accounts', '0012_pushdevice')]
    operations = [
        migrations.AddField(model_name='pushdevice', name='show_details',
                            field=models.BooleanField(default=False)),
    ]
