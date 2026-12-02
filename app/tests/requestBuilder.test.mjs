import assert from "node:assert/strict";
import { test } from "node:test";
import { buildRecommendRequest } from "../src/utils/requestBuilder.ts";

const location = {
    latitude: 50.061,
    longitude: 19.938
};

const days = [{
    date: "2026-12-02",
    startHour: "08:20",
    endHour: "19:30",
    meals: {
        breakfast: false,
        lunch: false,
        dinner: true,
        supper: true
    }
}];

for (const preferences of [
    ["catering.restaurant.indian"],
    [
        "catering.restaurant.italian",
        "catering.cafe",
        "catering.pub"
    ],
    []
]) {
    test(`Preserves food preferences: ${preferences.join(", ") || "none"}`, () => {
        const request = buildRecommendRequest(
            location,
            days,
            ["entertainment.cinema"],
            preferences
        );

        assert.deepEqual(
            request.food_preferences,
            preferences
        );

        assert.deepEqual(
            request.preferred_categories,
            ["entertainment.cinema"]
        );
    });
}