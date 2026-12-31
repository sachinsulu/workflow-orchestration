from django.conf import settings
from django.db import DatabaseError
from django.db.models import F
from django.db.models.signals import post_delete, post_save, pre_delete, pre_save
from django.dispatch import receiver

from .models import Comment, DeletedSubmission, Task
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
    reason = "Account removed" if include_completed else "Account deactivated"
    tasks = Task.objects.filter(assigned_to=owner)
    if not include_completed:
        tasks = tasks.filter(status__in=OPEN_STATUSES)
    for task in tasks.order_by("pk"):
        task.assigned_to = None
        fields = {"assigned_to"}
        if task.status in OPEN_STATUSES:
            task.status = "todo"
            fields.add("status")
        save_and_score(task, fields=fields, release_reason=reason)


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def release_open_work(sender, instance, created, raw, update_fields, **kwargs):
    if not created and not raw and not instance.is_active and (
        update_fields is None or "is_active" in update_fields
    ):
        release_tasks(instance, include_completed=False)


@receiver(pre_delete, sender=settings.AUTH_USER_MODEL)
def release_all_work(sender, instance, **kwargs):
    release_tasks(instance, include_completed=True)


@receiver(pre_save, sender=Comment)
def remember_previous_thread(sender, instance, using, raw, **kwargs):
    if not raw and not instance._state.adding:
        instance.previous_thread = sender.objects.using(using).filter(pk=instance.pk).values_list(
            "task_id", flat=True,
        ).first()


@receiver(post_save, sender=Comment)
@receiver(post_delete, sender=Comment)
def invalidate_deletion_review(sender, instance, using, raw=False, origin=None, **kwargs):
    # A comment moved in admin changes both discussions. Skip task cascades.
    if raw or isinstance(origin, Task) or getattr(origin, "model", None) is Task:
        return
    ids = {instance.task_id, getattr(instance, "previous_thread", None)} - {None}
    Task.objects.using(using).filter(pk__in=ids).update(discussion_revision=F("discussion_revision") + 1)
