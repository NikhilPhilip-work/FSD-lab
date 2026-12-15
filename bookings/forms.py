from datetime import date

from django import forms
from django.core.exceptions import ValidationError

from .models import Booking, Room


class RoomForm(forms.ModelForm):
    """Form for Admin users to create or update hotel rooms."""

    class Meta:
        model = Room
        fields = [
            'room_number',
            'name',
            'room_type',
            'price_per_night',
            'capacity',
            'description',
            'is_available',
        ]
        labels = {
            'room_number': 'Room Number',
            'name': 'Room Title',
            'room_type': 'Room Category',
            'price_per_night': 'Price Per Night (INR)',
            'capacity': 'Max Guests',
            'description': 'Description & Amenities',
            'is_available': 'Available for Booking',
        }
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', 'form-check-input')
            else:
                field.widget.attrs.setdefault('class', 'form-control')

    def clean_price_per_night(self):
        price = self.cleaned_data.get('price_per_night')
        if price is not None and price <= 0:
            raise ValidationError('Price per night must be greater than zero.')
        return price

    def clean_capacity(self):
        capacity = self.cleaned_data.get('capacity')
        if capacity is not None and capacity < 1:
            raise ValidationError('Capacity must be at least 1 guest.')
        return capacity


class BookingForm(forms.ModelForm):
    """Form for guests to create or update a room reservation."""

    class Meta:
        model = Booking
        fields = ['check_in', 'check_out', 'guests']
        labels = {
            'check_in': 'Check-in Date',
            'check_out': 'Check-out Date',
            'guests': 'Number of Guests',
        }
        widgets = {
            'check_in': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'check_out': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'guests': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
        }

    def __init__(self, *args, room=None, **kwargs):
        self.room = room
        super().__init__(*args, **kwargs)
        today_str = date.today().isoformat()
        self.fields['check_in'].widget.attrs['min'] = today_str
        self.fields['check_out'].widget.attrs['min'] = today_str

    def clean(self):
        cleaned_data = super().clean()
        check_in = cleaned_data.get('check_in')
        check_out = cleaned_data.get('check_out')
        guests = cleaned_data.get('guests')
        room = self.room or getattr(self.instance, 'room', None)

        if check_in and check_in < date.today():
            self.add_error('check_in', 'Check-in date cannot be in the past.')

        if check_in and check_out and check_out <= check_in:
            self.add_error('check_out', 'Check-out date must be after check-in date.')

        if room is not None:
            if not room.is_available:
                raise ValidationError('This room is currently marked as unavailable.')

            if guests is not None:
                if guests < 1:
                    self.add_error('guests', 'At least 1 guest is required.')
                elif guests > room.capacity:
                    self.add_error(
                        'guests',
                        f'This room accommodates at most {room.capacity} guest(s).',
                    )

            if check_in and check_out and check_out > check_in:
                overlapping = Booking.objects.filter(
                    room=room,
                    status__in=['Pending', 'Confirmed'],
                    check_in__lt=check_out,
                    check_out__gt=check_in,
                )
                if self.instance.pk:
                    overlapping = overlapping.exclude(pk=self.instance.pk)
                if overlapping.exists():
                    raise ValidationError(
                        'This room is already booked for the selected dates.'
                    )

        return cleaned_data


class BookingStatusForm(forms.ModelForm):
    """Form for Admin users to update booking status."""

    class Meta:
        model = Booking
        fields = ['status']
        labels = {'status': 'Booking Status'}
        widgets = {
            'status': forms.Select(attrs={'class': 'form-select'}),
        }
