r"""Create a user.  Examples:
  python scripts\create_user.py --username helpinghands --role ngo --ngo-id 1 --full-name "Helping Hands"
  python scripts\create_user.py --username swatti --role admin
"""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from app.db import get_connection  # noqa: E402
from app.security import hash_password  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--username", required=True)
ap.add_argument("--role", required=True, choices=["admin", "donor", "ngo"])
ap.add_argument("--ngo-id", type=int)
ap.add_argument("--full-name")
a = ap.parse_args()
if a.role == "ngo" and not a.ngo_id:
    sys.exit("An NGO user needs --ngo-id (the id from the ngos table).")

pw = getpass.getpass("Password (min 10 characters): ")
if len(pw) < 10 or pw != getpass.getpass("Repeat password: "):
    sys.exit("Passwords must match and be at least 10 characters.")

with get_connection() as conn, conn.cursor() as cur:
    cur.execute(
        "INSERT INTO users (username, password_hash, full_name, role, ngo_id) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (a.username.strip(), hash_password(pw), a.full_name, a.role, a.ngo_id),
    )
    print("Created user id", cur.fetchone()["id"])
