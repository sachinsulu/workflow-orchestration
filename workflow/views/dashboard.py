from django.contrib.auth.decorators import login_required
from django.db.models import Count, OuterRef, Q, Subquery
from django.utils import timezone
from django.shortcuts import render

from accounts.decorators import manager_required
from accounts.models import CustomUser
from accounts.workspaces import workspace_is_demo
from workflow.ml.inference import model_warnings
from workflow.permissions import visible_tasks


@login_required
@manager_required
def manager_dashboard(request):
    demo_done = Q(is_demo=True, status="done")
    tasks = visible_tasks(request)
    open_work = Q(status__in=["todo", "in_progress"])
    context = tasks.aggregate(
        overdue_count=Count("pk", filter=open_work & Q(due_date__lt=timezone.localdate())),
        unassigned_count=Count("pk", filter=open_work & Q(assigned_to=None)),
        total_tasks=Count("pk"),
        todo_count=Count("pk", filter=Q(status="todo")),
        in_progress_count=Count("pk", filter=Q(status="in_progress")),
        done_count=Count("pk", filter=Q(status="done")),
        high_count=Count("pk", filter=Q(priority="High")),
        medium_count=Count("pk", filter=Q(priority="Medium")),
        low_count=Count("pk", filter=Q(priority="Low")),
        original_dated=Count("pk", filter=Q(status="done", original_was_on_time__isnull=False)),
        original_met=Count("pk", filter=Q(status="done", original_was_on_time=True)),
        final_dated=Count("pk", filter=Q(status="done", due_date__isnull=False, was_on_time__isnull=False)),
        final_met=Count("pk", filter=Q(status="done", due_date__isnull=False, was_on_time=True)),
        demo_total=Count("pk", filter=Q(is_demo=True)),
        demo_on_time=Count("pk", filter=demo_done & Q(due_date__isnull=False, was_on_time=True)),
        demo_late=Count("pk", filter=demo_done & Q(due_date__isnull=False, was_on_time=False)),
        demo_undated=Count("pk", filter=demo_done & Q(due_date__isnull=True)),
    )
    # Group by the owner ID before looking up usernames for ranked results.
    username = CustomUser.objects.filter(pk=OuterRef("assigned_to_id")).values("username")[:1]
    context["workloads"] = (tasks.filter(open_work, assigned_to__isnull=False)
                            .values("assigned_to_id")
                            .annotate(total=Count("pk"))
                            .annotate(assigned_to__username=Subquery(username))
                            .order_by("-total", "assigned_to_id")[:5])
    context["pending_tasks"] = context["todo_count"] + context["in_progress_count"]
    context["completed_tasks"] = context["done_count"]
    context["total_users"] = CustomUser.objects.filter(is_superuser=False, is_demo=workspace_is_demo(request)).count()
    context["model_warnings"] = model_warnings()
    context["demo_counts"] = {
        key: context.pop(f"demo_{key}") for key in ("total", "on_time", "late", "undated")
    }
    return render(request, 'workflow/dashboard/manager_dashboard.html', context)


@login_required
def dashboard(request):
    tasks = visible_tasks(request)

    context = tasks.aggregate(
        total_tasks=Count("pk"),
        pending_tasks=Count("pk", filter=Q(status__in=["todo", "in_progress"])),
        todo_count=Count("pk", filter=Q(status="todo")),
        in_progress_count=Count("pk", filter=Q(status="in_progress")),
        completed_tasks=Count("pk", filter=Q(status="done")),
    )
    return render(request, 'workflow/dashboard/dashboard.html', context)
