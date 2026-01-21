# 📈 InvestTrack

A secure, local web application for tracking investments across multiple accounts with **AES-256 encryption**. Built with Streamlit, SQLCipher, and Plotly.

🔐 **Security First**: Your financial data is encrypted with military-grade AES-256 encryption. Each user gets their own encrypted database, secured with their login password.

## Table of Contents

- [What's New in v2.0](#whats-new-in-v20-)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Installation](#installation)
- [Running the App](#running-the-app)
- [Database Schema](#database-schema)
- [Usage Guide](#usage-guide)
- [Browser Scraper](#browser-scraper-human-in-the-loop)
- [File Structure](#file-structure)
- [Testing](#testing)
- [Security Architecture](#security-architecture)
- [Troubleshooting](#troubleshooting)
- [License](#license)

## What's New in v2.0 🎉

- **🔐 Database Encryption**: AES-256 encryption for all user data using SQLCipher
- **👤 Per-User Databases**: Each user gets their own isolated encrypted database
- **🔄 Automatic Migration**: Existing data automatically encrypted on first login
- **💾 Automatic Backups**: Timestamped backups created before migration
- **🔑 Custom Authentication**: Secure login with password-based encryption
- **📊 Net Worth Timeline**: Track portfolio value over time with interactive charts
- **📈 Enhanced Dashboard**: Better visualizations and metrics
- **🧪 Comprehensive Testing**: Full test suite for encryption and migration

**Upgrading from v1.x?** Your data will be automatically migrated to encrypted format on your next login. See [First-Time Login](#first-time-login) below.

## Features

### 🔐 Security & Privacy
- **AES-256 Encryption** - Military-grade database encryption using SQLCipher
- **Per-User Isolation** - Each user has their own encrypted database file
- **Password-Based Encryption** - Your login password encrypts your data (PBKDF2 key derivation)
- **Automatic Migration** - Existing data is automatically encrypted on first login
- **Secure Authentication** - Bcrypt password hashing with custom auth system
- **No Cloud Dependencies** - All data stays on your local machine

### 💼 Portfolio Management
- **Dashboard** - View KPI cards (Total Net Worth, by Asset Class), pie chart for allocation, bar chart by account
- **Net Worth Timeline** - Track your portfolio value over time with interactive charts
- **Add Holdings** - Form to add new investments with account, ticker, type, quantity, and prices
- **Manage Accounts** - Create and delete investment accounts (401k, IRA, Brokerage, etc.)
- **View Data** - Searchable table of all holdings with filtering, sorting, and CSV export
- **Live Price Refresh** - Fetch current stock prices from Yahoo Finance with one click
- **Bulk CSV Import** - Import multiple holdings from a CSV file
- **Browser Scraper** - Scrape holdings directly from your brokerage website (human-in-the-loop)

## Tech Stack

- **Python 3.11+**
- **Streamlit** - Web application framework
- **SQLCipher** - Encrypted SQLite database (AES-256)
- **pysqlcipher3** - Python bindings for SQLCipher
- **bcrypt** - Password hashing for authentication
- **Pandas** - Data manipulation
- **Plotly Express** - Interactive charts
- **yfinance** - Yahoo Finance API for live prices
- **Playwright** - Browser automation for scraping
- **pytest** - Testing framework

## Installation

### Prerequisites

**macOS** (via Homebrew):
```bash
brew install sqlcipher
```

**Ubuntu/Debian**:
```bash
sudo apt-get install libsqlcipher-dev
```

**Windows**:
```bash
# Download and install SQLCipher from: https://www.zetetic.net/sqlcipher/
# Or use pre-built binaries
```

### Setup

1. **Create a virtual environment** (recommended):

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

2. **Install Python dependencies**:

**macOS** (with Homebrew paths):
```bash
CFLAGS="-I/opt/homebrew/opt/sqlcipher/include -I/opt/homebrew/opt/openssl@3/include" \
LDFLAGS="-L/opt/homebrew/opt/sqlcipher/lib -L/opt/homebrew/opt/openssl@3/lib" \
pip install pysqlcipher3

pip install -r requirements.txt
```

**Linux**:
```bash
pip install -r requirements.txt
```

3. **Install Playwright browsers** (optional, for scraping feature):

```bash
playwright install chromium
```

## Running the App

Start the Streamlit server:

```bash
streamlit run app.py
```

The app will open in your default browser at `http://localhost:8501`.

### First-Time Login

1. **Login Page**: You'll see a login form
2. **Default Credentials**: Username: `adongara` (configure in `app.py`)
3. **Automatic Encryption**: On first login, your existing data will be automatically encrypted
   - Creates backup: `investments_backup_YYYYMMDD_HHMMSS.db`
   - Migrates to encrypted database: `investments_username.db.encrypted`
   - Verifies all data was copied successfully
4. **Success**: You'll see a success message with balloons 🎉

### ⚠️ Important Security Notes

- **Password is Critical**: Your password encrypts your data. If you forget it, your data is **unrecoverable** (by design)
- **No Password Recovery**: There is no password reset mechanism for security reasons
- **Use a Password Manager**: Store your password in 1Password, Bitwarden, or similar
- **Backup Your Data**: Keep backups of both `investments_username.db.encrypted` and `db_metadata.json`

See [DATABASE_ENCRYPTION.md](DATABASE_ENCRYPTION.md) for comprehensive security documentation.

## Database Schema

The app uses **encrypted SQLite databases** (SQLCipher) with AES-256 encryption. Each user gets their own encrypted database file: `investments_username.db.encrypted`

### Tables

#### `accounts`
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| name | TEXT | Account name (unique) |
| type | TEXT | Account type (401k, IRA, etc.) |

#### `holdings`
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| account_id | INTEGER | Foreign key to accounts |
| ticker | TEXT | Stock symbol or asset name |
| quantity | REAL | Number of shares/units |
| cost_basis | REAL | Average purchase price |
| current_price | REAL | Current market price |
| asset_type | TEXT | Stock, IntlStock, ETF, Crypto, Bond, Cash, Other |

#### `net_worth_snapshots`
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| snapshot_date | TEXT | ISO timestamp |
| total_value | REAL | Total portfolio value |
| Stock | REAL | U.S. stocks value |
| IntlStock | REAL | International stocks value |
| ETF | REAL | ETFs value |
| Crypto | REAL | Cryptocurrency value |
| Bond | REAL | Bonds value |
| Cash | REAL | Cash value |
| Other | REAL | Other assets value |

### Encryption Details

- **Algorithm**: AES-256 (SQLCipher 4.x)
- **Key Derivation**: PBKDF2-HMAC-SHA256 (100,000 iterations)
- **Salt Storage**: `db_metadata.json` (one unique salt per user)
- **Database Files**: `investments_username.db.encrypted`

## Usage Guide

1. **Create Accounts First** - Go to "Manage Accounts" and create your investment accounts
2. **Add Holdings** - Navigate to "Add Holdings" to enter your stocks, crypto, etc.
3. **View Dashboard** - See your portfolio overview with charts and KPIs
4. **Manage Data** - Use "View Data" to filter, search, or delete holdings

## Browser Scraper (Human-in-the-Loop)

Scrape holdings directly from your brokerage website without using Plaid.

### How It Works

1. Run the scraper from your terminal:
   ```bash
   python scraper.py
   ```

2. A browser window opens and navigates to your brokerage

3. **You log in manually** (handles MFA/2FA prompts yourself)

4. Navigate to the holdings/positions page

5. Press Enter in the terminal when ready

6. The scraper extracts your holdings and saves to the database

### Finding CSS Selectors

To set up a new brokerage, you need to find the CSS selectors for the holdings table:

```bash
python scraper.py --finder
```

**Steps to find selectors:**
1. Open your brokerage in the browser that launches
2. Log in and go to your holdings page
3. Right-click on the holdings table → **Inspect**
4. Find the `<table>` or `<tr>` elements containing your data
5. Note the CSS selector (e.g., `table.positions tbody tr`)

**Common selectors:**
- `table tbody tr` - Basic table rows
- `table.holdings-table tr` - Table with class
- `div[data-testid='positions'] tr` - React-style testid
- `.portfolio-grid tbody tr` - Class-based selector

### Adding Your Brokerage

Edit `scraper.py` and add your config to `EXAMPLE_CONFIGS`:

```python
"my_broker": ScraperConfig(
    name="My Broker",
    url="https://mybroker.com/portfolio",
    table_selector="table.holdings tbody tr",
    ticker_column=0,      # Column index for ticker
    quantity_column=2,    # Column index for quantity
    price_column=3,       # Column index for price
    value_column=4,       # Column index for total value
    skip_header_rows=1,   # Header rows to skip
    account_name="My Broker Account"
),
```

## File Structure

```
InvestTrack/
├── app.py                              # Main Streamlit application (UI)
├── auth.py                             # Custom authentication module
├── db.py                               # Database operations (encrypted)
├── encryption.py                       # Encryption utilities (PBKDF2, salt management)
├── migration.py                        # Database migration (plaintext → encrypted)
├── scraper.py                          # Browser scraper module (Playwright)
├── test_encryption.py                  # Unit tests for encryption
├── test_migration.py                   # Integration tests for migration
├── requirements.txt                    # Python dependencies
├── README.md                           # This file
├── DATABASE_ENCRYPTION.md              # Comprehensive encryption documentation
│
├── investments.db                      # Legacy plaintext database (backup)
├── investments_backup_*.db             # Timestamped backups (auto-created)
├── investments_username.db.encrypted   # Encrypted user database (per-user)
└── db_metadata.json                    # Encryption salts (600 permissions)
```

### Key Files

- **encryption.py**: Key derivation (PBKDF2), salt management, validation
- **migration.py**: Automatic migration from plaintext to encrypted databases
- **auth.py**: Custom login form that captures password for encryption
- **db_metadata.json**: Stores unique encryption salts for each user (restricted permissions)

## Testing

Run the test suite to verify encryption and migration:

```bash
# Activate virtual environment
source venv/bin/activate

# Run encryption tests
pytest test_encryption.py -v

# Run migration tests
pytest test_migration.py -v

# Run all tests
pytest -v
```

### Test Coverage

- **Encryption Tests**: Key derivation, salt management, determinism, uniqueness
- **Migration Tests**: Data preservation, row count verification, encryption validation
- **Integration Tests**: Full migration workflow, backup creation, error handling

## Security Architecture

### Encryption Stack

```
User Password
    ↓
PBKDF2-HMAC-SHA256 (100,000 iterations)
    ↓
256-bit Encryption Key
    ↓
SQLCipher AES-256
    ↓
Encrypted Database File
```

### Key Features

- **No Plaintext Storage**: Passwords never stored, only bcrypt hashes
- **Unique Salts**: Each user has cryptographically secure random salt
- **Memory Protection**: Encryption keys cleared on logout
- **File Permissions**: Metadata file restricted to owner-only (600)
- **Automatic Backups**: All migrations create timestamped backups

### Threat Model

**Protected Against**:
- ✅ Database file theft (data is encrypted)
- ✅ Memory dumps after logout (keys cleared)
- ✅ Unauthorized access (per-user encryption)
- ✅ Rainbow table attacks (unique salts)
- ✅ Brute force attacks (100,000 PBKDF2 iterations)

**Not Protected Against**:
- ❌ Keyloggers (captures password as you type)
- ❌ Compromised system with malware
- ❌ Physical access while logged in
- ❌ Weak passwords (use strong passwords!)

### Best Practices

1. **Use a strong password** (12+ characters, mix of types)
2. **Store password in a password manager** (1Password, Bitwarden, etc.)
3. **Enable full-disk encryption** on your computer (FileVault, BitLocker)
4. **Backup regularly** (both `.encrypted` file and `db_metadata.json`)
5. **Never share your password** or encrypted database together
6. **Keep backups offline** (external drive, not just cloud)

See [DATABASE_ENCRYPTION.md](DATABASE_ENCRYPTION.md) for complete security documentation.

## Troubleshooting

### "Cannot decrypt database" Error

**Cause**: Wrong password or corrupted database/metadata

**Solutions**:
1. Double-check password (try logging in again)
2. Restore from backup if available
3. Check that `db_metadata.json` exists and is readable

### SQLCipher Installation Issues

**macOS**: Make sure Homebrew SQLCipher is installed:
```bash
brew install sqlcipher
```

**Linux**: Install development libraries:
```bash
sudo apt-get install libsqlcipher-dev
```

### Migration Failed

**What to do**:
- Your original database is safe (not modified)
- Check error message for specific issue
- Verify disk space is available
- Try logging in again (migration will retry)

## License

MIT License - Feel free to use and modify for personal use.
