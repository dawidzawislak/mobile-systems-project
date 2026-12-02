from collections.abc import Sequence


def matches_category(category: str, preference: str) -> bool:
    """Match an exact category or a descendant of the preference."""
    return bool(category and preference) and (
        category == preference or category.startswith(f"{preference}.")
    )


def matches_any_category(
    categories: Sequence[str],
    preferences: Sequence[str],
) -> bool:
    """Return whether any category matches any requested preference."""
    return any(
        matches_category(category, preference)
        for category in categories
        for preference in preferences
    )