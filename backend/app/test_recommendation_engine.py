
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace

from .recommendation_engine import (
    calculate_distance_km,
    calculate_ride_score,
)


def make_ride(
    ride_id=1,
    pickup_latitude=18.532,
    pickup_longitude=73.845,
    destination_latitude=18.550,
    destination_longitude=73.830,
    fare=300,
    created_at=None,
):
    """Create a test ride without needing the database."""
    return SimpleNamespace(
        id=ride_id,
        pickup_latitude=pickup_latitude,
        pickup_longitude=pickup_longitude,
        destination_latitude=destination_latitude,
        destination_longitude=destination_longitude,
        fare=fare,
        created_at=created_at or datetime.utcnow(),
    )


class RecommendationEngineTests(unittest.TestCase):

    def setUp(self):
        # Expected location where the current ride finishes.
        self.transition_lat = 18.5314
        self.transition_lon = 73.8446

    def test_same_location_has_zero_distance(self):
        distance = calculate_distance_km(
            18.52, 73.85, 18.52, 73.85
        )
        self.assertAlmostEqual(distance, 0, places=5)

    def test_distance_is_symmetric(self):
        a = calculate_distance_km(
            18.52, 73.85, 18.55, 73.82
        )
        b = calculate_distance_km(
            18.55, 73.82, 18.52, 73.85
        )
        self.assertAlmostEqual(a, b, places=5)

    def test_score_stays_between_zero_and_100(self):
        ride = make_ride()
        result = calculate_ride_score(
            ride, self.transition_lat, self.transition_lon
        )
        self.assertGreaterEqual(result["final_score"], 0)
        self.assertLessEqual(result["final_score"], 100)

    def test_closer_pickup_gets_better_pickup_score(self):
        close_ride = make_ride(
            ride_id=1,
            pickup_latitude=18.532,
            pickup_longitude=73.845,
        )
        far_ride = make_ride(
            ride_id=2,
            pickup_latitude=18.560,
            pickup_longitude=73.870,
        )

        close_result = calculate_ride_score(
            close_ride, self.transition_lat, self.transition_lon
        )
        far_result = calculate_ride_score(
            far_ride, self.transition_lat, self.transition_lon
        )

        self.assertGreater(
            close_result["pickup_score"],
            far_result["pickup_score"],
        )

    def test_higher_fare_gets_better_fare_score(self):
        low_fare = make_ride(fare=100)
        high_fare = make_ride(fare=400)

        low_result = calculate_ride_score(
            low_fare, self.transition_lat, self.transition_lon
        )
        high_result = calculate_ride_score(
            high_fare, self.transition_lat, self.transition_lon
        )

        self.assertGreater(
            high_result["fare_score"],
            low_result["fare_score"],
        )

    def test_longer_waiting_time_gets_better_waiting_score(self):
        now = datetime.utcnow()

        new_ride = make_ride(created_at=now)
        waiting_ride = make_ride(
            ride_id=2,
            created_at=now - timedelta(minutes=10),
        )

        new_result = calculate_ride_score(
            new_ride, self.transition_lat, self.transition_lon
        )
        waiting_result = calculate_ride_score(
            waiting_ride, self.transition_lat, self.transition_lon
        )

        self.assertGreater(
            waiting_result["waiting_score"],
            new_result["waiting_score"],
        )

    def test_closer_ride_ranks_higher_when_other_factors_match(self):
        now = datetime.utcnow()

        close_ride = make_ride(
            ride_id=1,
            pickup_latitude=18.532,
            pickup_longitude=73.845,
            created_at=now,
        )
        far_ride = make_ride(
            ride_id=2,
            pickup_latitude=18.560,
            pickup_longitude=73.870,
            created_at=now,
        )

        candidates = [
            calculate_ride_score(
                ride, self.transition_lat, self.transition_lon
            )
            for ride in [far_ride, close_ride]
        ]

        ranked = sorted(
            candidates,
            key=lambda item: item["final_score"],
            reverse=True,
        )

        self.assertEqual(ranked[0]["ride_id"], 1)

    def test_score_contains_explanation_fields(self):
        result = calculate_ride_score(
            make_ride(), self.transition_lat, self.transition_lon
        )

        required_fields = [
            "ride_id",
            "pickup_distance_km",
            "destination_distance_km",
            "pickup_score",
            "transition_score",
            "fare_score",
            "waiting_score",
            "final_score",
        ]

        for field in required_fields:
            with self.subTest(field=field):
                self.assertIn(field, result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
