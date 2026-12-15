from decimal import Decimal

from django.conf import settings
from django.db import models


class Room(models.Model):
    """Represents a hotel room available for booking."""

    ROOM_TYPE_CHOICES = [
        ('Single', 'Single'),
        ('Double', 'Double'),
        ('Deluxe', 'Deluxe'),
        ('Suite', 'Suite'),
    ]

    room_number = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=100)
    room_type = models.CharField(
        max_length=20,
        choices=ROOM_TYPE_CHOICES,
        default='Single',
    )
    price_per_night = models.DecimalField(max_digits=8, decimal_places=2)
    capacity = models.PositiveIntegerField(default=1)
    description = models.TextField(blank=True)
    is_available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['room_number']

    @property
    def primary_image(self):
        """Return the first uploaded image for this room, if any."""
        return self.images.first()

    def __str__(self):
        return f"Room {self.room_number} - {self.name} ({self.room_type})"


class RoomImage(models.Model):
    """Stores an image associated with a hotel room."""

    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        related_name='images',
    )
    image = models.ImageField(upload_to='room_images/')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f"Image #{self.pk} for Room {self.room.room_number}"


class Booking(models.Model):
    """Represents a guest reservation for a specific hotel room."""

    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('Confirmed', 'Confirmed'),
        ('Cancelled', 'Cancelled'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='bookings',
    )
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        related_name='bookings',
    )
    check_in = models.DateField()
    check_out = models.DateField()
    guests = models.PositiveIntegerField(default=1)
    total_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        editable=False,
        default=Decimal('0.00'),
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='Pending',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    @property
    def nights(self):
        """Return the number of nights between check-in and check-out."""
        if self.check_in and self.check_out:
            return max((self.check_out - self.check_in).days, 0)
        return 0

    def save(self, *args, **kwargs):
        """Automatically compute total price based on nights and room rate."""
        if self.room_id and self.check_in and self.check_out:
            self.total_price = Decimal(self.nights) * self.room.price_per_night
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Booking #{self.pk} - {self.user.username} (Room {self.room.room_number})"
