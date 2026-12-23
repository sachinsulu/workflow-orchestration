import logging
import sqlite3

from django.db import DatabaseError, IntegrityError, OperationalError, connection, transaction
from django.db.models import Count, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.permissions import assignment_candidates
from workflow.ml_utils import predict_best_assignee, predict_task_priority
from workflow.artifacts import ASSIGNMENT_VERSION
from workflow.models import AssignmentObservation, Task


logger = logging.getLogger(__name__)
OPEN_STATUSES = ("todo", "in_progress")


class TaskProcessingError(Exception):
    """The task write was rolled back."""


class AlreadySubmitted(Exception):
    """The unique creation key was committed by a previous request."""


def raise_if_locked(error, operation):
    if connection.vendor != "sqlite":
        return
    code = getattr(error.__cause__, "sqlite_errorcode", None)
    if code is not None:
        locked = code & 0xff in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
    else:
        locked = str(error).lower() in {"database is locked", "database table is locked"}
    if locked:
        logger.warning("SQLite lock during task %s, transaction rolled back", operation)
        raise TaskProcessingError("Database busy. Task changes were not saved. Please retry.") from error


def save_and_score(task: Task, *, fields=None):
    creating = task._state.adding
    operation = "create" if creating else "status update" if fields == {"status"} else "edit"
    # Handle failures outside atomic so rollback (including failed commits) runs first.
    try:
        _save_and_score(task, fields=fields)
    except OperationalError as error:
        raise_if_locked(error, operation)
        raise
    except IntegrityError as error:
        if creating and task.submission_id and Task.objects.filter(submission_id=task.submission_id).exists():
            raise AlreadySubmitted("This form was already submitted. Check the saved task before making changes.") from error
        raise


@transaction.atomic
def _save_and_score(task: Task, *, fields=None):
    """Persist a new task or a limited edit, including its final score."""
    creating = task._state.adding
    if not creating and not fields:
        return
    task.save(update_fields=fields)
    # A deadline or ownership change breaks attribution to the original decision.
    if fields and {"assigned_to", "due_date"}.intersection(fields):
        AssignmentObservation.objects.filter(task=task).delete()
    try:
        if creating and task.auto_assign_pending:
            assign_task_and_set_priority(task)
        else:
            recalculate_task_priority(task)
    except DatabaseError:
        raise
    except Exception as exc:
        logger.exception("Scoring failed for task %s", task.pk)
        raise TaskProcessingError("Task changes were not saved. Please retry.") from exc


@transaction.atomic
def assign_task_and_set_priority(task: Task) -> bool:
    """Repeated scoring must preserve manual assignment decisions."""
    return _score(task, auto_assign=True)


def recalculate_task_priority(task: Task) -> None:
    _score(task, auto_assign=False)


def _score(task, *, auto_assign):
    # Standalone refreshes can race edits. Recheck the inputs in the UPDATE.
    for _ in range(3):
        task.refresh_from_db()
        if auto_assign and (not task.auto_assign_pending or task.assigned_to_id is not None):
            return task.assigned_to_id is not None

        today = timezone.localdate()
        days = max((task.due_date - today).days, 0) if task.due_date else None
        assignee_id = task.assigned_to_id
        changes = {}
        estimate = None
        if auto_assign:
            changes["auto_assign_pending"] = False
            candidates = list(assignment_candidates())
            if candidates:
                initial = predict_task_priority(status=task.status, days_to_due=days, pending_tasks=0)
                chosen, scores = predict_best_assignee(users=candidates, days_to_due=days, priority=initial)
                if chosen:
                    assignee_id = chosen.pk
                    changes["assigned_to_id"] = assignee_id
                    estimate = scores.get(chosen.username)

        current = Task.objects.filter(
            pk=task.pk, status=task.status, due_date=task.due_date,
            assigned_to_id=task.assigned_to_id, auto_assign_pending=task.auto_assign_pending,
        )
        workload = 0
        if assignee_id is not None:
            others = Task.objects.filter(
                assigned_to_id=assignee_id, status__in=OPEN_STATUSES,
            ).exclude(pk=task.pk).order_by()
            workload = others.count()
            counts = others.values("assigned_to_id").annotate(n=Count("pk")).values("n")
            current = current.alias(open_count=Coalesce(Subquery(counts), 0)).filter(open_count=workload)

        priority = predict_task_priority(
            status=task.status, days_to_due=days, pending_tasks=workload,
        )
        if timezone.localdate() == today and current.update(
            workload=workload, priority=priority, **changes,
        ):
            if (estimate and estimate["success_prob"] is not None and estimate["current_workload"] == workload
                    and task.status in OPEN_STATUSES and task.due_date and task.due_date >= today):
                AssignmentObservation.objects.create(
                    task=task, model_version=ASSIGNMENT_VERSION, days_to_due=days,
                    workload=workload, initial_priority=initial, probability=estimate["success_prob"],
                )
            task.refresh_from_db()
            return task.assigned_to_id is not None

    raise RuntimeError(f"Task {task.pk} changed repeatedly during scoring")
