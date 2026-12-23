from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from workflow.models import Task
from workflow.permissions import visible_tasks
from workflow.services import TaskConflict, TaskProcessingError, set_status
from .listing import ASSIGNEE_FIELDS, PRIORITY_ORDER


@login_required
def kanban_board(request):
    tasks = visible_tasks(request).only(
        "revision", "title", "description", "status", "priority", "due_date", *ASSIGNEE_FIELDS,
    )
    active = {"todo": [], "in_progress": []}
    for task in tasks.filter(status__in=active.keys()).order_by(PRIORITY_ORDER, "due_date", "pk"):
        active[task.status].append(task)
    completed = tasks.filter(status="done").order_by("-completed_at", "-pk")
    context = {
        "todo": active["todo"],
        "in_progress": active["in_progress"],
        "done_page": Paginator(completed, 25).get_page(request.GET.get("done_page")),
    }
    return render(request, 'workflow/kanban/kanban_board.html', context)


@login_required
@require_POST
def update_task_status_htmx(request, pk):
    task = get_object_or_404(visible_tasks(request), pk=pk)

    new_status = request.POST.get("status")
    if new_status not in dict(Task.STATUS_CHOICES):
        return render(request, "workflow/partials/kanban_task_card_partial.html", {"task": task}, status=400)
    try:
        set_status(task, new_status, request.POST.get("expected_revision"))
    except TaskProcessingError as error:
        task = get_object_or_404(visible_tasks(request), pk=task.pk)
        response = render(request, "workflow/partials/kanban_task_card_partial.html", {"task": task}, status=503)
        if isinstance(error, TaskConflict):
            response.status_code = 409
        response["X-Task-Error"] = str(error)
        return response

    return render(request, 'workflow/partials/kanban_task_card_partial.html', {'task': task})
