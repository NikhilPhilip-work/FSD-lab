from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import redirect, render

from bookings.models import Booking, Room
from .forms import RegisterForm


def register_view(request):
    """Register a new guest account (non-staff User role)."""
    if request.user.is_authenticated:
        return redirect('accounts:dashboard')

    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.is_staff = False
            user.save()
            login(request, user)
            messages.success(request, f'Welcome, {user.username}! Your account has been created.')
            return redirect('accounts:dashboard')
        messages.error(request, 'Please correct the errors below.')
    else:
        form = RegisterForm()

    return render(request, 'accounts/register.html', {'form': form})


@login_required
def dashboard_view(request):
    """Render role-specific dashboard for Admin or regular User."""
    if request.user.is_staff:
        total_rooms = Room.objects.count()
        available_rooms = Room.objects.filter(is_available=True).count()
        all_bookings = Booking.objects.select_related('user', 'room')
        pending_count = all_bookings.filter(status='Pending').count()
        confirmed_revenue = (
            all_bookings.filter(status='Confirmed').aggregate(total=Sum('total_price'))['total']
            or 0
        )
        context = {
            'total_rooms': total_rooms,
            'available_rooms': available_rooms,
            'total_bookings': all_bookings.count(),
            'pending_count': pending_count,
            'confirmed_revenue': confirmed_revenue,
            'recent_bookings': all_bookings[:6],
        }
    else:
        user_bookings = Booking.objects.filter(user=request.user).select_related('room')
        context = {
            'total_bookings': user_bookings.count(),
            'confirmed_count': user_bookings.filter(status='Confirmed').count(),
            'pending_count': user_bookings.filter(status='Pending').count(),
            'recent_bookings': user_bookings[:6],
        }
    return render(request, 'accounts/dashboard.html', context)
