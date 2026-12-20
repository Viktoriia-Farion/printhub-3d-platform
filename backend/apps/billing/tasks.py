from celery import shared_task
from django.utils import timezone

from .models import Payout


@shared_task
def release_due_payouts():
    """Позначає виплати, строк утримання яких минув (інтеграція з банківським API - окремий адаптер)."""
    due = Payout.objects.filter(paid_at__isnull=True, release_at__lte=timezone.now())
    return due.update(paid_at=timezone.now())
