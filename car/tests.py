from django.test import TestCase
from django.urls import reverse

from car.models import Car


class CarListViewTests(TestCase):
    def test_car_list_renders_empty_state(self):
        response = self.client.get(reverse("car:car_list"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "car/car_list.html")

    def test_car_list_paginates_two_per_page(self):
        for index in range(3):
            Car.objects.create(name=f"Car {index}", car_image="car/test.jpg")

        response = self.client.get(reverse("car:car_list"))

        self.assertEqual(len(response.context["car_list"]), 2)
        self.assertTrue(response.context["is_paginated"])
