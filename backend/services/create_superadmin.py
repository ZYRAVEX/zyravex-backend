from contextlib import closing
from getpass import getpass
from hashlib import scrypt
from hmac import compare_digest
import re
from secrets import token_bytes
import sqlite3

from backend.database.init_db import DB_PATH


def normalize_mobile(value: str) -> str:
    mobile = re.sub(r"[ ()-]", "", value.strip())
    if not re.fullmatch(r"\+[1-9][0-9]{1,14}", mobile):
        raise ValueError(
            "Enter a mobile number with a country code, e.g. +919876543210."
        )
    return mobile


def hash_password(password: str) -> str:
    salt = token_bytes(16)
    digest = scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt$16384$8$1${salt.hex()}${digest.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algorithm, n, r, p, salt_hex, digest_hex = password_hash.split("$")
        if (algorithm, n, r, p) != ("scrypt", "16384", "8", "1"):
            return False

        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except ValueError:
        return False

    actual = scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return compare_digest(actual, expected)


def create_superadmin() -> None:
    try:
        with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=rw", uri=True)) as db:
            db.row_factory = sqlite3.Row

            existing = db.execute("""
                SELECT id, email, mobile, password_hash
                FROM users
                WHERE role = 'superadmin'
            """).fetchone()

            if existing is not None and existing["mobile"] is not None:
                print(f"Superadmin already has a mobile number: {existing['email']}")
                return

            if existing is None:
                email = input("Superadmin email: ").strip().lower()
                if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
                    raise ValueError("Enter a valid email address.")
            else:
                email = existing["email"]
                print(f"Adding a mobile number for {email}")

            mobile = normalize_mobile(input("Mobile number with country code: "))

            if existing is not None:
                password = getpass("Current superadmin password: ")
                if not verify_password(password, existing["password_hash"]):
                    raise ValueError("Incorrect password.")

                with db:
                    result = db.execute("""
                        UPDATE users
                        SET mobile = ?
                        WHERE id = ?
                          AND role = 'superadmin'
                          AND mobile IS NULL
                          AND password_hash = ?
                    """, (mobile, existing["id"], existing["password_hash"]))

                if result.rowcount == 1:
                    print(f"Mobile number added for: {email}")
                else:
                    print("The superadmin account changed. Run the command again.")
                return

            password = getpass("Password: ")
            if not password.strip():
                raise ValueError("Enter a password.")
            if password != getpass("Confirm password: "):
                raise ValueError("Passwords do not match.")

            password_hash = hash_password(password)

            with db:
                result = db.execute("""
                    INSERT INTO users (
                        email, mobile, password_hash, role, organization_id
                    )
                    SELECT ?, ?, ?, 'superadmin', NULL
                    WHERE NOT EXISTS (
                        SELECT 1 FROM users WHERE role = 'superadmin'
                    )
                """, (email, mobile, password_hash))

            if result.rowcount == 1:
                print(f"Superadmin created: {email}")
            else:
                print("A platform superadmin already exists.")

    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    except sqlite3.IntegrityError:
        raise SystemExit("That email or mobile number is already registered.") from None
    except sqlite3.OperationalError as exc:
        raise SystemExit(
            f"SQLite error: {exc}. Run python -m backend.database.init_db first."
        ) from None


if __name__ == "__main__":
    create_superadmin()