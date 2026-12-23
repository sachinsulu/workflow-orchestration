from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from .models import Task
from .ml_utils import model_warnings
from .forms import TaskForm, CommentForm
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.db.models import Case, When, IntegerField, Q, Count
from django.core.paginator import Paginator

from .services import AlreadySubmitted, CONFLICT, TaskConflict, TaskProcessingError, save_and_score
from myproject.writes import WriteBusy, recoverable_write

from accounts.models import CustomUser
from accounts.decorators import manager_required
from .permissions import visible_tasks


ASSIGNEE_FIELDS = ("assigned_to__username", "assigned_to__name", "assigned_to__first_name", "assigned_to__last_name")
PRIORITY_ORDER = Case(
    When(priority='High', then=0),
    When(priority='Medium', then=1),
    When(priority='Low', then=2),
    default=3,
    output_field=IntegerField()
)


@login_required
@manager_required
def manager_dashboard(request):
    demo_done = Q(is_demo=True, status="done")
    context = visible_tasks(request).aggregate(
        total_tasks=Count("pk"),
        todo_count=Count("pk", filter=Q(status="todo")),
        in_progress_count=Count("pk", filter=Q(status="in_progress")),
        done_count=Count("pk", filter=Q(status="done")),
        high_count=Count("pk", filter=Q(priority="High")),
        medium_count=Count("pk", filter=Q(priority="Medium")),
        low_count=Count("pk", filter=Q(priority="Low")),
        demo_total=Count("pk", filter=Q(is_demo=True)),
        demo_on_time=Count("pk", filter=demo_done & Q(due_date__isnull=False, was_on_time=True)),
        demo_late=Count("pk", filter=demo_done & Q(due_date__isnull=False, was_on_time=False)),
        demo_undated=Count("pk", filter=demo_done & Q(due_date__isnull=True)),
    )
    context["pending_tasks"] = context["todo_count"] + context["in_progress_count"]
    context["completed_tasks"] = context["done_count"]
    context["total_users"] = CustomUser.objects.filter(is_superuser=False, is_demo=request.user.is_demo).count()
    context["model_warnings"] = model_warnings()
    context["demo_counts"] = {
        key: context.pop(f"demo_{key}") for key in ("total", "on_time", "late", "undated")
    }
    return render(request, 'workflow/manager_dashboard.html', context)

@login_required
@manager_required
def create_task(request):
    new_task = Task(is_demo=request.user.is_demo)
    if request.method == 'POST':
        form = TaskForm(request.POST, instance=new_task)
        if form.is_valid():
            task = form.save(commit=False)
            try:
                save_and_score(task)
            except AlreadySubmitted as error:
                messages.info(request, str(error))
                return redirect("task_list")
            except TaskProcessingError as error:
                form.add_error(None, str(error))
                return render(request, "workflow/create_task.html", {"form": form}, status=503)
            if task.assigned_to_id:
                messages.success(request, f"Task created and assigned to {task.assigned_to.username}.")
            else:
                messages.warning(request, "Task created unassigned. No eligible user was available.")
            return redirect("task_list")
    else:
        form = TaskForm(instance=new_task)

    return render(request, 'workflow/create_task.html', {'form': form})


@login_required
def task_list(request):
    sort_by = request.GET.get('sort', 'priority')  # default sort by priority

    tasks = visible_tasks(request).only(
        "revision", "title", "status", "priority", "due_date", *ASSIGNEE_FIELDS,
    )

    # Apply search filter
    query = request.GET.get('q', '')
    if query:
        tasks = tasks.filter(
            Q(title__icontains=query) | Q(description__icontains=query)
        )

    # Apply sorting
    if sort_by == 'priority':
        tasks = tasks.order_by(PRIORITY_ORDER, 'due_date', 'pk')
    elif sort_by == 'due_date':
        tasks = tasks.order_by('due_date', 'pk')
    elif sort_by == 'status':
        tasks = tasks.order_by('status', PRIORITY_ORDER, 'pk')
    else:
        tasks = tasks.order_by('due_date', 'pk')  # fallback

    # Apply pagination (25 tasks per page)
    paginator = Paginator(tasks, 25)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'tasks': page_obj,  # Pass the paginated object instead of the full queryset
        'sort_by': sort_by,
        'query': query,
    }
    return render(request, 'workflow/task_list.html', context)

def _set_status(task, status, revision):
    if status != task.status:
        if revision != str(task.revision):
            raise TaskConflict(CONFLICT)
        task.status = status
        save_and_score(task, fields={"status"})


@login_required
def update_task_status(request, task_id):
    task = get_object_or_404(visible_tasks(request), pk=task_id)

    if request.method == 'POST':
        new_status = request.POST.get('status')

        valid_statuses = [choice[0] for choice in Task.STATUS_CHOICES]
        if new_status not in valid_statuses:
            if request.headers.get("HX-Request"):
                return render(request, "workflow/task_row_partial.html", {"task": task, "error": "Invalid status."})
            messages.error(request, "Invalid status value.")
            return render(request, 'workflow/update_task.html', {'task': task})

        try:
            _set_status(task, new_status, request.POST.get("expected_revision"))
        except TaskProcessingError as error:
            task = get_object_or_404(visible_tasks(request), pk=task.pk)
            if request.headers.get("HX-Request"):
                return render(request, "workflow/task_row_partial.html", {"task": task, "error": str(error)})
            messages.error(request, str(error))
            if isinstance(error, TaskConflict):
                return render(request, "workflow/update_task.html", {"task": task}, status=409)
            return render(request, "workflow/update_task.html", {"task": task, "selected": new_status}, status=503)

        if request.headers.get('HX-Request'):
            # Return just the updated row for HTMX
            response = render(request, 'workflow/task_row_partial.html', {'task': task})
            response["X-Task-Saved"] = str(task.pk)
            return response

        messages.success(request, "Task updated successfully.")
        return redirect('task_list')

    return render(request, 'workflow/update_task.html', {'task': task})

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
    return render(request, 'workflow/kanban_board.html', context)

@login_required
@require_POST
def update_task_status_htmx(request, pk):
    task = get_object_or_404(visible_tasks(request), pk=pk)

    new_status = request.POST.get("status")
    if new_status not in dict(Task.STATUS_CHOICES):
        return render(request, "workflow/kanban_task_card_partial.html", {"task": task}, status=400)
    try:
        _set_status(task, new_status, request.POST.get("expected_revision"))
    except TaskProcessingError as error:
        task = get_object_or_404(visible_tasks(request), pk=task.pk)
        response = render(request, "workflow/kanban_task_card_partial.html", {"task": task}, status=503)
        if isinstance(error, TaskConflict):
            response.status_code = 409
        response["X-Task-Error"] = str(error)
        return response

    return render(request, 'workflow/kanban_task_card_partial.html', {'task': task})

@login_required
def task_detail(request, pk):
    task = get_object_or_404(visible_tasks(request), pk=pk)
    comments = task.comments.select_related('author').all()
    
    if request.method == 'POST':
        form = CommentForm(request.POST)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.task = task
            comment.author = request.user
            try:
                with recoverable_write("comment"):
                    comment.save()
            except WriteBusy as error:
                form.add_error(None, str(error))
                return render(request, "workflow/task_detail.html", {
                    "task": task, "comments": comments, "form": form,
                }, status=503)
            messages.success(request, "Comment added.")
            return redirect('task_detail', pk=task.pk)
    else:
        form = CommentForm()

    context = {
        'task': task,
        'comments': comments,
        'form': form
    }
    return render(request, 'workflow/task_detail.html', context)


@login_required
def dashboard(request):
    tasks = visible_tasks(request)

    context = tasks.aggregate(
        total_tasks=Count("pk"),
        pending_tasks=Count("pk", filter=Q(status__in=["todo", "in_progress"])),
        completed_tasks=Count("pk", filter=Q(status="done")),
    )
    context["notifications"] = [
        "Welcome back!",
        f"You have {context['pending_tasks']} pending tasks.",
    ]
    return render(request, 'workflow/dashboard.html', context)


@login_required
@manager_required
@require_POST
def delete_task(request, pk):
    task = get_object_or_404(visible_tasks(request), pk=pk)
    try:
        with recoverable_write("task deletion"):
            task.delete()
    except WriteBusy as error:
        messages.error(request, str(error))
        return render(request, "workflow/delete_retry.html", {"task": task}, status=503)
    messages.success(request, "Task deleted successfully.")
    return redirect("task_list")


@login_required
@manager_required
def edit_task(request, pk):
    task = get_object_or_404(visible_tasks(request), pk=pk)
    if request.method == 'POST':
        form = TaskForm(request.POST, instance=task)
        if form.is_valid():
            task = form.save(commit=False)
            try:
                save_and_score(task, fields=form.edit_fields())
            except TaskProcessingError as error:
                form.add_error(None, str(error))
                return render(request, "workflow/edit_task.html", {"form": form, "task": task},
                              status=409 if isinstance(error, TaskConflict) else 503)
            messages.success(request, "Task updated successfully.")
            return redirect('task_list')
    else:
        form = TaskForm(instance=task)
    conflict = form.is_bound and form.has_error("__all__", "conflict")
    return render(request, 'workflow/edit_task.html', {'form': form, 'task': task},
                  status=409 if conflict else 200)
