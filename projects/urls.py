from django.urls import path
from . import views

urlpatterns = [
    path("create/", views.project_create_view, name="project_create"),
]
