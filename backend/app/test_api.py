
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from .database import Base, get_db
from .main import app


# --------------------------------------------------
# SEPARATE TEST DATABASE
# --------------------------------------------------

test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)

TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=test_engine
)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


# --------------------------------------------------
# AUTOMATED API TESTS
# --------------------------------------------------

class SmartRideAPITests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=test_engine)
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()

    def setUp(self):
        # Give every test a clean database.
        Base.metadata.drop_all(bind=test_engine)
        Base.metadata.create_all(bind=test_engine)

    # --------------------------------------------------
    # TEST 1: BASIC ENDPOINTS
    # --------------------------------------------------

    def test_home_and_health(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("message", response.json())

        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "OK")

    # --------------------------------------------------
    # TEST 2: CREATE AND RETRIEVE DRIVER
    # --------------------------------------------------

    def test_create_and_get_driver(self):
        response = self.client.post(
            "/drivers",
            json={
                "name": "Automated Test Driver",
                "latitude": 18.5204,
                "longitude": 73.8567
            }
        )

        self.assertEqual(response.status_code, 200)

        driver = response.json()

        self.assertEqual(
            driver["name"],
            "Automated Test Driver"
        )
        self.assertEqual(driver["status"], "AVAILABLE")

        driver_id = driver["id"]

        response = self.client.get(
            f"/drivers/{driver_id}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], driver_id)

    # --------------------------------------------------
    # TEST 3: CREATE RIDE
    # --------------------------------------------------

    def test_create_ride(self):
        response = self.client.post(
            "/rides",
            json={
                "passenger_name": "Test Passenger",
                "pickup_latitude": 18.5210,
                "pickup_longitude": 73.8570,
                "destination_latitude": 18.5300,
                "destination_longitude": 73.8700,
                "fare": 150
            }
        )

        self.assertEqual(response.status_code, 200)

        ride = response.json()

        self.assertEqual(ride["passenger"], "Test Passenger")
        self.assertEqual(ride["status"], "REQUESTED")
        self.assertEqual(ride["fare"], 150)

    # --------------------------------------------------
    # TEST 4: COMPLETE RIDE LIFECYCLE
    # --------------------------------------------------

    def test_complete_ride_lifecycle(self):

        # A. Create first driver.
        driver_response = self.client.post(
            "/drivers",
            json={
                "name": "Lifecycle Driver",
                "latitude": 18.5204,
                "longitude": 73.8567
            }
        )

        self.assertEqual(driver_response.status_code, 200)

        driver_id = driver_response.json()["id"]

        # B. Create first passenger ride.
        ride_response = self.client.post(
            "/rides",
            json={
                "passenger_name": "Passenger One",
                "pickup_latitude": 18.5210,
                "pickup_longitude": 73.8570,
                "destination_latitude": 18.5300,
                "destination_longitude": 73.8700,
                "fare": 150
            }
        )

        self.assertEqual(ride_response.status_code, 200)

        ride_id = ride_response.json()["id"]

        # C. Create another ride for recommendation.
        next_ride_response = self.client.post(
            "/rides",
            json={
                "passenger_name": "Passenger Two",
                "pickup_latitude": 18.5310,
                "pickup_longitude": 73.8710,
                "destination_latitude": 18.5400,
                "destination_longitude": 73.8800,
                "fare": 200
            }
        )

        self.assertEqual(next_ride_response.status_code, 200)

        next_ride_id = next_ride_response.json()["id"]

        # D. Check pending rides.
        response = self.client.get(
            f"/drivers/{driver_id}/pending-rides"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["pending_count"], 2)
        self.assertTrue(response.json()["notifications_allowed"])

        # E. Accept first ride.
        response = self.client.post(
            f"/drivers/{driver_id}/accept/{ride_id}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["ride_status"], "ACCEPTED")

        # F. Check driver details.
        response = self.client.get(
            f"/drivers/{driver_id}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ON_RIDE")

        # G. Start ride.
        response = self.client.post(
            f"/drivers/{driver_id}/start/{ride_id}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["ride_status"], "STARTED")

        # H. Mark near completion.
        response = self.client.post(
            f"/drivers/{driver_id}/near-completion"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["driver_status"],
            "NEAR_COMPLETION"
        )

        # I. Get next ride recommendation.
        response = self.client.get(
            f"/drivers/{driver_id}/recommend-next"
        )

        self.assertEqual(response.status_code, 200)

        recommendation = response.json()["recommendation"]

        self.assertIsNotNone(recommendation)
        self.assertEqual(recommendation["ride_id"], next_ride_id)

        # J. Complete current ride.
        response = self.client.post(
            f"/drivers/{driver_id}/complete"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["ride_status"], "COMPLETED")
        self.assertEqual(response.json()["driver_status"], "AVAILABLE")

        # K. Confirm driver is available again.
        response = self.client.get(
            f"/drivers/{driver_id}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "AVAILABLE")
        self.assertIsNone(response.json()["current_ride_id"])

    # --------------------------------------------------
    # TEST 5: PREVENT TWO DRIVERS ACCEPTING SAME RIDE
    # --------------------------------------------------

    def test_duplicate_ride_assignment_is_rejected(self):

        driver_ids = []

        for name in ["Driver One", "Driver Two"]:
            response = self.client.post(
                "/drivers",
                json={
                    "name": name,
                    "latitude": 18.5204,
                    "longitude": 73.8567
                }
            )

            self.assertEqual(response.status_code, 200)
            driver_ids.append(response.json()["id"])

        ride_response = self.client.post(
            "/rides",
            json={
                "passenger_name": "Assignment Test",
                "pickup_latitude": 18.5210,
                "pickup_longitude": 73.8570,
                "destination_latitude": 18.5300,
                "destination_longitude": 73.8700,
                "fare": 150
            }
        )

        ride_id = ride_response.json()["id"]

        # First driver accepts.
        response = self.client.post(
            f"/drivers/{driver_ids[0]}/accept/{ride_id}"
        )

        self.assertEqual(response.status_code, 200)

        # Second driver must be rejected.
        response = self.client.post(
            f"/drivers/{driver_ids[1]}/accept/{ride_id}"
        )

        self.assertEqual(response.status_code, 409)

        # Second driver must remain available.
        response = self.client.get(
            f"/drivers/{driver_ids[1]}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "AVAILABLE")

    # --------------------------------------------------
    # TEST 6: INVALID DRIVER
    # --------------------------------------------------

    def test_invalid_driver_returns_404(self):
        response = self.client.get("/drivers/99999")

        self.assertEqual(response.status_code, 404)

    # --------------------------------------------------
    # TEST 7: INVALID INPUT
    # --------------------------------------------------

    def test_invalid_driver_coordinates_are_rejected(self):
        response = self.client.post(
            "/drivers",
            json={
                "name": "Invalid Driver",
                "latitude": 200,
                "longitude": 73.8567
            }
        )

        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main(verbosity=2)

if __name__ == "__main__":

    def test_create_next_ride_offer(self):
        # 1. Create driver
        response = self.client.post(
            "/drivers",
            json={
                "name": "Offer Test Driver",
                "latitude": 18.5204,
                "longitude": 73.8567
            }
        )
        self.assertEqual(response.status_code, 200)
        driver_id = response.json()["id"]

        # 2. Create current ride
        response = self.client.post(
            "/rides",
            json={
                "passenger_name": "Current Passenger",
                "pickup_latitude": 18.5210,
                "pickup_longitude": 73.8570,
                "destination_latitude": 18.5300,
                "destination_longitude": 73.8700,
                "fare": 150
            }
        )
        self.assertEqual(response.status_code, 200)
        current_ride_id = response.json()["id"]

        # 3. Create next ride
        response = self.client.post(
            "/rides",
            json={
                "passenger_name": "Next Passenger",
                "pickup_latitude": 18.5310,
                "pickup_longitude": 73.8710,
                "destination_latitude": 18.5400,
                "destination_longitude": 73.8800,
                "fare": 200
            }
        )
        self.assertEqual(response.status_code, 200)
        next_ride_id = response.json()["id"]

        # 4. Accept current ride
        response = self.client.post(
            f"/drivers/{driver_id}/accept/{current_ride_id}"
        )
        self.assertEqual(response.status_code, 200)

        # 5. Start current ride
        response = self.client.post(
            f"/drivers/{driver_id}/start/{current_ride_id}"
        )
        self.assertEqual(response.status_code, 200)

        # 6. Mark near completion
        response = self.client.post(
            f"/drivers/{driver_id}/near-completion"
        )
        self.assertEqual(response.status_code, 200)

        # 7. Create next ride offer
        response = self.client.post(
            f"/drivers/{driver_id}/create-offer"
        )

        self.assertEqual(response.status_code, 200)

        offer = response.json()["offer"]

        self.assertIsNotNone(offer)
        self.assertEqual(offer["driver_id"], driver_id)
        self.assertEqual(offer["ride_id"], next_ride_id)
        self.assertEqual(offer["status"], "PENDING")

        # 8. Verify duplicate pending offer is rejected
        response = self.client.post(
            f"/drivers/{driver_id}/create-offer"
        )

        self.assertEqual(response.status_code, 409)
