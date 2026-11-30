from django.test import TestCase
from django.urls import reverse

from accounts.models import User, UserProfile


class SignUpPageTests(TestCase):
    def test_signup_page_renders_crispy_form(self):
        response = self.client.get(reverse("accounts:signup"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/signup.html")
        self.assertContains(response, 'name="email"')


class LoginPageTests(TestCase):
    def test_login_page_renders(self):
        response = self.client.get(reverse("accounts:login"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/login.html")


class UserModelTests(TestCase):
    def test_creating_user_creates_profile(self):
        user = User.objects.create_superuser(
            email="admin@example.com",
            password="test-password-123",
            username="admin",
            phone="0123456789",
        )

        self.assertTrue(UserProfile.objects.filter(user=user).exists())
