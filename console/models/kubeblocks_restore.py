"""Durable restore identity and reconciliation progress; never stores credentials."""
from django.db import models


class KubeBlocksRestore(models.Model):
    key = models.CharField(max_length=64, unique=True)
    source_id = models.CharField(max_length=32)
    target_id = models.CharField(max_length=32, blank=True, default="")
    region = models.CharField(max_length=64)
    backup = models.CharField(max_length=253)
    engine = models.CharField(max_length=32)
    phase = models.CharField(max_length=32, default="prepared")
    cluster_component = models.CharField(max_length=253, blank=True, default="")
    progress = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "console_kubeblocks_restore"
