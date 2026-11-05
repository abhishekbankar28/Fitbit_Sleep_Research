
import json
from pathlib import Path
from datetime import datetime
import os

import pandas as pd
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google.auth.transport.requests import AuthorizedSession


# --------------------------------------------------
# 1. PROJECT PATHS
# --------------------------------------------------

PROJECT_DIR = Path(__file__).resolve().parents[1]

TOKEN_FILE = Path(
    os.environ.get(
        "GOOGLE_TOKEN_PATH",
        str(PROJECT_DIR / "credentials" / "health_token.json")
    )
)

OUTPUT_DIR = PROJECT_DIR / "data" / "raw" / "google_health"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------
# 2. GOOGLE HEALTH API SETTINGS
# --------------------------------------------------

API_URL = (
    "https://health.googleapis.com/v4/"
    "users/me/dataTypes/sleep/dataPoints:reconcile"
)

PARAMETERS = {
    "dataSourceFamily": "users/me/dataSourceFamilies/google-wearables",
    "pageSize": 25
}

SCOPES = [
    "https://www.googleapis.com/auth/googlehealth.sleep.readonly",
    "https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly"
]


# --------------------------------------------------
# 3. LOAD AUTHENTICATION TOKEN
# --------------------------------------------------

def load_credentials():

    if not TOKEN_FILE.exists():
        raise FileNotFoundError(
            f"Token file not found: {TOKEN_FILE}"
        )

    credentials = Credentials.from_authorized_user_file(
        str(TOKEN_FILE),
        scopes=SCOPES
    )

    if credentials.expired and credentials.refresh_token:

        print("Refreshing expired access token...")

        credentials.refresh(Request())

        # Save refreshed token only to writable local storage.
        # In Cloud Run, the mounted secret is read-only.
        if "GOOGLE_TOKEN_PATH" not in os.environ:

            TOKEN_FILE.write_text(
                credentials.to_json(),
                encoding="utf-8"
            )

    if not credentials.valid:
        raise Exception(
            "Google authentication failed. "
            "Please check your OAuth token."
        )

    return credentials


# --------------------------------------------------
# 4. FETCH SLEEP DATA
# --------------------------------------------------

def fetch_sleep_data():

    print("Connecting to Google Health API...")

    credentials = load_credentials()

    session = AuthorizedSession(credentials)

    all_records = []
    page_token = None

    while True:

        params = PARAMETERS.copy()

        if page_token:
            params["pageToken"] = page_token

        print("Requesting sleep data...")

        response = session.get(
            API_URL,
            params=params,
            timeout=60
        )

        if not response.ok:

            print("API request failed!")
            print("Status code:", response.status_code)
            print("Response:", response.text[:3000])

            response.raise_for_status()

        result = response.json()

        records = result.get("dataPoints", [])

        all_records.extend(records)

        print(f"Retrieved {len(records)} records in this request.")

        page_token = result.get("nextPageToken")

        if not page_token:
            break

    print("\nTotal sleep records:", len(all_records))

    return all_records


# --------------------------------------------------
# 5. SAVE RAW JSON AND CSV
# --------------------------------------------------

def save_sleep_data(records):

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    json_file = OUTPUT_DIR / f"sleep_data_{timestamp}.json"

    csv_file = OUTPUT_DIR / f"sleep_data_{timestamp}.csv"

    with open(json_file, "w", encoding="utf-8") as file:

        json.dump(
            records,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\nRaw JSON saved:", json_file)

    if records:

        df = pd.json_normalize(records, sep=".")

        df.to_csv(
            csv_file,
            index=False,
            encoding="utf-8-sig"
        )

        print("CSV saved:", csv_file)

        print("\nFirst few records:")

        print(df.head().to_string())

    else:

        print("No sleep records were returned.")

    return records


# --------------------------------------------------
# 6. MAIN
# --------------------------------------------------

if __name__ == "__main__":

    try:

        sleep_records = fetch_sleep_data()

        save_sleep_data(sleep_records)

        print("\nSleep data retrieval completed!")

    except Exception as error:

        print("\nSomething went wrong:")
        print(error)

        raise
