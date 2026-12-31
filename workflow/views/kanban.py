from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from workflow.lifecycle import with_eligibility
from workflow.models import Task
from workflow.permissions import visible_tasks
from workflow.services import TaskConflict, TaskProcessingError, set_status
from .feedback import status_fragment
from .saved_views import view_options
from .listing import ASSIGNEE_FIELDS, DUE_ORDER, PRIORITY_ORDER, filtered_tasks, render_results


@login_required
def kanban_board(request):
    response, options = view_options(request, "kanban_board")
    if response:
        return response
    tasks, context = filtered_tasks(request)
    context.update(options)
    # One grouped count keeps page totals accurate without three count queries.
    totals = dict(tasks.values_list("status").annotate(total=Count("pk")))
    columns = []
    for status, title in Task.STATUS_CHOICES:
        key = f"{status}_page"
        order = ("-completed_at", "-pk") if status == "done" else (PRIORITY_ORDER, DUE_ORDER, "pk")
        paginator = Paginator(tasks.filter(status=status).order_by(*order), 25)
        paginator.count = totals.get(status, 0)
        page = paginator.get_page(request.GET.get(key))
        # Sort narrow, scoped IDs first. Join people and check eligibility only
        # for the current page, even when the offset is large.
        ids = page.object_list.values("pk")
        page.object_list = with_eligibility(
            Task.objects.filter(pk__in=ids).select_related("assigned_to")
        ).only(
            "revision", "title", "description", "status", "priority", "due_date", *ASSIGNEE_FIELDS,
        ).order_by(*order)
        links = {}
        for direction, number in (("prev", page.number - 1), ("next", page.number + 1)):
            params = request.GET.copy()
            params[key] = number
            links[direction] = "?" + params.urlencode()
        columns.append({"status": status, "title": title, "page": page, **links})
    context.update(columns=columns, board_view=True)
    for column in columns:
        key = "done_page" if column["status"] == "done" else column["status"]
        context[key] = column["page"]
    return render_results(request, context, "workflow/kanban/kanban_board.html",
                          "workflow/partials/board_results.html")


@login_required
@require_POST
def update_task_status_htmx(request, pk):
    task = get_object_or_404(visible_tasks(request), pk=pk)

    new_status = request.POST.get("status")
    if new_status not in dict(Task.STATUS_CHOICES):
        return render(request, "workflow/partials/kanban_task_card_partial.html", {"task": task}, status=400)
    previous_status = task.status
    try:
        set_status(task, new_status, request.POST.get("expected_revision"), request=request)
    except TaskProcessingError as error:
        task = get_object_or_404(visible_tasks(request), pk=task.pk)
        response = render(request, "workflow/partials/kanban_task_card_partial.html", {"task": task}, status=503)
        if isinstance(error, TaskConflict):
            response.status_code = 409
        response["X-Task-Error"] = str(error)
        return response

    return status_fragment(request, "workflow/partials/kanban_task_card_partial.html", task, previous_status)
