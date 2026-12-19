
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from datetime import datetime

from .database import Base


class Driver(Base):
    __tablename__ = "drivers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)

    # AVAILABLE, ON_RIDE, NEAR_COMPLETION, OFFLINE
    status = Column(String, default="AVAILABLE")

    # The ride currently being handled
    current_ride_id = Column(Integer, nullable=True)


class Ride(Base):
    __tablename__ = "rides"

    id = Column(Integer, primary_key=True, index=True)
    passenger_name = Column(String, nullable=False)

    # NULL means not assigned or reserved
    driver_id = Column(Integer, nullable=True)

    pickup_latitude = Column(Float, nullable=False)
    pickup_longitude = Column(Float, nullable=False)

    destination_latitude = Column(Float, nullable=False)
    destination_longitude = Column(Float, nullable=False)

    fare = Column(Float, default=0)

    # REQUESTED, ACCEPTED, STARTED,
    # NEAR_COMPLETION, COMPLETED, CANCELLED
    status = Column(String, default="REQUESTED")

    created_at = Column(DateTime, default=datetime.utcnow)
    estimated_completion = Column(DateTime, nullable=True)


class RideOffer(Base):
    __tablename__ = "ride_offers"

    id = Column(Integer, primary_key=True, index=True)

    driver_id = Column(Integer, ForeignKey("drivers.id"), nullable=False)
    ride_id = Column(Integer, ForeignKey("rides.id"), nullable=False)

    # PENDING, ACCEPTED, REJECTED, EXPIRED
    status = Column(String, default="PENDING")

    created_at = Column(DateTime, default=datetime.utcnow)
    responded_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
