"""
Migration utilities for converting plaintext databases to encrypted format.
Handles automatic migration of existing data to per-user encrypted databases.
"""

import sqlite3
import pysqlcipher3.dbapi2 as sqlite3_encrypted
from pathlib import Path
from datetime import datetime
from typing import Optional, Tuple
import shutil


# Path to legacy plaintext database
LEGACY_DB_PATH = Path(__file__).parent / "investments.db"


class MigrationError(Exception):
    """Base exception for migration-related errors."""
    pass


def needs_migration(username: str) -> bool:
    """
    Check if migration is needed for a user.

    Migration is needed if:
    1. Legacy plaintext database exists
    2. User's encrypted database doesn't exist

    Args:
        username: Username to check

    Returns:
        True if migration needed, False otherwise
    """
    from encryption import get_user_db_path

    # Check if legacy database exists
    if not LEGACY_DB_PATH.exists():
        return False

    # Check if user's encrypted database already exists
    user_db_path = get_user_db_path(username)
    if user_db_path.exists():
        return False

    return True


def create_backup(source_db: Path) -> Path:
    """
    Create a timestamped backup of the source database.

    Args:
        source_db: Path to database to backup

    Returns:
        Path to backup file

    Raises:
        MigrationError: If backup fails
    """
    if not source_db.exists():
        raise MigrationError(f"Source database not found: {source_db}")

    # Generate timestamped backup filename
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = source_db.parent / f"investments_backup_{timestamp}.db"

    try:
        shutil.copy2(source_db, backup_path)
        return backup_path
    except IOError as e:
        raise MigrationError(f"Failed to create backup: {e}")


def get_table_names(conn) -> list[str]:
    """
    Get all table names from a database connection.

    Args:
        conn: Database connection

    Returns:
        List of table names
    """
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
    tables = [row[0] for row in cursor.fetchall()]
    return tables


def get_table_schema(conn, table_name: str) -> str:
    """
    Get CREATE TABLE statement for a table.

    Args:
        conn: Database connection
        table_name: Name of table

    Returns:
        CREATE TABLE SQL statement
    """
    cursor = conn.cursor()
    cursor.execute(f"SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
    row = cursor.fetchone()
    if row:
        return row[0]
    return None


def get_table_row_count(conn, table_name: str) -> int:
    """
    Get row count for a table.

    Args:
        conn: Database connection
        table_name: Name of table

    Returns:
        Number of rows in table
    """
    cursor = conn.cursor()
    cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
    return cursor.fetchone()[0]


def copy_table_data(source_conn, target_conn, table_name: str) -> int:
    """
    Copy all data from source table to target table.

    Args:
        source_conn: Source database connection
        target_conn: Target database connection
        table_name: Name of table to copy

    Returns:
        Number of rows copied

    Raises:
        MigrationError: If data copy fails
    """
    try:
        # Get all data from source
        source_cursor = source_conn.cursor()
        source_cursor.execute(f"SELECT * FROM {table_name}")
        rows = source_cursor.fetchall()

        if not rows:
            return 0

        # Get column names
        column_names = [description[0] for description in source_cursor.description]
        placeholders = ','.join(['?' for _ in column_names])
        columns_str = ','.join(column_names)

        # Insert into target
        target_cursor = target_conn.cursor()
        insert_sql = f"INSERT INTO {table_name} ({columns_str}) VALUES ({placeholders})"

        for row in rows:
            target_cursor.execute(insert_sql, row)

        return len(rows)

    except Exception as e:
        raise MigrationError(f"Failed to copy table {table_name}: {e}")


def migrate_to_encrypted(username: str, encryption_key: str) -> Tuple[bool, Optional[str]]:
    """
    Migrate plaintext database to encrypted format for a user.

    Migration process:
    1. Create backup of plaintext database
    2. Open source (plaintext) and target (encrypted) databases
    3. Copy schema (CREATE TABLE statements)
    4. Copy all data from each table
    5. Verify row counts match
    6. Commit and close

    Args:
        username: Username for database
        encryption_key: Hex-encoded encryption key

    Returns:
        Tuple of (success: bool, error_message: Optional[str])
    """
    from encryption import get_user_db_path

    try:
        # Step 1: Create backup
        backup_path = create_backup(LEGACY_DB_PATH)
        print(f"Created backup: {backup_path}")

        # Get target database path
        target_db_path = get_user_db_path(username)

        # Ensure target doesn't already exist
        if target_db_path.exists():
            return False, f"Target database already exists: {target_db_path}"

        # Step 2: Open connections
        source_conn = sqlite3.connect(str(LEGACY_DB_PATH))
        target_conn = sqlite3_encrypted.connect(str(target_db_path))

        # Set encryption key on target
        target_conn.execute(f"PRAGMA key = \"x'{encryption_key}'\"")
        target_conn.execute("PRAGMA cipher_compatibility = 4")

        # Step 3: Get all tables
        tables = get_table_names(source_conn)

        if not tables:
            source_conn.close()
            target_conn.close()
            return False, "No tables found in source database"

        # Step 4: Copy schema for each table
        for table in tables:
            schema_sql = get_table_schema(source_conn, table)
            if schema_sql:
                target_conn.execute(schema_sql)

        # Get indexes and other schema objects
        source_cursor = source_conn.cursor()
        source_cursor.execute("""
            SELECT sql FROM sqlite_master
            WHERE type IN ('index', 'trigger', 'view')
            AND name NOT LIKE 'sqlite_%'
            AND sql IS NOT NULL
        """)

        for row in source_cursor.fetchall():
            try:
                target_conn.execute(row[0])
            except Exception as e:
                print(f"Warning: Could not copy schema object: {e}")

        # Step 5: Copy data for each table
        total_rows = 0
        for table in tables:
            rows_copied = copy_table_data(source_conn, target_conn, table)
            total_rows += rows_copied
            print(f"Copied {rows_copied} rows from {table}")

        # Step 6: Verify migration
        print("\nVerifying migration...")
        all_verified = True

        for table in tables:
            source_count = get_table_row_count(source_conn, table)
            target_count = get_table_row_count(target_conn, table)

            if source_count != target_count:
                print(f"ERROR: Row count mismatch in {table}: source={source_count}, target={target_count}")
                all_verified = False
            else:
                print(f"✓ {table}: {source_count} rows")

        if not all_verified:
            target_conn.close()
            source_conn.close()
            # Delete incomplete database
            if target_db_path.exists():
                target_db_path.unlink()
            return False, "Row count verification failed. Migration aborted."

        # Commit and close
        target_conn.commit()
        target_conn.close()
        source_conn.close()

        print(f"\n✅ Migration successful! Migrated {total_rows} total rows.")
        print(f"Backup saved at: {backup_path}")

        return True, None

    except Exception as e:
        error_msg = f"Migration failed: {e}"
        print(f"ERROR: {error_msg}")
        return False, error_msg


def verify_encrypted_database(username: str, encryption_key: str) -> Tuple[bool, dict]:
    """
    Verify an encrypted database can be opened and has data.

    Args:
        username: Username for database
        encryption_key: Hex-encoded encryption key

    Returns:
        Tuple of (success: bool, stats: dict with table counts)
    """
    from encryption import get_user_db_path

    try:
        db_path = get_user_db_path(username)

        if not db_path.exists():
            return False, {"error": "Database file not found"}

        # Open encrypted database
        conn = sqlite3_encrypted.connect(str(db_path))
        conn.execute(f"PRAGMA key = \"x'{encryption_key}'\"")
        conn.execute("PRAGMA cipher_compatibility = 4")

        # Get table stats
        tables = get_table_names(conn)
        stats = {}

        for table in tables:
            count = get_table_row_count(conn, table)
            stats[table] = count

        conn.close()
        return True, stats

    except Exception as e:
        return False, {"error": str(e)}
