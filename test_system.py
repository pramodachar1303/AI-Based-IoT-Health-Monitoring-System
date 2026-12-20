import os
import tempfile
import unittest

# Configure isolated test DB before importing app modules
TEST_DB = os.path.join(tempfile.gettempdir(), "test_healthcare_app.db")
os.environ["HEALTHCARE_DB_PATH"] = TEST_DB

from database import init_db  # noqa: E402
from models import User  # noqa: E402
from app import app, predictor  # noqa: E402


class HealthMonitoringTestCase(unittest.TestCase):
    def setUp(self):
        if os.path.exists(TEST_DB):
            os.remove(TEST_DB)
        init_db()
        app.config["TESTING"] = True
        self.client = app.test_client()

    def tearDown(self):
        if os.path.exists(TEST_DB):
            os.remove(TEST_DB)

    def test_register_and_login_flow(self):
        # Unregistered user login should suggest registration
        resp = self.client.post(
            "/login",
            data={"email": "missing@test.com", "password": "secret"},
            follow_redirects=True,
        )
        self.assertIn(b"User account not found", resp.data)

        # Register new user
        resp = self.client.post(
            "/register",
            data={
                "name": "Test Patient",
                "dob": "2004-01-01",
                "email": "test@test.com",
                "phone": "9876543210",
                "age": "21",
                "gender": "Male",
                "password": "password123",
                "guardian_phone": "9999999999",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Registration successful", resp.data)
        self.assertIsNotNone(User.get_by_email("test@test.com"))

        # Login with registered credentials
        resp = self.client.post(
            "/login",
            data={"email": "test@test.com", "password": "password123"},
            follow_redirects=True,
        )
        self.assertIn(b"Login successful!", resp.data)
        self.assertIn(b"Profile Information", resp.data)

    def test_manual_health_check_and_alert(self):
        self.client.post(
            "/register",
            data={
                "name": "Alert Patient",
                "dob": "2002-05-10",
                "email": "alert@test.com",
                "phone": "9876543210",
                "age": "23",
                "gender": "Female",
                "password": "password123",
            },
        )
        self.client.post(
            "/login",
            data={"email": "alert@test.com", "password": "password123"},
        )

        # Normal reading
        healthy_res = predictor.predict(36.8, 98.0, 75, 1.0)
        self.assertEqual(healthy_res["label"], "Healthy")
        self.assertFalse(healthy_res["trigger_alert"])

        # Critical reading triggers alert
        resp = self.client.post(
            "/health-check",
            data={
                "temperature": "40.5",
                "spo2": "85.0",
                "heart_rate": "160",
                "ecg_value": "4.8",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Critical", resp.data)
        self.assertIn(b"Emergency Alert Dispatched", resp.data)


if __name__ == "__main__":
    unittest.main()
