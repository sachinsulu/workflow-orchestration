from django.contrib import admin
from django.shortcuts import redirect

from .forms import TaskForm
from .models import Comment, Task
from .services import TaskProcessingError, save_and_score


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    form = TaskForm
    readonly_fields = ("priority", "workload", "completed_at", "was_on_time")

    def save_model(self, request, obj, form, change):
        save_and_score(obj, fields=form.edit_fields() if change else None)

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        try:
            return super().changeform_view(request, object_id, form_url, extra_context)
        except TaskProcessingError as error:
            self.message_user(request, str(error), level="ERROR")
            return redirect(request.path)


admin.site.register(Comment)
