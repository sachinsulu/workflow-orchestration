from django.db.models import Count, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.permissions import assignment_candidates
from workflow.ml_utils import predict_best_assignee, predict_task_priority
from workflow.models import Task


OPEN_STATUSES = ("todo", "in_progress")


def assign_task_and_set_priority(task: Task) -> bool:
    """A delayed or repeated job must never replace an existing assignment."""
    return _score(task, auto_assign=True)


def recalculate_task_priority(task: Task) -> None:
    _score(task, auto_assign=False)


def _score(task, *, auto_assign):
    # Keep slow model inference outside write transactions. Compare the inputs
    # again in the UPDATE, including other open work, before storing the result.
    for _ in range(3):
        task.refresh_from_db()
        if auto_assign and (not task.auto_assign_pending or task.assigned_to_id is not None):
            return task.assigned_to_id is not None

        today = timezone.localdate()
        days = max((task.due_date - today).days, 0) if task.due_date else 999
        assignee_id = task.assigned_to_id
        changes = {}
        if auto_assign:
            changes["auto_assign_pending"] = False
            candidates = list(assignment_candidates())
            if candidates:
                initial = predict_task_priority(status=task.status, days_to_due=days, pending_tasks=0)
                chosen, _ = predict_best_assignee(users=candidates, days_to_due=days, priority=initial)
                if chosen:
                    assignee_id = chosen.pk
                    changes["assigned_to_id"] = assignee_id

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
            task.refresh_from_db()
            return task.assigned_to_id is not None

    raise RuntimeError(f"Task {task.pk} changed repeatedly during scoring")
