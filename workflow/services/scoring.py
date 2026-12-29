from django.db import transaction
from django.db.models import Count, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.permissions import assignment_candidates
from workflow.ml.artifacts import ASSIGNMENT_VERSION
from workflow.ml.inference import predict_best_assignee, predict_task_priority
from workflow.models import AssignmentObservation, Task

OPEN_STATUSES = ("todo", "in_progress")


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
            candidates = list(assignment_candidates(demo=task.is_demo))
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
                assigned_to_id=assignee_id, status__in=OPEN_STATUSES, is_demo=task.is_demo,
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


def refresh_owners(demo, owner_ids, *, exclude=None):
    """Recompute changed open snapshots in the same write transaction."""
    ids = owner_ids - {None}
    if not ids:
        return
    tasks = Task.objects.filter(is_demo=demo, assigned_to_id__in=ids, status__in=OPEN_STATUSES)
    counts = dict(tasks.order_by().values_list("assigned_to_id").annotate(n=Count("pk")))
    today = timezone.localdate()
    predictions = {}
    changed = []
    for peer in tasks.exclude(pk=exclude).only("assigned_to_id", "status", "due_date", "workload", "priority"):
        workload = counts[peer.assigned_to_id] - 1
        if peer.workload == workload:
            continue
        peer.workload = workload
        days = max((peer.due_date - today).days, 0) if peer.due_date else None
        features = (peer.status, days, workload)
        if features not in predictions:
            predictions[features] = predict_task_priority(status=peer.status, days_to_due=days, pending_tasks=workload)
        peer.priority = predictions[features]
        changed.append(peer)
    if changed:
        Task.objects.bulk_update(changed, ["workload", "priority"])
