"""Private filter presets. Task queries always use the current request's permissions."""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from accounts.models import CustomUser
from accounts.permissions import can_manage_tasks
from accounts.workspaces import workspace_is_demo, workspace_url
from config.writes import WriteBusy, recoverable_write
from workflow.models import SavedTaskView, Task


class ViewForm(forms.Form):
    name = forms.CharField(max_length=60)
    q = forms.CharField(required=False, max_length=255, strip=False)
    state = forms.ChoiceField(required=False, choices=[*Task.STATUS_CHOICES, ("open", "Open")])
    priority = forms.ChoiceField(required=False, choices=Task.PRIORITY_CHOICES)
    due = forms.ChoiceField(required=False, choices=[("today", "Today"), ("overdue", "Overdue")])
    owner = forms.CharField(required=False, max_length=18)
    sort = forms.ChoiceField(required=False, choices=[
        ("queue", "Grouped"), ("priority", "Priority"), ("due_date", "Due date"), ("status", "Status"),
    ])

    def __init__(self, request):
        data = request.GET.copy()
        data["name"] = request.POST.get("name", "")
        super().__init__(data)
        self.request = request

    def clean_owner(self):
        owner = self.cleaned_data["owner"]
        if not owner:
            return ""
        if can_manage_tasks(self.request):
            if owner == "unassigned":
                return owner
            if owner.isascii() and owner.isdecimal() and CustomUser.objects.filter(
                pk=owner, is_demo=workspace_is_demo(self.request), is_superuser=False,
            ).exists():
                return str(int(owner))
        raise forms.ValidationError("Choose an available owner.")


def personal_views(request):
    return SavedTaskView.objects.filter(user=request.user, is_demo=workspace_is_demo(request))


def view_options(request, route):
    if route == "kanban_board" and request.headers.get("X-Task-Results") == "1":
        # The board toolbar lives outside the refreshed lanes.
        return None, {}
    views = list(personal_views(request))
    default = None
    for view in views:
        if view.is_default:
            default = view
        if view.filters.get("owner") and not can_manage_tasks(request):
            view.url = None
        else:
            view.url = workspace_url(request, route, query=view.filters)
    # Expand the default into ordinary filters so paging, returns and refreshes
    # use the same URL. Explicit deep links always win.
    if default and not request.GET and request.headers.get("X-Task-Results") != "1":
        if default.url:
            return redirect(default.url), {}
        messages.warning(request, "Your default view requires manager access. Showing your tasks.")
    return None, {"saved_views": views, "default_view": default}


@login_required
@require_POST
def manage_view(request, pk=None):
    views = personal_views(request)
    route = "kanban_board" if request.POST.get("surface") == "board" else "task_list"
    destination = workspace_url(request, route, query=request.GET or {"all": "1"})
    action = request.POST.get("action")
    try:
        with recoverable_write("saved task view"):
            if pk is None:
                form = ViewForm(request)
                if not form.is_valid():
                    messages.error(request, next(iter(form.errors.values()))[0])
                    return redirect(destination)
                filters = {k: v for k, v in form.cleaned_data.items() if k != "name" and v}
                if filters.get("sort") == "queue":
                    filters.pop("sort")
                if not filters:
                    messages.error(request, "Apply a filter or change the sort order first.")
                    return redirect(destination)
                SavedTaskView.objects.create(
                    user=request.user, is_demo=workspace_is_demo(request),
                    name=form.cleaned_data["name"], filters=filters,
                )
                messages.success(request, "View saved.")
            else:
                view = get_object_or_404(views.select_for_update(), pk=pk)
                if action == "delete":
                    view.delete()
                    messages.success(request, "View deleted.")
                elif action == "rename":
                    name = request.POST.get("name", "").strip()
                    if not 1 <= len(name) <= 60:
                        messages.error(request, "Enter a name of 1 to 60 characters.")
                        return redirect(destination)
                    view.name = name
                    view.save(update_fields=["name"])
                    messages.success(request, "View renamed.")
                elif action == "default":
                    if view.filters.get("owner") and not can_manage_tasks(request):
                        messages.error(request, "This view requires manager access.")
                        return redirect(destination)
                    views.filter(is_default=True).update(is_default=False)
                    view.is_default = True
                    view.save(update_fields=["is_default"])
                    messages.success(request, "Default set for the board and task list.")
                elif action == "unset":
                    view.is_default = False
                    view.save(update_fields=["is_default"])
                    messages.success(request, "Default removed.")
                else:
                    messages.error(request, "Unknown view action.")
    except IntegrityError:
        messages.error(request, "Could not save the view. Check for a duplicate name and try again.")
    except WriteBusy as error:
        messages.error(request, str(error))
    return redirect(destination)
