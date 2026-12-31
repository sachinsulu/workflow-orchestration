from functools import wraps

from django.db.models import Count, F, Q
from django.utils import timezone
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.core.paginator import Paginator
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.contrib.auth.models import Group
from django.contrib.auth.forms import PasswordChangeForm
from django.db import IntegrityError, transaction
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.views.decorators.http import require_POST
from config.writes import WriteBusy, recoverable_write
from .forms import ApprovalForm, InitialPasswordForm, SignupRequestForm, UserProfileForm
from .models import SignupRequest, CustomUser
from .decorators import manager_required
from .permissions import assignment_candidates, assignment_ready
from .workspaces import workspace_is_demo
from workflow.permissions import visible_tasks


@login_required
def home(request):
    pending_tasks = visible_tasks(request).filter(status__in=['todo', 'in_progress'])
    return render(request, 'accounts/home.html', {
        **pending_tasks.aggregate(
            pending_tasks_count=Count("pk"),
            active_count=Count("pk", filter=Q(status="in_progress")),
            today_count=Count("pk", filter=Q(due_date=timezone.localdate())),
        ),
        "upcoming": pending_tasks.order_by(F("due_date").asc(nulls_last=True), "pk")[:5],
    })

def signup_request_view(request):
    if request.method == 'POST':
        form = SignupRequestForm(request.POST)
        if form.is_valid():
            try:
                with recoverable_write("signup"):
                    form.save()
            except WriteBusy as error:
                form.add_error(None, str(error))
                return render(request, "accounts/auth/signup_request.html", {"form": form}, status=503)
            except IntegrityError:
                if not SignupRequest.objects.filter(employee_id=form.cleaned_data["employee_id"]).exists():
                    raise
                form.add_error("employee_id", "This employee ID has already been requested.")
                return render(request, "accounts/auth/signup_request.html", {"form": form}, status=409)
            messages.success(request, "Signup request sent! Please wait for admin approval.")
            request.session["signup_sent"] = True
            return redirect('signup_request')
        else:
            messages.error(request, "There was an error with your submission. Please check the form below.")
    else:
        form = SignupRequestForm()
    return render(request, 'accounts/auth/signup_request.html', {
        'form': form, 'sent': request.session.pop("signup_sent", False) and request.method == "GET",
    })


def superuser_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied("Superuser access is required.")
        return view(request, *args, **kwargs)
    return wrapped


def _requests(request):
    query = request.GET.get("q", "").strip()
    records = SignupRequest.objects.all()
    if query:
        records = records.filter(Q(name__icontains=query) | Q(employee_id__icontains=query))
    return records.order_by("created_at", "pk")


def _return_to_requests(request):
    params = {}
    if query := request.GET.get("q", "").strip():
        params["q"] = query
    if request.GET.get("page"):
        params["page"] = Paginator(_requests(request), 25).get_page(request.GET["page"]).number
    return redirect(reverse("pending_requests", query=params))


@login_required
@superuser_required
def pending_requests_view(request):
    signup_requests = _requests(request)
    signup_requests = Paginator(signup_requests, 25).get_page(request.GET.get('page'))
    return render(request, 'accounts/users/pending_requests.html', {'requests': signup_requests})


@login_required
@superuser_required
def create_user_from_request(request, request_id):
    signup_req = get_object_or_404(SignupRequest, id=request_id)
    account = CustomUser(name=signup_req.name, employee_id=signup_req.employee_id)
    form = ApprovalForm(request.POST if request.method == "POST" else None, instance=account)
    if request.method == "POST" and form.is_valid():
        role = form.cleaned_data["role"]
        try:
            with transaction.atomic():
                pending = get_object_or_404(SignupRequest.objects.select_for_update(), pk=request_id)
                account.name = pending.name
                account.employee_id = pending.employee_id
                account.set_password(form.cleaned_data["password"])
                account.save()
                group, _ = Group.objects.get_or_create(name=role)
                account.groups.add(group)
                pending.delete()
        except IntegrityError:
            form.add_error(None, "This username or employee ID is already registered.")
        else:
            messages.success(request, f"User {account.username} created with role {role}.")
            return _return_to_requests(request)

    return render(request, "accounts/users/create_user.html", {"signup_req": signup_req, "form": form})


def login_view(request):
    target = request.GET.get("next", "")
    if not target.startswith("/") or not url_has_allowed_host_and_scheme(target, allowed_hosts=set()):
        target = reverse("home")
    if request.user.is_authenticated:
        return redirect(target)

    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            if user.is_first_login:
                if target != reverse("home"):
                    request.session["after_setup"] = target
                return redirect('change_password')
            return redirect(target)
        else:
            messages.error(request, "Invalid credentials")

    return render(request, 'accounts/auth/login.html')


@login_required
@require_POST
def logout_view(request):
    logout(request)
    return redirect('login')


@login_required
def change_password_view(request):
    user = request.user
    form_type = InitialPasswordForm if user.is_first_login else PasswordChangeForm
    form = form_type(user, request.POST if request.method == "POST" else None)
    if "old_password" in form.fields:
        form.fields["old_password"].label = "Current password"
    form.fields["new_password2"].label = "Confirm new password"
    form.fields["new_password2"].help_text = ""
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        user.is_first_login = False
        user.save(update_fields=["password", "is_first_login"])
        update_session_auth_hash(request, user)
        messages.success(request, "Password changed successfully.")
        return redirect(request.session.pop("after_setup", None) or reverse("profile"))
    return render(request, "accounts/auth/change_password.html", {"form": form})


@login_required
def profile_view(request):
    user = request.user
    return render(request, 'accounts/profile/profile.html', {'user': user})


@login_required
def profile_edit_view(request):
    user = request.user
    if request.method == 'POST':
        form = UserProfileForm(request.POST, instance=user)
        if form.is_valid():
            try:
                with recoverable_write("profile edit"):
                    form.save()
            except WriteBusy as error:
                form.add_error(None, str(error))
                return render(request, "accounts/profile/profile_edit.html", {"form": form}, status=503)
            messages.success(request, "Profile updated successfully.")
            return redirect('profile')
    else:
        form = UserProfileForm(instance=user)
    return render(request, 'accounts/profile/profile_edit.html', {'form': form})


@login_required
@manager_required
def user_list(request):
    users = (
        CustomUser.objects.filter(is_superuser=False, is_demo=workspace_is_demo(request))
        .only("name", "first_name", "last_name", "username", "employee_id", "department", "phone_number", "email", "is_superuser", "is_active")
        .prefetch_related("groups")
    )
    if query := request.GET.get("q", "").strip():
        users = users.filter(Q(name__icontains=query) | Q(employee_id__icontains=query) |
                             Q(username__icontains=query) | Q(first_name__icontains=query) |
                             Q(last_name__icontains=query))
    eligible = assignment_candidates(demo=workspace_is_demo(request))
    users = users.annotate(ready=assignment_ready())
    users = Paginator(users.order_by("username", "pk"), 25).get_page(request.GET.get("page"))
    for person in users:
        person.admin_role = any(group.name == "Admin" for group in person.groups.all())
    return render(request, "accounts/users/user_list.html", {
        "users": users, "eligible_count": eligible.count(),
    })


@login_required
@superuser_required
@require_POST
def delete_signup_request(request, request_id):
    signup_request = get_object_or_404(SignupRequest, id=request_id)
    signup_request.delete()
    messages.success(request, "Signup request deleted successfully.")
    return _return_to_requests(request)
