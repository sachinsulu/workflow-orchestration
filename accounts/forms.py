from django import forms
from django.contrib.auth.forms import SetPasswordForm, UsernameField
from django.contrib.auth.password_validation import validate_password
from .permissions import APPROVAL_ROLES
from .models import SignupRequest, CustomUser

class SignupRequestForm(forms.ModelForm):
    class Meta:
        model = SignupRequest
        fields = ['name', 'employee_id']
        labels = {"name": "Employee name", "employee_id": "Employee ID"}
        widgets = {"name": forms.TextInput(attrs={"autocomplete": "name"})}

    def clean_name(self):
        name = self.cleaned_data.get('name', '').strip()
        if len(name) < 2:
            raise forms.ValidationError("Name must be at least 2 characters.")
        return name

    def clean_employee_id(self):
        employee_id = self.cleaned_data.get('employee_id', '').strip()
        if not employee_id.isalnum():
            raise forms.ValidationError("Employee ID must be alphanumeric.")
            
        if SignupRequest.objects.filter(employee_id=employee_id).exists():
            raise forms.ValidationError("This Employee ID has already been requested.")
        if CustomUser.objects.filter(employee_id=employee_id).exists():
            raise forms.ValidationError("This Employee ID is already registered.")
        return employee_id

class UserProfileForm(forms.ModelForm):
    def save(self, commit=True):
        user = super().save(commit=False)
        if commit:
            user.save(update_fields=self.changed_data)
        return user

    class Meta:
        model = CustomUser
        fields = ['name', 'email', 'department', 'phone_number']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'department': forms.TextInput(attrs={'class': 'form-control'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-control'}),
        }


class ApprovalForm(forms.ModelForm):
    password = forms.CharField(strip=False, widget=forms.PasswordInput)
    role = forms.ChoiceField(choices=APPROVAL_ROLES, initial="Member")

    class Meta:
        model = CustomUser
        fields = ["username"]
        field_classes = {"username": UsernameField}

    def _post_clean(self):
        super()._post_clean()
        password = self.cleaned_data.get("password")
        if password:
            try:
                validate_password(password, self.instance)
            except forms.ValidationError as error:
                self.add_error("password", error)


class InitialPasswordForm(SetPasswordForm):
    def clean_new_password1(self):
        password = self.cleaned_data["new_password1"]
        if self.user.check_password(password):
            raise forms.ValidationError("Choose a password different from the temporary password.")
        return password
