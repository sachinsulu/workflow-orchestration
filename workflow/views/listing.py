"""Shared selection and ordering for the task table and board."""
from django.db.models import Case, F, IntegerField, When

ASSIGNEE_FIELDS = ("assigned_to__username", "assigned_to__name", "assigned_to__first_name", "assigned_to__last_name")
PRIORITY_ORDER = Case(
    When(priority='High', then=0),
    When(priority='Medium', then=1),
    When(priority='Low', then=2),
    default=3,
    output_field=IntegerField()
)

STATUS_ORDER = Case(When(status="todo", then=0), When(status="in_progress", then=1), default=2)
DUE_ORDER = F("due_date").asc(nulls_last=True)
