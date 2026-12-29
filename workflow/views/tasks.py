from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import manager_required
from accounts.models import CustomUser
from accounts.permissions import can_manage_tasks
from accounts.workspaces import workspace_is_demo, workspace_url
from config.writes import WriteBusy, recoverable_write
from workflow.forms import CommentForm, TaskForm
from workflow.lifecycle import with_eligibility
from workflow.models import Comment, Task
from workflow.permissions import visible_tasks
from workflow.services import AlreadySubmitted, TaskConflict, TaskProcessingError, save_and_score, set_status
from workflow.services.tasks import claim_deletion
from .feedback import status_fragment
from .listing import ASSIGNEE_FIELDS, DUE_ORDER, PRIORITY_ORDER, STATUS_ORDER


@login_required
@manager_required
def create_task(request):
    new_task = Task(is_demo=workspace_is_demo(request))
    if request.method == 'POST':
        form = TaskForm(request.POST, instance=new_task)
        if form.is_valid():
            task = form.save(commit=False)
            try:
                save_and_score(task, request=request)
            except AlreadySubmitted as error:
                messages.info(request, str(error))
                return redirect(workspace_url(request, "task_list"))
            except TaskProcessingError as error:
                form.add_error(None, str(error))
                return render(request, "workflow/tasks/create_task.html", {"form": form}, status=503)
            if task.assigned_to_id:
                messages.success(request, f"Task created and assigned to {task.assigned_to.username}.")
            else:
                messages.warning(request, "Task created unassigned. No eligible user was available.")
            return redirect(workspace_url(request, "task_list"))
    else:
        form = TaskForm(instance=new_task)

    return render(request, 'workflow/tasks/create_task.html', {'form': form})


def _list_params(request):
    return {key: request.GET[key] for key in ("q", "sort", "owner", "page") if key in request.GET}


def filtered_tasks(request):
    tasks = with_eligibility(visible_tasks(request)).only(
        "revision", "title", "status", "priority", "due_date", *ASSIGNEE_FIELDS,
    )

    unavailable_owner = False
    owners = []
    owner = ""
    if can_manage_tasks(request):
        owners = list(CustomUser.objects.filter(
            pk__in=tasks.values("assigned_to_id"), is_demo=workspace_is_demo(request),
        ).only("username", "name", "first_name", "last_name").order_by("username"))
        owner = request.GET.get("owner", "")
        if owner == "unassigned":
            tasks = tasks.filter(assigned_to=None)
        elif owner in {str(person.pk) for person in owners}:
            tasks = tasks.filter(assigned_to_id=owner)
        elif owner:
            unavailable_owner = True
            tasks = tasks.none()

    # Apply search filter
    query = request.GET.get('q', '')
    if query:
        tasks = tasks.filter(
            Q(title__icontains=query) | Q(description__icontains=query)
        )

    return tasks, owners, owner, unavailable_owner, query


@login_required
def task_list(request):
    tasks, owners, owner, unavailable_owner, query = filtered_tasks(request)
    sort_by = request.GET.get("sort", "queue")
    if sort_by not in ("queue", "priority", "due_date", "status"):
        sort_by = "queue"
    orders = {
        "priority": (PRIORITY_ORDER, DUE_ORDER),
        "due_date": (DUE_ORDER, PRIORITY_ORDER),
        "status": (STATUS_ORDER, PRIORITY_ORDER, DUE_ORDER),
        "queue": (STATUS_ORDER, PRIORITY_ORDER, DUE_ORDER),
    }
    tasks = tasks.order_by(*orders[sort_by], "pk")

    # Apply pagination (25 tasks per page)
    paginator = Paginator(tasks, 25)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'tasks': page_obj,  # Pass the paginated object instead of the full queryset
        'sort_by': sort_by,
        'owners': owners,
        'unavailable_owner': unavailable_owner,
        'owner': owner,
        'query': query,
    }
    return render(request, 'workflow/tasks/task_list.html', context)


@login_required
def update_task_status(request, task_id):
    task = get_object_or_404(visible_tasks(request), pk=task_id)

    if request.method == 'POST':
        new_status = request.POST.get('status')

        valid_statuses = [choice[0] for choice in Task.STATUS_CHOICES]
        if new_status not in valid_statuses:
            if request.headers.get("HX-Request"):
                response = render(request, "workflow/partials/task_row_partial.html", {"task": task, "error": "Invalid status."})
                response["X-Task-Error"] = "Invalid status."
                return response
            messages.error(request, "Invalid status value.")
            return render(request, 'workflow/tasks/update_task.html', {'task': task})

        previous_status = task.status
        try:
            set_status(task, new_status, request.POST.get("expected_revision"), request=request)
        except TaskProcessingError as error:
            task = get_object_or_404(visible_tasks(request), pk=task.pk)
            if request.headers.get("HX-Request"):
                response = render(request, "workflow/partials/task_row_partial.html", {"task": task, "error": str(error)})
                if isinstance(error, TaskConflict):
                    response["X-Task-Conflict"] = "1"
                response["X-Task-Error"] = str(error)
                return response
            messages.error(request, str(error))
            if isinstance(error, TaskConflict):
                return render(request, "workflow/tasks/update_task.html", {"task": task}, status=409)
            return render(request, "workflow/tasks/update_task.html", {"task": task, "selected": new_status}, status=503)

        if request.headers.get('HX-Request'):
            return status_fragment(request, "workflow/partials/task_row_partial.html", task, previous_status)

        if previous_status == task.status:
            messages.info(request, f"Task is already in {task.get_status_display()}.")
        else:
            messages.success(request, f"Task moved to {task.get_status_display()}.")
        return redirect(workspace_url(request, "task_list", query=_list_params(request)))

    return render(request, 'workflow/tasks/update_task.html', {'task': task})


@login_required
def task_detail(request, pk):
    task = get_object_or_404(visible_tasks(request), pk=pk)
    thread = task.comments.select_related("author").order_by("-created_at", "-pk")
    comments = Paginator(thread, 25).get_page(request.GET.get("comments"))

    if request.method == 'POST':
        form = CommentForm(request.POST)
        if form.is_valid():
            try:
                with recoverable_write("comment"):
                    comment, created = Comment.objects.get_or_create(
                        submission_key=form.cleaned_data["submission_key"],
                        defaults={"task": task, "author": request.user, "text": form.cleaned_data["text"]},
                    )
                if (comment.task_id, comment.author_id, comment.text) != (
                    task.pk, request.user.pk, form.cleaned_data["text"]
                ):
                    form.add_error(None, "This comment form has already been used. Reload before posting.")
                    return render(request, "workflow/tasks/task_detail.html", {
                        "task": task, "comments": comments, "form": form,
                    }, status=409)
            except WriteBusy as error:
                form.add_error(None, str(error))
                return render(request, "workflow/tasks/task_detail.html", {
                    "task": task, "comments": comments, "form": form,
                }, status=503)
            messages.success(request, "Comment added." if created else "Comment already posted.")
            return redirect(workspace_url(request, "task_detail", task.pk, query=_list_params(request)))
    else:
        form = CommentForm()

    context = {
        'task': task,
        'comments': comments,
        'form': form
    }
    return render(request, 'workflow/tasks/task_detail.html', context)


@login_required
@manager_required
@require_POST
def delete_task(request, pk):
    task = get_object_or_404(visible_tasks(request), pk=pk)
    try:
        with recoverable_write("task deletion"):
            claim_deletion(task, request.POST.get("expected_revision"))
            task.delete()
    except TaskConflict as error:
        messages.error(request, str(error))
        return render(request, "workflow/tasks/delete_retry.html", {"task": task, "conflict": True}, status=409)
    except (WriteBusy, TaskProcessingError) as error:
        messages.error(request, str(error))
        return render(request, "workflow/tasks/delete_retry.html", {"task": task, "reason": str(error)}, status=503)
    messages.success(request, "Task deleted successfully.")
    params = _list_params(request)
    if "page" in params:
        # Reuse the list filters to clamp the redirect when its last row disappeared.
        params["page"] = Paginator(filtered_tasks(request)[0].order_by("pk"), 25).get_page(params["page"]).number
    return redirect(workspace_url(request, "task_list", query=params))


@login_required
@manager_required
@require_POST
def retry_assignment(request, pk):
    task = get_object_or_404(visible_tasks(request), pk=pk)
    try:
        if request.POST.get("expected_revision") != str(task.revision):
            raise TaskConflict("Task changed. Review the current assignment.")
        save_and_score(task, request=request, retry_assignment=True)
    except TaskProcessingError as error:
        messages.error(request, str(error))
        return render(request, "workflow/tasks/assignment_retry.html", {"task": task},
                      status=409 if isinstance(error, TaskConflict) else 503)
    if task.assigned_to_id:
        messages.success(request, f"Assigned to {task.assigned_to.username}.")
    else:
        messages.warning(request, "Still unassigned. No eligible employee has completed setup in this workspace.")
    return redirect(workspace_url(request, "task_detail", pk, query=_list_params(request)))


@login_required
@manager_required
def edit_task(request, pk):
    task = get_object_or_404(visible_tasks(request), pk=pk)
    if request.method == 'POST':
        form = TaskForm(request.POST, instance=task)
        if form.is_valid():
            task = form.save(commit=False)
            try:
                save_and_score(task, fields=form.edit_fields(), request=request)
            except TaskProcessingError as error:
                form.add_error(None, str(error))
                return render(request, "workflow/tasks/edit_task.html", {"form": form, "task": task},
                              status=409 if isinstance(error, TaskConflict) else 503)
            if form.edit_fields():
                messages.success(request, "Task updated successfully.")
            else:
                messages.info(request, "No changes made.")
            return redirect(workspace_url(request, "task_list", query=_list_params(request)))
    else:
        form = TaskForm(instance=task)
    conflict = form.is_bound and form.has_error("__all__", "conflict")
    return render(request, 'workflow/tasks/edit_task.html', {'form': form, 'task': task},
                  status=409 if conflict else 200)
