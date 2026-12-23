"""Distance and the site circle. Pure functions."""

from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

EARTH_M = 6_371_000


def distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    a = sin(radians(lat2 - lat1) / 2) ** 2
    b = cos(radians(lat1)) * cos(radians(lat2)) * sin(radians(lng2 - lng1) / 2) ** 2
    return 2 * EARTH_M * asin(min(1.0, sqrt(a + b)))


@dataclass(frozen=True)
class Circle:
    lat: float
    lng: float
    radius_m: int
    tolerance_m: int
    max_accuracy_m: int


def check(
    circle: Circle, lat: float | None, lng: float | None, accuracy_m: float | None
) -> tuple[str | None, int | None]:
    """Returns (problem, distance). Problem: no_location, weak_gps, outside_site or None.

    Clearly outside wins over weak GPS, so the person gets the useful message.
    The GPS error is forgiven only up to the site's tolerance: a bad reading must not open the gate."""
    if lat is None or lng is None:
        return "no_location", None
    distance = distance_m(circle.lat, circle.lng, lat, lng)
    accuracy = accuracy_m if accuracy_m is not None else float("inf")
    if distance > circle.radius_m + min(accuracy, circle.tolerance_m):
        far = distance > circle.radius_m + (0 if accuracy == float("inf") else accuracy)
        return ("outside_site" if far or accuracy <= circle.max_accuracy_m else "weak_gps"), round(distance)
    if accuracy > circle.max_accuracy_m:
        return "weak_gps", round(distance)
    return None, round(distance)
