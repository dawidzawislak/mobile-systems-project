import type { RecommendRequest, DayRequest } from "./api";
import type { PlanDay, Location } from "../types/models";

/**
 * Converts a meals object to an array of meal type strings.
 */
export function convertMealsToArray(meals: {
  breakfast: boolean;
  lunch: boolean;
  dinner: boolean;
  supper: boolean;
}): string[] {
  const mealTypes: string[] = [];

  if (meals.breakfast) mealTypes.push("breakfast");
  if (meals.lunch) mealTypes.push("lunch");
  if (meals.dinner) mealTypes.push("dinner");
  if (meals.supper) mealTypes.push("supper");

  return mealTypes;
}

/**
 * Converts plan days to API day request format.
 */
export function convertPlanDaysToDayRequests(
  planDays: PlanDay[]
): DayRequest[] {
  return planDays.map(day => ({
    date: day.date,
    start_time: day.startHour,
    end_time: day.endHour,
    meals: convertMealsToArray(day.meals),
  }));
}

/**
 * Builds a recommendation request from user selections.
 */
export function buildRecommendRequest(
  homeLocation: Location,
  planDays: PlanDay[],
  placeCategories: string[],
  cuisineTypes: string[]
): RecommendRequest {
  return {
    start_location: {
      lat: homeLocation.latitude,
      lng: homeLocation.longitude,
    },
    end_location: {
      lat: homeLocation.latitude,
      lng: homeLocation.longitude,
    },
    days: convertPlanDaysToDayRequests(planDays),
    preferred_categories: placeCategories,
    food_preferences: [...cuisineTypes],
  };
}