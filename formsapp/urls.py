from django.urls import path, re_path
from . import views

urlpatterns = [
    # Site home (brand link "/")
    path('', views.site_home, name='site_home'),

    # Public (thanks first; path converter supports dots)
    path('forms/<path:slug>/thanks/', views.form_thanks, name='form_thanks'),
    path('forms/<path:slug>/', views.form_render, name='form_render'),

    # Admin
    path('admin/forms/', views.admin_forms_list, name='admin_forms_list'),
    path('admin/forms/new/', views.admin_form_new, name='admin_form_new'),
    path('admin/forms/<int:form_id>/', views.admin_form_edit, name='admin_form_edit'),
    path('admin/forms/<int:form_id>/delete/', views.admin_form_delete, name='admin_form_delete'),
    path('admin/forms/<int:form_id>/submissions/', views.admin_submissions_list, name='admin_submissions_list'),
    path('admin/submissions/<int:submission_id>/', views.admin_submission_view, name='admin_submission_view'),
    path('admin/submissions/<int:submission_id>/delete/', views.admin_submission_delete, name='admin_submission_delete'),

    # CSV export
    path('admin/forms/<int:form_id>/export.csv', views.admin_export_csv, name='admin_export_csv'),

    # --- Catch-all fallback: Under Development (prevents 404 on any link) ---
    re_path(r'^(?P<rest>.+)$', views.under_development, name='under_dev'),
]
