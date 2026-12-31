"""Shared selection and ordering for the task table and board."""
from django.contrib.auth.decorators import login_required
from django.db.models import Case, F, IntegerField, Q, When
from django.http import JsonResponse
from django.shortcuts import render
from django.utils.cache import patch_vary_headers
from django.utils import timezone
from django.views.decorators.http import require_GET

from accounts.decorators import manager_required
from accounts.models import CustomUser
from accounts.permissions import assignment_candidates, can_manage_tasks, person_label, person_options
from accounts.workspaces import workspace_is_demo
from workflow.models import Task
from workflow.permissions import visible_tasks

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


def task_owners(request):
    return CustomUser.objects.filter(
        is_demo=workspace_is_demo(request),
        pk__in=visible_tasks(request).order_by().values("assigned_to_id"),
    ).only("username", "name", "first_name", "last_name")


@login_required
@manager_required
@require_GET
def people_search(request):
    people = (task_owners(request) if request.GET.get("scope") == "owners"
              else assignment_candidates(demo=workspace_is_demo(request)))
    term = request.GET.get("q", "").strip()[:150]
    if term:
        people = people.filter(Q(username__icontains=term) | Q(employee_id__icontains=term) |
                               Q(name__icontains=term) | Q(first_name__icontains=term) |
                               Q(last_name__icontains=term))
    return JsonResponse({"people": [{"id": person.pk, "label": person_label(person)}
                                    for person in person_options(people)]})


def filtered_tasks(request):
    tasks = visible_tasks(request)
    owner = ""
    owners = []
    unavailable = False
    if can_manage_tasks(request):
        owner = request.GET.get("owner", "")
        # Directory links can select a person who has no tasks yet.
        directory = CustomUser.objects.filter(is_demo=workspace_is_demo(request), is_superuser=False)
        owners = person_options(task_owners(request), owner, selection_scope=directory)
        if owner == "unassigned":
            tasks = tasks.filter(assigned_to=None)
        elif owner in {str(person.pk) for person in owners}:
            tasks = tasks.filter(assigned_to_id=owner)
        elif owner:
            unavailable = True
            tasks = tasks.none()

    query = request.GET.get("q", "")
    if query:
        tasks = tasks.filter(Q(title__icontains=query) | Q(description__icontains=query))
    state = request.GET.get("state", "")
    if state in dict(Task.STATUS_CHOICES):
        tasks = tasks.filter(status=state)
    elif state == "open":
        tasks = tasks.filter(status__in=["todo", "in_progress"])
    priority = request.GET.get("priority", "")
    if priority in dict(Task.PRIORITY_CHOICES):
        tasks = tasks.filter(priority=priority)
    due = request.GET.get("due", "")
    if due in ("today", "overdue"):
        tasks = tasks.filter(status__in=["todo", "in_progress"])
        today = timezone.localdate()
        tasks = tasks.filter(due_date=today) if due == "today" else tasks.filter(due_date__lt=today)
    return tasks, {
        "query": query, "owner": owner, "owners": owners, "unavailable_owner": unavailable,
        "state": state, "priority": priority, "due": due,
        "states": Task.STATUS_CHOICES, "priorities": Task.PRIORITY_CHOICES,
        "filtered": bool(query or owner or state or priority or due),
    }


def render_results(request, context, page, fragment):
    partial = request.headers.get("X-Task-Results") == "1"
    response = render(request, fragment if partial else page, context)
    patch_vary_headers(response, ["X-Task-Results"])
    if partial:
        response["X-Task-User"] = str(request.user.pk)
    return response
