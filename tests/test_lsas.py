import pytest
from django.urls import reverse
from rest_framework import status

@pytest.mark.django_db
class TestLSASearchAPI:
    """Unit tests for LSA Search API endpoint and query optimization."""

    def test_search_lsas_all(self, api_client, lsa_profile1, lsa_profile2):
        url = reverse('lsa-search')
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 2

    def test_search_lsas_filter_by_skill(self, api_client, lsa_profile1, lsa_profile2):
        url = reverse('lsa-search')
        
        # Search for ADHD Support
        response = api_client.get(url, {'skill': 'ADHD Support'})
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1
        assert response.data[0]['id'] == lsa_profile1.id

        # Search for Speech Therapy
        response_speech = api_client.get(url, {'skill': 'Speech Therapy'})
        assert response_speech.status_code == status.HTTP_200_OK
        assert len(response_speech.data) == 1
        assert response_speech.data[0]['id'] == lsa_profile2.id

    def test_search_lsas_filter_by_experience_and_rate(self, api_client, lsa_profile1, lsa_profile2):
        url = reverse('lsa-search')
        response = api_client.get(url, {'min_experience': 6, 'max_rate': 70.00})
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1
        assert response.data[0]['id'] == lsa_profile2.id

    def test_lsa_search_query_optimization_avoids_n_plus_one(self, api_client, django_assert_num_queries, lsa_profile1, lsa_profile2):
        """
        Verify that fetching LSAs executes exactly 2 SQL queries (1 for LSA+User join, 1 for prefetching M2M skills),
        proving that the N+1 query problem is solved.
        """
        url = reverse('lsa-search')
        
        with django_assert_num_queries(2):
            response = api_client.get(url)
            assert response.status_code == status.HTTP_200_OK
            # Force evaluation of all nested fields (user, skills)
            for lsa in response.data:
                _ = lsa['user']['first_name']
                _ = [s['name'] for s in lsa['skills']]
