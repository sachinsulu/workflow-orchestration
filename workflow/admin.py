from django.contrib import admin
from django.db import transaction

from .forms import TaskForm
from .models import Comment, Task
from .tasks import assign_and_score_task_async, recalculate_task_priority_async


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    form = TaskForm
    readonly_fields = ("priority", "workload", "completed_at", "was_on_time")

    def save_model(self, request, obj, form, change):
        if change:
            fields = form.edit_fields()
            if not fields:
                return
            obj.save(update_fields=fields)
        else:
            super().save_model(request, obj, form, change)
        job = recalculate_task_priority_async
        if not change and obj.auto_assign_pending:
            job = assign_and_score_task_async
        transaction.on_commit(lambda: job.delay(obj.pk))


admin.site.register(Comment)
