
import os
from pathlib import Path

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google.auth.exceptions import RefreshError
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload


# --------------------------------------------------
# 1. PROJECT CONFIGURATION
# --------------------------------------------------

PROJECT_DIR = Path(__file__).resolve().parents[1]

TOKEN_FILE = Path(
    os.environ.get(
        "GOOGLE_TOKEN_PATH",
        str(PROJECT_DIR / "credentials" / "token.json")
    )
)

FOLDER_ID = os.environ.get(
    "GOOGLE_DRIVE_FOLDER_ID",
    "1hpJo_5CwoN_C6aHviwN5YYH8zWDhlaWY"
)

CSV_DIRECTORIES = [
    PROJECT_DIR / "data" / "raw" / "google_health",
    PROJECT_DIR / "data" / "processed"
]

SCOPES = [
    "https://www.googleapis.com/auth/drive.file"
]


# --------------------------------------------------
# 2. AUTHENTICATE WITH GOOGLE DRIVE
# --------------------------------------------------

def get_drive_service():

    credentials = Credentials.from_authorized_user_file(
        str(TOKEN_FILE),
        scopes=SCOPES
    )

    if credentials.expired and credentials.refresh_token:

        print("Refreshing Google access token...")

        credentials.refresh(Request())

        # Save refreshed token locally.
        # GitHub Actions will use its own temporary token file.
        if "GOOGLE_TOKEN_PATH" not in os.environ:

            TOKEN_FILE.write_text(
                credentials.to_json(),
                encoding="utf-8"
            )

    if not credentials.valid:
        raise RuntimeError("Google credentials are invalid.")

    return build(
        "drive",
        "v3",
        credentials=credentials
    )


# --------------------------------------------------
# 3. FIND EXISTING FILE IN DRIVE
# --------------------------------------------------

def find_existing_file(drive, filename):

    safe_name = filename.replace("\\", "\\\\").replace("'", "\\'")

    query = (
        f"name = '{safe_name}' "
        f"and '{FOLDER_ID}' in parents "
        "and trashed = false"
    )

    results = drive.files().list(
        q=query,
        fields="files(id, name)",
        pageSize=100
    ).execute()

    files = results.get("files", [])

    if files:
        return files[0]["id"]

    return None


# --------------------------------------------------
# 4. UPLOAD OR UPDATE CSV
# --------------------------------------------------

def upload_csv(drive, csv_path):

    filename = csv_path.name

    media = MediaFileUpload(
        str(csv_path),
        mimetype="text/csv",
        resumable=True
    )

    existing_id = find_existing_file(
        drive,
        filename
    )

    if existing_id:

        drive.files().update(
            fileId=existing_id,
            media_body=media,
            fields="id, name"
        ).execute()

        print("Updated:", filename)

    else:

        metadata = {
            "name": filename,
            "mimeType": "text/csv",
            "parents": [FOLDER_ID]
        }

        uploaded = drive.files().create(
            body=metadata,
            media_body=media,
            fields="id, name"
        ).execute()

        print("Uploaded:", uploaded["name"])


# --------------------------------------------------
# 5. MAIN
# --------------------------------------------------

def main():

    print("Starting Google Drive CSV upload...")

    drive = get_drive_service()

    csv_files = []

    for directory in CSV_DIRECTORIES:

        if directory.exists():

            csv_files.extend(
                directory.rglob("*.csv")
            )

    # Avoid uploading the same local file twice
    csv_files = sorted(set(csv_files))

    if not csv_files:
        print("No CSV files found.")
        return

    print(f"Found {len(csv_files)} CSV files.")

    for csv_path in csv_files:

        upload_csv(
            drive,
            csv_path
        )

    print("\nGoogle Drive upload completed successfully.")


if __name__ == "__main__":
    main()
