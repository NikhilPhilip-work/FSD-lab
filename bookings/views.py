from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Min, Q
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import admin_required
from .forms import BookingForm, BookingStatusForm, RoomForm
from .models import Booking, Room, RoomImage


def _ensure_booking_owner_or_admin(request, booking):
    """Verify that the current user owns the booking or is an Admin."""
    if booking.user != request.user and not request.user.is_staff:
        raise PermissionDenied('You do not have permission to access this booking.')


def _paginate_queryset(request, queryset, per_page):
    """Paginate a queryset and preserve existing GET filter parameters."""
    paginator = Paginator(queryset, per_page)
    page_obj = paginator.get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return page_obj, params.urlencode()


def _save_uploaded_room_images(request, room):
    """Validate and save multiple uploaded image files for a room."""
    image_validator = forms.ImageField()
    saved_count = 0
    for uploaded_file in request.FILES.getlist('images'):
        try:
            validated_file = image_validator.clean(uploaded_file)
            RoomImage.objects.create(room=room, image=validated_file)
            saved_count += 1
        except ValidationError:
            messages.warning(
                request,
                f'Skipped "{uploaded_file.name}" because it is not a valid image.',
            )
    return saved_count


def home_view(request):
    """Application home page with overview metrics and featured rooms."""
    available_rooms = Room.objects.filter(is_available=True)
    min_price = available_rooms.aggregate(lowest=Min('price_per_night'))['lowest']
    return render(
        request,
        'bookings/home.html',
        {
            'total_rooms': Room.objects.count(),
            'available_count': available_rooms.count(),
            'total_bookings': Booking.objects.count(),
            'min_price': min_price,
            'featured_rooms': available_rooms.prefetch_related('images')[:3],
        },
    )


def room_list_view(request):
    """Display rooms with search and multi-field filtering."""
    rooms = Room.objects.prefetch_related('images').all()
    query = request.GET.get('q', '').strip()
    room_type = request.GET.get('room_type', '').strip()
    max_price = request.GET.get('max_price', '').strip()
    available_only = request.GET.get('available', '')

    if query:
        rooms = rooms.filter(
            Q(room_number__icontains=query)
            | Q(name__icontains=query)
            | Q(description__icontains=query)
        )
    if room_type:
        rooms = rooms.filter(room_type=room_type)
    if max_price:
        try:
            rooms = rooms.filter(price_per_night__lte=float(max_price))
        except ValueError:
            messages.warning(request, 'Ignored invalid max price filter.')
    if available_only == '1':
        rooms = rooms.filter(is_available=True)

    page_obj, filter_query = _paginate_queryset(request, rooms, per_page=6)

    context = {
        'rooms': page_obj,
        'page_obj': page_obj,
        'filter_query': filter_query,
        'room_types': Room.ROOM_TYPE_CHOICES,
        'query': query,
        'selected_type': room_type,
        'max_price': max_price,
        'available_only': available_only,
    }
    return render(request, 'bookings/room_list.html', context)


def room_detail_view(request, pk):
    """Display details for a single room."""
    room = get_object_or_404(Room.objects.prefetch_related('images'), pk=pk)
    return render(request, 'bookings/room_detail.html', {'room': room})


@admin_required
def room_create_view(request):
    """Create a new hotel room with optional multiple images (Admin only)."""
    if request.method == 'POST':
        form = RoomForm(request.POST)
        if form.is_valid():
            room = form.save()
            _save_uploaded_room_images(request, room)
            messages.success(request, f'Room {room.room_number} created successfully.')
            return redirect('bookings:room_list')
    else:
        form = RoomForm()
    return render(request, 'bookings/room_form.html', {'form': form, 'action': 'Add'})


@admin_required
def room_update_view(request, pk):
    """Update an existing hotel room and upload additional images (Admin only)."""
    room = get_object_or_404(Room.objects.prefetch_related('images'), pk=pk)
    if request.method == 'POST':
        form = RoomForm(request.POST, instance=room)
        if form.is_valid():
            form.save()
            _save_uploaded_room_images(request, room)
            messages.success(request, f'Room {room.room_number} updated successfully.')
            return redirect('bookings:room_detail', pk=room.pk)
    else:
        form = RoomForm(instance=room)
    return render(
        request,
        'bookings/room_form.html',
        {'form': form, 'room': room, 'action': 'Edit'},
    )


@admin_required
def room_image_delete_view(request, pk):
    """Delete a single room image (Admin only)."""
    room_image = get_object_or_404(RoomImage, pk=pk)
    room_pk = room_image.room_id
    if request.method == 'POST':
        room_image.image.delete(save=False)
        room_image.delete()
        messages.success(request, 'Room image removed.')
    return redirect('bookings:room_update', pk=room_pk)


@admin_required
def room_delete_view(request, pk):
    """Delete a hotel room (Admin only)."""
    room = get_object_or_404(Room, pk=pk)
    if request.method == 'POST':
        room_num = room.room_number
        room.delete()
        messages.success(request, f'Room {room_num} deleted.')
        return redirect('bookings:room_list')
    return render(request, 'bookings/room_confirm_delete.html', {'room': room})


@login_required
def booking_list_view(request):
    """List bookings: Admin sees all with status filter; User sees own bookings."""
    status_filter = request.GET.get('status', '').strip()
    if request.user.is_staff:
        bookings = Booking.objects.select_related('user', 'room')
    else:
        bookings = Booking.objects.filter(user=request.user).select_related('room')

    if status_filter:
        bookings = bookings.filter(status=status_filter)

    page_obj, filter_query = _paginate_queryset(request, bookings, per_page=10)

    return render(
        request,
        'bookings/booking_list.html',
        {
            'bookings': page_obj,
            'page_obj': page_obj,
            'filter_query': filter_query,
            'status_choices': Booking.STATUS_CHOICES,
            'selected_status': status_filter,
        },
    )


@login_required
def booking_create_view(request, room_pk):
    """Create a booking for a given room (Guests only; Admins cannot book)."""
    if request.user.is_staff:
        raise PermissionDenied('Admin accounts cannot book rooms; you can manage rooms and bookings.')

    room = get_object_or_404(Room, pk=room_pk)
    if request.method == 'POST':
        form = BookingForm(request.POST, room=room)
        if form.is_valid():
            booking = form.save(commit=False)
            booking.user = request.user
            booking.room = room
            booking.save()
            messages.success(
                request,
                f'Booking #{booking.pk} submitted for Room {room.room_number} '
                f'(Total: INR {booking.total_price}).',
            )
            return redirect('bookings:booking_list')
    else:
        form = BookingForm(room=room)
    return render(
        request,
        'bookings/booking_form.html',
        {'form': form, 'room': room, 'action': 'Book'},
    )


@login_required
def booking_update_view(request, pk):
    """Allow booking owner or Admin to update booking dates/guests."""
    booking = get_object_or_404(Booking, pk=pk)
    _ensure_booking_owner_or_admin(request, booking)

    if booking.status == 'Cancelled' and not request.user.is_staff:
        messages.error(request, 'Cancelled bookings cannot be edited.')
        return redirect('bookings:booking_list')

    if request.method == 'POST':
        form = BookingForm(request.POST, instance=booking, room=booking.room)
        if form.is_valid():
            form.save()
            messages.success(request, f'Booking #{booking.pk} updated.')
            return redirect('bookings:booking_list')
    else:
        form = BookingForm(instance=booking, room=booking.room)

    return render(
        request,
        'bookings/booking_form.html',
        {'form': form, 'room': booking.room, 'booking': booking, 'action': 'Edit'},
    )


@admin_required
def booking_status_update_view(request, pk):
    """Allow Admin to confirm or cancel a booking."""
    booking = get_object_or_404(Booking, pk=pk)
    if request.method == 'POST':
        form = BookingStatusForm(request.POST, instance=booking)
        if form.is_valid():
            form.save()
            messages.success(
                request,
                f'Booking #{booking.pk} status updated to {booking.status}.',
            )
            return redirect('bookings:booking_list')
    else:
        form = BookingStatusForm(instance=booking)
    return render(
        request,
        'bookings/booking_status_form.html',
        {'form': form, 'booking': booking},
    )


@login_required
def booking_delete_view(request, pk):
    """Allow booking owner or Admin to delete a booking."""
    booking = get_object_or_404(Booking, pk=pk)
    _ensure_booking_owner_or_admin(request, booking)

    if request.method == 'POST':
        booking_id = booking.pk
        booking.delete()
        messages.success(request, f'Booking #{booking_id} has been deleted.')
        return redirect('bookings:booking_list')

    return render(request, 'bookings/booking_confirm_delete.html', {'booking': booking})
