from django.test import TestCase

from accounts.models import User, UserProfile


class UserModelTests(TestCase):
    def test_creating_user_creates_profile(self):
        user = User.objects.create_superuser(
            email="admin@example.com",
            password="test-password-123",
            username="admin",
            phone="0123456789",
        )

        self.assertTrue(UserProfile.objects.filter(user=user).exists())
