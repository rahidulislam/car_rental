from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from car.models import Car


class BookingViewTests(TestCase):
    def setUp(self):
        self.car = Car.objects.create(name="Test Car", car_image="car/test.jpg")
        self.url = reverse("booking:add_reservation", kwargs={"pk": self.car.pk})

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_logged_in_user_sees_reservation_form(self):
        user = User.objects.create(
            email="driver@example.com", username="driver", phone="0123456789"
        )
        self.client.force_login(user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["car"], self.car)
