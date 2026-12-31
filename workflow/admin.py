from django.contrib import admin
from django.db import OperationalError
from django.shortcuts import redirect, render

from accounts.permissions import can_manage_tasks
from .forms import TaskForm
from .services.tasks import claim_deletion, deletion_review
from .models import Comment, Task
from .services import AlreadySubmitted, TaskConflict, TaskProcessingError, raise_if_locked, save_and_score


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    form = TaskForm
    change_form_template = "workflow/tasks/admin_task_form.html"
    readonly_fields = ("priority", "workload", "completed_at", "was_on_time")

    def get_queryset(self, request):
        return super().get_queryset(request).filter(is_demo=request.user.is_demo)

    delete_confirmation_template = "workflow/tasks/admin_delete.html"
    # Bulk deletion cannot confirm a separate revision per selected task.
    actions = None

    def render_delete_form(self, request, context):
        context.update(deletion_review(context["object"], request))
        return super().render_delete_form(request, context)

    def delete_model(self, request, obj):
        claim_deletion(obj, request)
        super().delete_model(request, obj)

    def delete_view(self, request, object_id, extra_context=None):
        try:
            try:
                return super().delete_view(request, object_id, extra_context)
            except OperationalError as error:
                raise_if_locked(error, "admin deletion")
                raise
        except TaskProcessingError as error:
            return render(request, "workflow/tasks/admin_delete_error.html", {
                **self.admin_site.each_context(request),
                "title": "Task deletion failed", "reason": str(error),
            }, status=409 if isinstance(error, TaskConflict) else 503)

    def get_exclude(self, request, obj=None):
        return ("status",) if obj is None else ()

    def save_model(self, request, obj, form, change):
        save_and_score(obj, request=request, fields=form.edit_fields() if change else None)

    def get_form(self, request, obj=None, **kwargs):
        base = super().get_form(request, obj, **kwargs)

        class ScopedForm(base):
            def __init__(self, *args, **options):
                super().__init__(*args, manager=can_manage_tasks(request), **options)

        form = ScopedForm
        if obj is None and request.user.is_demo:
            class DemoForm(form):
                def __init__(self, *args, **options):
                    options["instance"] = Task(is_demo=True)
                    super().__init__(*args, **options)
            form = DemoForm
        failure = getattr(request, "task_save_error", None)
        if not failure:
            return form

        # Rebind the POST after rollback without allowing a second save.
        class FailedForm(form):
            def clean(self):
                data = super().clean()
                self.add_error(None, failure)
                return data

        return FailedForm

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        changeform = super().changeform_view
        try:
            try:
                return changeform(request, object_id, form_url, extra_context)
            except OperationalError as error:
                # Admin also wraps the save and its audit log in an outer transaction.
                if request.method == "POST":
                    raise_if_locked(error, "admin edit" if object_id else "admin create")
                raise
        except AlreadySubmitted as error:
            self.message_user(request, str(error))
            return redirect("admin:workflow_task_changelist")
        except TaskProcessingError as error:
            request.task_save_error = str(error)
            response = changeform(request, object_id, form_url, extra_context)
            response.status_code = 409 if isinstance(error, TaskConflict) else 503
            return response


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    def get_queryset(self, request):
        return super().get_queryset(request).filter(task__is_demo=request.user.is_demo)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name in ("task", "author"):
            kwargs["queryset"] = db_field.related_model.objects.filter(is_demo=request.user.is_demo)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
