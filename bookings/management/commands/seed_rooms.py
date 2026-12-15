import io
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw, ImageFont

from bookings.models import Room, RoomImage

CATEGORY_COLORS = {
    'Single': ((37, 99, 235), (30, 64, 175)),
    'Double': ((13, 148, 136), (17, 94, 89)),
    'Deluxe': ((124, 58, 237), (91, 33, 182)),
    'Suite': ((180, 83, 9), (120, 53, 15)),
}


def _build_room_png(room, subtitle):
    """Create a clean 800x450 PNG preview image for a room."""
    width, height = 800, 450
    top_rgb, bottom_rgb = CATEGORY_COLORS.get(room.room_type, ((30, 41, 59), (15, 23, 42)))

    img = Image.new('RGB', (width, height))
    draw = ImageDraw.Draw(img)

    for y in range(height):
        ratio = y / height
        r = int(top_rgb[0] * (1 - ratio) + bottom_rgb[0] * ratio)
        g = int(top_rgb[1] * (1 - ratio) + bottom_rgb[1] * ratio)
        b = int(top_rgb[2] * (1 - ratio) + bottom_rgb[2] * ratio)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Subtle decorative frame
    draw.rectangle([28, 28, width - 28, height - 28], outline=(255, 255, 255), width=2)

    font_large = ImageFont.load_default(size=42)
    font_med = ImageFont.load_default(size=26)
    font_small = ImageFont.load_default(size=20)

    draw.text((60, 120), f'Room {room.room_number} - {room.name}', fill=(255, 255, 255), font=font_large)
    draw.text((60, 190), f'{room.room_type} Category  |  {subtitle}', fill=(226, 232, 240), font=font_med)
    draw.text((60, 245), f'INR {room.price_per_night} / night  |  Up to {room.capacity} guest(s)', fill=(241, 245, 249), font=font_small)
    draw.text((60, 360), 'StayEase Hotel', fill=(203, 213, 225), font=font_small)

    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return ContentFile(buf.getvalue())


class Command(BaseCommand):
    help = 'Seed sample hotel rooms and preview images into the database.'

    def handle(self, *args, **options):
        sample_rooms = [
            {
                'room_number': '101',
                'name': 'Cozy Standard Single',
                'room_type': 'Single',
                'price_per_night': Decimal('1500.00'),
                'capacity': 1,
                'description': 'Comfortable single room with Wi-Fi, workspace, and city view.',
                'is_available': True,
            },
            {
                'room_number': '102',
                'name': 'Classic Twin Double',
                'room_type': 'Double',
                'price_per_night': Decimal('2600.00'),
                'capacity': 2,
                'description': 'Spacious double room with queen bed, smart TV, and complimentary breakfast.',
                'is_available': True,
            },
            {
                'room_number': '201',
                'name': 'Executive Deluxe',
                'room_type': 'Deluxe',
                'price_per_night': Decimal('4200.00'),
                'capacity': 3,
                'description': 'Deluxe room featuring a balcony, mini-bar, and lounge seating.',
                'is_available': True,
            },
            {
                'room_number': '301',
                'name': 'Grand Ocean Suite',
                'room_type': 'Suite',
                'price_per_night': Decimal('6800.00'),
                'capacity': 4,
                'description': 'Luxury suite with separate living area, panoramic view, and jacuzzi.',
                'is_available': True,
            },
            {
                'room_number': '202',
                'name': 'Garden Deluxe',
                'room_type': 'Deluxe',
                'price_per_night': Decimal('3900.00'),
                'capacity': 2,
                'description': 'Quiet garden-facing deluxe room ideal for weekend getaways.',
                'is_available': False,
            },
            {
                'room_number': '103',
                'name': 'Budget Solo Room',
                'room_type': 'Single',
                'price_per_night': Decimal('1200.00'),
                'capacity': 1,
                'description': 'Compact single room with high-speed Wi-Fi and study desk.',
                'is_available': True,
            },
            {
                'room_number': '104',
                'name': 'Family Double Room',
                'room_type': 'Double',
                'price_per_night': Decimal('2900.00'),
                'capacity': 3,
                'description': 'Bright double room with extra sofa bed and city balcony.',
                'is_available': True,
            },
            {
                'room_number': '203',
                'name': 'Skyline Deluxe',
                'room_type': 'Deluxe',
                'price_per_night': Decimal('4500.00'),
                'capacity': 2,
                'description': 'Upper-floor deluxe room with panoramic skyline views.',
                'is_available': True,
            },
            {
                'room_number': '302',
                'name': 'Royal Presidential Suite',
                'room_type': 'Suite',
                'price_per_night': Decimal('8500.00'),
                'capacity': 4,
                'description': 'Spacious presidential suite with dining area and private lounge.',
                'is_available': True,
            },
        ]

        created_count = 0
        images_added = 0
        for data in sample_rooms:
            room, created = Room.objects.get_or_create(
                room_number=data['room_number'],
                defaults=data,
            )
            if created:
                created_count += 1

            if not room.images.exists():
                views = ['Main Bedroom View']
                if room.room_type in ('Deluxe', 'Suite'):
                    views.append('Balcony & Lounge View')
                for idx, label in enumerate(views, start=1):
                    img_obj = RoomImage(room=room)
                    img_obj.image.save(
                        f'room_{room.room_number}_{idx}.png',
                        _build_room_png(room, label),
                        save=True,
                    )
                    images_added += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Seed complete: {created_count} new room(s) added, {images_added} room image(s) added.'
            )
        )
