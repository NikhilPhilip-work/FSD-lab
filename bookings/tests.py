import io
import tempfile
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import Booking, Room, RoomImage


class HotelBookingTests(TestCase):
    """Verify models, RBAC security, CRUD operations, and search/filtering."""

    def setUp(self):
        self.admin_user = User.objects.create_user(
            username='admin_test',
            password='TestPass123!',
            is_staff=True,
        )
        self.guest_one = User.objects.create_user(
            username='guest_one',
            password='TestPass123!',
            is_staff=False,
        )
        self.guest_two = User.objects.create_user(
            username='guest_two',
            password='TestPass123!',
            is_staff=False,
        )

        self.room_available = Room.objects.create(
            room_number='101',
            name='Ocean Suite',
            room_type='Suite',
            price_per_night=Decimal('5000.00'),
            capacity=4,
            description='Sea view luxury suite',
            is_available=True,
        )
        self.room_unavailable = Room.objects.create(
            room_number='102',
            name='Garden Single',
            room_type='Single',
            price_per_night=Decimal('1500.00'),
            capacity=1,
            description='Quiet garden room',
            is_available=False,
        )

        self.check_in = date.today() + timedelta(days=2)
        self.check_out = date.today() + timedelta(days=5)
        self.booking = Booking.objects.create(
            user=self.guest_one,
            room=self.room_available,
            check_in=self.check_in,
            check_out=self.check_out,
            guests=2,
        )

    def test_booking_total_price_calculation(self):
        self.assertEqual(self.booking.nights, 3)
        self.assertEqual(self.booking.total_price, Decimal('15000.00'))

    def test_public_pages_and_search_filtering(self):
        resp = self.client.get(reverse('bookings:home'))
        self.assertEqual(resp.status_code, 200)

        resp = self.client.get(reverse('bookings:room_list'), {'q': 'Ocean'})
        self.assertContains(resp, 'Ocean Suite')
        self.assertNotContains(resp, 'Garden Single')

        resp = self.client.get(reverse('bookings:room_list'), {'available': '1'})
        self.assertContains(resp, 'Ocean Suite')
        self.assertNotContains(resp, 'Garden Single')

        resp = self.client.get(reverse('bookings:room_list'), {'max_price': '2000'})
        self.assertContains(resp, 'Garden Single')
        self.assertNotContains(resp, 'Ocean Suite')

    def test_direct_url_access_blocked_for_non_admin(self):
        # Unauthenticated redirects to login
        resp = self.client.get(reverse('bookings:room_create'))
        self.assertEqual(resp.status_code, 302)

    def test_room_list_pagination_preserves_filters(self):
        for i in range(7):
            Room.objects.create(
                room_number=f'40{i}',
                name=f'Deluxe Room {i}',
                room_type='Deluxe',
                price_per_night=Decimal('3000.00'),
                capacity=2,
                is_available=True,
            )

        resp_page1 = self.client.get(reverse('bookings:room_list'), {'room_type': 'Deluxe'})
        self.assertEqual(resp_page1.status_code, 200)
        self.assertEqual(len(resp_page1.context['rooms']), 6)
        self.assertTrue(resp_page1.context['page_obj'].has_next())
        self.assertContains(resp_page1, 'room_type=Deluxe&page=2')

        resp_page2 = self.client.get(
            reverse('bookings:room_list'),
            {'room_type': 'Deluxe', 'page': 2},
        )
        self.assertEqual(resp_page2.status_code, 200)
        self.assertEqual(len(resp_page2.context['rooms']), 1)

    def _make_test_image(self, filename='room.png'):
        buf = io.BytesIO()
        Image.new('RGB', (10, 10), color='navy').save(buf, format='PNG')
        return SimpleUploadedFile(filename, buf.getvalue(), content_type='image/png')

    def test_admin_can_upload_and_delete_multiple_room_images(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                self.client.force_login(self.admin_user)
                resp = self.client.post(
                    reverse('bookings:room_create'),
                    {
                        'room_number': '501',
                        'name': 'Gallery Suite',
                        'room_type': 'Suite',
                        'price_per_night': '7000.00',
                        'capacity': 4,
                        'description': 'Suite with photos',
                        'is_available': True,
                        'images': [
                            self._make_test_image('img1.png'),
                            self._make_test_image('img2.png'),
                        ],
                    },
                )
                self.assertEqual(resp.status_code, 302)
                room = Room.objects.get(room_number='501')
                self.assertEqual(room.images.count(), 2)

                first_img = room.images.first()

                # Guest cannot delete room image
                self.client.force_login(self.guest_one)
                resp_forbidden = self.client.post(
                    reverse('bookings:room_image_delete', args=[first_img.pk])
                )
                self.assertEqual(resp_forbidden.status_code, 403)

                # Admin can delete room image
                self.client.force_login(self.admin_user)
                resp_del = self.client.post(
                    reverse('bookings:room_image_delete', args=[first_img.pk])
                )
                self.assertEqual(resp_del.status_code, 302)
                self.assertEqual(room.images.count(), 1)

        # Authenticated regular user gets 403 Forbidden
        self.client.force_login(self.guest_one)
        for url in [
            reverse('bookings:room_create'),
            reverse('bookings:room_update', args=[self.room_available.pk]),
            reverse('bookings:room_delete', args=[self.room_available.pk]),
            reverse('bookings:booking_status', args=[self.booking.pk]),
        ]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 403)

    def test_guest_cannot_modify_another_users_booking(self):
        self.client.force_login(self.guest_two)
        resp_edit = self.client.get(reverse('bookings:booking_update', args=[self.booking.pk]))
        resp_del = self.client.get(reverse('bookings:booking_delete', args=[self.booking.pk]))
        self.assertEqual(resp_edit.status_code, 403)
        self.assertEqual(resp_del.status_code, 403)

    def test_admin_room_crud_and_status_update(self):
        self.client.force_login(self.admin_user)
        resp = self.client.post(
            reverse('bookings:room_create'),
            {
                'room_number': '205',
                'name': 'City Deluxe',
                'room_type': 'Deluxe',
                'price_per_night': '3200.00',
                'capacity': 2,
                'description': 'Modern room',
                'is_available': True,
            },
        )
        self.assertEqual(resp.status_code, 302)

    def test_room_list_pagination_preserves_filters(self):
        for i in range(7):
            Room.objects.create(
                room_number=f'40{i}',
                name=f'Deluxe Room {i}',
                room_type='Deluxe',
                price_per_night=Decimal('3000.00'),
                capacity=2,
                is_available=True,
            )

        resp_page1 = self.client.get(reverse('bookings:room_list'), {'room_type': 'Deluxe'})
        self.assertEqual(resp_page1.status_code, 200)
        self.assertEqual(len(resp_page1.context['rooms']), 6)
        self.assertTrue(resp_page1.context['page_obj'].has_next())
        self.assertContains(resp_page1, 'room_type=Deluxe&page=2')

        resp_page2 = self.client.get(
            reverse('bookings:room_list'),
            {'room_type': 'Deluxe', 'page': 2},
        )
        self.assertEqual(resp_page2.status_code, 200)
        self.assertEqual(len(resp_page2.context['rooms']), 1)

    def _make_test_image(self, filename='room.png'):
        buf = io.BytesIO()
        Image.new('RGB', (10, 10), color='navy').save(buf, format='PNG')
        return SimpleUploadedFile(filename, buf.getvalue(), content_type='image/png')

    def test_admin_can_upload_and_delete_multiple_room_images(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                self.client.force_login(self.admin_user)
                resp = self.client.post(
                    reverse('bookings:room_create'),
                    {
                        'room_number': '501',
                        'name': 'Gallery Suite',
                        'room_type': 'Suite',
                        'price_per_night': '7000.00',
                        'capacity': 4,
                        'description': 'Suite with photos',
                        'is_available': True,
                        'images': [
                            self._make_test_image('img1.png'),
                            self._make_test_image('img2.png'),
                        ],
                    },
                )
                self.assertEqual(resp.status_code, 302)
                room = Room.objects.get(room_number='501')
                self.assertEqual(room.images.count(), 2)

                first_img = room.images.first()

                # Guest cannot delete room image
                self.client.force_login(self.guest_one)
                resp_forbidden = self.client.post(
                    reverse('bookings:room_image_delete', args=[first_img.pk])
                )
                self.assertEqual(resp_forbidden.status_code, 403)

                # Admin can delete room image
                self.client.force_login(self.admin_user)
                resp_del = self.client.post(
                    reverse('bookings:room_image_delete', args=[first_img.pk])
                )
                self.assertEqual(resp_del.status_code, 302)
                self.assertEqual(room.images.count(), 1)
        self.assertTrue(Room.objects.filter(room_number='205').exists())

        resp = self.client.post(
            reverse('bookings:booking_status', args=[self.booking.pk]),
            {'status': 'Confirmed'},
        )
        self.assertEqual(resp.status_code, 302)

    def test_room_list_pagination_preserves_filters(self):
        for i in range(7):
            Room.objects.create(
                room_number=f'40{i}',
                name=f'Deluxe Room {i}',
                room_type='Deluxe',
                price_per_night=Decimal('3000.00'),
                capacity=2,
                is_available=True,
            )

        resp_page1 = self.client.get(reverse('bookings:room_list'), {'room_type': 'Deluxe'})
        self.assertEqual(resp_page1.status_code, 200)
        self.assertEqual(len(resp_page1.context['rooms']), 6)
        self.assertTrue(resp_page1.context['page_obj'].has_next())
        self.assertContains(resp_page1, 'room_type=Deluxe&page=2')

        resp_page2 = self.client.get(
            reverse('bookings:room_list'),
            {'room_type': 'Deluxe', 'page': 2},
        )
        self.assertEqual(resp_page2.status_code, 200)
        self.assertEqual(len(resp_page2.context['rooms']), 1)

    def _make_test_image(self, filename='room.png'):
        buf = io.BytesIO()
        Image.new('RGB', (10, 10), color='navy').save(buf, format='PNG')
        return SimpleUploadedFile(filename, buf.getvalue(), content_type='image/png')

    def test_admin_can_upload_and_delete_multiple_room_images(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                self.client.force_login(self.admin_user)
                resp = self.client.post(
                    reverse('bookings:room_create'),
                    {
                        'room_number': '501',
                        'name': 'Gallery Suite',
                        'room_type': 'Suite',
                        'price_per_night': '7000.00',
                        'capacity': 4,
                        'description': 'Suite with photos',
                        'is_available': True,
                        'images': [
                            self._make_test_image('img1.png'),
                            self._make_test_image('img2.png'),
                        ],
                    },
                )
                self.assertEqual(resp.status_code, 302)
                room = Room.objects.get(room_number='501')
                self.assertEqual(room.images.count(), 2)

                first_img = room.images.first()

                # Guest cannot delete room image
                self.client.force_login(self.guest_one)
                resp_forbidden = self.client.post(
                    reverse('bookings:room_image_delete', args=[first_img.pk])
                )
                self.assertEqual(resp_forbidden.status_code, 403)

                # Admin can delete room image
                self.client.force_login(self.admin_user)
                resp_del = self.client.post(
                    reverse('bookings:room_image_delete', args=[first_img.pk])
                )
                self.assertEqual(resp_del.status_code, 302)
                self.assertEqual(room.images.count(), 1)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, 'Confirmed')

    def test_guest_booking_crud_and_validation(self):
        self.client.force_login(self.guest_two)

        # Invalid dates (check_out before check_in)
        resp = self.client.post(
            reverse('bookings:booking_create', args=[self.room_available.pk]),
            {
                'check_in': self.check_out.isoformat(),
                'check_out': self.check_in.isoformat(),
                'guests': 2,
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFormError(resp.context['form'], 'check_out', 'Check-out date must be after check-in date.')

        # Valid booking
        resp = self.client.post(
            reverse('bookings:booking_create', args=[self.room_available.pk]),
            {
                'check_in': (date.today() + timedelta(days=10)).isoformat(),
                'check_out': (date.today() + timedelta(days=12)).isoformat(),
                'guests': 2,
            },
        )
        self.assertEqual(resp.status_code, 302)

    def test_room_list_pagination_preserves_filters(self):
        for i in range(7):
            Room.objects.create(
                room_number=f'40{i}',
                name=f'Deluxe Room {i}',
                room_type='Deluxe',
                price_per_night=Decimal('3000.00'),
                capacity=2,
                is_available=True,
            )

        resp_page1 = self.client.get(reverse('bookings:room_list'), {'room_type': 'Deluxe'})
        self.assertEqual(resp_page1.status_code, 200)
        self.assertEqual(len(resp_page1.context['rooms']), 6)
        self.assertTrue(resp_page1.context['page_obj'].has_next())
        self.assertContains(resp_page1, 'room_type=Deluxe&page=2')

        resp_page2 = self.client.get(
            reverse('bookings:room_list'),
            {'room_type': 'Deluxe', 'page': 2},
        )
        self.assertEqual(resp_page2.status_code, 200)
        self.assertEqual(len(resp_page2.context['rooms']), 1)

    def _make_test_image(self, filename='room.png'):
        buf = io.BytesIO()
        Image.new('RGB', (10, 10), color='navy').save(buf, format='PNG')
        return SimpleUploadedFile(filename, buf.getvalue(), content_type='image/png')

    def test_admin_can_upload_and_delete_multiple_room_images(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                self.client.force_login(self.admin_user)
                resp = self.client.post(
                    reverse('bookings:room_create'),
                    {
                        'room_number': '501',
                        'name': 'Gallery Suite',
                        'room_type': 'Suite',
                        'price_per_night': '7000.00',
                        'capacity': 4,
                        'description': 'Suite with photos',
                        'is_available': True,
                        'images': [
                            self._make_test_image('img1.png'),
                            self._make_test_image('img2.png'),
                        ],
                    },
                )
                self.assertEqual(resp.status_code, 302)
                room = Room.objects.get(room_number='501')
                self.assertEqual(room.images.count(), 2)

                first_img = room.images.first()

                # Guest cannot delete room image
                self.client.force_login(self.guest_one)
                resp_forbidden = self.client.post(
                    reverse('bookings:room_image_delete', args=[first_img.pk])
                )
                self.assertEqual(resp_forbidden.status_code, 403)

                # Admin can delete room image
                self.client.force_login(self.admin_user)
                resp_del = self.client.post(
                    reverse('bookings:room_image_delete', args=[first_img.pk])
                )
                self.assertEqual(resp_del.status_code, 302)
                self.assertEqual(room.images.count(), 1)
        new_booking = Booking.objects.get(user=self.guest_two)
        self.assertEqual(new_booking.total_price, Decimal('10000.00'))

        # Delete own booking
        resp = self.client.post(reverse('bookings:booking_delete', args=[new_booking.pk]))
        self.assertEqual(resp.status_code, 302)

    def test_room_list_pagination_preserves_filters(self):
        for i in range(7):
            Room.objects.create(
                room_number=f'40{i}',
                name=f'Deluxe Room {i}',
                room_type='Deluxe',
                price_per_night=Decimal('3000.00'),
                capacity=2,
                is_available=True,
            )

        resp_page1 = self.client.get(reverse('bookings:room_list'), {'room_type': 'Deluxe'})
        self.assertEqual(resp_page1.status_code, 200)
        self.assertEqual(len(resp_page1.context['rooms']), 6)
        self.assertTrue(resp_page1.context['page_obj'].has_next())
        self.assertContains(resp_page1, 'room_type=Deluxe&page=2')

        resp_page2 = self.client.get(
            reverse('bookings:room_list'),
            {'room_type': 'Deluxe', 'page': 2},
        )
        self.assertEqual(resp_page2.status_code, 200)
        self.assertEqual(len(resp_page2.context['rooms']), 1)

    def _make_test_image(self, filename='room.png'):
        buf = io.BytesIO()
        Image.new('RGB', (10, 10), color='navy').save(buf, format='PNG')
        return SimpleUploadedFile(filename, buf.getvalue(), content_type='image/png')

    def test_admin_can_upload_and_delete_multiple_room_images(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                self.client.force_login(self.admin_user)
                resp = self.client.post(
                    reverse('bookings:room_create'),
                    {
                        'room_number': '501',
                        'name': 'Gallery Suite',
                        'room_type': 'Suite',
                        'price_per_night': '7000.00',
                        'capacity': 4,
                        'description': 'Suite with photos',
                        'is_available': True,
                        'images': [
                            self._make_test_image('img1.png'),
                            self._make_test_image('img2.png'),
                        ],
                    },
                )
                self.assertEqual(resp.status_code, 302)
                room = Room.objects.get(room_number='501')
                self.assertEqual(room.images.count(), 2)

                first_img = room.images.first()

                # Guest cannot delete room image
                self.client.force_login(self.guest_one)
                resp_forbidden = self.client.post(
                    reverse('bookings:room_image_delete', args=[first_img.pk])
                )
                self.assertEqual(resp_forbidden.status_code, 403)

                # Admin can delete room image
                self.client.force_login(self.admin_user)
                resp_del = self.client.post(
                    reverse('bookings:room_image_delete', args=[first_img.pk])
                )
                self.assertEqual(resp_del.status_code, 302)
                self.assertEqual(room.images.count(), 1)
        self.assertFalse(Booking.objects.filter(pk=new_booking.pk).exists())

    def test_admin_cannot_book_room(self):
        self.client.force_login(self.admin_user)
        resp = self.client.get(reverse('bookings:booking_create', args=[self.room_available.pk]))
        self.assertEqual(resp.status_code, 403)
        resp_post = self.client.post(
            reverse('bookings:booking_create', args=[self.room_available.pk]),
            {
                'check_in': (date.today() + timedelta(days=20)).isoformat(),
                'check_out': (date.today() + timedelta(days=22)).isoformat(),
                'guests': 1,
            },
        )
        self.assertEqual(resp_post.status_code, 403)

    def test_past_dates_capacity_unavailable_and_overlap_validation(self):
        self.client.force_login(self.guest_two)

        # Past check-in date
        resp = self.client.post(
            reverse('bookings:booking_create', args=[self.room_available.pk]),
            {
                'check_in': (date.today() - timedelta(days=1)).isoformat(),
                'check_out': (date.today() + timedelta(days=1)).isoformat(),
                'guests': 1,
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFormError(resp.context['form'], 'check_in', 'Check-in date cannot be in the past.')

        # Guests exceeding room capacity
        resp = self.client.post(
            reverse('bookings:booking_create', args=[self.room_available.pk]),
            {
                'check_in': (date.today() + timedelta(days=15)).isoformat(),
                'check_out': (date.today() + timedelta(days=17)).isoformat(),
                'guests': 10,
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFormError(
            resp.context['form'],
            'guests',
            f'This room accommodates at most {self.room_available.capacity} guest(s).',
        )

        # Unavailable room
        resp = self.client.post(
            reverse('bookings:booking_create', args=[self.room_unavailable.pk]),
            {
                'check_in': (date.today() + timedelta(days=15)).isoformat(),
                'check_out': (date.today() + timedelta(days=17)).isoformat(),
                'guests': 1,
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFormError(
            resp.context['form'],
            None,
            'This room is currently marked as unavailable.',
        )

        # Overlapping dates with guest_one's Pending booking
        resp = self.client.post(
            reverse('bookings:booking_create', args=[self.room_available.pk]),
            {
                'check_in': (self.check_in + timedelta(days=1)).isoformat(),
                'check_out': (self.check_out + timedelta(days=1)).isoformat(),
                'guests': 2,
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFormError(
            resp.context['form'],
            None,
            'This room is already booked for the selected dates.',
        )

        # If guest_one's booking is Cancelled, guest_two can book those dates
        self.booking.status = 'Cancelled'
        self.booking.save()
        resp = self.client.post(
            reverse('bookings:booking_create', args=[self.room_available.pk]),
            {
                'check_in': self.check_in.isoformat(),
                'check_out': self.check_out.isoformat(),
                'guests': 2,
            },
        )
        self.assertEqual(resp.status_code, 302)

    def test_room_list_pagination_preserves_filters(self):
        for i in range(7):
            Room.objects.create(
                room_number=f'40{i}',
                name=f'Deluxe Room {i}',
                room_type='Deluxe',
                price_per_night=Decimal('3000.00'),
                capacity=2,
                is_available=True,
            )

        resp_page1 = self.client.get(reverse('bookings:room_list'), {'room_type': 'Deluxe'})
        self.assertEqual(resp_page1.status_code, 200)
        self.assertEqual(len(resp_page1.context['rooms']), 6)
        self.assertTrue(resp_page1.context['page_obj'].has_next())
        self.assertContains(resp_page1, 'room_type=Deluxe&page=2')

        resp_page2 = self.client.get(
            reverse('bookings:room_list'),
            {'room_type': 'Deluxe', 'page': 2},
        )
        self.assertEqual(resp_page2.status_code, 200)
        self.assertEqual(len(resp_page2.context['rooms']), 1)

    def _make_test_image(self, filename='room.png'):
        buf = io.BytesIO()
        Image.new('RGB', (10, 10), color='navy').save(buf, format='PNG')
        return SimpleUploadedFile(filename, buf.getvalue(), content_type='image/png')

    def test_admin_can_upload_and_delete_multiple_room_images(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                self.client.force_login(self.admin_user)
                resp = self.client.post(
                    reverse('bookings:room_create'),
                    {
                        'room_number': '501',
                        'name': 'Gallery Suite',
                        'room_type': 'Suite',
                        'price_per_night': '7000.00',
                        'capacity': 4,
                        'description': 'Suite with photos',
                        'is_available': True,
                        'images': [
                            self._make_test_image('img1.png'),
                            self._make_test_image('img2.png'),
                        ],
                    },
                )
                self.assertEqual(resp.status_code, 302)
                room = Room.objects.get(room_number='501')
                self.assertEqual(room.images.count(), 2)

                first_img = room.images.first()

                # Guest cannot delete room image
                self.client.force_login(self.guest_one)
                resp_forbidden = self.client.post(
                    reverse('bookings:room_image_delete', args=[first_img.pk])
                )
                self.assertEqual(resp_forbidden.status_code, 403)

                # Admin can delete room image
                self.client.force_login(self.admin_user)
                resp_del = self.client.post(
                    reverse('bookings:room_image_delete', args=[first_img.pk])
                )
                self.assertEqual(resp_del.status_code, 302)
                self.assertEqual(room.images.count(), 1)
