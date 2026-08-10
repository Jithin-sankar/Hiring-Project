from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

class Skill(models.Model):
    """Skill entity representing specializations of Learning Support Assistants (LSAs)."""
    name = models.CharField(max_length=100, unique=True, db_index=True)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name

class Parent(models.Model):
    """Parent entity linked to standard User account."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='parent_profile')
    phone_number = models.CharField(max_length=20)
    address = models.CharField(max_length=255, blank=True)
    child_details = models.TextField(blank=True, help_text="Special learning needs or support guidelines.")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Parent: {self.user.get_full_name() or self.user.username}"

class LSA_Profile(models.Model):
    """Learning Support Assistant (LSA) profile entity."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='lsa_profile')
    bio = models.TextField()
    hourly_rate = models.DecimalField(max_digits=8, decimal_places=2, db_index=True)
    years_of_experience = models.PositiveIntegerField(default=0, db_index=True)
    skills = models.ManyToManyField(Skill, related_name='lsas')
    is_available = models.BooleanField(default=True, db_index=True)
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=5.00)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "LSA Profile"
        verbose_name_plural = "LSA Profiles"
        indexes = [
            models.Index(fields=['is_available', 'hourly_rate']),
            models.Index(fields=['is_available', 'years_of_experience']),
        ]

    def __str__(self):
        return f"LSA: {self.user.get_full_name() or self.user.username}"

class BookingStatus(models.TextChoices):
    PENDING = 'PENDING', _('Pending')
    CONFIRMED = 'CONFIRMED', _('Confirmed')
    COMPLETED = 'COMPLETED', _('Completed')
    CANCELLED = 'CANCELLED', _('Cancelled')
    REJECTED = 'REJECTED', _('Rejected')

class Booking_Request(models.Model):
    """Booking Request connecting a Parent with an LSA for specific session hours."""
    parent = models.ForeignKey(Parent, on_delete=models.CASCADE, related_name='bookings')
    lsa = models.ForeignKey(LSA_Profile, on_delete=models.CASCADE, related_name='bookings')
    start_time = models.DateTimeField(db_index=True)
    end_time = models.DateTimeField(db_index=True)
    status = models.CharField(
        max_length=20,
        choices=BookingStatus.choices,
        default=BookingStatus.PENDING,
        db_index=True
    )
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    special_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Booking Request"
        verbose_name_plural = "Booking Requests"
        indexes = [
            models.Index(fields=['lsa', 'status', 'start_time', 'end_time']),
            models.Index(fields=['parent', 'status']),
        ]

    def clean(self):
        """Model validation logic ensuring start_time < end_time and no overlaps."""
        super().clean()
        if self.start_time and self.end_time and self.start_time >= self.end_time:
            raise ValidationError({'end_time': _('End time must be strictly after start time.')})
        
        # Check for overlaps
        if self.lsa_id and self.start_time and self.end_time:
            overlapping = Booking_Request.objects.filter(
                lsa_id=self.lsa_id,
                status__in=[BookingStatus.PENDING, BookingStatus.CONFIRMED],
                start_time__lt=self.end_time,
                end_time__gt=self.start_time
            )
            if self.pk:
                overlapping = overlapping.exclude(pk=self.pk)
            
            if overlapping.exists():
                raise ValidationError(_('The selected LSA is already booked for an overlapping time slot.'))

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Booking #{self.pk} - LSA: {self.lsa.user.username} | Parent: {self.parent.user.username} ({self.status})"

class PaymentStatus(models.TextChoices):
    PENDING = 'PENDING', _('Pending')
    SUCCESS = 'SUCCESS', _('Success')
    FAILED = 'FAILED', _('Failed')
    REFUNDED = 'REFUNDED', _('Refunded')

class Payment(models.Model):
    """Payment record linked to a Booking Request."""
    booking = models.OneToOneField(Booking_Request, on_delete=models.CASCADE, related_name='payment')
    transaction_id = models.CharField(max_length=100, unique=True, db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING,
        db_index=True
    )
    provider_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Payment {self.transaction_id} - Booking #{self.booking_id} ({self.status})"
