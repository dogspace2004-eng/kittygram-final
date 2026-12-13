import base64
from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase


class KittygramAPITests(APITestCase):
    def setUp(self):
        self.media = TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        self.settings_override = override_settings(MEDIA_ROOT=self.media.name)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.password = 'Kittygram-test-password-2026!'
        self.user = get_user_model().objects.create_user(
            username='cat_owner', password=self.password,
        )

    def test_registration_and_login(self):
        response = self.client.post('/api/users/', {
            'username': 'new_cat_owner', 'password': self.password,
        }, format='json')
        self.assertEqual(response.status_code, 201)
        response = self.client.post('/api/token/login/', {
            'username': 'new_cat_owner', 'password': self.password,
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['auth_token'])

    def test_create_and_edit_cat_with_photo(self):
        response = self.client.post('/api/token/login/', {
            'username': self.user.username, 'password': self.password,
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {response.data['auth_token']}",
        )
        image = BytesIO()
        Image.new('RGB', (2, 2), 'white').save(image, format='PNG')
        encoded = base64.b64encode(image.getvalue()).decode()
        response = self.client.post('/api/cats/', {
            'name': 'Test cat', 'color': '#FFFFFF', 'birth_year': 2020,
            'image': 'data:image/png;base64,' + encoded,
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data['image'])
        cat_id = response.data['id']
        response = self.client.patch(
            f'/api/cats/{cat_id}/', {'name': 'Edited cat'}, format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['name'], 'Edited cat')
        self.assertTrue(response.data['image'])
        response = self.client.delete(f'/api/cats/{cat_id}/')
        self.assertEqual(response.status_code, 204)

    def test_anonymous_user_cannot_create_cat(self):
        response = self.client.post('/api/cats/', {
            'name': 'Test cat', 'color': '#FFFFFF', 'birth_year': 2020,
        }, format='json')
        self.assertEqual(response.status_code, 401)
