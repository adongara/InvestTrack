"""
Integration tests for database migration.
Tests migration from plaintext to encrypted databases.
"""

import pytest
import sqlite3
import pysqlcipher3.dbapi2 as sqlite3_encrypted
import tempfile
import shutil
from pathlib import Path
import encryption
import migration


class TestMigration:
    """Test database migration functionality."""

    def setup_method(self):
        """Set up test environment with temporary databases."""
        # Create temporary directory
        self.temp_dir = Path(tempfile.mkdtemp())

        # Backup original paths
        self.original_legacy_db = migration.LEGACY_DB_PATH
        self.original_metadata_file = encryption.METADATA_FILE

        # Set paths to temp location
        self.test_legacy_db = self.temp_dir / "investments.db"
        migration.LEGACY_DB_PATH = self.test_legacy_db
        encryption.METADATA_FILE = self.temp_dir / "test_metadata.json"

        # Create test plaintext database with sample data
        self._create_test_database()

    def teardown_method(self):
        """Clean up temporary directory and restore original paths."""
        # Restore original paths
        migration.LEGACY_DB_PATH = self.original_legacy_db
        encryption.METADATA_FILE = self.original_metadata_file

        # Clean up temp directory
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)

    def _create_test_database(self):
        """Create a test plaintext database with sample data."""
        conn = sqlite3.connect(str(self.test_legacy_db))
        cursor = conn.cursor()

        # Create accounts table
        cursor.execute("""
            CREATE TABLE accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                type TEXT NOT NULL
            )
        """)

        # Create holdings table
        cursor.execute("""
            CREATE TABLE holdings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER NOT NULL,
                ticker TEXT NOT NULL,
                quantity REAL NOT NULL,
                cost_basis REAL NOT NULL,
                current_price REAL NOT NULL,
                asset_type TEXT NOT NULL DEFAULT 'Stock',
                FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
            )
        """)

        # Insert sample data
        cursor.execute("INSERT INTO accounts (name, type) VALUES (?, ?)", ("Test Account 1", "Brokerage"))
        cursor.execute("INSERT INTO accounts (name, type) VALUES (?, ?)", ("Test Account 2", "IRA"))

        cursor.execute("""
            INSERT INTO holdings (account_id, ticker, quantity, cost_basis, current_price, asset_type)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (1, "AAPL", 10.0, 150.0, 180.0, "Stock"))

        cursor.execute("""
            INSERT INTO holdings (account_id, ticker, quantity, cost_basis, current_price, asset_type)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (1, "GOOGL", 5.0, 2500.0, 2800.0, "Stock"))

        cursor.execute("""
            INSERT INTO holdings (account_id, ticker, quantity, cost_basis, current_price, asset_type)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (2, "BTC", 0.5, 40000.0, 45000.0, "Crypto"))

        conn.commit()
        conn.close()

    def test_needs_migration_true(self):
        """Test that needs_migration returns True when migration needed."""
        username = "test_user"

        # Override get_user_db_path to use temp dir
        original_get_user_db_path = encryption.get_user_db_path
        encryption.get_user_db_path = lambda u: self.temp_dir / f"investments_{u}.db.encrypted"

        try:
            result = migration.needs_migration(username)
            assert result is True, "Should need migration when legacy DB exists and user DB doesn't"
        finally:
            encryption.get_user_db_path = original_get_user_db_path

    def test_needs_migration_false_no_legacy(self):
        """Test that needs_migration returns False when no legacy database."""
        username = "test_user"

        # Remove legacy database
        if self.test_legacy_db.exists():
            self.test_legacy_db.unlink()

        result = migration.needs_migration(username)
        assert result is False, "Should not need migration when no legacy DB"

    def test_create_backup(self):
        """Test that backup is created successfully."""
        backup_path = migration.create_backup(self.test_legacy_db)

        assert backup_path.exists(), "Backup file should exist"
        assert "backup" in str(backup_path), "Backup filename should contain 'backup'"
        assert backup_path.stat().st_size > 0, "Backup file should not be empty"

    def test_get_table_names(self):
        """Test getting table names from database."""
        conn = sqlite3.connect(str(self.test_legacy_db))
        tables = migration.get_table_names(conn)
        conn.close()

        assert "accounts" in tables, "Should find accounts table"
        assert "holdings" in tables, "Should find holdings table"

    def test_get_table_row_count(self):
        """Test getting row count for a table."""
        conn = sqlite3.connect(str(self.test_legacy_db))

        accounts_count = migration.get_table_row_count(conn, "accounts")
        holdings_count = migration.get_table_row_count(conn, "holdings")

        conn.close()

        assert accounts_count == 2, "Should have 2 accounts"
        assert holdings_count == 3, "Should have 3 holdings"

    def test_migrate_to_encrypted(self):
        """Test full migration from plaintext to encrypted."""
        username = "test_user"
        password = "test_password_123"

        # Override get_user_db_path to use temp dir
        original_get_user_db_path = encryption.get_user_db_path
        encryption.get_user_db_path = lambda u: self.temp_dir / f"investments_{u}.db.encrypted"

        try:
            # Get encryption key
            salt = encryption.get_or_create_salt(username)
            encryption_key = encryption.derive_encryption_key(password, salt)

            # Perform migration
            success, error_msg = migration.migrate_to_encrypted(username, encryption_key)

            assert success is True, f"Migration should succeed, but got error: {error_msg}"

            # Verify encrypted database exists
            encrypted_db_path = encryption.get_user_db_path(username)
            assert encrypted_db_path.exists(), "Encrypted database should exist"

            # Verify backup was created
            backups = list(self.temp_dir.glob("investments_backup_*.db"))
            assert len(backups) > 0, "Backup should be created"

        finally:
            encryption.get_user_db_path = original_get_user_db_path

    def test_migration_preserves_data(self):
        """Test that migration preserves all data correctly."""
        username = "test_user"
        password = "test_password_123"

        # Override get_user_db_path to use temp dir
        original_get_user_db_path = encryption.get_user_db_path
        encryption.get_user_db_path = lambda u: self.temp_dir / f"investments_{u}.db.encrypted"

        try:
            # Get original data
            source_conn = sqlite3.connect(str(self.test_legacy_db))
            source_cursor = source_conn.cursor()

            source_cursor.execute("SELECT COUNT(*) FROM accounts")
            original_accounts_count = source_cursor.fetchone()[0]

            source_cursor.execute("SELECT COUNT(*) FROM holdings")
            original_holdings_count = source_cursor.fetchone()[0]

            source_conn.close()

            # Perform migration
            salt = encryption.get_or_create_salt(username)
            encryption_key = encryption.derive_encryption_key(password, salt)
            success, error_msg = migration.migrate_to_encrypted(username, encryption_key)

            assert success is True, f"Migration should succeed: {error_msg}"

            # Verify encrypted database data
            encrypted_db_path = encryption.get_user_db_path(username)
            target_conn = sqlite3_encrypted.connect(str(encrypted_db_path))
            target_conn.execute(f"PRAGMA key = \"x'{encryption_key}'\"")
            target_conn.execute("PRAGMA cipher_compatibility = 4")

            target_cursor = target_conn.cursor()

            target_cursor.execute("SELECT COUNT(*) FROM accounts")
            migrated_accounts_count = target_cursor.fetchone()[0]

            target_cursor.execute("SELECT COUNT(*) FROM holdings")
            migrated_holdings_count = target_cursor.fetchone()[0]

            target_conn.close()

            assert migrated_accounts_count == original_accounts_count, \
                f"Accounts count should match: {original_accounts_count} vs {migrated_accounts_count}"
            assert migrated_holdings_count == original_holdings_count, \
                f"Holdings count should match: {original_holdings_count} vs {migrated_holdings_count}"

        finally:
            encryption.get_user_db_path = original_get_user_db_path

    def test_encrypted_database_requires_key(self):
        """Test that encrypted database cannot be opened without correct key."""
        username = "test_user"
        password = "test_password_123"

        # Override get_user_db_path to use temp dir
        original_get_user_db_path = encryption.get_user_db_path
        encryption.get_user_db_path = lambda u: self.temp_dir / f"investments_{u}.db.encrypted"

        try:
            # Perform migration
            salt = encryption.get_or_create_salt(username)
            encryption_key = encryption.derive_encryption_key(password, salt)
            success, _ = migration.migrate_to_encrypted(username, encryption_key)

            assert success is True, "Migration should succeed"

            # Try to open encrypted database with wrong key
            encrypted_db_path = encryption.get_user_db_path(username)
            wrong_key = encryption.derive_encryption_key("wrong_password", salt)

            conn = sqlite3_encrypted.connect(str(encrypted_db_path))
            conn.execute(f"PRAGMA key = \"x'{wrong_key}'\"")
            conn.execute("PRAGMA cipher_compatibility = 4")

            # This should fail
            cursor = conn.cursor()
            with pytest.raises(Exception):
                cursor.execute("SELECT * FROM accounts")

            conn.close()

        finally:
            encryption.get_user_db_path = original_get_user_db_path

    def test_verify_encrypted_database(self):
        """Test verify_encrypted_database function."""
        username = "test_user"
        password = "test_password_123"

        # Override get_user_db_path to use temp dir
        original_get_user_db_path = encryption.get_user_db_path
        encryption.get_user_db_path = lambda u: self.temp_dir / f"investments_{u}.db.encrypted"

        try:
            # Perform migration
            salt = encryption.get_or_create_salt(username)
            encryption_key = encryption.derive_encryption_key(password, salt)
            success, _ = migration.migrate_to_encrypted(username, encryption_key)

            assert success is True, "Migration should succeed"

            # Verify encrypted database
            is_valid, stats = migration.verify_encrypted_database(username, encryption_key)

            assert is_valid is True, "Encrypted database should be valid"
            assert 'accounts' in stats, "Stats should include accounts table"
            assert 'holdings' in stats, "Stats should include holdings table"
            assert stats['accounts'] == 2, "Should have 2 accounts"
            assert stats['holdings'] == 3, "Should have 3 holdings"

        finally:
            encryption.get_user_db_path = original_get_user_db_path


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
