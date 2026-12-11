import unittest

from app import app


class HomePageTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_homepage_renders(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Flask app is running", response.data)


if __name__ == "__main__":
    unittest.main()
