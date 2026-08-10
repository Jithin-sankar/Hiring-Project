import pytest
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta
from rest_framework import status
from api.models import Booking_Request, BookingStatus

@pytest.mark.django_db
class TestBookingAPI:
    """Unit and edge-case tests for Booking Creation API endpoint."""

    def test_create_booking_success(self, api_client, parent_user, lsa_profile1):
        url = reverse('booking-create')
        start_time = timezone.now() + timedelta(days=1, hours=10)
        end_time = start_time + timedelta(hours=2) # 2 hours @ 45.00/hr = 90.00

        payload = {
            "parent_id": parent_user.id,
            "lsa_id": lsa_profile1.id,
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "special_notes": "First session focus on reading exercises."
        }

        response = api_client.post(url, payload, format='json')
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['status'] == BookingStatus.PENDING
        assert float(response.data['total_amount']) == 90.00
        assert Booking_Request.objects.filter(id=response.data['id']).exists()

    def test_create_booking_overlapping_time_fails(self, api_client, parent_user, lsa_profile1):
        """Poka-Yoke verification: Double-booking must be rejected."""
        url = reverse('booking-create')
        base_start = timezone.now() + timedelta(days=2, hours=14)
        base_end = base_start + timedelta(hours=2)

        # Existing initial booking
        Booking_Request.objects.create(
            parent=parent_user,
            lsa=lsa_profile1,
            start_time=base_start,
            end_time=base_end,
            total_amount=90.00,
            status=BookingStatus.PENDING
        )

        # Attempt to create overlapping booking (starts 1 hour into existing session)
        overlapping_payload = {
            "parent_id": parent_user.id,
            "lsa_id": lsa_profile1.id,
            "start_time": (base_start + timedelta(hours=1)).isoformat(),
            "end_time": (base_end + timedelta(hours=1)).isoformat(),
            "special_notes": "Attempted overlapping session."
        }

        response = api_client.post(url, overlapping_payload, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "non_field_errors" in response.data or "error" in response.data

    def test_create_booking_invalid_time_range_fails(self, api_client, parent_user, lsa_profile1):
        """Reject bookings where end_time <= start_time."""
        url = reverse('booking-create')
        start_time = timezone.now() + timedelta(days=1, hours=10)
        end_time = start_time - timedelta(hours=1) # Invalid: end before start

        payload = {
            "parent_id": parent_user.id,
            "lsa_id": lsa_profile1.id,
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat()
        }

        response = api_client.post(url, payload, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "end_time" in response.data

    def test_create_booking_past_datetime_fails(self, api_client, parent_user, lsa_profile1):
        """Reject bookings set in the past."""
        url = reverse('booking-create')
        start_time = timezone.now() - timedelta(days=1)
        end_time = start_time + timedelta(hours=1)

        payload = {
            "parent_id": parent_user.id,
            "lsa_id": lsa_profile1.id,
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat()
        }

        response = api_client.post(url, payload, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "start_time" in response.data
