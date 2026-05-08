"""config.py — all pipeline settings. Edit this file to change any behaviour."""
import os
from pathlib import Path

BASE_DIR       = Path(__file__).resolve().parent.parent
DATA_RAW       = BASE_DIR / "data" / "raw"
DATA_PROCESSED = BASE_DIR / "data" / "processed"
DATA_ARCHIVE   = BASE_DIR / "data" / "archive"
LOGS_DIR       = BASE_DIR / "logs"
REPORTS_DIR    = BASE_DIR / "reports"
DB_PATH        = DATA_PROCESSED / "ipl.db"

KAGGLE_DATASET  = "patrickb1912/ipl-complete-dataset-20082020"
KAGGLE_ZIP_NAME = "ipl-complete-dataset-20082020.zip"
EXPECTED_FILES  = ["matches.csv", "deliveries.csv"]

SCHEDULE_HOUR   = 6      # 06:00 IST daily
SCHEDULE_MINUTE = 0

RARE_VENUE_THRESHOLD = 5

TEAM_MAP = {
    "Delhi Daredevils":        "Delhi Capitals",
    "Deccan Chargers":         "Sunrisers Hyderabad",
    "Rising Pune Supergiants": "Rising Pune Supergiant",
    "Kings XI Punjab":         "Punjab Kings",
    "Gujarat Lions":           "Gujarat Titans",
}

LOG_LEVEL        = "INFO"
LOG_MAX_BYTES    = 5 * 1024 * 1024
LOG_BACKUP_COUNT = 3

NOTIFY_EMAIL = os.getenv("NOTIFY_EMAIL", "")
SMTP_HOST    = os.getenv("SMTP_HOST",    "smtp.gmail.com")
SMTP_PORT    = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER    = os.getenv("SMTP_USER",    "")
SMTP_PASS    = os.getenv("SMTP_PASS",    "")
