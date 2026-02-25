from django.contrib.auth import authenticate, login, logout
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.models import User
from django.db.models import Q

def login_view(request):
    if request.method == "POST":
        identifier = (request.POST.get("email") or "").strip()
        password = request.POST.get("password", "")

        user = authenticate(request, username=identifier, password=password)
        if not user:
            try:
                u = User.objects.get(Q(email__iexact=identifier))
                user = authenticate(request, username=u.username, password=password)
            except User.DoesNotExist:
                user = None

        if user and user.is_active:
            login(request, user)
            return redirect(request.GET.get("next") or "admin_forms_list")

        messages.error(request, "Invalid credentials")
    return render(request, "login.html")

def logout_view(request):
    logout(request)
    return redirect('login')
