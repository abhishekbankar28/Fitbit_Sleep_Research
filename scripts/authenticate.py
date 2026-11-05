from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials


# Project paths
PROJECT_DIR = Path(__file__).resolve().parents[1]

CREDENTIALS_FILE = (
    PROJECT_DIR / "credentials" / "client_secret.json"
)

TOKEN_FILE = (
    PROJECT_DIR / "credentials" / "token.json"
)


# Requested permissions
SCOPES = [
    "https://www.googleapis.com/auth/googlehealth.sleep.readonly",
    "https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly"
]


def authenticate():

    credentials = None

    # Check whether an access token already exists
    if TOKEN_FILE.exists():

        credentials = Credentials.from_authorized_user_file(
            str(TOKEN_FILE),
            SCOPES
        )

    # Refresh expired credentials
    if credentials and credentials.expired and credentials.refresh_token:

        credentials.refresh(Request())

    # Start authentication if necessary
    if not credentials or not credentials.valid:

        flow = InstalledAppFlow.from_client_secrets_file(
            str(CREDENTIALS_FILE),
            SCOPES
        )

        credentials = flow.run_local_server(
            port=0,
            access_type="offline",
            prompt="consent"
        )

    # Save token
    TOKEN_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    TOKEN_FILE.write_text(
        credentials.to_json(),
        encoding="utf-8"
    )

    print("Authentication successful!")
    print("Token saved:", TOKEN_FILE)

    return credentials


if __name__ == "__main__":

    authenticate()