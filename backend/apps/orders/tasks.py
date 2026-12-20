from celery import shared_task

from . import services


@shared_task
def run_nesting_cycle():
    batches = services.run_nesting_cycle()
    return [b.pk for b in batches]
