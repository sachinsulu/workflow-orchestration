"""Shared status policy for the service, forms and interactive controls."""
from django.db.models import Exists, OuterRef

from accounts.permissions import assignment_candidates
from .models import Task


def with_eligibility(tasks):
    candidates = assignment_candidates(demo=OuterRef("is_demo")).filter(pk=OuterRef("assigned_to_id"))
    return tasks.annotate(owner_eligible=Exists(candidates))


def eligible(task):
    if hasattr(task, "owner_eligible"):
        return task.owner_eligible
    return bool(task.assigned_to_id and assignment_candidates(demo=task.is_demo).filter(
        pk=task.assigned_to_id,
    ).exists())


def choices(task, manager):
    allowed = {task.status}
    if task.status == "done":
        if manager:
            allowed.add("todo")
    elif task.status == "in_progress":
        allowed.add("todo")
        if eligible(task):
            allowed.add("done")
    elif eligible(task):
        allowed.add("in_progress")
    return [(value, label) for value, label in Task.STATUS_CHOICES if value in allowed]
