import math

from sqlalchemy import func

EARTH_RADIUS_KM = 6371.0088


def _haversine_term(trig, start_lat, start_lng, end_lat, end_lng):
    start_rad = trig.radians(start_lat)
    end_rad = trig.radians(end_lat)
    half_latitude_delta = (end_rad - start_rad) / 2.0
    half_longitude_delta = trig.radians(end_lng - start_lng) / 2.0
    sin_latitude = trig.sin(half_latitude_delta)
    sin_longitude = trig.sin(half_longitude_delta)
    return sin_latitude * sin_latitude + (
        trig.cos(start_rad) * trig.cos(end_rad) * sin_longitude * sin_longitude
    )


def haversine_km(
    start_lat: float, start_lng: float, end_lat: float, end_lng: float
) -> float:
    term = _haversine_term(math, start_lat, start_lng, end_lat, end_lng)
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(max(0.0, min(1.0, term))))


def haversine_km_sql(start_lat, start_lng, end_lat, end_lng):
    term = _haversine_term(func, start_lat, start_lng, end_lat, end_lng)
    return (
        2
        * EARTH_RADIUS_KM
        * func.asin(func.sqrt(func.greatest(0.0, func.least(1.0, term))))
    )
