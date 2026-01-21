"""
Unit tests for encryption module.
Tests key derivation, salt management, and encryption utilities.
"""

import pytest
import os
import tempfile
import shutil
from pathlib import Path
import encryption


class TestKeyDerivation:
    """Test PBKDF2 key derivation."""

    def test_derive_key_deterministic(self):
        """Test that same password and salt produce same key."""
        password = "test_password_123"
        salt = os.urandom(32)

        key1 = encryption.derive_encryption_key(password, salt)
        key2 = encryption.derive_encryption_key(password, salt)

        assert key1 == key2, "Same password and salt should produce same key"

    def test_different_passwords_different_keys(self):
        """Test that different passwords produce different keys."""
        salt = os.urandom(32)

        key1 = encryption.derive_encryption_key("password1", salt)
        key2 = encryption.derive_encryption_key("password2", salt)

        assert key1 != key2, "Different passwords should produce different keys"

    def test_different_salts_different_keys(self):
        """Test that different salts produce different keys."""
        password = "test_password"

        salt1 = os.urandom(32)
        salt2 = os.urandom(32)

        key1 = encryption.derive_encryption_key(password, salt1)
        key2 = encryption.derive_encryption_key(password, salt2)

        assert key1 != key2, "Different salts should produce different keys"

    def test_key_length(self):
        """Test that derived key has correct length."""
        password = "test_password"
        salt = os.urandom(32)

        key = encryption.derive_encryption_key(password, salt)

        # Key is hex-encoded, so length should be KEY_LENGTH * 2
        expected_length = encryption.KEY_LENGTH * 2
        assert len(key) == expected_length, f"Key should be {expected_length} hex chars"

    def test_empty_password_raises_error(self):
        """Test that empty password raises error."""
        salt = os.urandom(32)

        with pytest.raises(ValueError):
            encryption.derive_encryption_key("", salt)

    def test_invalid_salt_raises_error(self):
        """Test that invalid salt raises error."""
        password = "test_password"

        # Too short
        with pytest.raises(ValueError):
            encryption.derive_encryption_key(password, b"short")

        # None
        with pytest.raises(ValueError):
            encryption.derive_encryption_key(password, None)


class TestSaltManagement:
    """Test salt generation and management."""

    def setup_method(self):
        """Set up test environment with temporary metadata file."""
        # Create temporary directory
        self.temp_dir = Path(tempfile.mkdtemp())

        # Backup original metadata file location
        self.original_metadata_file = encryption.METADATA_FILE

        # Set metadata file to temp location
        encryption.METADATA_FILE = self.temp_dir / "test_metadata.json"

    def teardown_method(self):
        """Clean up temporary directory and restore original metadata file."""
        # Restore original metadata file location
        encryption.METADATA_FILE = self.original_metadata_file

        # Clean up temp directory
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)

    def test_generate_salt(self):
        """Test that salt generation produces correct length."""
        salt = encryption.generate_salt()

        assert len(salt) == encryption.SALT_LENGTH, "Salt should be correct length"
        assert isinstance(salt, bytes), "Salt should be bytes"

    def test_generate_salt_unique(self):
        """Test that each generated salt is unique."""
        salt1 = encryption.generate_salt()
        salt2 = encryption.generate_salt()

        assert salt1 != salt2, "Generated salts should be unique"

    def test_get_or_create_salt_creates_new(self):
        """Test that get_or_create_salt creates new salt for new user."""
        username = "test_user"

        salt = encryption.get_or_create_salt(username)

        assert salt is not None, "Should create new salt"
        assert len(salt) == encryption.SALT_LENGTH, "Salt should be correct length"

    def test_get_or_create_salt_returns_existing(self):
        """Test that get_or_create_salt returns same salt for existing user."""
        username = "test_user"

        salt1 = encryption.get_or_create_salt(username)
        salt2 = encryption.get_or_create_salt(username)

        assert salt1 == salt2, "Should return same salt for same user"

    def test_different_users_different_salts(self):
        """Test that different users get different salts."""
        salt1 = encryption.get_or_create_salt("user1")
        salt2 = encryption.get_or_create_salt("user2")

        assert salt1 != salt2, "Different users should have different salts"

    def test_empty_username_raises_error(self):
        """Test that empty username raises error."""
        with pytest.raises(ValueError):
            encryption.get_or_create_salt("")


class TestDatabasePath:
    """Test user database path generation."""

    def test_get_user_db_path(self):
        """Test that user database path is generated correctly."""
        username = "test_user"
        db_path = encryption.get_user_db_path(username)

        assert "test_user" in str(db_path), "Path should contain username"
        assert db_path.suffix == ".encrypted", "Path should have .encrypted extension"
        assert "investments_" in str(db_path), "Path should contain investments prefix"

    def test_sanitize_username(self):
        """Test that special characters in username are sanitized."""
        username = "test@user#123"
        db_path = encryption.get_user_db_path(username)

        # Should only contain alphanumeric, underscore, hyphen
        filename = db_path.stem  # Get filename without extension
        for char in filename:
            if char not in "investments_":
                assert char.isalnum() or char in ('_', '-'), \
                    f"Filename should not contain '{char}'"

    def test_empty_username_raises_error(self):
        """Test that empty username raises error."""
        with pytest.raises(ValueError):
            encryption.get_user_db_path("")


class TestMetadataPersistence:
    """Test metadata file save/load."""

    def setup_method(self):
        """Set up test environment with temporary metadata file."""
        self.temp_dir = Path(tempfile.mkdtemp())
        self.original_metadata_file = encryption.METADATA_FILE
        encryption.METADATA_FILE = self.temp_dir / "test_metadata.json"

    def teardown_method(self):
        """Clean up temporary directory and restore original metadata file."""
        encryption.METADATA_FILE = self.original_metadata_file
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)

    def test_salt_persists_across_calls(self):
        """Test that salt persists when metadata is saved and loaded."""
        username = "test_user"

        # Create salt
        salt1 = encryption.get_or_create_salt(username)

        # Load metadata and get salt again (simulating fresh load)
        metadata = encryption.load_metadata()
        salt_hex = metadata['users'][username]['salt']
        salt2 = bytes.fromhex(salt_hex)

        assert salt1 == salt2, "Salt should persist in metadata file"

    def test_metadata_file_permissions(self):
        """Test that metadata file has restricted permissions."""
        username = "test_user"
        encryption.get_or_create_salt(username)

        # Check file permissions (should be 600 on Unix systems)
        if os.name != 'nt':  # Skip on Windows
            stat_info = os.stat(encryption.METADATA_FILE)
            permissions = oct(stat_info.st_mode)[-3:]
            assert permissions == '600', f"Metadata file should have 600 permissions, got {permissions}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
