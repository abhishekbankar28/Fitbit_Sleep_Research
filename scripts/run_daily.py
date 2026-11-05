
import os
import sys
import time
import logging
import subprocess

from pathlib import Path
from datetime import datetime

from google.cloud import storage

BASE_DIR = Path(__file__).resolve().parent.parent

LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOG_FILE = LOG_DIR / (
    f"collection_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_FILE, encoding="utf-8")
    ]
)

def run_script(script_name):

    script_path = BASE_DIR / "scripts" / script_name

    logging.info(f"Starting {script_name}")

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=BASE_DIR,
        capture_output=True,
        text=True
    )

    if result.stdout:
        logging.info(result.stdout)

    if result.stderr:
        logging.warning(result.stderr)

    if result.returncode != 0:
        raise RuntimeError(
            f"{script_name} failed with exit code {result.returncode}"
        )

    logging.info(f"Completed {script_name}")


def upload_new_files(run_started):

    bucket_name = os.environ.get("GCS_BUCKET")

    if not bucket_name:
        logging.info("No GCS_BUCKET configured. Skipping cloud upload.")
        return

    client = storage.Client()
    bucket = client.bucket(bucket_name)

    folders = [
        BASE_DIR / "data" / "raw" / "google_health",
        BASE_DIR / "data" / "processed"
    ]

    for folder in folders:

        if not folder.exists():
            continue

        for file_path in folder.rglob("*"):

            if not file_path.is_file():
                continue

            if file_path.stat().st_mtime < run_started - 5:
                continue

            relative_path = file_path.relative_to(BASE_DIR)

            blob_name = relative_path.as_posix()

            logging.info(f"Uploading: {blob_name}")

            bucket.blob(blob_name).upload_from_filename(
                str(file_path)
            )

    logging.info("Cloud upload completed")


def main():

    run_started = time.time()

    logging.info("========== DAILY COLLECTION STARTED ==========")

    try:

        run_script("fetch_sleep.py")

        run_script("fetch_activity.py")

        run_script("prepare_data.py")

        upload_new_files(run_started)

        logging.info("========== DAILY COLLECTION COMPLETED ==========")

    except Exception:

        logging.exception("DAILY COLLECTION FAILED")

        sys.exit(1)


if __name__ == "__main__":
    main()
