"""
URL configuration for the workflow project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include

from accounts import views as accounts
from workflow.views.workspaces import workspace_summary

# Account settings, signup approvals and Django admin stay outside the demo routes.
demo_patterns = [
    path("", accounts.home, name="home"),
    path("users/", accounts.user_list, name="user_list"),
    path("", include("workflow.urls")),
]

urlpatterns = [
    path("workspaces/", workspace_summary, name="workspace_summary"),
    path("demo/", include((demo_patterns, "demo"))),
    path('', include('accounts.urls')),
    path('admin/', admin.site.urls),
    path('', include('workflow.urls')),

    
]
