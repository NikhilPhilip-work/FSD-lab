from django.urls import path

from . import views

app_name = 'bookings'

urlpatterns = [
    path('', views.home_view, name='home'),
    path('rooms/', views.room_list_view, name='room_list'),
    path('rooms/add/', views.room_create_view, name='room_create'),
    path('rooms/<int:pk>/', views.room_detail_view, name='room_detail'),
    path('rooms/<int:pk>/edit/', views.room_update_view, name='room_update'),
    path('rooms/<int:pk>/delete/', views.room_delete_view, name='room_delete'),
    path('room-images/<int:pk>/delete/', views.room_image_delete_view, name='room_image_delete'),
    path('rooms/<int:room_pk>/book/', views.booking_create_view, name='booking_create'),
    path('bookings/', views.booking_list_view, name='booking_list'),
    path('bookings/<int:pk>/edit/', views.booking_update_view, name='booking_update'),
    path('bookings/<int:pk>/status/', views.booking_status_update_view, name='booking_status'),
    path('bookings/<int:pk>/delete/', views.booking_delete_view, name='booking_delete'),
]
