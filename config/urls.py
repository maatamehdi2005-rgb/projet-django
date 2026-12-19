from django.contrib import admin
from django.urls import include, path

from stat_app.admin import admin_dashboard
from stat_app.views import signup_view

urlpatterns = [
    # Tableau de bord admin : avant "admin/" pour ne pas etre capte par l'admin
    path("admin/tableau-de-bord/", admin_dashboard, name="admin_dashboard"),
    path("admin/", admin.site.urls),
    # Comptes : inscription + login, logout, password_reset... fournis par Django
    path("comptes/inscription/", signup_view, name="signup"),
    path("comptes/", include("django.contrib.auth.urls")),
    path("", include("stat_app.urls")),
]
