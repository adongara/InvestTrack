"""
Encryption utilities for per-user database encryption.
Handles key derivation, salt management, and encryption key validation.
"""

import hashlib
import json
import os
from pathlib import Path
from typing import Optional

# Encryption constants (OWASP recommended)
PBKDF2_ITERATIONS = 100000  # OWASP recommended minimum
KEY_LENGTH = 32  # 256 bits for AES-256
SALT_LENGTH = 32  # 256 bits

# Metadata file for storing user salts
METADATA_FILE = Path(__file__).parent / "db_metadata.json"


class EncryptionError(Exception):
    """Base exception for encryption-related errors."""
    pass


class InvalidEncryptionKeyError(EncryptionError):
    """Raised when encryption key cannot decrypt database."""
    pass


def derive_encryption_key(password: str, salt: bytes) -> str:
    """
    Derive encryption key from password using PBKDF2-HMAC-SHA256.

    Args:
        password: User's plaintext password
        salt: Unique salt for this user (32 bytes)

    Returns:
        Hex-encoded encryption key suitable for SQLCipher PRAGMA key
    """
    if not password:
        raise ValueError("Password cannot be empty")

    if not salt or len(salt) != SALT_LENGTH:
        raise ValueError(f"Salt must be exactly {SALT_LENGTH} bytes")

    # Derive key using PBKDF2
    key = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode('utf-8'),
        salt,
        PBKDF2_ITERATIONS,
        dklen=KEY_LENGTH
    )

    # Return hex-encoded key
    return key.hex()


def generate_salt() -> bytes:
    """
    Generate a cryptographically secure random salt.

    Returns:
        Random 32-byte salt
    """
    return os.urandom(SALT_LENGTH)


def load_metadata() -> dict:
    """
    Load metadata from JSON file.

    Returns:
        Dictionary with user metadata (salts, etc.)
    """
    if not METADATA_FILE.exists():
        return {}

    try:
        with open(METADATA_FILE, 'r') as f:
            data = json.load(f)
        return data
    except (json.JSONDecodeError, IOError) as e:
        raise EncryptionError(f"Failed to load metadata: {e}")


def save_metadata(metadata: dict) -> None:
    """
    Save metadata to JSON file with restricted permissions.

    Args:
        metadata: Dictionary with user metadata
    """
    try:
        # Write metadata
        with open(METADATA_FILE, 'w') as f:
            json.dump(metadata, f, indent=2)

        # Set restrictive permissions (owner read/write only)
        os.chmod(METADATA_FILE, 0o600)
    except IOError as e:
        raise EncryptionError(f"Failed to save metadata: {e}")


def get_or_create_salt(username: str) -> bytes:
    """
    Get existing salt for user or create new one.

    Args:
        username: Username to get/create salt for

    Returns:
        32-byte salt for this user
    """
    if not username:
        raise ValueError("Username cannot be empty")

    # Load existing metadata
    metadata = load_metadata()

    # Check if user already has a salt
    if 'users' not in metadata:
        metadata['users'] = {}

    if username in metadata['users']:
        # Return existing salt (stored as hex string)
        salt_hex = metadata['users'][username].get('salt')
        if salt_hex:
            return bytes.fromhex(salt_hex)

    # Generate new salt
    salt = generate_salt()

    # Save salt to metadata
    if username not in metadata['users']:
        metadata['users'][username] = {}

    metadata['users'][username]['salt'] = salt.hex()
    save_metadata(metadata)

    return salt


def get_user_db_path(username: str) -> Path:
    """
    Get the database path for a specific user.

    Args:
        username: Username

    Returns:
        Path to user's encrypted database file
    """
    if not username:
        raise ValueError("Username cannot be empty")

    # Sanitize username (remove special characters)
    safe_username = "".join(c for c in username if c.isalnum() or c in ('_', '-'))

    if not safe_username:
        raise ValueError("Username contains no valid characters")

    return Path(__file__).parent / f"investments_{safe_username}.db.encrypted"


def validate_encryption_key(db_path: Path, encryption_key: str) -> bool:
    """
    Validate that an encryption key can decrypt a database.

    Args:
        db_path: Path to encrypted database
        encryption_key: Hex-encoded encryption key

    Returns:
        True if key is valid, False otherwise
    """
    if not db_path.exists():
        # Database doesn't exist yet, key is "valid" (will be used to create)
        return True

    try:
        import pysqlcipher3.dbapi2 as sqlite3

        # Try to open database with the key
        conn = sqlite3.connect(str(db_path))
        conn.execute(f"PRAGMA key = \"x'{encryption_key}'\"")
        conn.execute("PRAGMA cipher_compatibility = 4")

        # Try to query a system table to verify decryption
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' LIMIT 1")
        cursor.fetchone()

        conn.close()
        return True

    except Exception as e:
        # Any error means key is invalid
        return False


def clear_user_salt(username: str) -> bool:
    """
    Clear a user's salt from metadata (use with caution).

    Args:
        username: Username to clear salt for

    Returns:
        True if salt was cleared, False if user not found
    """
    metadata = load_metadata()

    if 'users' not in metadata or username not in metadata['users']:
        return False

    # Remove user's salt
    del metadata['users'][username]
    save_metadata(metadata)

    return True
