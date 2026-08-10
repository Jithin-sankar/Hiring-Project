import pytest
from rest_framework.test import APIClient
from django.contrib.auth.models import User
from api.models import Skill, Parent, LSA_Profile

@pytest.fixture
def api_client():
    return APIClient()

@pytest.fixture
def skills(db):
    s1 = Skill.objects.create(name="ADHD Support", description="Specialized ADHD support")
    s2 = Skill.objects.create(name="Dyslexia Tutoring", description="Reading & writing assistance")
    s3 = Skill.objects.create(name="Speech Therapy", description="Verbal communication support")
    return [s1, s2, s3]

@pytest.fixture
def parent_user(db):
    user = User.objects.create_user(
        username="parent_john",
        email="john@example.com",
        password="password123",
        first_name="John",
        last_name="Doe"
    )
    parent = Parent.objects.create(
        user=user,
        phone_number="+1234567890",
        address="123 Main St",
        child_details="Child with mild ADHD requiring reading support."
    )
    return parent

@pytest.fixture
def lsa_profile1(db, skills):
    user = User.objects.create_user(
        username="lsa_sarah",
        email="sarah@example.com",
        password="password123",
        first_name="Sarah",
        last_name="Smith"
    )
    lsa = LSA_Profile.objects.create(
        user=user,
        bio="Certified LSA with 5 years experience in ADHD & Dyslexia.",
        hourly_rate=45.00,
        years_of_experience=5,
        is_available=True,
        rating=4.90
    )
    lsa.skills.add(skills[0], skills[1]) # ADHD and Dyslexia
    return lsa

@pytest.fixture
def lsa_profile2(db, skills):
    user = User.objects.create_user(
        username="lsa_mike",
        email="mike@example.com",
        password="password123",
        first_name="Mike",
        last_name="Taylor"
    )
    lsa = LSA_Profile.objects.create(
        user=user,
        bio="Speech and language therapist with 8 years experience.",
        hourly_rate=60.00,
        years_of_experience=8,
        is_available=True,
        rating=4.95
    )
    lsa.skills.add(skills[2]) # Speech Therapy
    return lsa
