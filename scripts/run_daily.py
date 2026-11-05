
import sys
import logging
import subprocess

from pathlib import Path
from datetime import datetime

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


def main():

    logging.info("========== DAILY COLLECTION STARTED ==========")

    try:

        # 1. Fetch sleep data
        run_script("fetch_sleep.py")

        # 2. Fetch activity data
        run_script("fetch_activity.py")

        # 3. Prepare daily datasets
        run_script("prepare_data.py")

        # 4. Upload collected files to Google Drive
        run_script("upload_to_drive.py")

        logging.info("========== DAILY COLLECTION COMPLETED ==========")

    except Exception:

        logging.exception("DAILY COLLECTION FAILED")

        sys.exit(1)


if __name__ == "__main__":
    main()
