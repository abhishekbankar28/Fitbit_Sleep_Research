
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google.auth.exceptions import RefreshError


# --------------------------------------------------
# 1. PROJECT PATHS
# --------------------------------------------------

PROJECT_DIR = Path(__file__).resolve().parents[1]

CREDENTIALS_FILE = (
    PROJECT_DIR / "credentials" / "client_secret.json"
)

# Keep the existing token.json for Google Drive.
HEALTH_TOKEN_FILE = (
    PROJECT_DIR / "credentials" / "health_token.json"
)


# --------------------------------------------------
# 2. GOOGLE HEALTH PERMISSIONS ONLY
# --------------------------------------------------

SCOPES = [
    "https://www.googleapis.com/auth/googlehealth.sleep.readonly",
    "https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly"
]


# --------------------------------------------------
# 3. AUTHENTICATION
# --------------------------------------------------

def authenticate():

    credentials = None

    if HEALTH_TOKEN_FILE.exists():

        credentials = Credentials.from_authorized_user_file(
            str(HEALTH_TOKEN_FILE)
        )

        if not credentials.has_scopes(SCOPES):

            print("Existing Health token has incorrect permissions.")
            credentials = None

    if credentials and credentials.expired and credentials.refresh_token:

        try:

            print("Refreshing Google Health token...")

            credentials.refresh(Request())

        except RefreshError as error:

            print("Token refresh failed:", error)
            print("Starting fresh authorization...")

            credentials = None

    if not credentials or not credentials.valid:

        print("Opening Google authorization page...")

        flow = InstalledAppFlow.from_client_secrets_file(
            str(CREDENTIALS_FILE),
            SCOPES
        )

        credentials = flow.run_local_server(
            port=0,
            access_type="offline",
            prompt="consent"
        )

    if not credentials.has_scopes(SCOPES):

        raise RuntimeError(
            "Google Health permissions were not granted."
        )

    HEALTH_TOKEN_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    HEALTH_TOKEN_FILE.write_text(
        credentials.to_json(),
        encoding="utf-8"
    )

    print("\nGoogle Health authentication successful!")
    print("Sleep permission: available")
    print("Activity permission: available")
    print("Health token saved:", HEALTH_TOKEN_FILE)

    return credentials


if __name__ == "__main__":

    authenticate()
