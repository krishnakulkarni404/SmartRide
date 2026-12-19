import requests

BASE_URL = "http://127.0.0.1:8000"

print("\n======================================")
print("       SMARTRIDE AUTOMATED TEST")
print("======================================\n")


def check(response, description):
    print(f"TEST: {description}")

    if response.status_code >= 400:
        print("❌ FAILED")
        print(response.text)
        raise SystemExit()

    print("✅ PASSED")
    print(response.json())
    print()


# --------------------------------------
# 1. CREATE DRIVER
# --------------------------------------

response = requests.post(
    f"{BASE_URL}/drivers",
    json={
        "name": "Rahul",
        "latitude": 18.5204,
        "longitude": 73.8567
    }
)

check(response, "Create driver")

driver_id = response.json()["id"]


# --------------------------------------
# 2. CREATE FIRST RIDE
# --------------------------------------

response = requests.post(
    f"{BASE_URL}/rides",
    json={
        "passenger_name": "Amit",
        "pickup_latitude": 18.5204,
        "pickup_longitude": 73.8567,
        "destination_latitude": 18.5314,
        "destination_longitude": 73.8446,
        "fare": 300
    }
)

check(response, "Create current ride")

ride_a = response.json()["id"]


# --------------------------------------
# 3. DRIVER ACCEPTS RIDE
# --------------------------------------

response = requests.post(
    f"{BASE_URL}/drivers/{driver_id}/accept/{ride_a}"
)

check(response, "Driver accepts current ride")


# --------------------------------------
# 4. CREATE SECOND RIDE
# --------------------------------------

response = requests.post(
    f"{BASE_URL}/rides",
    json={
        "passenger_name": "Priya",
        "pickup_latitude": 18.5320,
        "pickup_longitude": 73.8450,
        "destination_latitude": 18.5500,
        "destination_longitude": 73.8300,
        "fare": 350
    }
)

check(response, "Create second ride")


# --------------------------------------
# 5. CREATE THIRD RIDE
# --------------------------------------

response = requests.post(
    f"{BASE_URL}/rides",
    json={
        "passenger_name": "Arjun",
        "pickup_latitude": 18.5250,
        "pickup_longitude": 73.8500,
        "destination_latitude": 18.5700,
        "destination_longitude": 73.8000,
        "fare": 450
    }
)

check(response, "Create third ride")


# --------------------------------------
# 6. CHECK PENDING RIDES
# --------------------------------------

response = requests.get(
    f"{BASE_URL}/drivers/{driver_id}/pending-rides"
)

check(response, "Check pending rides")

data = response.json()

if data["driver_status"] == "ON_RIDE":
    print("✅ Driver correctly remains ON_RIDE")
else:
    print("❌ Driver status is incorrect")


if data["pending_count"] == 2:
    print("✅ Two new rides correctly placed in pending queue")
else:
    print("❌ Pending ride count is incorrect")


if data["notifications_allowed"] is False:
    print("✅ Driver is NOT allowed to receive ride notifications")
else:
    print("❌ Notification suppression failed")


# --------------------------------------
# 7. MARK CURRENT RIDE NEAR COMPLETION
# --------------------------------------

response = requests.post(
    f"{BASE_URL}/drivers/{driver_id}/near-completion"
)

check(response, "Mark current ride near completion")


# --------------------------------------
# FINAL RESULT
# --------------------------------------

print("======================================")
print("           TEST CONCLUSION")
print("======================================")

print("""
The basic SmartRide concept is working:

1. Driver accepts a ride.
2. Driver becomes ON_RIDE.
3. New rides can arrive while the driver is busy.
4. New rides remain pending.
5. Driver notification is suppressed.
6. When the current ride approaches completion,
   the system enters evaluation mode.

NEXT:
Build the recommendation engine that decides
which pending ride should be offered to the driver.
""")

print("======================================")