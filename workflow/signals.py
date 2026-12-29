from django.conf import settings
from django.db import DatabaseError
from django.db.models.signals import post_delete, post_save, pre_delete
from django.dispatch import receiver

from .models import DeletedSubmission, Task
from .services import OPEN_STATUSES, TaskProcessingError, save_and_score
from .services.scoring import refresh_owners


@receiver(post_delete, sender=Task)
def remember_deleted_submission(sender, instance, using, **kwargs):
    if instance.status in OPEN_STATUSES and instance.assigned_to_id:
        try:
            refresh_owners(instance.is_demo, {instance.assigned_to_id})
        except DatabaseError:
            raise
        except Exception as error:
            raise TaskProcessingError("Could not refresh the remaining workload. Deletion rolled back.") from error
    if instance.submission_id:
        DeletedSubmission.objects.using(using).get_or_create(key=instance.submission_id)


def release_tasks(owner, include_completed):
    tasks = Task.objects.filter(assigned_to=owner)
    if not include_completed:
        tasks = tasks.filter(status__in=OPEN_STATUSES)
    for task in tasks.order_by("pk"):
        task.assigned_to = None
        fields = {"assigned_to"}
        if task.status in OPEN_STATUSES:
            task.status = "todo"
            fields.add("status")
        save_and_score(task, fields=fields, release=True)


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def release_open_work(sender, instance, created, raw, update_fields, **kwargs):
    if not created and not raw and not instance.is_active and (
        update_fields is None or "is_active" in update_fields
    ):
        release_tasks(instance, include_completed=False)


@receiver(pre_delete, sender=settings.AUTH_USER_MODEL)
def release_all_work(sender, instance, **kwargs):
    release_tasks(instance, include_completed=True)
