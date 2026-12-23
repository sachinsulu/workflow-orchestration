from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import render
from django.views.decorators.http import require_safe

from accounts.models import CustomUser
from accounts.workspaces import can_switch
from workflow.models import Task


@login_required
@require_safe
def workspace_summary(request):
    if not can_switch(request.user):
        raise PermissionDenied("Only workspace administrators can compare workspaces.")

    people = dict(CustomUser.objects.filter(is_superuser=False).values_list("is_demo").annotate(n=Count("pk")))
    tasks = {
        row["is_demo"]: row
        for row in Task.objects.values("is_demo").annotate(
            total=Count("pk"),
            todo=Count("pk", filter=Q(status="todo")),
            active=Count("pk", filter=Q(status="in_progress")),
            done=Count("pk", filter=Q(status="done")),
        )
    }
    rows = []
    for label, field in (("People", "people"), ("Tasks", "total"), ("To do", "todo"),
                         ("In progress", "active"), ("Completed", "done")):
        counts = people if field == "people" else {key: item[field] for key, item in tasks.items()}
        real, demo = counts.get(False, 0), counts.get(True, 0)
        rows.append({"label": label, "real": real, "demo": demo, "total": real + demo})
    return render(request, "workflow/dashboard/workspaces.html", {"rows": rows})
