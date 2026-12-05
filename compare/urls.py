from django.urls import path

from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('login/', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),
    path('reports/', views.list_reports, name='list_reports'),
    path('reports/<uuid:token>/delete/', views.delete_report, name='delete_report'),
    path('reports/<uuid:token>/', views.view_report, name='view_report'),
    path('export/<uuid:token>/', views.export_diff, name='export_diff'),
    path('export/<uuid:token>/docx/', views.export_docx, name='export_docx'),
    path('export/<uuid:token>/pdf/', views.export_pdf, name='export_pdf'),
    path('task/<uuid:token>/', views.task_status, name='task_status'),
    path('corpus/', views.corpus, name='corpus'),
    path('batch/', views.batch_compare_view, name='batch_compare'),
    path('batch/<uuid:token>/', views.batch_detail, name='batch_detail'),
]
