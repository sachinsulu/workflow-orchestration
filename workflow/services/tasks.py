import logging

from django.core import signing
from django.db import DatabaseError, IntegrityError, OperationalError, transaction
from django.db.models import F

from accounts.permissions import can_manage_tasks
from config.writes import is_sqlite_lock
from workflow.lifecycle import choices, eligible
from workflow.models import AssignmentObservation, DeletedSubmission, Task, TaskEvent
from .scoring import OPEN_STATUSES, assign_task_and_set_priority, recalculate_task_priority, refresh_owners

logger = logging.getLogger("workflow.services")


class TaskProcessingError(Exception):
    """The task write was rolled back."""


class TaskConflict(TaskProcessingError):
    """The submitted version is out of date."""


CONFLICT = "Task changed since you opened it. Reload and review the latest version before saving."


class AlreadySubmitted(Exception):
    """The unique creation key was committed by a previous request."""


def raise_if_locked(error, operation):
    if is_sqlite_lock(error):
        logger.warning("SQLite lock during task %s, transaction rolled back", operation)
        raise TaskProcessingError("Database busy. Task changes were not saved. Please retry.") from error


def save_and_score(task: Task, *, fields=None, request=None, retry_assignment=False, release_reason=None):
    creating = task._state.adding
    operation = "create" if creating else "status update" if fields == {"status"} else "edit"
    # Handle failures outside atomic so rollback (including failed commits) runs first.
    try:
        _save_and_score(task, fields=fields, request=request, retry_assignment=retry_assignment, release_reason=release_reason)
    except OperationalError as error:
        raise_if_locked(error, operation)
        raise
    except IntegrityError as error:
        if creating and task.submission_id and Task.objects.filter(submission_id=task.submission_id).exists():
            raise AlreadySubmitted("This form was already submitted. Check the saved task before making changes.") from error
        raise


@transaction.atomic
def _save_and_score(task: Task, *, fields=None, request=None, retry_assignment=False, release_reason=None):
    """Persist a new task or a limited edit, including its final score."""
    creating = task._state.adding
    previous = None
    if creating:
        task.status = "todo"
    if not creating and not fields and not retry_assignment:
        return
    if not creating:
        # Claim the exact version before writing any user fields. The claim and
        # all scoring changes roll back together, including on a failed commit.
        claimed = Task.objects.filter(pk=task.pk, revision=task.revision).update(revision=F("revision") + 1)
        if not claimed:
            if fields == {"status"} and Task.objects.filter(pk=task.pk, status=task.status).exists():
                task.refresh_from_db()
                return
            raise TaskConflict(CONFLICT)
        previous = Task.objects.select_related("assigned_to").get(pk=task.pk)
        if retry_assignment:
            if previous.assigned_to_id or previous.status != "todo" or not request or not can_manage_tasks(request):
                raise TaskConflict("Only an unassigned To Do task can be routed again.")
            task.auto_assign_pending = True
            fields = {"auto_assign_pending"}
        elif not release_reason:
            validate_edit(previous, task, fields, request)
    if task.assigned_to_id and (creating or "assigned_to" in fields) and not eligible(task):
        raise TaskConflict("Choose an eligible owner in this workspace.")
    if previous and previous.status == "done" and task.status == "todo" and not eligible(task):
        task.assigned_to = None
        fields = fields | {"assigned_to"}
    task.save(update_fields=fields)
    if creating and task.submission_id and DeletedSubmission.objects.filter(pk=task.submission_id).exists():
        raise AlreadySubmitted("This task was deleted. Open a fresh form to create a new task.")
    # A deadline or ownership change breaks attribution to the original decision.
    if fields and {"assigned_to", "due_date"}.intersection(fields):
        AssignmentObservation.objects.filter(task=task).delete()
    try:
        automatic = (creating or retry_assignment) and task.auto_assign_pending
        if automatic:
            assign_task_and_set_priority(task)
        else:
            recalculate_task_priority(task)
        before = previous.assigned_to_id if previous and previous.status in OPEN_STATUSES else None
        after = task.assigned_to_id if task.status in OPEN_STATUSES else None
        if before != after and not release_reason:
            refresh_owners(task.is_demo, {before, after}, exclude=task.pk)
        record_event(previous, task, request, automatic, retry_assignment, release_reason)
    except DatabaseError:
        raise
    except Exception as exc:
        logger.exception("Scoring failed for task %s", task.pk)
        raise TaskProcessingError("Task changes were not saved. Please retry.") from exc


def validate_edit(previous, task, fields, request):
    manager = request is not None and can_manage_tasks(request)
    if request and not manager and (fields != {"status"} or request.user.pk != previous.assigned_to_id):
        raise TaskConflict("Only managers can edit task details.")
    if previous.status == "done" and fields - {"status"}:
        raise TaskConflict("Reopen the task before editing it.")
    if task.status != previous.status:
        if task.status not in dict(choices(previous, manager)):
            raise TaskConflict("Invalid transition. Start assigned work before completing it. Only managers can reopen it.")
        if task.status == "done" and fields & {"due_date", "assigned_to"}:
            raise TaskConflict("Save deadline and owner changes separately before completing work.")
    if task.status == "in_progress" and not eligible(task):
        raise TaskConflict("Return the task to To Do before removing its owner.")


def record_event(previous, task, request, automatic, retry_assignment, release_reason):
    actor = request.user if request else None
    label = actor.username if actor else "System"
    if actor and task.is_demo and not actor.is_demo:
        label = "Workspace administrator"
    details = dict(task=task, actor_label=label, due_date=task.due_date)
    before = previous.assigned_to_id if previous else None
    if before != task.assigned_to_id:
        if release_reason:
            reason = release_reason
        elif retry_assignment:
            reason = "Automatic assignment retried"
        elif automatic:
            reason = "Automatic assignment"
        elif previous and previous.status == "done":
            reason = "Owner unavailable at reopening"
        else:
            reason = "Manual assignment" if task.assigned_to_id else "Manually unassigned"
        kind = "released" if not task.assigned_to_id else "reassigned" if before else "assigned"
        TaskEvent.objects.create(
            **details, kind=kind, reason=reason,
            previous_owner_label=previous.assigned_to.username if before else "",
            owner_label=task.assigned_to.username if task.assigned_to_id else "",
        )
    if not previous:
        return
    if previous.due_date != task.due_date:
        TaskEvent.objects.create(**details, kind="deadline", previous_due_date=previous.due_date)
    if previous.status == task.status:
        return
    if task.status == "done":
        TaskEvent.objects.create(**details, kind="completed", owner_label=task.assigned_to.username,
                                 occurred_at=task.completed_at, was_on_time=task.was_on_time,
                                 original_was_on_time=task.original_was_on_time)
    elif previous.status == "done":
        TaskEvent.objects.create(**details, kind="reopened",
                                 owner_label=previous.assigned_to.username if previous.assigned_to_id else "")
    elif task.status == "in_progress":
        TaskEvent.objects.create(**details, kind="started", owner_label=task.assigned_to.username)
    elif task.status == "todo":
        TaskEvent.objects.create(**details, kind="returned", owner_label=task.assigned_to.username if task.assigned_to_id else "")


def set_status(task, status, revision, *, request):
    if status != task.status:
        if revision != str(task.revision):
            raise TaskConflict(CONFLICT)
        task.status = status
        save_and_score(task, fields={"status"}, request=request)


def _review_snapshot(task, request):
    return [request.user.pk, request.path, task.pk, task.revision, task.discussion_revision]


def deletion_review(task, request):
    """Bind the review to the actor, task and versions shown on this surface."""
    return {
        "review_token": signing.dumps(_review_snapshot(task, request), salt="workflow.delete"),
        "comment_count": task.comments.count(),
        "event_count": task.events.count(),
    }


def claim_deletion(task, request):
    """Compare and lock both versions inside the caller's deletion transaction."""
    conflict = "The task or its discussion changed. Review it again before deleting."
    try:
        reviewed = signing.loads(request.POST.get("review_token", ""), salt="workflow.delete")
    except signing.BadSignature:
        raise TaskConflict(conflict) from None
    current = _review_snapshot(task, request)
    if (reviewed != current or request.POST.get("expected_revision") != str(task.revision)
            or request.POST.get("post") != "yes"):
        raise TaskConflict(conflict)
    if not Task.objects.filter(pk=task.pk, revision=task.revision,
                               discussion_revision=task.discussion_revision).update(revision=F("revision") + 1):
        raise TaskConflict(conflict)
