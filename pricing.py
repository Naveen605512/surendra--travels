"""Exact Round-Trip map-kilometer fare engine with minimum 250 km/day, ₹300/day driver fare, and toll/parking exclusions."""

from typing import Dict, Any, Optional


def calculate_booking_price(
    car: Dict[str, Any],
    pricing_cfg: Dict[str, str],
    trip_type: str = "Round-Trip",
    distance_km: float = 20.0,
    pickup_date: str = "",
    return_date: Optional[str] = None,
    pickup_time: Optional[str] = None,
    tour_package: Optional[Dict[str, Any]] = None,
    days: int = 1,
) -> Dict[str, Any]:
    """Compute Round-Trip fare: max(2 x map_km, 250 x days) x per-km rate + (₹300 x days) driver fare."""
    tax_percent = float(pricing_cfg.get("tax_percent", 0))
    driver_fare_per_day = float(pricing_cfg.get("driver_allowance_per_day", 300))
    min_km_per_day = float(pricing_cfg.get("min_km_per_day", 250))
    night_charge = float(pricing_cfg.get("night_charge", 0))

    trip_days = max(1, int(days or 1))
    map_distance = max(float(distance_km or 0), 1.0)
    per_km_rate = float(car.get("per_km_rate", 15))
    base_fare = float(car.get("base_fare", 0))

    # Round-Trip actual km vs minimum 250 km/day charge
    actual_round_trip_km = round(map_distance * 2.0, 1)
    min_km = round(min_km_per_day * trip_days, 1)
    billable_km = max(actual_round_trip_km, min_km)
    min_km_applied = actual_round_trip_km < min_km

    driver_fare = round(driver_fare_per_day * trip_days, 2)
    extra_charges = driver_fare
    if night_charge > 0 and pickup_time:
        try:
            hour = int(pickup_time.split(":")[0])
            if hour >= 22 or hour < 5:
                extra_charges += night_charge
        except (ValueError, IndexError):
            pass

    base_amount = base_fare
    distance_amount = round(billable_km * per_km_rate, 2)

    subtotal = max(0.0, base_amount + distance_amount + extra_charges)
    tax_amount = round(subtotal * (tax_percent / 100.0), 2)
    total = round(subtotal + tax_amount, 2)

    return {
        "days": trip_days,
        "distance_km": round(map_distance, 1),
        "actual_round_trip_km": actual_round_trip_km,
        "min_km_per_day": min_km_per_day,
        "min_km": min_km,
        "min_km_applied": min_km_applied,
        "billable_km": billable_km,
        "per_km_rate": per_km_rate,
        "is_round_trip": True,
        "base_amount": round(base_amount, 2),
        "distance_amount": round(distance_amount, 2),
        "driver_fare": driver_fare,
        "extra_charges": round(extra_charges, 2),
        "discount_amount": 0.0,
        "tax_percent": tax_percent,
        "tax_amount": tax_amount,
        "estimated_price": total,
        "excluded_note": "Tollgates & Parking excluded (payable extra as per actuals)",
    }
