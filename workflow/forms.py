from uuid import uuid4

from django import forms
from .models import Task, Comment
from django.utils import timezone
from accounts.permissions import assignment_candidates
from .services import CONFLICT


class TaskForm(forms.ModelForm):
    expected_revision = forms.IntegerField(required=False, widget=forms.HiddenInput)
    submission_key = forms.UUIDField(
        initial=uuid4, widget=forms.HiddenInput,
        error_messages={"required": "Reopen Create Task in a new tab to get a fresh form."},
    )

    def clean_submission_key(self):
        key = self.cleaned_data["submission_key"]
        if self.instance._state.adding:
            self.instance.submission_id = key
        return key

    class Meta:
        model = Task
        fields = ['title', 'description', 'due_date', 'status', 'assigned_to']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'due_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'assigned_to': forms.Select(attrs={'class': 'form-select'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['submission_key'].required = self.instance._state.adding
        if not self.instance._state.adding:
            self.initial["expected_revision"] = self.instance.revision
        today = timezone.localdate()
        original = self.instance.due_date
        self.fields["due_date"].widget.attrs["min"] = min(today, original or today).isoformat()
        field = self.fields["assigned_to"]
        field.queryset = assignment_candidates(demo=self.instance.is_demo).order_by("username")
        field.empty_label = "Unassigned" if self.instance.pk else "Assign automatically"
        if self.instance.assigned_to_id:
            # Retain a previous assignee who has since become ineligible.
            existing = field.queryset.model.objects.filter(pk=self.instance.assigned_to_id, is_demo=self.instance.is_demo)
            field.queryset = (field.queryset | existing).order_by("username")

    def clean(self):
        data = super().clean()
        if self.instance.pk:
            if data.get("expected_revision") != self.instance.revision:
                raise forms.ValidationError(CONFLICT, code="conflict")
            if self.instance.status == data.get("status") == "done" and "due_date" in self.changed_data:
                self.add_error("due_date", "Reopen the task before changing its deadline.")
        return data

    def edit_fields(self):
        fields = set(self.changed_data) - {"submission_key", "expected_revision"}
        if self.add_prefix("assigned_to") not in self.data:
            fields.discard("assigned_to")
        return fields

    def clean_assigned_to(self):
        if self.instance.pk and self.add_prefix("assigned_to") not in self.data:
            return self.instance.assigned_to
        return self.cleaned_data["assigned_to"]

    def clean_due_date(self):
        due_date = self.cleaned_data.get('due_date')
        if due_date and due_date < timezone.localdate():
            # Allow editing an existing task whose due_date is already past
            original = getattr(self.instance, 'due_date', None)
            if due_date != original:
                raise forms.ValidationError("Due date cannot be in the past.")
        return due_date

class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ['text']
        widgets = {
            'text': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Leave a comment...'}),
        }
        labels = {
            'text': 'Comment'
        }