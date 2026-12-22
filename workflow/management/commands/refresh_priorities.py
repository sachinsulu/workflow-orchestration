from django.core.management.base import BaseCommand

from workflow.models import Task
from workflow.services import OPEN_STATUSES, recalculate_task_priority


class Command(BaseCommand):
    help = "Refresh open task priorities and workload snapshots without a queue."

    def handle(self, **options):
        count = 0
        for task in Task.objects.filter(status__in=OPEN_STATUSES).order_by("pk").iterator():
            try:
                recalculate_task_priority(task)
            except Task.DoesNotExist:
                continue
            count += 1
        self.stdout.write(f"Refreshed {count} open tasks.")
