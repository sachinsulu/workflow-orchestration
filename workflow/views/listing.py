"""Shared selection and ordering for the task table and board."""
from django.db.models import Case, IntegerField, When

ASSIGNEE_FIELDS = ("assigned_to__username", "assigned_to__name", "assigned_to__first_name", "assigned_to__last_name")
PRIORITY_ORDER = Case(
    When(priority='High', then=0),
    When(priority='Medium', then=1),
    When(priority='Low', then=2),
    default=3,
    output_field=IntegerField()
)
