import pandas as pd
from pathlib import Path

folder = Path("data/raw/google_health")

# Load the latest exercise CSV
files = sorted(
    folder.glob("exercise_*.csv"),
    key=lambda f: f.stat().st_mtime
)

exercise = pd.read_csv(files[-1])

# Display all exercise sessions on October 30
exercise["local_start"] = (
    pd.to_datetime(exercise["exercise.interval.startTime"], utc=True)
    .dt.tz_convert("Europe/Berlin")
)

exercise["local_date"] = exercise["local_start"].dt.date

oct30 = exercise[exercise["local_date"] == pd.to_datetime("2026-10-30").date()]

columns = [
    "local_start",
    "exercise.displayName",
    "exercise.exerciseType",
    "exercise.activeDuration",
    "exercise.metricsSummary.distanceMillimeters",
    "exercise.metricsSummary.caloriesKcal",
    "exercise.metricsSummary.steps",
]

print("Exercise sessions on October 30:")
print(oct30[columns].to_string(index=False))

print("\nNumber of sessions:", len(oct30))