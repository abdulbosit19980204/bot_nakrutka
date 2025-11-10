from django.urls import path

from .views import DashboardSummaryAPIView, DashboardView, execute_job, run_debug_task

urlpatterns = [
    path("", DashboardView.as_view(), name="dashboard"),
    path("api/summary/", DashboardSummaryAPIView.as_view(), name="dashboard-summary"),
    path("run-task/", run_debug_task, name="dashboard-run-task"),
    path("jobs/<int:job_id>/execute/", execute_job, name="dashboard-execute-job"),
]

