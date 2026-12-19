from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import update
from .database import engine, get_db, Base
from .models import Driver, Ride, RideOffer
from datetime import datetime, timedelta, timezone
from .schemas import DriverCreate, RideCreate
from .recommendation_engine import calculate_ride_score

# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(title="SmartRide API")


# --------------------------------------------------
# BASIC
# --------------------------------------------------

@app.get("/")
def home():
    return {
        "message": "SmartRide backend is running!"
    }


@app.get("/health")
def health():
    return {
        "status": "OK"
    }


# --------------------------------------------------
# DRIVER
# --------------------------------------------------

@app.post("/drivers")
def create_driver(
    driver: DriverCreate,
    db: Session = Depends(get_db)
):

    new_driver = Driver(
        name=driver.name,
        latitude=driver.latitude,
        longitude=driver.longitude,
        status="AVAILABLE"
    )

    db.add(new_driver)
    db.commit()
    db.refresh(new_driver)

    return {
        "id": new_driver.id,
        "name": new_driver.name,
        "status": new_driver.status
    }


@app.get("/drivers/{driver_id}")
def get_driver(
    driver_id: int,
    db: Session = Depends(get_db)
):

    driver = db.query(Driver).filter(
        Driver.id == driver_id
    ).first()

    if not driver:
        raise HTTPException(
            status_code=404,
            detail="Driver not found"
        )

    return {
        "id": driver.id,
        "name": driver.name,
        "latitude": driver.latitude,
        "longitude": driver.longitude,
        "status": driver.status,
        "current_ride_id": driver.current_ride_id
    }


# --------------------------------------------------
# CREATE RIDE
# --------------------------------------------------

@app.post("/rides")
def create_ride(
    ride: RideCreate,
    db: Session = Depends(get_db)
):

    new_ride = Ride(
        passenger_name=ride.passenger_name,

        pickup_latitude=ride.pickup_latitude,
        pickup_longitude=ride.pickup_longitude,

        destination_latitude=ride.destination_latitude,
        destination_longitude=ride.destination_longitude,

        fare=ride.fare,

        status="REQUESTED"
    )

    db.add(new_ride)
    db.commit()
    db.refresh(new_ride)


    return {
        "id": new_ride.id,
        "passenger": new_ride.passenger_name,
        "status": new_ride.status,
        "fare": new_ride.fare
    }


# --------------------------------------------------
# DRIVER ACCEPTS A RIDE
# --------------------------------------------------

# --------------------------------------------------
# DRIVER ACCEPTS A RIDE
# --------------------------------------------------

@app.post("/drivers/{driver_id}/accept/{ride_id}")
def accept_ride(
    driver_id: int,
    ride_id: int,
    db: Session = Depends(get_db)
):
    driver = db.query(Driver).filter(
        Driver.id == driver_id
    ).first()

    if not driver:
        raise HTTPException(
            status_code=404,
            detail="Driver not found"
        )

    ride = db.query(Ride).filter(
        Ride.id == ride_id
    ).first()

    if not ride:
        raise HTTPException(
            status_code=404,
            detail="Ride not found"
        )

    if driver.status != "AVAILABLE" or driver.current_ride_id is not None:
        raise HTTPException(
            status_code=409,
            detail="Driver is already handling a ride"
        )

    if ride.status != "REQUESTED" or ride.driver_id is not None:
        raise HTTPException(
            status_code=409,
            detail="Ride is no longer available"
        )

    try:
        driver_result = db.execute(
            update(Driver)
            .where(
                Driver.id == driver_id,
                Driver.status == "AVAILABLE",
                Driver.current_ride_id.is_(None)
            )
            .values(
                status="ON_RIDE",
                current_ride_id=ride_id
            )
        )

        if driver_result.rowcount != 1:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Driver is no longer available"
            )

        ride_result = db.execute(
            update(Ride)
            .where(
                Ride.id == ride_id,
                Ride.status == "REQUESTED",
                Ride.driver_id.is_(None)
            )
            .values(
                driver_id=driver_id,
                status="ACCEPTED"
            )
        )

        if ride_result.rowcount != 1:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Another driver has accepted this ride"
            )

        db.commit()

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not assign ride"
        )

    return {
        "message": "Ride successfully accepted",
        "driver_id": driver_id,
        "ride_id": ride_id,
        "driver_status": "ON_RIDE",
        "ride_status": "ACCEPTED"
    }

@app.post("/drivers/{driver_id}/start/{ride_id}")
def start_ride(
    driver_id: int,
    ride_id: int,
    db: Session = Depends(get_db)
):
    driver = db.query(Driver).filter(
        Driver.id == driver_id
    ).first()

    if not driver:
        raise HTTPException(
            status_code=404,
            detail="Driver not found"
        )

    if driver.current_ride_id != ride_id:
        raise HTTPException(
            status_code=400,
            detail="This ride is not assigned to this driver"
        )

    result = db.execute(
        update(Ride)
        .where(
            Ride.id == ride_id,
            Ride.driver_id == driver_id,
            Ride.status == "ACCEPTED"
        )
        .values(status="STARTED")
    )

    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Ride cannot be started in its current state"
        )

    db.commit()

    return {
        "message": "Ride started successfully",
        "driver_id": driver_id,
        "ride_id": ride_id,
        "ride_status": "STARTED",
        "driver_status": driver.status
    }


# --------------------------------------------------
# NEW RIDE REQUESTS
# --------------------------------------------------

@app.get("/drivers/{driver_id}/pending-rides")
def get_pending_rides(
    driver_id: int,
    db: Session = Depends(get_db)
):

    driver = db.query(Driver).filter(
        Driver.id == driver_id
    ).first()

    if not driver:
        raise HTTPException(
            status_code=404,
            detail="Driver not found"
        )

    # Only rides that haven't been assigned yet
    pending_rides = db.query(Ride).filter(
        Ride.status == "REQUESTED",
        Ride.driver_id == None
    ).all()

    return {
        "driver_id": driver.id,
        "driver_status": driver.status,
        "notifications_allowed": driver.status == "AVAILABLE",
        "pending_count": len(pending_rides),
        "rides": [
            {
                "id": ride.id,
                "passenger": ride.passenger_name,
                "pickup": {
                    "latitude": ride.pickup_latitude,
                    "longitude": ride.pickup_longitude
                },
                "destination": {
                    "latitude": ride.destination_latitude,
                    "longitude": ride.destination_longitude
                },
                "fare": ride.fare,
                "status": ride.status
            }
            for ride in pending_rides
        ]
    }


# --------------------------------------------------
# CURRENT RIDE NEAR COMPLETION
# --------------------------------------------------
 
@app.post("/drivers/{driver_id}/near-completion")
def mark_near_completion(
    driver_id: int,
    db: Session = Depends(get_db)
):
    driver = db.query(Driver).filter(
        Driver.id == driver_id
    ).first()

    if not driver:
        raise HTTPException(
            status_code=404,
            detail="Driver not found"
        )

    if driver.status != "ON_RIDE" or driver.current_ride_id is None:
        raise HTTPException(
            status_code=400,
            detail="Driver is not currently on a ride"
        )

    ride = db.query(Ride).filter(
        Ride.id == driver.current_ride_id,
        Ride.driver_id == driver_id,
        Ride.status == "STARTED"
    ).first()

    if not ride:
        raise HTTPException(
            status_code=409,
            detail="No started ride found for this driver"
        )

    ride.status = "NEAR_COMPLETION"
    driver.status = "NEAR_COMPLETION"

    db.commit()

    return {
        "message": "Driver is now near completion",
        "driver_id": driver.id,
        "ride_id": ride.id,
        "driver_status": driver.status,
        "ride_status": ride.status,
        "notification_mode": "EVALUATE_NEXT_RIDE"
    }



# --------------------------------------------------
# COMPLETE CURRENT RIDE
# --------------------------------------------------
   
@app.post("/drivers/{driver_id}/complete")
def complete_current_ride(
    driver_id: int,
    db: Session = Depends(get_db)
):
    driver = db.query(Driver).filter(
        Driver.id == driver_id
    ).first()

    if not driver:
        raise HTTPException(
            status_code=404,
            detail="Driver not found"
        )

    if driver.current_ride_id is None:
        raise HTTPException(
            status_code=400,
            detail="Driver has no current ride"
        )

    ride = db.query(Ride).filter(
        Ride.id == driver.current_ride_id,
        Ride.driver_id == driver_id
    ).first()

    if not ride or ride.status not in ["STARTED", "NEAR_COMPLETION"]:
        raise HTTPException(
            status_code=409,
            detail="Current ride cannot be completed"
        )

    ride.status = "COMPLETED"

    driver.status = "AVAILABLE"
    driver.current_ride_id = None

    db.commit()

    return {
        "message": "Current ride completed",
        "driver_id": driver.id,
        "ride_id": ride.id,
        "driver_status": driver.status,
        "ride_status": ride.status
    }

# --------------------------------------------------
# RECOMMEND NEXT RIDE
# --------------------------------------------------

@app.get("/drivers/{driver_id}/recommend-next")
def recommend_next_ride(
    driver_id: int,
    db: Session = Depends(get_db)
):

    driver = db.query(Driver).filter(
        Driver.id == driver_id
    ).first()

    if not driver:
        raise HTTPException(
            status_code=404,
            detail="Driver not found"
        )

    # Driver must be near completion before
    # the system evaluates the next ride.
    if driver.status != "NEAR_COMPLETION":

        raise HTTPException(
            status_code=400,
            detail=(
                "Driver is not in "
                "NEAR_COMPLETION state"
            )
        )

    # --------------------------------------------------
    # FIND CURRENT RIDE
    # --------------------------------------------------

    current_ride = None

    if driver.current_ride_id:

        current_ride = db.query(Ride).filter(
            Ride.id == driver.current_ride_id
        ).first()

    if not current_ride:

        raise HTTPException(
            status_code=400,
            detail="Current ride not found"
        )

    # The destination of the current ride is
    # our expected transition point.
    transition_latitude = (
        current_ride.destination_latitude
    )

    transition_longitude = (
        current_ride.destination_longitude
    )

    # --------------------------------------------------
    # FIND PENDING RIDES
    # --------------------------------------------------

    pending_rides = db.query(Ride).filter(
        Ride.status == "REQUESTED",
        Ride.driver_id == None
    ).all()

    if not pending_rides:

        return {
            "driver_id": driver.id,
            "message": "No pending rides available",
            "recommendation": None
        }

    # --------------------------------------------------
    # SCORE EACH RIDE
    # --------------------------------------------------

    scored_rides = []

    for ride in pending_rides:

        score = calculate_ride_score(
            ride,
            transition_latitude,
            transition_longitude
        )

        scored_rides.append(score)

    # --------------------------------------------------
    # SORT BY SCORE
    # --------------------------------------------------

    scored_rides.sort(
        key=lambda ride: ride["final_score"],
        reverse=True
    )

    best_ride = scored_rides[0]

    return {
        "driver_id": driver.id,

        "transition_point": {
            "latitude": transition_latitude,
            "longitude": transition_longitude
        },

        "recommendation": best_ride,

        "all_candidates": scored_rides
    }


@app.post("/drivers/{driver_id}/create-offer")
def create_next_ride_offer(
    driver_id: int,
    db: Session = Depends(get_db)
):
    # 1. Find driver
    driver = db.query(Driver).filter(
        Driver.id == driver_id
    ).first()

    if not driver:
        raise HTTPException(
            status_code=404,
            detail="Driver not found"
        )

    # 2. Driver must be near completion
    if driver.status != "NEAR_COMPLETION":
        raise HTTPException(
            status_code=400,
            detail="Driver is not near completion"
        )

    # 3. Check for an existing pending offer
    existing_offer = db.query(RideOffer).filter(
        RideOffer.driver_id == driver_id,
        RideOffer.status == "PENDING"
    ).first()

    if existing_offer:
        raise HTTPException(
            status_code=409,
            detail="Driver already has a pending offer"
        )

    # 4. Find current ride
    current_ride = db.query(Ride).filter(
        Ride.id == driver.current_ride_id,
        Ride.driver_id == driver_id,
        Ride.status == "NEAR_COMPLETION"
    ).first()

    if not current_ride:
        raise HTTPException(
            status_code=409,
            detail="Current ride not found or not near completion"
        )

    # 5. Find rides that are not already offered
    active_offer_ride_ids = db.query(
        RideOffer.ride_id
    ).filter(
        RideOffer.status == "PENDING"
    )

    pending_rides = db.query(Ride).filter(
        Ride.status == "REQUESTED",
        Ride.driver_id.is_(None),
        ~Ride.id.in_(active_offer_ride_ids)
    ).all()

    if not pending_rides:
        return {
            "message": "No available rides to offer",
            "offer": None
        }

    # 6. Score candidate rides
    scored_rides = []

    for ride in pending_rides:
        score = calculate_ride_score(
            ride,
            current_ride.destination_latitude,
            current_ride.destination_longitude
        )
        scored_rides.append((ride, score))

    # 7. Select highest-scoring ride
    best_ride, best_score = max(
        scored_rides,
        key=lambda item: item[1]["final_score"]
    )

    # 8. Create offer with 2-minute expiry
    now = datetime.now(timezone.utc)

    offer = RideOffer(
        driver_id=driver_id,
        ride_id=best_ride.id,
        status="PENDING",
        created_at=now,
        expires_at=now + timedelta(minutes=2)
    )

    db.add(offer)
    db.commit()
    db.refresh(offer)

    return {
        "message": "Next ride offer created",
        "offer": {
            "offer_id": offer.id,
            "driver_id": offer.driver_id,
            "ride_id": offer.ride_id,
            "passenger": best_ride.passenger_name,
            "fare": best_ride.fare,
            "score": best_score["final_score"],
            "status": offer.status,
            "expires_at": offer.expires_at.isoformat()
        }
    }
