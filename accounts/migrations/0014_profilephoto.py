from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('accounts', '0013_push_details')]
    operations = [migrations.CreateModel(name='ProfilePhoto', fields=[
        ('user', models.OneToOneField(primary_key=True, serialize=False, related_name='avatar_photo',
                                      on_delete=models.CASCADE, to='auth.user')),
        ('data', models.BinaryField()),
        ('updated', models.DateTimeField(auto_now=True)),
    ])]
