"""Fixed inspection suggestions; these describe checks, not causes."""

LABELS = {
    "road_km": "Road length", "major_road_km": "Major road length",
    "junction_count": "Junctions", "hour_sin": "Hour (sine)",
    "hour_cos": "Hour (cosine)", "dow": "Day of week", "weekend": "Weekend",
    "sun_elev": "Sun elevation", "temp": "Temperature", "humidity": "Humidity",
    "precip": "Precipitation", "cloud": "Cloud cover", "wind": "Wind speed",
}

PROMPTS = {
    "road_km": "Inspect the road layout and markings.",
    "major_road_km": "Inspect the road layout and markings.",
    "junction_count": "Check sight lines and signal timing at junctions.",
    "hour_sin": "Review conditions at this time of day.",
    "hour_cos": "Review conditions at this time of day.",
    "dow": "Review conditions on this day of the week.",
    "weekend": "Review conditions on this day of the week.",
    "sun_elev": "Inspect lighting and visibility.",
    "temp": "Review conditions in the current weather.",
    "humidity": "Review conditions in the current weather.",
    "precip": "Review conditions in the current weather.",
    "cloud": "Review conditions in the current weather.",
    "wind": "Review conditions in the current weather.",
}
