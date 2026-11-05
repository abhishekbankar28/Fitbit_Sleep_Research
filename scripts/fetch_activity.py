
from pathlib import Path
from datetime import datetime
import json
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
# 2. API SETTINGS
# --------------------------------------------------

BASE_URL = "https://health.googleapis.com/v4/users/me/dataTypes"

DATA_SOURCE_FAMILY = (
    "users/me/dataSourceFamilies/google-wearables"
)

DATA_TYPES = {
    "steps": 10000,
    "active-zone-minutes": 10000,
    "exercise": 25,
    "distance": 10000,
    "active-energy-burned": 10000
}

SCOPES = [
    "https://www.googleapis.com/auth/googlehealth.sleep.readonly",
    "https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly"
]


# --------------------------------------------------
# 3. AUTHENTICATION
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

        # Do not attempt to modify the mounted Cloud Run secret.
        if "GOOGLE_TOKEN_PATH" not in os.environ:

            TOKEN_FILE.write_text(
                credentials.to_json(),
                encoding="utf-8"
            )

    if not credentials.valid:
        raise Exception(
            "Authentication failed. Check your OAuth token."
        )

    return credentials


# --------------------------------------------------
# 4. FETCH DATA FOR ONE DATA TYPE
# --------------------------------------------------

def fetch_data(session, data_type, page_size):

    print(f"\nFetching {data_type}...")

    endpoint = f"{BASE_URL}/{data_type}/dataPoints:reconcile"

    params = {
        "dataSourceFamily": DATA_SOURCE_FAMILY,
        "pageSize": page_size
    }

    all_records = []

    while True:

        response = session.get(
            endpoint,
            params=params,
            timeout=120
        )

        if not response.ok:

            print(f"Error retrieving {data_type}")
            print("Status:", response.status_code)
            print("Details:", response.text[:2000])

            response.raise_for_status()

        result = response.json()

        records = result.get("dataPoints", [])

        all_records.extend(records)

        print(
            f"Retrieved {len(records)} records. "
            f"Total: {len(all_records)}"
        )

        next_page_token = result.get("nextPageToken")

        if not next_page_token:
            break

        params["pageToken"] = next_page_token

    return all_records


# --------------------------------------------------
# 5. SAVE DATA
# --------------------------------------------------

def save_data(data_type, records):

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    json_file = OUTPUT_DIR / f"{data_type}_{timestamp}.json"

    csv_file = OUTPUT_DIR / f"{data_type}_{timestamp}.csv"

    with open(json_file, "w", encoding="utf-8") as file:

        json.dump(
            records,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("JSON saved:", json_file)

    if records:

        df = pd.json_normalize(records, sep=".")

        df.to_csv(
            csv_file,
            index=False,
            encoding="utf-8-sig"
        )

        print("CSV saved:", csv_file)

        print("Columns:", df.columns.tolist())

    else:

        print(f"No {data_type} records found.")


# --------------------------------------------------
# 6. MAIN FUNCTION
# --------------------------------------------------

def main():

    print("Connecting to Google Health API...")

    credentials = load_credentials()

    session = AuthorizedSession(credentials)

    for data_type, page_size in DATA_TYPES.items():

        try:

            records = fetch_data(
                session,
                data_type,
                page_size
            )

            save_data(data_type, records)

            print(
                f"Successfully processed {data_type}: "
                f"{len(records)} records"
            )

        except Exception as error:

            print(f"\nFailed to retrieve {data_type}:")
            print(error)

            # Fail the pipeline if any data type fails.
            raise

    print("\nActivity data retrieval completed!")


if __name__ == "__main__":

    main()
