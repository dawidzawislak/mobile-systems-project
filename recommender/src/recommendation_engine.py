"""
Recommendation engine for suggesting places to visit.
"""
import logging
from time import perf_counter
from typing import List, Dict, Set, Tuple, Optional
from datetime import datetime, timedelta, time
from haversine import haversine, Unit
from pymongo.database import Database
from collections.abc import Iterable

from src.models import Location, DayRequest, Place, Restaurant, DaySchedule, TimelineItem
from src.opening_hours_parser import (
    OpeningHoursParser,
    OpeningStatus,
    calculate_travel_time,
)
from src.category_matching import matches_any_category, matches_category
from src.activity_filter import is_activity_allowed
from src.availability_policy import can_assume_outdoor_access
from src.schedule_policy import (
    MEAL_WINDOWS,
    get_meal_window,
    get_attraction_duration_override,
)

logger = logging.getLogger("uvicorn.error").getChild("recommender")


class InvalidItineraryError(ValueError):
    """Raised when an itinerary cannot meet basic travel constraints."""

class RecommendationEngine:
    """Engine for generating place recommendations."""

    FALLBACK_CATEGORIES = (
        "tourism",
        "heritage",
        "entertainment.museum",
        "entertainment.culture",
        "leisure.park",
    )

    FALLBACK_EXCLUDED_CATEGORIES = (
        "adult",
        "healthcare",
        "service",
        "no_access",
        "access_limited.private",
    )
    
    # Minimum separation between meals in minutes
    MIN_MEAL_SEPARATION_MINUTES = 120
    
    def __init__(self, db: Database):
        self.db = db
        self.parser = OpeningHoursParser()
    
    def calculate_meal_schedule(
        self,
        meal_types: List[str],
        day_start: datetime,
        day_end: datetime,
    ) -> List[Tuple[datetime, str]]:
        """Schedule requested meals within their preferred time windows."""

        scheduled_meals = []
        requested_meals = {
            meal_type.lower()
            for meal_type in meal_types
        }

        next_allowed_time = day_start

        for meal_type in MEAL_WINDOWS:
            if meal_type not in requested_meals:
                continue

            window = get_meal_window(
                meal_type,
                day_start,
                day_end,
            )

            if window is None:
                continue

            earliest, target, latest = window

            scheduled_time = max(
                earliest,
                target,
                next_allowed_time,
            )

            if scheduled_time > latest:
                continue

            scheduled_meals.append(
                (scheduled_time, meal_type)
            )

            next_allowed_time = scheduled_time + timedelta(
                minutes=self.MIN_MEAL_SEPARATION_MINUTES
            )

        return scheduled_meals
    
    def calculate_distance(self, loc1: Location, loc2: Dict[str, float]) -> float:
        """Calculate distance between two locations in kilometers."""
        point1 = (loc1.lat, loc1.lng)
        point2 = (loc2["lat"], loc2["lng"])
        return haversine(point1, point2, unit=Unit.KILOMETERS)
    
    def score_place(
        self,
        place: Dict,
        distance_km: float,
        preferred_categories: List[str]
    ) -> float:
        """
        Calculate an attraction score based on popularity and distance.

        Preferred attractions:
            score = 100 + popularity * 3 - distance_km * 10

        Fallback attractions:
            score = popularity - distance_km * 15

        Scores determine the ranking within each candidate group.
        Preferred attractions are ranked ahead of fallbacks separately.
        """
        popularity = place.get("popularity", 5)
        place_geoapify_categories = place.get("geoapify_categories", [])
        
        # Check if any geoapify_category matches preferred categories
        # We check for substring match (e.g., "tourism.attraction" matches "tourism")
        category_match = matches_any_category(
            place_geoapify_categories,
            preferred_categories,
        )
        
        if category_match:
            # Good bonus for preferred categories, but distance is heavily weighted
            score = 100 + (popularity * 3) - (distance_km * 10)
        else:
            # Much weaker score for non-preferred places, distance extremely important
            score = (popularity * 1) - (distance_km * 15)
        
        return score
    
    def is_food_place(self, place: Dict) -> bool:
        """Check if a place is a food/restaurant venue."""
        categories = place.get("categories", [])
        geoapify_categories = place.get("geoapify_categories", [])
        
        # Check if "food" in categories or "catering" in geoapify_categories
        if "food" in categories:
            return True
        
        for geo_cat in geoapify_categories:
            if matches_category(geo_cat, "catering"):
                return True
        
        return False
    
    def get_candidate_places(
        self,
        current_location: Location,
        date: datetime,
        visited_ids: Set[str],
        preferred_categories: List[str],
        max_distance_km: float = 10.0,
        *,
        places: Optional[List[Dict]] = None,
    ) -> List[Tuple[Dict, float, float]]:
        """
        Return preferred attractions first, followed by suitable fallbacks.

        Candidates within each group are ranked by score.

        Returns:
            List of tuples (place_dict, distance_km, score).
        """
        preferred_candidates = []
        fallback_candidates = []

        if places is None:
            places = list(self.db.places.find())

        for place in places:
            if place.get("id") in visited_ids:
                continue

            if self.is_food_place(place):
                continue

            categories = place.get("geoapify_categories") or []

            if not is_activity_allowed(categories, preferred_categories):
                continue

            category_match = matches_any_category(
                categories,
                preferred_categories,
            )

            # Only suitable tourist attractions may be used as fallbacks.
            if not category_match:
                if not matches_any_category(
                    categories,
                    self.FALLBACK_CATEGORIES,
                ):
                    continue

                if matches_any_category(
                    categories,
                    self.FALLBACK_EXCLUDED_CATEGORIES,
                ):
                    continue

            if not place.get("lat") or not place.get("lng"):
                continue

            distance_km = self.calculate_distance(
                current_location,
                {
                    "lat": place["lat"],
                    "lng": place["lng"],
                },
            )

            if distance_km > max_distance_km:
                continue

            travel_time = calculate_travel_time(distance_km)
            arrival_time = date + timedelta(minutes=travel_time)

            opening_hours = place.get("opening_hours")
            opening_status = self.parser.get_status(
                opening_hours,
                arrival_time,
            )

            if opening_status == OpeningStatus.CLOSED:
                continue

            if opening_status == OpeningStatus.UNKNOWN:
                if not can_assume_outdoor_access(
                    categories,
                    opening_hours,
                ):
                    continue

            score = self.score_place(
                place,
                distance_km,
                preferred_categories,
            )

            candidate = (place, distance_km, score)

            if category_match:
                preferred_candidates.append(candidate)
            else:
                fallback_candidates.append(candidate)

        preferred_candidates.sort(
            key=lambda candidate: candidate[2],
            reverse=True,
        )

        fallback_candidates.sort(
            key=lambda candidate: candidate[2],
            reverse=True,
        )

        return preferred_candidates + fallback_candidates
    
    def get_restaurant_suggestions(
        self,
        location: Location,
        meal_type: str,
        meal_time: datetime,
        visited_ids: Set[str],
        food_preferences: List[str] = [],
        max_distance_km: float = 5.0,
        limit: Optional[int] = 5,
        *,
        places: Optional[List[Dict]] = None,
    ) -> List[Tuple[Dict, float]]:
        """
        Get restaurant suggestions for a specific meal.
        
        Returns:
            List of tuples (restaurant_dict, distance_km)
        """
        suggestions = []
        
        # Default food type preferences by meal type (using startswith logic)
        default_preferences = {
            "breakfast": ["catering.cafe", "catering.bar"],
            "lunch": ["catering.cafe", "catering.bar", "catering.fast_food"],
            "dinner": ["catering.fast_food", "catering.restaurant"],
            "supper": ["catering.restaurant", "catering.pub"]
        }
        
        if places is None:
            places = list(self.db.places.find())
        
        for place in places:
            # Skip if already visited
            if place.get("id") in visited_ids:
                continue
            
            # Only include food places
            if not self.is_food_place(place):
                continue
            
            # Check if place has required fields
            if not place.get("lat") or not place.get("lng"):
                continue
            
            # Calculate distance
            distance_km = self.calculate_distance(
                location,
                {"lat": place["lat"], "lng": place["lng"]}
            )
            
            # Skip if too far
            if distance_km > max_distance_km:
                continue
            
            # Check if open at meal time
            # Check whether the restaurant is open upon arrival
            travel_time = calculate_travel_time(distance_km)
            arrival_time = meal_time + timedelta(minutes=travel_time)

            if not self.parser.is_open(
                place.get("opening_hours"),
                arrival_time,
            ):
                continue
                        
            place_food_categories = place.get('geoapify_categories', [])
            
            meal_defaults = default_preferences.get(meal_type.lower(), [])

            has_preferred_food = matches_any_category(
                place_food_categories,
                food_preferences,
            )

            has_default_match = matches_any_category(
                place_food_categories,
                meal_defaults,
            )

            if food_preferences and not has_preferred_food and not has_default_match:
                continue

            popularity = place.get("popularity", 5)
            score = (popularity * 2) - distance_km

            if has_preferred_food:
                score += 8

            if has_default_match:
                score += 3
            
            suggestions.append(
                (place, distance_km, score, has_preferred_food)
            )

        # Prioritize matching food preferences, then sort by score
        suggestions.sort(
            key=lambda suggestion: (suggestion[3], suggestion[2]),
            reverse=True,
        )

        # Return top suggestions without internal ranking metadata
        return [
            (place, distance)
            for place, distance, _, _ in suggestions[:limit]
        ]
    
    def allocate_places_to_day(
        self,
        candidates: List[Tuple[Dict, float, float]],
        available_minutes: int,
        visited_ids: Set[str]
    ) -> List[Tuple[Dict, float]]:
        """
        Allocate places to a day schedule based on available time.
        
        Returns:
            List of tuples (place_dict, distance_km)
        """
        allocated = []
        remaining_minutes = available_minutes
        
        for place, distance_km, score in candidates:
            # Get visit duration
            visit_duration = self.parser.parse_visit_time(place.get("avg_visit_time"))
            travel_time = calculate_travel_time(distance_km)
            
            total_time_needed = visit_duration + travel_time
            
            # Check if we have enough time
            if total_time_needed <= remaining_minutes:
                allocated.append((place, distance_km))
                visited_ids.add(place.get("id"))
                remaining_minutes -= total_time_needed
                
                # Stop if we have less than 30 minutes left
                if remaining_minutes < 30:
                    break
        
        return allocated

    def get_return_travel_time(
        self,
        current_location: Location,
        end_location: Location,
    ) -> int:
        """Estimate travel time to the final destination."""

        if (
            current_location.lat == end_location.lat
            and current_location.lng == end_location.lng
        ):
            return 0

        distance = self.calculate_distance(
            current_location,
            {
                "lat": end_location.lat,
                "lng": end_location.lng,
            },
        )

        return calculate_travel_time(distance)

    def select_feasible_visit(
        self,
        candidates: Iterable[Tuple[Dict, float]],
        current_time: datetime,
        end_of_day: datetime,
        is_food: bool = False,
        latest_arrival: Optional[datetime] = None,
        end_location: Optional[Location] = None,
        visit_deadline: Optional[datetime] = None,
    ) -> Optional[Tuple[Dict, float, int, int]]:
        """Select the highest-ranked feasible visit."""

        for place, distance_km in candidates:
            travel_time = calculate_travel_time(distance_km)
            arrival_time = current_time + timedelta(minutes=travel_time)

            if latest_arrival is not None:
                if arrival_time > latest_arrival:
                    continue

            return_travel_time = 0

            if end_location is not None:
                return_travel_time = self.get_return_travel_time(
                    Location(
                        lat=place["lat"],
                        lng=place["lng"],
                    ),
                    end_location,
                )

            latest_visit_end = end_of_day - timedelta(
                minutes=return_travel_time
            )

            if visit_deadline is not None:
                latest_visit_end = min(
                    latest_visit_end,
                    visit_deadline,
                )

            remaining_minutes = int(
                (latest_visit_end - arrival_time).total_seconds() // 60
            )

            duration_override = (
                None if is_food
                else get_attraction_duration_override(place)
            )

            if duration_override is not None:
                min_duration, max_duration = duration_override
            else:
                min_duration, max_duration = self.parser.get_visit_time_range(
                    place.get("avg_visit_time"),
                    is_food=is_food,
                )

            if is_food:
                max_duration = min(
                    max_duration,
                    max(90, min_duration),
                )
            else:
                max_duration = (min_duration + max_duration) // 2

            max_duration = min(
                max_duration,
                remaining_minutes,
            )

            if max_duration < min_duration or max_duration <= 0:
                continue

            opening_hours = place.get("opening_hours")
            categories = place.get("geoapify_categories") or []

            if not is_food and can_assume_outdoor_access(
                categories,
                opening_hours,
            ):
                available_minutes = max_duration
            else:
                available_minutes = self.parser.get_open_minutes(
                    opening_hours,
                    arrival_time,
                    max_duration,
                )

            visit_duration = min(
                max_duration,
                available_minutes,
            )

            if visit_duration < min_duration or visit_duration <= 0:
                continue

            return (
                place,
                distance_km,
                travel_time,
                visit_duration,
            )

        return None
    
    def generate_recommendations(
        self,
        start_location: Location,
        end_location: Location,
        days: List[DayRequest],
        preferred_categories: List[str],
        food_preferences: List[str],
        *,
        request_id: str = "-",
    ) -> List[DaySchedule]:
        """Generate feasible daily itineraries with return travel."""

        schedule = []
        visited_ids: Set[str] = set()
        places = None

        direct_travel_time = self.get_return_travel_time(
            start_location,
            end_location,
        )

        for day_index, day_request in enumerate(days, start=1):
            current_date = datetime.strptime(
                day_request.date,
                "%Y-%m-%d",
            ).date()

            day_start_time = datetime.strptime(
                day_request.start_time,
                "%H:%M",
            ).time()

            day_end_time = datetime.strptime(
                day_request.end_time,
                "%H:%M",
            ).time()

            day_datetime = datetime.combine(
                current_date,
                day_start_time,
            )

            end_of_day = datetime.combine(
                current_date,
                day_end_time,
            )

            available_minutes = int(
                (end_of_day - day_datetime).total_seconds() // 60
            )

            if direct_travel_time > available_minutes:
                raise InvalidItineraryError(
                    f"Insufficient travel time on {day_request.date}"
                )

            if places is None:
                load_started_at = perf_counter()
                logger.info("recommend places_load_started request_id=%s", request_id)
                places = list(self.db.places.find())
                logger.info(
                    "recommend places_load_finished request_id=%s places=%d elapsed_s=%.3f",
                    request_id, len(places), perf_counter() - load_started_at,
                )

            day_started_at = perf_counter()
            logger.info("recommend day_started request_id=%s day=%d", request_id, day_index)

            meal_schedule = self.calculate_meal_schedule(
                meal_types=day_request.meals,
                day_start=day_datetime,
                day_end=end_of_day,
            )

            used_meals = set()

            meal_attempts = {
                meal_type: meal_time
                for meal_time, meal_type in meal_schedule
            }

            meal_deadlines = {}

            for meal_type in meal_attempts:
                window = get_meal_window(
                    meal_type,
                    day_datetime,
                    end_of_day,
                )

                if window is not None:
                    meal_deadlines[meal_type] = window[2]

            next_meal_allowed = day_datetime

            current_location = start_location
            current_time = day_datetime
            last_stop_end = day_datetime

            timeline = []

            while current_time < end_of_day:
                pending_meals = sorted(
                    (
                        max(attempt_time, next_meal_allowed),
                        meal_type,
                    )
                    for meal_type, attempt_time in meal_attempts.items()
                    if meal_type not in used_meals
                    and meal_type in meal_deadlines
                    and max(
                        current_time,
                        attempt_time,
                        next_meal_allowed,
                    ) <= meal_deadlines[meal_type]
                )

                meal_to_insert = (
                    pending_meals[0]
                    if pending_meals
                    and pending_meals[0][0] <= current_time
                    else None
                )

                if meal_to_insert is not None:
                    _, meal_type = meal_to_insert

                    restaurant_tuples = self.get_restaurant_suggestions(
                        location=current_location,
                        meal_type=meal_type,
                        meal_time=current_time,
                        visited_ids=visited_ids,
                        food_preferences=food_preferences,
                        max_distance_km=3.0,
                        limit=None,
                        places=places,
                    )

                    selected_restaurant = self.select_feasible_visit(
                        candidates=restaurant_tuples,
                        current_time=current_time,
                        end_of_day=end_of_day,
                        is_food=True,
                        latest_arrival=meal_deadlines[meal_type],
                        end_location=end_location,
                    )

                    if selected_restaurant is not None:
                        (
                            rest_dict,
                            distance_km,
                            travel_time,
                            visit_duration,
                        ) = selected_restaurant

                        current_time += timedelta(minutes=travel_time)

                        next_meal_allowed = current_time + timedelta(
                            minutes=self.MIN_MEAL_SEPARATION_MINUTES
                        )

                        restaurant = Restaurant(
                            id=rest_dict.get("id", ""),
                            name=rest_dict.get("name", "Unknown"),
                            location=Location(
                                lat=rest_dict["lat"],
                                lng=rest_dict["lng"],
                            ),
                            category=rest_dict.get("categories", []),
                            geoapify_categories=rest_dict.get(
                                "geoapify_categories"
                            ),
                            popularity=rest_dict.get("popularity"),
                            visit_duration_min=visit_duration,
                            distance_km=round(distance_km, 2),
                            opening_hours=rest_dict.get("opening_hours"),
                            travel_time_min=travel_time,
                            formatted_address=rest_dict.get(
                                "formatted_address"
                            ),
                            price_level=rest_dict.get("price_level"),
                            meal_type=meal_type,
                        )

                        meal_start = current_time.strftime("%H:%M")

                        current_time += timedelta(
                            minutes=visit_duration
                        )

                        meal_end = current_time.strftime("%H:%M")
                        last_stop_end = current_time

                        timeline.append(
                            TimelineItem(
                                item_type="meal",
                                scheduled_time=meal_start,
                                end_time=meal_end,
                                place=None,
                                restaurant=restaurant,
                            )
                        )

                        visited_ids.add(rest_dict.get("id"))
                        used_meals.add(meal_type)

                        current_location = restaurant.location

                        continue

                    meal_attempts[meal_type] = (
                        current_time + timedelta(minutes=15)
                    )

                    continue

                attraction_deadline = (
                    min(end_of_day, pending_meals[0][0])
                    if pending_meals
                    else end_of_day
                )

                candidates = self.get_candidate_places(
                    current_location=current_location,
                    date=current_time,
                    visited_ids=visited_ids,
                    preferred_categories=preferred_categories,
                    max_distance_km=5.0,
                    places=places,
                )

                selected_attraction = self.select_feasible_visit(
                    candidates=(
                        (place, distance)
                        for place, distance, _ in candidates
                    ),
                    current_time=current_time,
                    end_of_day=end_of_day,
                    visit_deadline=attraction_deadline,
                    end_location=end_location,
                )

                if selected_attraction is not None:
                    (
                        place_dict,
                        distance_km,
                        travel_time,
                        visit_duration,
                    ) = selected_attraction

                    current_time += timedelta(minutes=travel_time)

                    place = Place(
                        id=place_dict.get("id", ""),
                        name=place_dict.get("name", "Unknown"),
                        location=Location(
                            lat=place_dict["lat"],
                            lng=place_dict["lng"],
                        ),
                        category=place_dict.get("categories", []),
                        popularity=place_dict.get("popularity"),
                        visit_duration_min=visit_duration,
                        distance_km=round(distance_km, 2),
                        opening_hours=place_dict.get("opening_hours"),
                        travel_time_min=travel_time,
                        formatted_address=place_dict.get(
                            "formatted_address"
                        ),
                        geoapify_categories=place_dict.get(
                            "geoapify_categories"
                        ),
                        price_level=place_dict.get("price_level"),
                    )

                    attraction_start = current_time.strftime("%H:%M")

                    current_time += timedelta(
                        minutes=visit_duration
                    )

                    attraction_end = current_time.strftime("%H:%M")
                    last_stop_end = current_time

                    timeline.append(
                        TimelineItem(
                            item_type="attraction",
                            scheduled_time=attraction_start,
                            end_time=attraction_end,
                            place=place,
                            restaurant=None,
                        )
                    )

                    visited_ids.add(place_dict.get("id"))
                    current_location = place.location

                else:
                    current_time = min(
                        current_time + timedelta(minutes=15),
                        attraction_deadline,
                    )

            return_travel_time = self.get_return_travel_time(
                current_location,
                end_location,
            )

            return_time = last_stop_end + timedelta(
                minutes=return_travel_time
            )

            total_attractions = sum(
                1 for item in timeline
                if item.item_type == "attraction"
            )

            total_meals = sum(
                1 for item in timeline
                if item.item_type == "meal"
            )

            day_schedule = DaySchedule(
                date=current_date.strftime("%Y-%m-%d"),
                start_location=start_location,
                end_location=end_location,
                timeline=timeline,
                total_attractions=total_attractions,
                total_meals=total_meals,
                unscheduled_meals=[
                    meal_type
                    for meal_type in dict.fromkeys(
                        meal.lower() for meal in day_request.meals
                    )
                    if meal_type not in used_meals
                ],
                start_time=day_datetime.strftime("%H:%M"),
                return_time=return_time.strftime("%H:%M"),
                return_travel_time_min=return_travel_time,
            )

            schedule.append(day_schedule)
            logger.info(
                "recommend day_finished request_id=%s day=%d attractions=%d meals=%d elapsed_s=%.3f",
                request_id, day_index, total_attractions, total_meals,
                perf_counter() - day_started_at,
            )

        return schedule
