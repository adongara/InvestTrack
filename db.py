"""
Database module for InvestTrack application.
Handles all SQLite operations for accounts and holdings.
"""

import pysqlcipher3.dbapi2 as sqlite3
from pathlib import Path
from typing import Optional
import pandas as pd
from datetime import datetime


class DatabaseNotInitializedError(Exception):
    """Raised when database operations are attempted before initialization."""
    pass


class DatabaseEncryptionError(Exception):
    """Raised when database encryption/decryption fails."""
    pass


# Global variables for per-user database
_current_user_db_path: Optional[Path] = None
_current_encryption_key: Optional[str] = None


def set_user_database(username: str, password: str) -> None:
    """
    Set database path and encryption key for current user.
    Must be called after successful authentication.

    Args:
        username: Username for database lookup
        password: User's plaintext password (used for key derivation)

    Raises:
        DatabaseEncryptionError: If database exists but key cannot decrypt it
    """
    global _current_user_db_path, _current_encryption_key

    from encryption import get_user_db_path, get_or_create_salt, derive_encryption_key, validate_encryption_key

    # Get user's database path
    _current_user_db_path = get_user_db_path(username)

    # Get or create salt for this user
    salt = get_or_create_salt(username)

    # Derive encryption key from password
    _current_encryption_key = derive_encryption_key(password, salt)

    # Validate if database exists
    if _current_user_db_path.exists():
        if not validate_encryption_key(_current_user_db_path, _current_encryption_key):
            raise DatabaseEncryptionError(
                "Cannot decrypt database. Password may have changed or database is corrupted."
            )


def get_connection() -> sqlite3.Connection:
    """
    Create and return an encrypted database connection.

    Returns:
        SQLite connection with encryption enabled

    Raises:
        DatabaseNotInitializedError: If set_user_database() hasn't been called
    """
    if _current_user_db_path is None or _current_encryption_key is None:
        raise DatabaseNotInitializedError(
            "Database not initialized. Call set_user_database() first."
        )

    # Create connection
    conn = sqlite3.connect(str(_current_user_db_path), check_same_thread=False)

    # Set encryption key (must be first pragma)
    conn.execute(f"PRAGMA key = \"x'{_current_encryption_key}'\"")

    # Set cipher compatibility mode (SQLCipher 4.x)
    conn.execute("PRAGMA cipher_compatibility = 4")

    # Set row factory for dict-like access
    conn.row_factory = sqlite3.Row

    return conn


def clear_encryption_key() -> None:
    """
    Clear encryption key from memory.
    Should be called on logout for security.
    """
    global _current_encryption_key, _current_user_db_path
    _current_encryption_key = None
    _current_user_db_path = None


def init_db() -> None:
    """Initialize the database with required tables if they don't exist."""
    conn = get_connection()
    cursor = conn.cursor()
    
    # Create accounts table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            type TEXT NOT NULL
        )
    """)
    
    # Create holdings table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS holdings (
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

    # Create net worth snapshots table for historical tracking
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS net_worth_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_date TEXT NOT NULL,
            total_value REAL NOT NULL,
            Stock REAL DEFAULT 0,
            IntlStock REAL DEFAULT 0,
            ETF REAL DEFAULT 0,
            Crypto REAL DEFAULT 0,
            Bond REAL DEFAULT 0,
            Cash REAL DEFAULT 0,
            Other REAL DEFAULT 0,
            UNIQUE(snapshot_date)
        )
    """)

    # Create index for fast queries on snapshot_date
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_snapshot_date
        ON net_worth_snapshots(snapshot_date DESC)
    """)

    conn.commit()
    conn.close()


# ============== Account Operations ==============

def add_account(name: str, account_type: str) -> bool:
    """Add a new account. Returns True if successful, False if account exists."""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO accounts (name, type) VALUES (?, ?)",
            (name, account_type)
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def get_all_accounts() -> pd.DataFrame:
    """Retrieve all accounts as a DataFrame."""
    conn = get_connection()
    df = pd.read_sql_query("SELECT * FROM accounts ORDER BY name", conn)
    conn.close()
    return df


def get_account_names() -> list[str]:
    """Get list of all account names."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM accounts ORDER BY name")
    names = [row[0] for row in cursor.fetchall()]
    conn.close()
    return names


def get_account_id_by_name(name: str) -> Optional[int]:
    """Get account ID by name."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM accounts WHERE name = ?", (name,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None


def delete_account(account_id: int) -> None:
    """Delete an account and all its holdings."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM holdings WHERE account_id = ?", (account_id,))
    cursor.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
    conn.commit()
    conn.close()


# ============== Holdings Operations ==============

def add_holding(
    account_id: int,
    ticker: str,
    quantity: float,
    cost_basis: float,
    current_price: float,
    asset_type: str
) -> bool:
    """Add a new holding to an account."""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """INSERT INTO holdings 
               (account_id, ticker, quantity, cost_basis, current_price, asset_type) 
               VALUES (?, ?, ?, ?, ?, ?)""",
            (account_id, ticker.upper(), quantity, cost_basis, current_price, asset_type)
        )
        conn.commit()
        return True
    except Exception as e:
        print(f"Error adding holding: {e}")
        return False
    finally:
        conn.close()


def get_all_holdings() -> pd.DataFrame:
    """Retrieve all holdings with account names as a DataFrame."""
    conn = get_connection()
    query = """
        SELECT 
            h.id,
            a.name as account_name,
            h.ticker,
            h.asset_type,
            h.quantity,
            h.cost_basis,
            h.current_price,
            (h.quantity * h.current_price) as current_value,
            (h.quantity * h.current_price) - (h.quantity * h.cost_basis) as gain_loss
        FROM holdings h
        JOIN accounts a ON h.account_id = a.id
        ORDER BY a.name, h.ticker
    """
    df = pd.read_sql_query(query, conn)
    conn.close()
    return df


def delete_holding(holding_id: int) -> None:
    """Delete a holding by ID."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM holdings WHERE id = ?", (holding_id,))
    conn.commit()
    conn.close()


def update_holding_price(holding_id: int, new_price: float) -> None:
    """Update the current price of a holding."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE holdings SET current_price = ? WHERE id = ?",
        (new_price, holding_id)
    )
    conn.commit()
    conn.close()


def get_holding_by_id(holding_id: int) -> Optional[dict]:
    """Get a single holding by ID with account info."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT 
            h.id,
            h.account_id,
            a.name as account_name,
            h.ticker,
            h.asset_type,
            h.quantity,
            h.cost_basis,
            h.current_price
        FROM holdings h
        JOIN accounts a ON h.account_id = a.id
        WHERE h.id = ?
    """, (holding_id,))
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return {
            "id": row[0],
            "account_id": row[1],
            "account_name": row[2],
            "ticker": row[3],
            "asset_type": row[4],
            "quantity": row[5],
            "cost_basis": row[6],
            "current_price": row[7]
        }
    return None


def update_holding(
    holding_id: int,
    account_id: int,
    ticker: str,
    quantity: float,
    cost_basis: float,
    current_price: float,
    asset_type: str
) -> bool:
    """Update an existing holding."""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """UPDATE holdings 
               SET account_id = ?, ticker = ?, quantity = ?, 
                   cost_basis = ?, current_price = ?, asset_type = ?
               WHERE id = ?""",
            (account_id, ticker.upper(), quantity, cost_basis, current_price, asset_type, holding_id)
        )
        conn.commit()
        return cursor.rowcount > 0
    except Exception as e:
        print(f"Error updating holding: {e}")
        return False
    finally:
        conn.close()


# ============== Bulk Operations ==============

def get_unique_tickers() -> list[str]:
    """Get list of all unique tickers in the database."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT ticker FROM holdings")
    tickers = [row[0] for row in cursor.fetchall()]
    conn.close()
    return tickers


def update_prices_by_ticker(ticker: str, new_price: float) -> int:
    """Update current_price for all holdings with a given ticker.
    Returns the number of rows updated."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE holdings SET current_price = ? WHERE ticker = ?",
        (new_price, ticker.upper())
    )
    rows_updated = cursor.rowcount
    conn.commit()
    conn.close()
    return rows_updated


def get_or_create_account(name: str, account_type: str = "Other") -> int:
    """Get account ID by name, or create it if it doesn't exist.
    Returns the account ID."""
    conn = get_connection()
    cursor = conn.cursor()
    
    # Try to get existing account
    cursor.execute("SELECT id FROM accounts WHERE name = ?", (name,))
    row = cursor.fetchone()
    
    if row:
        conn.close()
        return row[0]
    
    # Create new account
    cursor.execute(
        "INSERT INTO accounts (name, type) VALUES (?, ?)",
        (name, account_type)
    )
    account_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return account_id


def bulk_insert_holdings(holdings_data: list[dict]) -> tuple[int, int]:
    """Insert multiple holdings at once.
    
    Args:
        holdings_data: List of dicts with keys: account_id, ticker, quantity, 
                      cost_basis, current_price (optional), asset_type (optional)
    
    Returns:
        Tuple of (successful_count, failed_count)
    """
    conn = get_connection()
    cursor = conn.cursor()
    success_count = 0
    fail_count = 0
    
    for holding in holdings_data:
        try:
            cursor.execute(
                """INSERT INTO holdings 
                   (account_id, ticker, quantity, cost_basis, current_price, asset_type) 
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    holding['account_id'],
                    holding['ticker'].upper(),
                    holding['quantity'],
                    holding['cost_basis'],
                    holding.get('current_price', holding['cost_basis']),
                    holding.get('asset_type', 'Stock')
                )
            )
            success_count += 1
        except Exception as e:
            print(f"Error inserting holding {holding}: {e}")
            fail_count += 1
    
    conn.commit()
    conn.close()
    return success_count, fail_count


# ============== Analytics Operations ==============

def get_portfolio_summary() -> dict:
    """Get summary statistics for the entire portfolio."""
    conn = get_connection()
    cursor = conn.cursor()
    
    # Total net worth
    cursor.execute("""
        SELECT COALESCE(SUM(quantity * current_price), 0) as total_value
        FROM holdings
    """)
    total_value = cursor.fetchone()[0]
    
    # Total cost basis
    cursor.execute("""
        SELECT COALESCE(SUM(quantity * cost_basis), 0) as total_cost
        FROM holdings
    """)
    total_cost = cursor.fetchone()[0]
    
    # Value by asset type
    cursor.execute("""
        SELECT asset_type, COALESCE(SUM(quantity * current_price), 0) as value
        FROM holdings
        GROUP BY asset_type
    """)
    by_type = {row[0]: row[1] for row in cursor.fetchall()}
    
    # Value by account
    cursor.execute("""
        SELECT a.name, COALESCE(SUM(h.quantity * h.current_price), 0) as value
        FROM holdings h
        JOIN accounts a ON h.account_id = a.id
        GROUP BY a.name
    """)
    by_account = {row[0]: row[1] for row in cursor.fetchall()}
    
    conn.close()
    
    return {
        "total_value": total_value,
        "total_cost": total_cost,
        "total_gain_loss": total_value - total_cost,
        "by_type": by_type,
        "by_account": by_account
    }


def create_net_worth_snapshot() -> bool:
    """Create a snapshot of current portfolio net worth with breakdown by asset type.
    Returns True if successful, False on error."""
    try:
        # Get current portfolio state
        summary = get_portfolio_summary()

        # Get current timestamp in ISO format (YYYY-MM-DD HH:MM:SS)
        snapshot_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Extract asset type values (default to 0 if not present)
        by_type = summary.get("by_type", {})

        conn = get_connection()
        cursor = conn.cursor()

        # INSERT OR REPLACE to handle duplicate timestamps
        cursor.execute("""
            INSERT OR REPLACE INTO net_worth_snapshots
            (snapshot_date, total_value, Stock, IntlStock, ETF, Crypto, Bond, Cash, Other)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            snapshot_date,
            summary["total_value"],
            by_type.get("Stock", 0),
            by_type.get("IntlStock", 0),
            by_type.get("ETF", 0),
            by_type.get("Crypto", 0),
            by_type.get("Bond", 0),
            by_type.get("Cash", 0),
            by_type.get("Other", 0)
        ))

        conn.commit()
        conn.close()
        return True

    except Exception as e:
        print(f"Error creating net worth snapshot: {e}")
        return False


def get_net_worth_timeline(days: int = 90) -> pd.DataFrame:
    """Get historical net worth snapshots for the specified number of days.

    Args:
        days: Number of days to look back (default: 90). Use 0 for all snapshots.

    Returns:
        DataFrame with columns: snapshot_date, total_value, Stock, IntlStock, ETF, Crypto, Bond, Cash, Other
    """
    conn = get_connection()

    try:
        if days > 0:
            # Calculate date cutoff
            cutoff_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            from datetime import timedelta
            cutoff_date = cutoff_date - timedelta(days=days)
            cutoff_str = cutoff_date.strftime("%Y-%m-%d %H:%M:%S")

            # Query with date filter
            query = """
                SELECT snapshot_date, total_value, Stock, IntlStock, ETF, Crypto, Bond, Cash, Other
                FROM net_worth_snapshots
                WHERE snapshot_date >= ?
                ORDER BY snapshot_date ASC
            """
            df = pd.read_sql_query(query, conn, params=(cutoff_str,))
        else:
            # Get all snapshots
            query = """
                SELECT snapshot_date, total_value, Stock, IntlStock, ETF, Crypto, Bond, Cash, Other
                FROM net_worth_snapshots
                ORDER BY snapshot_date ASC
            """
            df = pd.read_sql_query(query, conn)

        # Convert snapshot_date to datetime
        if not df.empty:
            df['snapshot_date'] = pd.to_datetime(df['snapshot_date'])

        conn.close()
        return df

    except Exception as e:
        print(f"Error getting net worth timeline: {e}")
        conn.close()
        return pd.DataFrame()


def get_snapshot_count() -> int:
    """Get the total number of net worth snapshots.
    Returns 0 if no snapshots exist or on error."""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM net_worth_snapshots")
        count = cursor.fetchone()[0]
        conn.close()
        return count
    except Exception as e:
        print(f"Error getting snapshot count: {e}")
        return 0
