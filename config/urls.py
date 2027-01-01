from django.contrib import admin
from django.urls import path
from django.contrib.auth.views import LoginView, LogoutView
from apps.billing import views
urlpatterns = [path("", views.home, name="home"), path("stock/", views.stock, name="stock"), path("customers/", views.customers, name="customers"), path("users/", views.users, name="users"),
    path("bill/new/", views.new_bill, name="new_bill"),
    path("bill/<int:pk>/", views.bill, name="bill"), path("bill/<int:pk>/pdf/", views.pdf, name="pdf"),
    path("login/", LoginView.as_view(), name="login"), path("logout/", LogoutView.as_view(), name="logout"), path("admin/", admin.site.urls)]
