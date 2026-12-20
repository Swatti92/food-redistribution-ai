import getpass
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from app.ui.login import hash_password  # noqa: E402

pw = getpass.getpass("New password: ")
if len(pw) < 10:
    sys.exit("Use at least 10 characters.")
if pw != getpass.getpass("Repeat password: "):
    sys.exit("Passwords do not match.")
print("\nAdd this line to your .env file:\n")
print(f"APP_ADMIN_PASSWORD_HASH={hash_password(pw)}")
