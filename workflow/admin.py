from django.contrib import admin
from django.db import OperationalError
from django.shortcuts import redirect

from .forms import TaskForm
from .models import Comment, Task
from .services import AlreadySubmitted, TaskProcessingError, raise_if_locked, save_and_score


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    form = TaskForm
    change_form_template = "workflow/admin_task_form.html"
    readonly_fields = ("priority", "workload", "completed_at", "was_on_time")

    def save_model(self, request, obj, form, change):
        save_and_score(obj, fields=form.edit_fields() if change else None)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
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
            response.status_code = 503
            return response


admin.site.register(Comment)
