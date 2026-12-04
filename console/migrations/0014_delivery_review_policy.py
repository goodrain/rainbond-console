from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("console", "0013_delivery_template_details")]
    operations = [
        migrations.CreateModel(
            name="DeliveryReviewPolicy",
            fields=[
                ("enterprise_id", models.CharField(max_length=32, primary_key=True, serialize=False)),
                ("local_market_review_enabled", models.BooleanField(default=False)),
            ],
            options={"db_table": "delivery_review_policy"}),
        migrations.AddField(
            model_name="deliverylistingrequest", name="review_required", field=models.BooleanField(default=True)),
    ]
