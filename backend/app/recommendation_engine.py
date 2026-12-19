from math import radians, sin, cos, sqrt, atan2
from datetime import datetime


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

MAX_PICKUP_DISTANCE_KM = 5.0

WEIGHT_PICKUP = 40
WEIGHT_TRANSITION = 30
WEIGHT_FARE = 15
WEIGHT_WAITING = 15


# --------------------------------------------------
# DISTANCE CALCULATION
# --------------------------------------------------

def calculate_distance_km(
    lat1,
    lon1,
    lat2,
    lon2
):
    """
    Calculate straight-line distance between
    two geographical coordinates using Haversine formula.
    """

    earth_radius_km = 6371.0

    lat1 = radians(lat1)
    lon1 = radians(lon1)

    lat2 = radians(lat2)
    lon2 = radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        sin(dlat / 2) ** 2
        + cos(lat1)
        * cos(lat2)
        * sin(dlon / 2) ** 2
    )

    c = 2 * atan2(sqrt(a), sqrt(1 - a))

    return earth_radius_km * c


# --------------------------------------------------
# NORMALIZATION
# --------------------------------------------------

def normalize_inverse(value, maximum):
    """
    Smaller value = higher score.

    Example:
    0 km → 100
    maximum km → 0
    """

    if maximum <= 0:
        return 100

    score = 100 - ((value / maximum) * 100)

    return max(0, min(100, score))


def normalize_positive(value, maximum):
    """
    Larger value = higher score.
    """

    if maximum <= 0:
        return 0

    score = (value / maximum) * 100

    return max(0, min(100, score))


# --------------------------------------------------
# RIDE SCORING
# --------------------------------------------------

def calculate_ride_score(
    ride,
    transition_latitude,
    transition_longitude
):
    """
    Calculate the suitability score for a pending ride.

    transition_latitude / longitude represent the
    expected location where the current ride finishes.
    """

    # ----------------------------------------------
    # 1. PICKUP DISTANCE
    # ----------------------------------------------

    pickup_distance = calculate_distance_km(
        transition_latitude,
        transition_longitude,
        ride.pickup_latitude,
        ride.pickup_longitude
    )

    pickup_score = normalize_inverse(
        pickup_distance,
        MAX_PICKUP_DISTANCE_KM
    )


    # ----------------------------------------------
    # 2. DESTINATION / TRANSITION COMPATIBILITY
    # ----------------------------------------------

    destination_distance = calculate_distance_km(
        transition_latitude,
        transition_longitude,
        ride.destination_latitude,
        ride.destination_longitude
    )

    transition_score = normalize_inverse(
        destination_distance,
        15.0
    )


    # ----------------------------------------------
    # 3. FARE
    # ----------------------------------------------

    fare_score = normalize_positive(
        ride.fare,
        500
    )


    # ----------------------------------------------
    # 4. WAITING TIME
    # ----------------------------------------------

    if ride.created_at:
        waiting_minutes = (
            datetime.utcnow() - ride.created_at
        ).total_seconds() / 60

        waiting_minutes = max(
            0,
            waiting_minutes
        )
    else:
        waiting_minutes = 0

    waiting_score = normalize_positive(
        waiting_minutes,
        30
    )


    # ----------------------------------------------
    # FINAL SCORE
    # ----------------------------------------------

    final_score = (
        pickup_score * WEIGHT_PICKUP / 100
        + transition_score * WEIGHT_TRANSITION / 100
        + fare_score * WEIGHT_FARE / 100
        + waiting_score * WEIGHT_WAITING / 100
    )


    return {
        "ride_id": ride.id,
        "pickup_distance_km": round(
            pickup_distance,
            2
        ),
        "destination_distance_km": round(
            destination_distance,
            2
        ),
        "fare": ride.fare,
        "waiting_minutes": round(
            waiting_minutes,
            1
        ),
        "pickup_score": round(
            pickup_score,
            1
        ),
        "transition_score": round(
            transition_score,
            1
        ),
        "fare_score": round(
            fare_score,
            1
        ),
        "waiting_score": round(
            waiting_score,
            1
        ),
        "final_score": round(
            final_score,
            1
        )
    }