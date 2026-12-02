from datetime import datetime, time, timedelta

from src.category_matching import matches_any_category


MEAL_WINDOWS = {
    "breakfast": (time(7), time(8, 30), time(10, 30)),
    "lunch": (time(11, 30), time(12), time(14)),
    "dinner": (time(13), time(14, 30), time(16, 30)),
    "supper": (time(18), time(18, 30), time(21)),
}


def get_meal_window(meal_type, day_start, day_end):
    window = MEAL_WINDOWS.get(meal_type)

    if window is None:
        return None

    earliest, target, latest = (
        datetime.combine(day_start.date(), value)
        for value in window
    )

    earliest = max(earliest, day_start)
    latest = min(latest, day_end - timedelta(minutes=60))

    if earliest > latest:
        return None

    target = max(earliest, min(target, latest))

    return earliest, target, latest


def get_attraction_duration_override(place):
    categories = place.get("geoapify_categories") or []

    if matches_any_category(
        categories,
        (
            "tourism.sights.memorial.tomb",
            "tourism.sights.memorial.aircraft",
        ),
    ):
        return None

    if matches_any_category(
        categories,
        ("tourism.sights.memorial",),
    ):
        name = (place.get("name") or "").casefold()

        if name.startswith(("płyta", "tablica", "memorial plaque")):
            return 5, 10

        return 10, 15

    if matches_any_category(
        categories,
        ("tourism.sights.square",),
    ):
        return 10, 20

    return None