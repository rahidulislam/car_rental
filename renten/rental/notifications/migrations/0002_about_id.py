from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("notifications", "0001_initial")]

    operations = [
        migrations.RenameField("sentemail", "booking_id", "about_id"),
        migrations.AddIndex(
            "sentemail",
            models.Index(fields=["kind", "about_id", "sent_at"], name="notif_kind_about_sent"),
        ),
    ]
