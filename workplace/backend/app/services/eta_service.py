from math import ceil

from sqlalchemy import func

from app.core.commerce_errors import CommerceError
from app.core.config import Settings
from app.models import Dish, Restaurant, User
from app.schemas.order import DeliveryDetails
from app.schemas.restaurant import DeliveryETA
from app.utils.distance import haversine_km, haversine_km_sql

CITY_CENTERS = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}


def delivery_details(user: User) -> DeliveryDetails:
    latitude, longitude = user.latitude, user.longitude
    fallback = latitude is None or longitude is None
    if fallback:
        if user.city not in CITY_CENTERS:
            raise CommerceError(
                "DELIVERY_LOCATION_UNAVAILABLE",
                "Set a supported delivery city in your profile.",
            )
        latitude, longitude = CITY_CENTERS[user.city]
    return DeliveryDetails(
        address=user.delivery_address,
        city=user.city,
        latitude=latitude,
        longitude=longitude,
        uses_city_center=fallback,
    )


def estimate_eta(
    restaurant: Restaurant,
    delivery: DeliveryDetails,
    prep_minutes: int,
    settings: Settings,
) -> DeliveryETA:
    distance = haversine_km(
        delivery.latitude, delivery.longitude, restaurant.lat, restaurant.lng
    )
    minutes = (
        prep_minutes
        + ceil(distance * 60 / settings.delivery_speed_kmh)
        + settings.delivery_overhead_minutes
    )
    return DeliveryETA(minutes=minutes, uses_city_center=delivery.uses_city_center)


def dish_eta_sql(delivery: DeliveryDetails, settings: Settings):
    distance = haversine_km_sql(
        delivery.latitude, delivery.longitude, Restaurant.lat, Restaurant.lng
    )
    return (
        Dish.prep_minutes
        + func.ceil(distance * 60 / settings.delivery_speed_kmh)
        + settings.delivery_overhead_minutes
    )
