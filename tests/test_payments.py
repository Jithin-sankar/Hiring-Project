import pytest
from unittest.mock import patch, MagicMock
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta
from rest_framework import status
import requests

from api.models import Booking_Request, BookingStatus, Payment, PaymentStatus
from api.services.payment_gateway import (
    PaymentGatewayService, 
    PaymentVerificationError, 
    PaymentGatewayNetworkError
)

@pytest.mark.django_db
class TestPaymentWebhookAPI:
    """Tests for Payment Webhook API endpoint and dynamic state machine transitions."""

    @pytest.fixture
    def initial_booking(self, parent_user, lsa_profile1):
        start_time = timezone.now() + timedelta(days=3, hours=10)
        end_time = start_time + timedelta(hours=2)
        return Booking_Request.objects.create(
            parent=parent_user,
            lsa=lsa_profile1,
            start_time=start_time,
            end_time=end_time,
            total_amount=90.00,
            status=BookingStatus.PENDING
        )

    def test_payment_webhook_success_confirms_booking(self, api_client, initial_booking):
        url = reverse('payment-webhook')
        payload = {
            "event_type": "payment.succeeded",
            "transaction_id": "tx_mock_998877",
            "booking_id": initial_booking.id,
            "signature": "mock_sig_valid",
            "amount": 90.00,
            "provider_response": {"gateway": "mock_stripe", "charge_id": "ch_12345"}
        }

        response = api_client.post(url, payload, format='json')
        assert response.status_code == status.HTTP_200_OK

        initial_booking.refresh_from_db()
        assert initial_booking.status == BookingStatus.CONFIRMED

        payment = Payment.objects.get(booking=initial_booking)
        assert payment.status == PaymentStatus.SUCCESS
        assert payment.transaction_id == "tx_mock_998877"

    def test_payment_webhook_failure_cancels_booking(self, api_client, initial_booking):
        url = reverse('payment-webhook')
        payload = {
            "event_type": "payment.failed",
            "transaction_id": "tx_mock_failed_1122",
            "booking_id": initial_booking.id,
            "signature": "mock_sig_valid",
            "provider_response": {"error_code": "insufficient_funds"}
        }

        response = api_client.post(url, payload, format='json')
        assert response.status_code == status.HTTP_200_OK

        initial_booking.refresh_from_db()
        assert initial_booking.status == BookingStatus.CANCELLED

        payment = Payment.objects.get(booking=initial_booking)
        assert payment.status == PaymentStatus.FAILED


class TestPaymentGatewayServiceIntegration:
    """Unit tests for third-party mock integration service using python-requests."""

    @patch('requests.get')
    def test_verify_transaction_success(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "success",
            "transaction_id": "tx_100",
            "amount": 90.00
        }
        mock_get.return_value = mock_response

        service = PaymentGatewayService()
        result = service.verify_transaction("tx_100")

        assert result['status'] == "success"
        assert result['transaction_id'] == "tx_100"
        mock_get.assert_called_once()

    @patch('requests.get')
    def test_verify_transaction_network_timeout(self, mock_get):
        mock_get.side_effect = requests.exceptions.Timeout("Connection timed out")

        service = PaymentGatewayService()
        with pytest.raises(PaymentGatewayNetworkError) as exc_info:
            service.verify_transaction("tx_timeout")

        assert "timed out" in str(exc_info.value).lower()
