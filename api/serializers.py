from rest_framework import serializers
from django.contrib.auth.models import User
from django.utils import timezone
from .models import Skill, Parent, LSA_Profile, Booking_Request, BookingStatus, Payment, PaymentStatus

class UserSerializer(serializers.ModelSerializer):
    """User serializer for exposing basic profile details."""
    class Meta:
        model = User
        fields = ['id', 'username', 'first_name', 'last_name', 'email']

class SkillSerializer(serializers.ModelSerializer):
    """Skill serializer."""
    class Meta:
        model = Skill
        fields = ['id', 'name', 'description']

class ParentSerializer(serializers.ModelSerializer):
    """Parent serializer with user nested object."""
    user = UserSerializer(read_only=True)
    
    class Meta:
        model = Parent
        fields = ['id', 'user', 'phone_number', 'address', 'child_details']

class LSAProfileSerializer(serializers.ModelSerializer):
    """
    LSA Profile serializer used in search queries.
    Includes nested skills array to ensure prefetch_related efficiency.
    """
    user = UserSerializer(read_only=True)
    skills = SkillSerializer(many=True, read_only=True)

    class Meta:
        model = LSA_Profile
        fields = [
            'id', 'user', 'bio', 'hourly_rate', 
            'years_of_experience', 'skills', 'is_available', 'rating'
        ]

class BookingRequestCreateSerializer(serializers.Serializer):
    """
    Serializer for creating booking requests with strict validation & overlap checks.
    """
    parent_id = serializers.PrimaryKeyRelatedField(
        queryset=Parent.objects.all(), source='parent', write_only=True
    )
    lsa_id = serializers.PrimaryKeyRelatedField(
        queryset=LSA_Profile.objects.all(), source='lsa', write_only=True
    )
    start_time = serializers.DateTimeField()
    end_time = serializers.DateTimeField()
    special_notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, data):
        start_time = data.get('start_time')
        end_time = data.get('end_time')
        lsa = data.get('lsa')

        # 1. Datetime Range Sanity Checks
        if start_time >= end_time:
            raise serializers.ValidationError({"end_time": "End time must be strictly after start time."})
        
        if start_time < timezone.now():
            raise serializers.ValidationError({"start_time": "Booking cannot be scheduled in the past."})

        # 2. Minimum duration check (e.g., 30 minutes)
        duration_minutes = (end_time - start_time).total_seconds() / 60.0
        if duration_minutes < 30:
            raise serializers.ValidationError({"end_time": "Booking session must be at least 30 minutes in duration."})

        # 3. LSA Availability Check
        if not lsa.is_available:
            raise serializers.ValidationError({"lsa_id": "Selected LSA is currently marked as unavailable for bookings."})

        # 4. Overlapping Session (Double-Booking) Check (Poka-Yoke principle)
        overlapping_bookings = Booking_Request.objects.filter(
            lsa=lsa,
            status__in=[BookingStatus.PENDING, BookingStatus.CONFIRMED],
            start_time__lt=end_time,
            end_time__gt=start_time
        )
        if overlapping_bookings.exists():
            raise serializers.ValidationError({
                "non_field_errors": "Overlapping booking detected! The LSA is already reserved during the requested time window."
            })

        return data

    def create(self, validated_data):
        start_time = validated_data['start_time']
        end_time = validated_data['end_time']
        lsa = validated_data['lsa']
        parent = validated_data['parent']
        special_notes = validated_data.get('special_notes', '')

        # Compute total amount dynamically based on hours * hourly_rate
        duration_hours = Decimal(str((end_time - start_time).total_seconds() / 3600.0))
        total_amount = (duration_hours * lsa.hourly_rate).quantize(Decimal('0.01'))

        booking = Booking_Request.objects.create(
            parent=parent,
            lsa=lsa,
            start_time=start_time,
            end_time=end_time,
            total_amount=total_amount,
            special_notes=special_notes,
            status=BookingStatus.PENDING
        )
        return booking


from decimal import Decimal

class BookingRequestDetailSerializer(serializers.ModelSerializer):
    """Serializer for displaying detailed Booking Request objects."""
    parent = ParentSerializer(read_only=True)
    lsa = LSAProfileSerializer(read_only=True)

    class Meta:
        model = Booking_Request
        fields = [
            'id', 'parent', 'lsa', 'start_time', 'end_time', 
            'status', 'total_amount', 'special_notes', 'created_at'
        ]

class PaymentWebhookSerializer(serializers.Serializer):
    """Serializer for processing mock payment gateway webhook payloads."""
    EVENT_CHOICES = [
        ('payment.succeeded', 'Payment Succeeded'),
        ('payment.failed', 'Payment Failed'),
        ('payment.refunded', 'Payment Refunded'),
    ]

    event_type = serializers.ChoiceField(choices=EVENT_CHOICES)
    transaction_id = serializers.CharField(max_length=100)
    booking_id = serializers.IntegerField()
    amount = serializers.DecimalField(max_digits=10, decimal_places=2, required=False)
    signature = serializers.CharField(required=False, allow_blank=True, default="mock_sig_valid")
    provider_response = serializers.DictField(required=False, default=dict)
