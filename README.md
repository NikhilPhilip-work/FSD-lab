# StayEase Hotel Booking System

**Course:** Full Stack Development (Django Practical Examination)  
**Registration Number:** 2648041  
**Topic:** Hotel Booking System

## Purpose
StayEase is a full-stack Django + SQLite web application for managing hotel rooms and guest reservations with role-based access control (**Admin** and **Guest/User**), form validation, search/filtering, and CRUD operations.

## Key Features
- **Two Django Apps:**
  - `accounts`: User registration, login, logout, role decorators (`admin_required`), and role-specific dashboards.
  - `bookings`: Room catalog, multi-criteria search & filtering, Room CRUD (Admin only), and Booking CRUD (User/Admin).
- **Related Models (`SQLite`):** `Room` and `Booking` (foreign keys to `User` and `Room`, automatic `total_price` calculation).
- **Role-Based Access Control & Security:**
  - `@login_required` and `@admin_required` (`403 Forbidden` for unauthorized direct URL access).
  - Object-level ownership checks preventing guests from viewing/editing/deleting other users' bookings.
- **Search & Filtering:** Filter rooms by keyword (`q`), category (`room_type`), maximum price (`max_price`), and availability (`available`), plus booking status filtering.
- **Validation:** Date checks (`check_in >= today`, `check_out > check_in`), guest capacity checks, room availability checks, and overlapping confirmed booking prevention.

## Setup & Run Instructions
1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Apply database migrations:**
   ```bash
   python manage.py migrate
   ```
3. **Seed sample rooms (optional):**
   ```bash
   python manage.py seed_rooms
   ```
4. **Create an Admin (staff) account:**
   ```bash
   python manage.py createsuperuser
   ```
5. **Run the development server:**
   ```bash
   python manage.py runserver
   ```
   Open `http://127.0.0.1:8000/` in your browser.

## Running Tests
```bash
python manage.py test
```

## Deployment Notes (Render / PythonAnywhere)
- **Render Build Command:** `bash build.sh`
- **Render Start Command:** `gunicorn hotel_booking.wsgi:application`
- **Environment Variables:** `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `DJANGO_ALLOWED_HOSTS=.onrender.com`
- Do not commit `.env` or real credentials to a public repository.
