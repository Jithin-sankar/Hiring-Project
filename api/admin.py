from django.contrib import admin
from .models import Skill, Parent, LSA_Profile, Booking_Request, Payment

@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'description')
    search_fields = ('name',)

@admin.register(Parent)
class ParentAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'phone_number', 'created_at')
    search_fields = ('user__username', 'user__email', 'phone_number')

@admin.register(LSA_Profile)
class LSAProfileAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'hourly_rate', 'years_of_experience', 'is_available', 'rating')
    list_filter = ('is_available', 'skills')
    search_fields = ('user__username', 'bio')

@admin.register(Booking_Request)
class BookingRequestAdmin(admin.ModelAdmin):
    list_display = ('id', 'parent', 'lsa', 'start_time', 'end_time', 'status', 'total_amount')
    list_filter = ('status', 'start_time')
    search_fields = ('parent__user__username', 'lsa__user__username')

@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('id', 'booking', 'transaction_id', 'amount', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('transaction_id', 'booking__id')
