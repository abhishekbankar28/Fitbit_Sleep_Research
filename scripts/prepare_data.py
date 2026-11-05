
from pathlib import Path
import pandas as pd
import ast

# --------------------------------------------------
# 1. PROJECT PATHS
# --------------------------------------------------

PROJECT_DIR = Path(__file__).resolve().parents[1]

DATA_DIR = PROJECT_DIR / "data" / "raw" / "google_health"
OUTPUT_DIR = PROJECT_DIR / "data" / "processed"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TIMEZONE = "Europe/Berlin"


# --------------------------------------------------
# 2. LOAD THE LATEST CSV FILE
# --------------------------------------------------

def load_latest(pattern):

    files = list(DATA_DIR.glob(pattern))

    if not files:
        print(f"No file found for: {pattern}")
        return None

    latest_file = max(files, key=lambda f: f.stat().st_mtime)

    print(f"Loading: {latest_file.name}")

    return pd.read_csv(latest_file)


# --------------------------------------------------
# 3. CREATE LOCAL DATE FROM CIVIL TIME
# --------------------------------------------------

def create_civil_date(df, prefix):

    columns = [
        f"{prefix}.interval.civilStartTime.date.year",
        f"{prefix}.interval.civilStartTime.date.month",
        f"{prefix}.interval.civilStartTime.date.day"
    ]

    if not all(col in df.columns for col in columns):
        raise ValueError(
            f"Missing civil date columns for {prefix}"
        )

    date_values = pd.DataFrame({
        "year": pd.to_numeric(df[columns[0]], errors="coerce"),
        "month": pd.to_numeric(df[columns[1]], errors="coerce"),
        "day": pd.to_numeric(df[columns[2]], errors="coerce")
    })

    return pd.to_datetime(date_values).dt.strftime("%Y-%m-%d")


# --------------------------------------------------
# 4. PROCESS STEPS
# --------------------------------------------------

def process_steps():

    df = load_latest("steps_*.csv")

    if df is None:
        return None

    df["date"] = create_civil_date(df, "steps")

    df["steps"] = pd.to_numeric(
        df["steps.count"], errors="coerce"
    )

    daily = (
        df.groupby("date", as_index=False)["steps"]
        .sum()
    )

    return daily


# --------------------------------------------------
# 5. PROCESS ACTIVE ZONE MINUTES
# --------------------------------------------------

def process_active_zone_minutes():

    df = load_latest("active-zone-minutes_*.csv")

    if df is None:
        return None

    df["date"] = create_civil_date(df, "activeZoneMinutes")

    df["active_zone_minutes"] = pd.to_numeric(
        df["activeZoneMinutes.activeZoneMinutes"],
        errors="coerce"
    )

    daily = (
        df.groupby("date", as_index=False)["active_zone_minutes"]
        .sum()
    )

    return daily


# --------------------------------------------------
# 6. PROCESS ACTIVE ENERGY
# --------------------------------------------------

def process_energy():

    df = load_latest("active-energy-burned_*.csv")

    if df is None:
        return None

    df["date"] = create_civil_date(df, "activeEnergyBurned")

    df["active_energy_kcal"] = pd.to_numeric(
        df["activeEnergyBurned.kcal"],
        errors="coerce"
    )

    daily = (
        df.groupby("date", as_index=False)["active_energy_kcal"]
        .sum()
    )

    return daily


# --------------------------------------------------
# 7. PROCESS EXERCISE SESSIONS
# --------------------------------------------------

def seconds_from_value(value):

    if pd.isna(value):
        return None

    return pd.to_timedelta(str(value)).total_seconds()


def process_exercise():

    df = load_latest("exercise_*.csv")

    if df is None:
        return None

    # Convert UTC timestamps to German local time
    start = pd.to_datetime(
        df["exercise.interval.startTime"],
        utc=True
    ).dt.tz_convert(TIMEZONE)

    df["date"] = start.dt.strftime("%Y-%m-%d")

    df["exercise_duration_seconds"] = (
        df["exercise.activeDuration"].apply(seconds_from_value)
    )

    df["exercise_distance_km"] = (
        pd.to_numeric(
            df["exercise.metricsSummary.distanceMillimeters"],
            errors="coerce"
        ) / 1_000_000
    )

    df["exercise_calories_kcal"] = pd.to_numeric(
        df["exercise.metricsSummary.caloriesKcal"],
        errors="coerce"
    )

    daily = df.groupby("date", as_index=False).agg(
        exercise_sessions=("dataPointName", "count"),
        exercise_duration_seconds=(
            "exercise_duration_seconds", "sum"
        ),
        exercise_distance_km=("exercise_distance_km", "sum"),
        exercise_calories_kcal=("exercise_calories_kcal", "sum")
    )

    daily["exercise_duration_minutes"] = (
        daily["exercise_duration_seconds"] / 60
    )

    daily = daily.drop(columns=["exercise_duration_seconds"])

    return daily


# --------------------------------------------------
# 8. COMBINE DAILY ACTIVITY DATA
# --------------------------------------------------

def combine_activity():

    datasets = [
        process_steps(),
        process_active_zone_minutes(),
        process_energy(),
        process_exercise()
    ]

    datasets = [df for df in datasets if df is not None]

    if not datasets:
        print("No activity datasets available.")
        return

    daily = datasets[0]

    for df in datasets[1:]:
        daily = daily.merge(
            df,
            on="date",
            how="outer"
        )

    daily = daily.sort_values("date")

    output_file = OUTPUT_DIR / "daily_activity.csv"

    daily.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig"
    )

    print("\nDaily activity dataset saved:")
    print(output_file)

    print("\nDaily activity preview:")
    print(daily.head(10).to_string(index=False))


# --------------------------------------------------
# 9. PREPARE SLEEP RECORDS FOR REVIEW
# --------------------------------------------------

def extract_stage_minutes(value):

    result = {
        "deep_sleep_minutes": None,
        "light_sleep_minutes": None,
        "rem_sleep_minutes": None,
        "awake_minutes": None
    }

    if pd.isna(value):
        return result

    try:
        stages = ast.literal_eval(value)

        mapping = {
            "DEEP": "deep_sleep_minutes",
            "LIGHT": "light_sleep_minutes",
            "REM": "rem_sleep_minutes",
            "AWAKE": "awake_minutes"
        }

        for stage in stages:
            stage_type = stage.get("type")
            column = mapping.get(stage_type)

            if column:
                result[column] = float(stage["minutes"])

    except (ValueError, SyntaxError, TypeError):
        pass

    return result


def process_sleep():

    df = load_latest("sleep_data_*.csv")

    if df is None:
        return

    # Convert sleep timestamps to German local time
    start = pd.to_datetime(
        df["sleep.interval.startTime"],
        utc=True
    ).dt.tz_convert(TIMEZONE)

    end = pd.to_datetime(
        df["sleep.interval.endTime"],
        utc=True
    ).dt.tz_convert(TIMEZONE)

    # Use wake-up date for assigning the sleep record
    df["date"] = end.dt.strftime("%Y-%m-%d")

    df["sleep_start_local"] = start.astype(str)
    df["sleep_end_local"] = end.astype(str)

    # Keep main sleep and nap information
    df["is_main_sleep"] = df["sleep.metadata.mainSleep"]
    df["is_nap"] = df["sleep.metadata.nap"]

    df["sleep_duration_minutes"] = pd.to_numeric(
        df["sleep.summary.minutesAsleep"],
        errors="coerce"
    )

    df["sleep_period_minutes"] = pd.to_numeric(
        df["sleep.summary.minutesInSleepPeriod"],
        errors="coerce"
    )

    df["sleep_latency_minutes"] = pd.to_numeric(
        df["sleep.summary.minutesToFallAsleep"],
        errors="coerce"
    )

    df["sleep_awake_minutes"] = pd.to_numeric(
        df["sleep.summary.minutesAwake"],
        errors="coerce"
    )

    # Extract sleep stages
    stage_data = df["sleep.summary.stagesSummary"].apply(
        extract_stage_minutes
    )

    stage_df = pd.DataFrame(stage_data.tolist())

    df = pd.concat(
        [df.reset_index(drop=True), stage_df],
        axis=1
    )

    # Select useful columns while preserving original record ID
    output_columns = [
        "dataPointName",
        "date",
        "sleep_start_local",
        "sleep_end_local",
        "sleep.type",
        "is_main_sleep",
        "is_nap",
        "sleep_duration_minutes",
        "sleep_period_minutes",
        "sleep_latency_minutes",
        "sleep_awake_minutes",
        "deep_sleep_minutes",
        "light_sleep_minutes",
        "rem_sleep_minutes",
        "awake_minutes"
    ]

    output = df[output_columns].copy()

    output_file = OUTPUT_DIR / "sleep_sessions_review.csv"

    output.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig"
    )

    print("\nSleep records saved:")
    print(output_file)

    print("\nSleep record preview:")
    print(output.to_string(index=False))


# --------------------------------------------------
# 10. MAIN
# --------------------------------------------------

if __name__ == "__main__":

    print("Preparing Fitbit research data...")

    combine_activity()

    process_sleep()

    print("\nData preparation completed!")
