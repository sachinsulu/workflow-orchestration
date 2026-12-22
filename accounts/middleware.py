from django.shortcuts import redirect
from django.urls import reverse


class FirstLoginMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (request.user.is_authenticated and request.user.is_first_login
                and request.path_info not in (reverse("change_password"), reverse("logout"))):
            return redirect("change_password")
        return self.get_response(request)
