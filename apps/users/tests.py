# apps/users/tests.py

import pytest
from io import StringIO

from django.core.management import call_command
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from apps.users.models import Follow, UserProfile

User = get_user_model()


@pytest.mark.django_db
class TestUserAuthentication:
    
    @pytest.fixture
    def api_client(self):
        return APIClient()
    
    @pytest.fixture
    def user_data(self):
        return {
            'username': 'testuser',
            'email': 'test@example.com',
            'password': 'testpass123',
            'password_confirm': 'testpass123',
            'first_name': 'Test',
            'last_name': 'User'
        }
    
    def test_user_registration(self, api_client, user_data):
        """Test user registration"""
        response = api_client.post('/api/users/', user_data, format='json')
        assert response.status_code == 201
        assert User.objects.count() == 1
        assert User.objects.get().username == 'testuser'
    
    def test_user_registration_password_mismatch(self, api_client, user_data):
        """Test registration fails with password mismatch"""
        user_data['password_confirm'] = 'different'
        response = api_client.post('/api/users/', user_data, format='json')
        assert response.status_code == 400
    
    def test_jwt_token_obtain(self, api_client):
        """Test JWT token generation"""
        user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        
        response = api_client.post('/api/token/', {
            'username': 'testuser',
            'password': 'testpass123'
        }, format='json')
        
        assert response.status_code == 200
        assert 'access' in response.data
        assert 'refresh' in response.data
    
    def test_authenticated_request(self, api_client):
        """Test making authenticated requests"""
        user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        
        api_client.force_authenticate(user=user)
        response = api_client.get('/api/users/me/')
        
        assert response.status_code == 200
        assert response.data['username'] == 'testuser'




@pytest.mark.django_db
class TestSessionAuthentication:

    @pytest.fixture
    def user(self):
        return User.objects.create_user(
            username='sessionuser',
            email='session@example.com',
            password='sessionpass123',
            first_name='Session',
            last_name='User',
        )

    @pytest.fixture
    def api_client(self):
        return APIClient(enforce_csrf_checks=True)

    def get_csrf_token(self, api_client):
        """Obtain a CSRF cookie and return its value."""
        response = api_client.get('/api/auth/session/status/')

        assert response.status_code == 200
        assert 'csrftoken' in api_client.cookies

        return api_client.cookies['csrftoken'].value

    def test_session_login_creates_authenticated_session(
        self, api_client, user
    ):
        """Valid credentials establish a Django session."""
        csrf_token = self.get_csrf_token(api_client)

        response = api_client.post(
            '/api/auth/session/login/',
            {
                'username': 'sessionuser',
                'password': 'sessionpass123',
            },
            format='json',
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        assert response.status_code == 200
        assert response.json()['authenticated'] is True
        assert response.json()['user']['username'] == 'sessionuser'
        assert 'sessionid' in api_client.cookies
        assert response.json()['csrf_token']

    def test_session_login_rejects_invalid_credentials(
        self, api_client, user
    ):
        """Invalid credentials must not establish a session."""
        csrf_token = self.get_csrf_token(api_client)

        response = api_client.post(
            '/api/auth/session/login/',
            {
                'username': 'sessionuser',
                'password': 'wrong-password',
            },
            format='json',
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        assert response.status_code == 401
        assert response.json()['detail'] == 'Invalid username or password.'
        assert 'sessionid' not in api_client.cookies

    def test_session_persists_across_requests(
        self, api_client, user
    ):
        """The session cookie authenticates subsequent requests."""
        csrf_token = self.get_csrf_token(api_client)

        login_response = api_client.post(
            '/api/auth/session/login/',
            {
                'username': 'sessionuser',
                'password': 'sessionpass123',
            },
            format='json',
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        assert login_response.status_code == 200

        status_response = api_client.get(
            '/api/auth/session/status/'
        )

        assert status_response.status_code == 200
        assert status_response.json()['authenticated'] is True
        assert status_response.json()['user']['username'] == 'sessionuser'

    def test_session_authentication_works_with_drf(
        self, api_client, user
    ):
        """DRF accepts the Django session cookie."""
        csrf_token = self.get_csrf_token(api_client)

        login_response = api_client.post(
            '/api/auth/session/login/',
            {
                'username': 'sessionuser',
                'password': 'sessionpass123',
            },
            format='json',
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        assert login_response.status_code == 200

        response = api_client.get('/api/users/me/')

        assert response.status_code == 200
        assert response.json()['username'] == 'sessionuser'

    def test_session_login_requires_csrf(self, api_client, user):
        """Login requests without a valid CSRF token are rejected."""
        self.get_csrf_token(api_client)

        response = api_client.post(
            '/api/auth/session/login/',
            {
                'username': 'sessionuser',
                'password': 'sessionpass123',
            },
            format='json',
        )

        assert response.status_code == 403

    def test_session_logout_invalidates_session(
        self, api_client, user
    ):
        """Logout invalidates the authenticated Django session."""
        csrf_token = self.get_csrf_token(api_client)

        login_response = api_client.post(
            '/api/auth/session/login/',
            {
                'username': 'sessionuser',
                'password': 'sessionpass123',
            },
            format='json',
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        assert login_response.status_code == 200

        logout_response = api_client.post(
            '/api/auth/session/logout/',
            {},
            format='json',
            HTTP_X_CSRFTOKEN=login_response.json()['csrf_token'],
        )

        assert logout_response.status_code == 200
        assert logout_response.json()['authenticated'] is False

        status_response = api_client.get(
            '/api/auth/session/status/'
        )

        assert status_response.status_code == 200
        assert status_response.json()['authenticated'] is False

        protected_response = api_client.get('/api/users/me/')

        assert protected_response.status_code == 401

    def test_session_logout_requires_csrf(
        self, api_client, user
    ):
        """Logout requests without a valid CSRF token are rejected."""
        csrf_token = self.get_csrf_token(api_client)

        login_response = api_client.post(
            '/api/auth/session/login/',
            {
                'username': 'sessionuser',
                'password': 'sessionpass123',
            },
            format='json',
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        assert login_response.status_code == 200

        response = api_client.post(
            '/api/auth/session/logout/',
            {},
            format='json',
        )

        assert response.status_code == 403

        status_response = api_client.get(
            '/api/auth/session/status/'
        )

        assert status_response.json()['authenticated'] is True



@pytest.mark.django_db
class TestUserProfile:

    @pytest.fixture
    def api_client(self):
        return APIClient()

    @pytest.fixture
    def user(self):
        user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123',
            first_name='Test',
            last_name='User',
        )
        UserProfile.objects.create(user=user)
        return user

    def test_get_user_profile(self, api_client, user):
        """Test retrieving user profile."""
        api_client.force_authenticate(user=user)

        response = api_client.get(f'/api/users/{user.id}/')

        assert response.status_code == 200
        assert response.data['username'] == 'testuser'

    def test_me_returns_extended_profile_fields(self, api_client, user):
        """The authenticated profile endpoint returns extended user fields."""
        user.bio = 'Python developer'
        user.location = 'Port Harcourt'
        user.website = 'https://example.com'
        user.github_username = 'testgithub'
        user.twitter_handle = 'testtwitter'
        user.save()

        user.profile.job_title = 'Software Engineer'
        user.profile.company = 'Example Ltd'
        user.profile.skills = ['Python', 'Django']
        user.profile.languages = ['English']
        user.profile.experience_years = 3
        user.profile.linkedin_url = 'https://linkedin.com/in/test'
        user.profile.portfolio_url = 'https://portfolio.example.com'
        user.profile.save()

        api_client.force_authenticate(user=user)
        response = api_client.get('/api/users/me/')

        assert response.status_code == 200

        assert response.data['first_name'] == 'Test'
        assert response.data['last_name'] == 'User'
        assert response.data['bio'] == 'Python developer'
        assert response.data['location'] == 'Port Harcourt'
        assert response.data['website'] == 'https://example.com'
        assert response.data['github_username'] == 'testgithub'
        assert response.data['twitter_handle'] == 'testtwitter'

        assert response.data['profile'] is not None
        assert response.data['profile']['job_title'] == 'Software Engineer'
        assert response.data['profile']['company'] == 'Example Ltd'
        assert response.data['profile']['skills'] == ['Python', 'Django']
        assert response.data['profile']['languages'] == ['English']
        assert response.data['profile']['experience_years'] == 3
        assert response.data['profile']['linkedin_url'] == 'https://linkedin.com/in/test'
        assert response.data['profile']['portfolio_url'] == 'https://portfolio.example.com'

    def test_me_returns_null_when_professional_profile_is_missing(self, api_client):
        """The authenticated profile endpoint handles a missing UserProfile."""
        user = User.objects.create_user(
            username='no-profile',
            email='no-profile@example.com',
            password='pass123',
        )

        api_client.force_authenticate(user=user)
        response = api_client.get('/api/users/me/')

        assert response.status_code == 200
        assert response.data['username'] == 'no-profile'
        assert response.data['profile'] is None

    def test_update_user_profile(self, api_client, user):
        """Test updating user profile, including nested professional details."""
        api_client.force_authenticate(user=user)

        data = {
            'bio': 'Updated bio',
            'location': 'Port Harcourt',
            'profile': {
                'job_title': 'Software Engineer',
                'company': 'Example Ltd',
                'skills': ['Python', 'Django', 'React'],
                'languages': ['English'],
                'experience_years': 3,
                'linkedin_url': 'https://linkedin.com/in/test',
                'portfolio_url': 'https://portfolio.example.com',
            }
        }

        response = api_client.patch(
            f'/api/users/{user.id}/',
            data,
            format='json'
        )

        assert response.status_code == 200
        assert response.data['profile']['job_title'] == 'Software Engineer'
        assert response.data['profile']['company'] == 'Example Ltd'
        assert response.data['profile']['skills'] == ['Python', 'Django', 'React']

        user.refresh_from_db()
        user.profile.refresh_from_db()

        assert user.bio == 'Updated bio'
        assert user.location == 'Port Harcourt'
        assert user.profile.job_title == 'Software Engineer'
        assert user.profile.company == 'Example Ltd'
        assert user.profile.skills == ['Python', 'Django', 'React']
        assert user.profile.languages == ['English']
        assert user.profile.experience_years == 3
        assert user.profile.linkedin_url == 'https://linkedin.com/in/test'
        assert user.profile.portfolio_url == 'https://portfolio.example.com'

    def test_cannot_delete_other_user(self, api_client):
        """Test that users cannot delete another user's account."""
        user1 = User.objects.create_user(
            username='user1',
            email='user1@example.com',
            password='pass123'
        )
        user2 = User.objects.create_user(
            username='user2',
            email='user2@example.com',
            password='pass123'
        )

        api_client.force_authenticate(user=user1)
        response = api_client.delete(f'/api/users/{user2.id}/')

        assert response.status_code == 403
        assert User.objects.filter(pk=user2.pk).exists()

    def test_can_delete_own_account(self, api_client):
        """Test that users can delete their own account."""
        user = User.objects.create_user(
            username='delete-me',
            email='delete-me@example.com',
            password='pass123'
        )

        api_client.force_authenticate(user=user)
        response = api_client.delete(f'/api/users/{user.id}/')

        assert response.status_code == 204
        assert not User.objects.filter(pk=user.pk).exists()

    def test_account_deletion_reconciles_follow_counters(self, api_client):
        """Deleting an account leaves surviving users' counters in sync."""
        deleted_user = User.objects.create_user(
            username='deleted-user',
            email='deleted-user@example.com',
            password='pass123'
        )
        follower = User.objects.create_user(
            username='follower',
            email='follower@example.com',
            password='pass123'
        )
        followed = User.objects.create_user(
            username='followed',
            email='followed@example.com',
            password='pass123'
        )
        other_user = User.objects.create_user(
            username='other-user',
            email='other-user@example.com',
            password='pass123'
        )

        # Relationships involving the account being deleted.
        Follow.objects.create(follower=follower, following=deleted_user)
        Follow.objects.create(follower=deleted_user, following=followed)

        # Unrelated relationships must remain reflected in the counters.
        Follow.objects.create(follower=followed, following=other_user)
        Follow.objects.create(follower=other_user, following=follower)

        follower.following_count = 1
        follower.followers_count = 1
        followed.following_count = 1
        followed.followers_count = 1
        other_user.following_count = 1
        other_user.followers_count = 1

        User.objects.bulk_update(
            [follower, followed, other_user],
            ['following_count', 'followers_count']
        )

        api_client.force_authenticate(user=deleted_user)
        response = api_client.delete(f'/api/users/{deleted_user.id}/')

        assert response.status_code == 204
        assert not User.objects.filter(pk=deleted_user.pk).exists()

        for user in (follower, followed, other_user):
            user.refresh_from_db()

            assert user.following_count == Follow.objects.filter(
                follower=user
            ).count()

            assert user.followers_count == Follow.objects.filter(
                following=user
            ).count()

    def test_cannot_update_other_user(self, api_client):
        """Users cannot update another user's account or professional profile."""
        user1 = User.objects.create_user(
            username='user1',
            email='user1@example.com',
            password='pass123'
        )
        user2 = User.objects.create_user(
            username='user2',
            email='user2@example.com',
            password='pass123'
        )
        UserProfile.objects.create(
            user=user2,
            job_title='Original Job Title'
        )

        api_client.force_authenticate(user=user1)

        response = api_client.patch(
            f'/api/users/{user2.id}/',
            {
                'bio': 'Hacked',
                'profile': {
                    'job_title': 'Unauthorized Change'
                }
            },
            format='json'
        )

        assert response.status_code == 403

        user2.refresh_from_db()
        user2.profile.refresh_from_db()

        assert user2.bio == ''
        assert user2.profile.job_title == 'Original Job Title'



@pytest.mark.django_db
class TestFollowSystem:
    
    @pytest.fixture
    def api_client(self):
        return APIClient()
    
    @pytest.fixture
    def users(self):
        user1 = User.objects.create_user(username='user1', email='user1@example.com', password='pass123')
        user2 = User.objects.create_user(username='user2', email='user2@example.com', password='pass123')
        UserProfile.objects.create(user=user1)
        UserProfile.objects.create(user=user2)
        return user1, user2
    
    def test_follow_user(self, api_client, users):
        """Test following another user"""
        user1, user2 = users
        api_client.force_authenticate(user=user1)
        
        response = api_client.post(f'/api/users/{user2.id}/follow/')
        assert response.status_code == 201
        assert Follow.objects.count() == 1
        
        user1.refresh_from_db()
        user2.refresh_from_db()
        assert user1.following_count == 1
        assert user2.followers_count == 1
    
    def test_cannot_follow_self(self, api_client, users):
        """Test that users cannot follow themselves"""
        user1, _ = users
        api_client.force_authenticate(user=user1)
        
        response = api_client.post(f'/api/users/{user1.id}/follow/')
        assert response.status_code == 400
    
    def test_unfollow_user(self, api_client, users):
        """Test unfollowing a user"""
        user1, user2 = users
        Follow.objects.create(follower=user1, following=user2)
        user1.following_count = 1
        user2.followers_count = 1
        user1.save()
        user2.save()
        
        api_client.force_authenticate(user=user1)
        response = api_client.post(f'/api/users/{user2.id}/unfollow/')
        
        assert response.status_code == 200
        assert Follow.objects.count() == 0
    
    def test_get_followers(self, api_client, users):
        """Test getting user's followers"""
        user1, user2 = users
        Follow.objects.create(follower=user1, following=user2)
        
        api_client.force_authenticate(user=user1)
        response = api_client.get(f'/api/users/{user2.id}/followers/')
        assert response.status_code == 200
        assert len(response.data) == 1
    
    def test_get_following(self, api_client, users):
        """Test getting users that a user is following"""
        user1, user2 = users
        Follow.objects.create(follower=user1, following=user2)
        
        api_client.force_authenticate(user=user1)
        response = api_client.get(f'/api/users/{user1.id}/following/')
        assert response.status_code == 200
        assert len(response.data) == 1






@pytest.mark.django_db
class TestReconcileFollowCounters:

    def create_users(self):
        users = [
            User.objects.create_user(
                username=f"counter-user-{i}",
                email=f"counter-user-{i}@example.com",
                password="pass123",
            )
            for i in range(4)
        ]
        return users

    def create_follow_relationships(self, users):
        user_a, user_b, user_c, user_d = users

        Follow.objects.create(follower=user_a, following=user_b)
        Follow.objects.create(follower=user_a, following=user_c)
        Follow.objects.create(follower=user_b, following=user_a)
        Follow.objects.create(follower=user_c, following=user_a)
        Follow.objects.create(follower=user_d, following=user_a)
        Follow.objects.create(follower=user_b, following=user_c)

    def test_dry_run_detects_mismatches_without_changing_records(self):
        users = self.create_users()
        self.create_follow_relationships(users)

        for user in users:
            user.following_count = 0
            user.followers_count = 0
        User.objects.bulk_update(
            users, ["following_count", "followers_count"]
        )

        output = StringIO()
        call_command("reconcile_follow_counters", stdout=output)

        assert "DRY RUN:" in output.getvalue()
        assert "found 4 mismatches" in output.getvalue()

        for user in users:
            user.refresh_from_db()
            assert user.following_count == 0
            assert user.followers_count == 0

    def test_apply_corrects_follow_counters(self):
        users = self.create_users()
        self.create_follow_relationships(users)

        for user in users:
            user.following_count = 0
            user.followers_count = 0
        User.objects.bulk_update(
            users, ["following_count", "followers_count"]
        )

        output = StringIO()
        call_command("reconcile_follow_counters", "--apply", stdout=output)

        assert "updated 4 users" in output.getvalue()

        expected_counts = [
            (2, 3),
            (2, 1),
            (1, 2),
            (1, 0),
        ]

        for user, (following, followers) in zip(users, expected_counts):
            user.refresh_from_db()
            assert user.following_count == following
            assert user.followers_count == followers

    def test_counts_are_not_inflated_by_multiple_relationships(self):
        users = self.create_users()
        self.create_follow_relationships(users)

        output = StringIO()
        call_command("reconcile_follow_counters", "--apply", stdout=output)

        expected_counts = [
            (2, 3),
            (2, 1),
            (1, 2),
            (1, 0),
        ]

        for user, (following, followers) in zip(users, expected_counts):
            user.refresh_from_db()
            assert user.following_count == following
            assert user.followers_count == followers

    def test_empty_user_table_completes_successfully(self):
        output = StringIO()
        call_command("reconcile_follow_counters", stdout=output)

        assert "scanned 0 users" in output.getvalue()
        assert "found 0 mismatches" in output.getvalue()
