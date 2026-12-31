"""Make an existing account an admin: python make_admin.py someone@example.com"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

from auth import make_admin  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python make_admin.py someone@example.com")
    if not make_admin(sys.argv[1]):
        sys.exit("No account has this email. Sign up first, then run this again.")
    print("Done. This account is now an admin.")
