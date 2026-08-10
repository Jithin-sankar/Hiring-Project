import logging
from rest_framework import status, generics
from rest_framework.views import APIView
from rest_framework.response import Response
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404

from .models import LSA_Profile, Booking_Request, BookingStatus, Payment, PaymentStatus
from .serializers import (
    LSAProfileSerializer, 
    BookingRequestCreateSerializer, 
    BookingRequestDetailSerializer,
    PaymentWebhookSerializer
)
from .services.payment_gateway import (
    PaymentGatewayService, 
    PaymentGatewayException, 
    PaymentVerificationError,
    PaymentGatewayNetworkError
)

logger = logging.getLogger("habotconnect.views")

class LSASearchView(generics.ListAPIView):
    """
    GET /api/v1/lsas/search/
    High-performance query endpoint to retrieve available LSAs filtered by skills.
    Explicitly optimized with select_related('user') and prefetch_related('skills') 
    to completely eliminate the N+1 query problem.
    """
    serializer_class = LSAProfileSerializer

    def get_queryset(self):
        # 1. Primary query optimization to solve N+1 problem
        # - select_related('user') performs SQL JOIN with auth_user table
        # - prefetch_related('skills') executes 1 additional batch SQL query for M2M relations
        # Total queries executed: EXACTLY 2, regardless of result set size.
        queryset = LSA_Profile.objects.filter(is_available=True)\
            .select_related('user')\
            .prefetch_related('skills')

        # 2. Filter by skill (single or comma-separated)
        skill_param = self.request.query_params.get('skill') or self.request.query_params.get('skills')
        if skill_param:
            skills_list = [s.strip() for s in skill_param.split(',') if s.strip()]
            for skill_name in skills_list:
                queryset = queryset.filter(skills__name__icontains=skill_name)

        # 3. Filter by minimum years of experience
        min_experience = self.request.query_params.get('min_experience')
        if min_experience:
            try:
                queryset = queryset.filter(years_of_experience__gte=int(min_experience))
            except ValueError:
                pass

        # 4. Filter by maximum hourly rate
        max_rate = self.request.query_params.get('max_rate')
        if max_rate:
            try:
                queryset = queryset.filter(hourly_rate__lte=float(max_rate))
            except ValueError:
                pass

        # Ensure distinct results if M2M joins yield duplicates
        return queryset.distinct()

class BookingCreateView(APIView):
    """
    POST /api/v1/bookings/
    Robust booking request endpoint enforcing Poka-Yoke overlap prevention 
    and atomic database isolation.
    """
    def post(self, request, *args, **kwargs):
        serializer = BookingRequestCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            # Wrap booking creation inside an atomic database transaction with pessimistic locking
            with transaction.atomic():
                # Acquire row lock on LSA profile to prevent concurrent double-booking race conditions
                lsa = serializer.validated_data['lsa']
                LSA_Profile.objects.select_for_update().get(pk=lsa.pk)

                # Re-verify overlap inside transaction isolation block
                start_time = serializer.validated_data['start_time']
                end_time = serializer.validated_data['end_time']
                
                overlapping = Booking_Request.objects.filter(
                    lsa=lsa,
                    status__in=[BookingStatus.PENDING, BookingStatus.CONFIRMED],
                    start_time__lt=end_time,
                    end_time__gt=start_time
                ).exists()

                if overlapping:
                    return Response({
                        "error": "Double booking prevented: LSA already has a confirmed or pending booking during this time."
                    }, status=status.HTTP_400_BAD_REQUEST)

                booking = serializer.save()
                
            response_serializer = BookingRequestDetailSerializer(booking)
            return Response(response_serializer.data, status=status.HTTP_201_CREATED)

        except Exception as exc:
            logger.error("Error creating booking request: %s", str(exc), exc_info=True)
            return Response({
                "error": "An unexpected error occurred while processing the booking request."
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class PaymentWebhookView(APIView):
    """
    POST /api/payments/webhook/ & POST /api/v1/payments/webhook/
    Automated payment webhook processing mock payment events 
    and dynamically transitioning booking states.
    """
    def post(self, request, *args, **kwargs):
        serializer = PaymentWebhookSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        validated_data = serializer.validated_data
        event_type = validated_data['event_type']
        transaction_id = validated_data['transaction_id']
        booking_id = validated_data['booking_id']
        signature = validated_data.get('signature', '')
        provider_response = validated_data.get('provider_response', {})

        # Service integration call with mock verification service
        gateway_service = PaymentGatewayService()
        if not gateway_service.verify_webhook_signature(validated_data, signature):
            logger.warning("Unverified webhook signature attempt for transaction %s", transaction_id)
            return Response({
                "error": "Invalid or missing webhook security signature."
            }, status=status.HTTP_401_UNAUTHORIZED)

        try:
            with transaction.atomic():
                booking = get_object_or_404(Booking_Request.objects.select_for_update(), pk=booking_id)

                # Get or create payment record for idempotency
                payment, created = Payment.objects.get_or_create(
                    booking=booking,
                    defaults={
                        'transaction_id': transaction_id,
                        'amount': booking.total_amount,
                        'status': PaymentStatus.PENDING,
                        'provider_response': provider_response
                    }
                )

                if event_type == 'payment.succeeded':
                    payment.status = PaymentStatus.SUCCESS
                    payment.transaction_id = transaction_id
                    payment.provider_response = provider_response
                    payment.save()

                    # Dynamic state transition
                    booking.status = BookingStatus.CONFIRMED
                    booking.save()

                    logger.info("Booking #%s successfully CONFIRMED via payment webhook.", booking.id)
                    return Response({
                        "message": "Payment processed successfully.",
                        "booking_id": booking.id,
                        "booking_status": booking.status,
                        "payment_status": payment.status
                    }, status=status.HTTP_200_OK)

                elif event_type == 'payment.failed':
                    payment.status = PaymentStatus.FAILED
                    payment.transaction_id = transaction_id
                    payment.provider_response = provider_response
                    payment.save()

                    # Dynamic state transition
                    booking.status = BookingStatus.CANCELLED
                    booking.save()

                    logger.warning("Booking #%s CANCELLED due to payment failure webhook.", booking.id)
                    return Response({
                        "message": "Payment failure recorded. Booking cancelled.",
                        "booking_id": booking.id,
                        "booking_status": booking.status,
                        "payment_status": payment.status
                    }, status=status.HTTP_200_OK)

                elif event_type == 'payment.refunded':
                    payment.status = PaymentStatus.REFUNDED
                    payment.save()

                    booking.status = BookingStatus.CANCELLED
                    booking.save()

                    return Response({
                        "message": "Payment refunded. Booking cancelled.",
                        "booking_id": booking.id,
                        "booking_status": booking.status
                    }, status=status.HTTP_200_OK)

        except PaymentGatewayException as exc:
            logger.error("Payment Gateway Service exception: %s", str(exc))
            return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        except Exception as exc:
            logger.error("Webhook processing failure for booking #%s: %s", booking_id, str(exc), exc_info=True)
            return Response({
                "error": "Failed to process payment webhook."
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
