
from pathlib import Path
import ast
import pandas as pd

# --------------------------------------------------
# 1. PROJECT PATHS
# --------------------------------------------------

PROJECT_DIR = Path(__file__).resolve().parents[1]

DATA_DIR = PROJECT_DIR / "data" / "raw" / "google_health"
OUTPUT_DIR = PROJECT_DIR / "data" / "processed"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TIMEZONE = "Europe/Berlin"


# --------------------------------------------------
# 2. LOAD THE LATEST API EXPORT
# --------------------------------------------------

def load_latest(pattern):

    files = list(DATA_DIR.glob(pattern))

    if not files:
        print(f"No file found for: {pattern}")
        return None

    latest_file = max(files, key=lambda f: f.stat().st_mtime)

    print(f"Loading: {latest_file.name}")

    return pd.read_csv(latest_file)


def to_number(series):
    return pd.to_numeric(series, errors="coerce")


# --------------------------------------------------
# 3. PROCESS DAILY ACTIVITY METRICS
# --------------------------------------------------

def create_civil_date(df, prefix):

    columns = [
        f"{prefix}.interval.civilStartTime.date.year",
        f"{prefix}.interval.civilStartTime.date.month",
        f"{prefix}.interval.civilStartTime.date.day"
    ]

    if not all(col in df.columns for col in columns):
        raise ValueError(f"Missing date columns for {prefix}")

    dates = pd.DataFrame({
        "year": to_number(df[columns[0]]),
        "month": to_number(df[columns[1]]),
        "day": to_number(df[columns[2]])
    })

    return pd.to_datetime(dates).dt.strftime("%Y-%m-%d")


def process_simple_activity(data_type, prefix, value_column, output_column):

    df = load_latest(f"{data_type}_*.csv")

    if df is None or df.empty:
        return None

    df["date"] = create_civil_date(df, prefix)
    df[output_column] = to_number(df[value_column])

    return (
        df.groupby("date", as_index=False)[output_column]
        .sum(min_count=1)
    )


def seconds_from_value(value):

    if pd.isna(value):
        return None

    try:
        return pd.to_timedelta(str(value)).total_seconds()
    except (ValueError, TypeError):
        return None


def process_exercise():

    df = load_latest("exercise_*.csv")

    if df is None or df.empty:
        return None

    required = [
        "exercise.interval.startTime",
        "exercise.activeDuration",
        "dataPointName"
    ]

    missing = [col for col in required if col not in df.columns]

    if missing:
        raise ValueError(f"Missing exercise columns: {missing}")

    # Remove repeated exercise records within this export.
    if "dataPointName" in df.columns:
        df = df.drop_duplicates(
            subset=["dataPointName"],
            keep="last"
        )

    start = pd.to_datetime(
        df["exercise.interval.startTime"],
        utc=True,
        errors="coerce"
    ).dt.tz_convert(TIMEZONE)

    df["date"] = start.dt.strftime("%Y-%m-%d")

    df["duration_seconds"] = (
        df["exercise.activeDuration"].apply(seconds_from_value)
    )

    distance_col = "exercise.metricsSummary.distanceMillimeters"
    calories_col = "exercise.metricsSummary.caloriesKcal"

    if distance_col in df.columns:
        df["distance_km"] = to_number(df[distance_col]) / 1_000_000
    else:
        df["distance_km"] = pd.NA

    if calories_col in df.columns:
        df["calories_kcal"] = to_number(df[calories_col])
    else:
        df["calories_kcal"] = pd.NA

    df = df.dropna(subset=["date"])

    daily = df.groupby("date", as_index=False).agg(
        exercise_sessions=("dataPointName", "nunique"),
        exercise_duration_seconds=("duration_seconds", "sum"),
        exercise_distance_km=("distance_km", "sum"),
        exercise_calories_kcal=("calories_kcal", "sum")
    )

    daily["exercise_duration_minutes"] = (
        daily["exercise_duration_seconds"] / 60
    )

    return daily.drop(columns=["exercise_duration_seconds"])


def combine_activity():

    datasets = [
        process_simple_activity(
            "steps",
            "steps",
            "steps.count",
            "steps"
        ),
        process_simple_activity(
            "active-zone-minutes",
            "activeZoneMinutes",
            "activeZoneMinutes.activeZoneMinutes",
            "active_zone_minutes"
        ),
        process_simple_activity(
            "active-energy-burned",
            "activeEnergyBurned",
            "activeEnergyBurned.kcal",
            "active_energy_kcal"
        ),
        process_exercise()
    ]

    datasets = [df for df in datasets if df is not None]

    if not datasets:
        print("No activity datasets available.")
        return pd.DataFrame(columns=["date"])

    daily = datasets[0]

    for df in datasets[1:]:
        daily = daily.merge(df, on="date", how="outer")

    daily["date"] = pd.to_datetime(
        daily["date"],
        errors="coerce"
    ).dt.strftime("%Y-%m-%d")

    daily = daily.dropna(subset=["date"])
    daily = daily.sort_values("date").reset_index(drop=True)

    return daily


# --------------------------------------------------
# 4. PROCESS SLEEP RECORDS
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
            column = mapping.get(stage.get("type"))

            if column:
                result[column] = float(stage["minutes"])

    except (ValueError, SyntaxError, TypeError, KeyError):
        pass

    return result


def convert_bool(value):

    if isinstance(value, bool):
        return value

    if pd.isna(value):
        return False

    return str(value).strip().lower() in ("true", "1", "yes")


def process_sleep():

    df = load_latest("sleep_data_*.csv")

    if df is None or df.empty:
        print("No sleep records available.")
        return pd.DataFrame()

    start = pd.to_datetime(
        df["sleep.interval.startTime"],
        utc=True,
        errors="coerce"
    ).dt.tz_convert(TIMEZONE)

    end = pd.to_datetime(
        df["sleep.interval.endTime"],
        utc=True,
        errors="coerce"
    ).dt.tz_convert(TIMEZONE)

    # Assign sleep to the date on which the user woke up.
    df["date"] = end.dt.strftime("%Y-%m-%d")

    df["sleep_start_local"] = start.astype(str)
    df["sleep_end_local"] = end.astype(str)

    df["is_main_sleep"] = (
        df["sleep.metadata.mainSleep"].apply(convert_bool)
    )

    df["is_nap"] = (
        df["sleep.metadata.nap"].apply(convert_bool)
    )

    numeric_columns = {
        "sleep_duration_minutes": "sleep.summary.minutesAsleep",
        "sleep_period_minutes": "sleep.summary.minutesInSleepPeriod",
        "sleep_latency_minutes": "sleep.summary.minutesToFallAsleep",
        "sleep_awake_minutes": "sleep.summary.minutesAwake"
    }

    for output_column, source_column in numeric_columns.items():
        df[output_column] = to_number(df[source_column])

    stage_data = df["sleep.summary.stagesSummary"].apply(
        extract_stage_minutes
    )

    stage_df = pd.DataFrame(stage_data.tolist(), index=df.index)
    df = pd.concat([df, stage_df], axis=1)

    columns = [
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

    output = df[columns].copy()
    output = output.dropna(subset=["date"])

    # Use the API record ID to identify a sleep session.
    # Use timestamps as a fallback if an ID is unavailable.
    output["record_id"] = output["dataPointName"]

    missing_id = (
        output["record_id"].isna()
        | output["record_id"].astype(str).str.strip().eq("")
    )

    output.loc[missing_id, "record_id"] = (
        output.loc[missing_id, "sleep_start_local"].astype(str)
        + "|"
        + output.loc[missing_id, "sleep_end_local"].astype(str)
    )

    # Prefer the latest updated version when duplicate IDs occur.
    if "sleep.updateTime" in df.columns:
        update_times = df.loc[output.index, "sleep.updateTime"]
        output["_update_time"] = update_times
        output = output.sort_values("_update_time")

    output = output.drop_duplicates(
        subset=["record_id"],
        keep="last"
    )

    output = output.drop(
        columns=["_update_time"],
        errors="ignore"
    )

    output = output.sort_values(
        ["date", "sleep_start_local"]
    ).reset_index(drop=True)

    return output


# --------------------------------------------------
# 5. SAVE CUMULATIVE DATASETS
# --------------------------------------------------

def save_dataset(df, filename):

    output_file = OUTPUT_DIR / filename

    df.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig"
    )

    print(f"Saved: {output_file}")
    print(f"Rows: {len(df)}")


def main():

    print("Preparing cumulative Fitbit research datasets...")

    # Build cumulative sleep and activity datasets from
    # the latest complete API exports.
    sleep = process_sleep()
    activity = combine_activity()

    # Keep every sleep session, including naps.
    save_dataset(
        sleep,
        "all_sleep_sessions.csv"
    )

    # One row per local activity date.
    save_dataset(
        activity,
        "all_daily_activity.csv"
    )

    # Initially use main overnight sleep sessions.
    main_sleep = sleep[
        sleep["is_main_sleep"] == True
    ].copy()

    # Associate activity with the sleep wake-up date.
    research = main_sleep.merge(
        activity,
        on="date",
        how="left",
        validate="many_to_one"
    )

    research = research.sort_values(
        ["date", "sleep_start_local"]
    ).reset_index(drop=True)

    save_dataset(
        research,
        "research_dataset.csv"
    )

    print("\nCumulative dataset preparation completed!")


if __name__ == "__main__":
    main()
