from django.urls import path
from .views import dashboard, kanban, listing, saved_views, tasks

urlpatterns = [
    path("tasks/views/", saved_views.manage_view, name="save_task_view"),
    path("tasks/views/<int:pk>/", saved_views.manage_view, name="manage_task_view"),
    path("tasks/people/", listing.people_search, name="people_search"),
    path('tasks/', tasks.task_list, name='task_list'),
    path('tasks/create/', tasks.create_task, name='create_task'),
    path('tasks/<int:task_id>/update/', tasks.update_task_status, name='update_task_status'),
    path('tasks/<int:pk>/status/htmx/', kanban.update_task_status_htmx, name='update_task_status_htmx'),
    path('tasks/<int:pk>/', tasks.task_detail, name='task_detail'),
    path('dashboard/', dashboard.dashboard, name='dashboard'),
    path('kanban/', kanban.kanban_board, name='kanban_board'),
    path('tasks/<int:pk>/edit/', tasks.edit_task, name='edit_task'),
    path('tasks/<int:pk>/assign/', tasks.retry_assignment, name='retry_assignment'),
    path('tasks/<int:pk>/delete/', tasks.delete_task, name='delete_task'),
    path('manager-dashboard/', dashboard.manager_dashboard, name='manager_dashboard'),
]
