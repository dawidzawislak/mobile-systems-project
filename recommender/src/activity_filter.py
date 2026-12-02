from collections.abc import Sequence

from src.category_matching import matches_any_category


RESTRICTED_ACTIVITY_CATEGORIES = (
    "sport",
    "activity.sport_club",
    "building.sport",
    "leisure.spa",
    "entertainment.activity_park.climbing",
    "entertainment.activity_park.trampoline",
)

EXPLICIT_ACTIVITY_PREFERENCES = (
    *RESTRICTED_ACTIVITY_CATEGORIES,
    "entertainment.activity_park",
)


def is_activity_allowed(
    categories: Sequence[str],
    preferred_categories: Sequence[str],
) -> bool:
    """Allow restricted activities only when explicitly requested."""
    if not matches_any_category(categories, RESTRICTED_ACTIVITY_CATEGORIES):
        return True

    explicit_preferences = [
        preference
        for preference in preferred_categories
        if matches_any_category([preference], EXPLICIT_ACTIVITY_PREFERENCES)
    ]

    return matches_any_category(categories, explicit_preferences)