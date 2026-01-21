"""
Scraper module for InvestTrack - Human-in-the-Loop Browser Automation
Uses Playwright to scrape holdings from brokerage websites with manual login support.
"""

import re
import sys
from dataclasses import dataclass
from typing import Optional
from playwright.sync_api import sync_playwright, Page, Browser
import pandas as pd
import db
from bs4 import BeautifulSoup


@dataclass
class ScraperConfig:
    """Configuration for a brokerage scraper."""
    name: str
    url: str
    table_selector: str
    ticker_column: int = 0      # Column index for ticker/symbol
    quantity_column: int = 1    # Column index for quantity/shares
    price_column: int = 2       # Column index for current price
    value_column: int = 3       # Column index for total value
    skip_header_rows: int = 1   # Number of header rows to skip
    account_name: str = ""      # Account name in database


# ============== Example Configurations ==============
# You'll need to inspect your actual brokerage site to find the correct selectors

EXAMPLE_CONFIGS = {
    
    # Add your actual brokerage configs here:
     "fidelity": ScraperConfig(
         name="Fidelity",
         url="https://digital.fidelity.com/ftgw/digital/portfolio/positions",
         table_selector="table.posweb-grid tbody tr",
         ticker_column=0,
         quantity_column=2,
         price_column=3,
         value_column=4,
         skip_header_rows=0,
         account_name="Fidelity 401k"
     )
}


class HoldingsScraper:
    """Human-in-the-loop browser scraper for brokerage holdings."""
    
    def __init__(self, headless: bool = False, slow_mo: int = 0):
        """
        Initialize the scraper.
        
        Args:
            headless: Run browser in headless mode (False = visible browser)
            slow_mo: Slow down operations by this many milliseconds (useful for debugging)
        """
        self.headless = headless
        self.slow_mo = slow_mo
        self.browser: Optional[Browser] = None
        self.page: Optional[Page] = None
    
    def launch_browser(self) -> Page:
        """Launch browser and return the page object."""
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(
            headless=self.headless,
            slow_mo=self.slow_mo
        )
        # Create context with a realistic viewport
        context = self.browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        self.page = context.new_page()
        return self.page
    
    def close_browser(self):
        """Clean up browser resources."""
        if self.browser:
            self.browser.close()
        if hasattr(self, 'playwright'):
            self.playwright.stop()
    
    def wait_for_user_login(self, message: str = None):
        """
        Pause and wait for user to complete manual login.
        
        Args:
            message: Custom message to display
        """
        if message is None:
            message = (
                "\n" + "=" * 60 + "\n"
                "🔐 MANUAL LOGIN REQUIRED\n"
                "=" * 60 + "\n"
                "1. Complete the login process in the browser\n"
                "2. Handle any MFA/2FA prompts\n"
                "3. Navigate to the holdings/positions page\n"
                "4. Make sure the holdings table is visible\n"
                "\n"
                "Press ENTER here when ready to scrape...\n"
                "=" * 60
            )
        print(message)
        input()
    
    def scrape_holdings(
        self, 
        config: ScraperConfig,
        auto_navigate: bool = True
    ) -> pd.DataFrame:
        """
        Scrape holdings from a brokerage website.
        
        Args:
            config: ScraperConfig with URL and selector info
            auto_navigate: Whether to navigate to the URL automatically
            
        Returns:
            DataFrame with columns: ticker, quantity, price, value
        """
        try:
            page = self.launch_browser()
            
            print(f"\n🌐 Launching browser for: {config.name}")
            
            if auto_navigate:
                print(f"📍 Navigating to: {config.url}")
                page.goto(config.url, wait_until="domcontentloaded")
            
            # Wait for user to log in manually
            self.wait_for_user_login()
            
            print("🔍 Scraping holdings table...")
            
            # Wait for table to be present
            page.wait_for_selector(config.table_selector, timeout=10000)
            
            # Get all rows matching the selector
            rows = page.query_selector_all(config.table_selector)
            
            holdings = []
            
            for i, row in enumerate(rows):
                if i < config.skip_header_rows:
                    continue
                
                cells = row.query_selector_all("td")
                
                if len(cells) <= max(config.ticker_column, config.quantity_column, 
                                     config.price_column, config.value_column):
                    continue  # Skip rows with insufficient columns
                
                try:
                    ticker = self._clean_text(cells[config.ticker_column].inner_text())
                    quantity = self._parse_number(cells[config.quantity_column].inner_text())
                    price = self._parse_number(cells[config.price_column].inner_text())
                    value = self._parse_number(cells[config.value_column].inner_text())
                    
                    # Skip invalid rows
                    if not ticker or quantity is None:
                        continue
                    
                    holdings.append({
                        "ticker": ticker.upper(),
                        "quantity": quantity,
                        "price": price or 0,
                        "value": value or (quantity * (price or 0))
                    })
                    
                except Exception as e:
                    print(f"  ⚠️ Skipping row {i}: {e}")
                    continue
            
            print(f"✅ Found {len(holdings)} holdings")
            
            return pd.DataFrame(holdings)
            
        finally:
            self.close_browser()
    
    def scrape_fidelity_holdings(self) -> pd.DataFrame:
        """
        Specialized scraper for Fidelity's AG Grid-based positions page.
        Uses BeautifulSoup to parse the complex grid structure.

        Returns:
            DataFrame with columns: account_name, account_number, ticker, quantity, price, value
        """
        try:
            page = self.launch_browser()

            print(f"\n🌐 Launching browser for: Fidelity")
            print(f"📍 Navigating to: https://digital.fidelity.com/ftgw/digital/portfolio/positions")
            page.goto("https://digital.fidelity.com/ftgw/digital/portfolio/positions", wait_until="domcontentloaded")

            # Wait for user to log in manually
            self.wait_for_user_login()

            print("🔍 Scraping Fidelity holdings from AG Grid...")

            # Wait for the AG Grid to load
            page.wait_for_selector(".ag-pinned-left-cols-container", timeout=30000)
            page.wait_for_selector(".ag-center-cols-container", timeout=30000)

            # Give the grid time to fully render
            page.wait_for_timeout(2000)

            # Get the full page HTML
            html_content = page.content()

            # Parse with BeautifulSoup
            soup = BeautifulSoup(html_content, 'html.parser')

            # Find the grid containers
            left_container = soup.find('div', class_='ag-pinned-left-cols-container')
            center_container = soup.find('div', class_='ag-center-cols-container')

            if not left_container or not center_container:
                print("❌ Could not find AG Grid containers")
                return pd.DataFrame()

            # Get all rows from both containers
            left_rows = left_container.find_all('div', {'role': 'row'})
            center_rows = center_container.find_all('div', {'role': 'row'})

            # Create a mapping of row-id to center row data
            center_data = {}
            for row in center_rows:
                row_id = row.get('row-id')
                if row_id:
                    center_data[row_id] = row

            holdings = []
            current_account = None

            for row in left_rows:
                row_id = row.get('row-id')
                row_classes = row.get('class', [])

                # Check if this is an account row
                if 'posweb-row-account' in row_classes:
                    account_header = row.find('h3', class_='posweb-cell-account')
                    if account_header:
                        account_name = account_header.find('span', class_='posweb-cell-account_primary')
                        account_number = account_header.find('span', class_='posweb-cell-account_secondary')

                        if account_name and account_number:
                            current_account = {
                                'name': account_name.text.strip(),
                                'number': account_number.text.strip()
                            }
                    continue

                # Check if this is a position row
                if (current_account and
                    'posweb-row-position' in row_classes and
                    'posweb-row-total' not in row_classes and
                    'posweb-row-grand_total' not in row_classes):

                    # Extract symbol
                    symbol_button = row.find('button', class_='posweb-cell-symbol-name')
                    if not symbol_button:
                        continue

                    symbol_span = symbol_button.find('span')
                    if not symbol_span:
                        continue

                    symbol = symbol_span.text.strip()

                    # Get corresponding center row data
                    last_price = None
                    current_value = None

                    if row_id and row_id in center_data:
                        center_row = center_data[row_id]

                        # Extract last price
                        last_price_cell = center_row.find('div', {'col-id': 'lstPrc'})
                        if last_price_cell:
                            price_span = last_price_cell.find('span', class_='ag-cell-value')
                            if price_span:
                                last_price = self._parse_number(price_span.text.strip())

                        # Extract current value
                        current_value_cell = center_row.find('div', {'col-id': 'curVal'})
                        if current_value_cell:
                            value_span = current_value_cell.find('span', class_='ag-cell-value')
                            if value_span:
                                current_value = self._parse_number(value_span.text.strip())

                    # Calculate quantity if we have both price and value
                    quantity = None
                    if current_value and last_price and last_price > 0:
                        quantity = current_value / last_price

                    holdings.append({
                        'account_name': current_account['name'],
                        'account_number': current_account['number'],
                        'ticker': symbol.upper(),
                        'quantity': quantity,
                        'price': last_price,
                        'value': current_value
                    })

            print(f"✅ Found {len(holdings)} holdings across all accounts")

            return pd.DataFrame(holdings)

        finally:
            self.close_browser()

    def scrape_vanguard_holdings(self) -> pd.DataFrame:
        """
        Specialized scraper for Vanguard's balance-by-date page.
        Uses BeautifulSoup to parse holdings using data-testid attributes.
        Supports multiple sub-accounts.

        Returns:
            DataFrame with columns: account_name, account_number, ticker, quantity, price, value
        """
        try:
            page = self.launch_browser()

            print(f"\n🌐 Launching browser for: Vanguard")
            print(f"📍 Navigating to: https://balance-by-date.web.vanguard.com/by-date")
            page.goto("https://balance-by-date.web.vanguard.com/by-date", wait_until="domcontentloaded")

            # Wait for user to log in manually
            self.wait_for_user_login()

            print("🔍 Scraping Vanguard holdings...")

            # Wait for ticker elements to load
            page.wait_for_selector('[data-testid="byd-ticker"]', timeout=30000)

            # Give the page time to fully render
            page.wait_for_timeout(2000)

            # Get the full page HTML
            html_content = page.content()

            # Parse with BeautifulSoup
            soup = BeautifulSoup(html_content, 'html.parser')

            all_holdings = []

            # Find all account headers (c11n-accordion__heading)
            account_headers = soup.find_all('span', class_='c11n-accordion__heading')

            print(f"  Found {len(account_headers)} account(s)")

            # If we have account headers, process by account
            if account_headers:
                # Each account is in its own c11n-accordion element
                # Find all accordion elements (one per account)
                account_accordions = soup.find_all('c11n-accordion', class_='c11n-accordion')

                print(f"  Found {len(account_accordions)} accordion containers (accounts)")

                # Process each accordion as a separate account
                for i, accordion in enumerate(account_accordions):
                    # Find the header within this specific accordion
                    header_elem = accordion.find('span', class_='c11n-accordion__heading')

                    if not header_elem:
                        continue

                    # Extract account info from header text
                    header_text = header_elem.get_text(strip=True)
                    # Parse format: "Name — Account Type — Account Number"
                    parts = [p.strip() for p in header_text.split('—')]

                    account_name = parts[1] if len(parts) > 1 else header_text
                    account_number = parts[2].replace('*', '') if len(parts) > 2 else ''

                    # Find all tickers within THIS specific accordion only
                    # Avoid getting tickers from nested accordions
                    section_tickers = []

                    # Get all tickers in this accordion
                    all_tickers_in_accordion = accordion.find_all(attrs={'data-testid': 'byd-ticker'})

                    # Filter out tickers that belong to nested accordions (if any)
                    for ticker_elem in all_tickers_in_accordion:
                        # Check if this ticker is within a nested accordion
                        parent_accordion = ticker_elem.find_parent('c11n-accordion', class_='c11n-accordion')
                        if parent_accordion == accordion:
                            # This ticker belongs to the current accordion, not a nested one
                            section_tickers.append(ticker_elem)

                    print(f"  Processing {account_name}: {len(section_tickers)} tickers")

                    for ticker_elem in section_tickers:
                            ticker = ticker_elem.get_text(strip=True)

                            # Try to find the parent row/container
                            parent = ticker_elem.find_parent('tr')
                            if not parent:
                                parent = ticker_elem.find_parent('div', class_=re.compile(r'.*row.*|.*item.*'))

                            if not parent:
                                # Try to find siblings with data-testid attributes
                                parent = ticker_elem.find_parent()
                                while parent and parent.name != 'body':
                                    testid_elements = parent.find_all(attrs={'data-testid': True})
                                    if len(testid_elements) > 1:
                                        break
                                    parent = parent.find_parent()

                            # Extract shares, price and value from testid elements
                            shares = None
                            price = None
                            value = None

                            if parent:
                                shares_elem = parent.find(attrs={'data-testid': re.compile(r'.*share.*', re.I)})
                                price_elem = parent.find(attrs={'data-testid': re.compile(r'.*price.*', re.I)})
                                value_elem = parent.find(attrs={'data-testid': re.compile(r'.*value.*|.*balance.*', re.I)})

                                if shares_elem:
                                    shares = self._parse_number(shares_elem.get_text(strip=True))
                                if price_elem:
                                    price = self._parse_number(price_elem.get_text(strip=True))
                                if value_elem:
                                    value = self._parse_number(value_elem.get_text(strip=True))

                            all_holdings.append({
                                'account_name': account_name,
                                'account_number': account_number,
                                'ticker': ticker.upper(),
                                'quantity': shares,
                                'price': price,
                                'value': value
                            })
            else:
                # Fallback: no account headers found, treat as single account
                ticker_elements = soup.find_all(attrs={'data-testid': 'byd-ticker'})

                for ticker_elem in ticker_elements:
                    ticker = ticker_elem.get_text(strip=True)

                    parent = ticker_elem.find_parent('tr')
                    if not parent:
                        parent = ticker_elem.find_parent('div', class_=re.compile(r'.*row.*|.*item.*'))

                    if not parent:
                        parent = ticker_elem.find_parent()
                        while parent and parent.name != 'body':
                            testid_elements = parent.find_all(attrs={'data-testid': True})
                            if len(testid_elements) > 1:
                                break
                            parent = parent.find_parent()

                    shares = None
                    price = None
                    value = None

                    if parent:
                        shares_elem = parent.find(attrs={'data-testid': re.compile(r'.*share.*', re.I)})
                        price_elem = parent.find(attrs={'data-testid': re.compile(r'.*price.*', re.I)})
                        value_elem = parent.find(attrs={'data-testid': re.compile(r'.*value.*|.*balance.*', re.I)})

                        if shares_elem:
                            shares = self._parse_number(shares_elem.get_text(strip=True))
                        if price_elem:
                            price = self._parse_number(price_elem.get_text(strip=True))
                        if value_elem:
                            value = self._parse_number(value_elem.get_text(strip=True))

                    all_holdings.append({
                        'account_name': 'Vanguard',
                        'account_number': '',
                        'ticker': ticker.upper(),
                        'quantity': shares,
                        'price': price,
                        'value': value
                    })

            print(f"✅ Found {len(all_holdings)} holdings across all accounts")

            return pd.DataFrame(all_holdings)

        finally:
            self.close_browser()

    def scrape_with_custom_selector(
        self,
        url: str,
        row_selector: str,
        cell_selector: str = "td",
        column_mapping: dict = None
    ) -> pd.DataFrame:
        """
        Flexible scraping with custom selectors.
        
        Args:
            url: URL to navigate to
            row_selector: CSS selector for table rows
            cell_selector: CSS selector for cells within rows
            column_mapping: Dict mapping column names to indices
                           e.g., {"ticker": 0, "quantity": 1, "price": 2}
        
        Returns:
            DataFrame with scraped data
        """
        if column_mapping is None:
            column_mapping = {"ticker": 0, "quantity": 1, "price": 2, "value": 3}
        
        try:
            page = self.launch_browser()
            
            print(f"\n🌐 Navigating to: {url}")
            page.goto(url, wait_until="domcontentloaded")
            
            self.wait_for_user_login()
            
            print("🔍 Scraping with custom selectors...")
            
            page.wait_for_selector(row_selector, timeout=10000)
            rows = page.query_selector_all(row_selector)
            
            data = []
            
            for row in rows:
                cells = row.query_selector_all(cell_selector)
                row_data = {}
                
                for col_name, col_idx in column_mapping.items():
                    if col_idx < len(cells):
                        text = self._clean_text(cells[col_idx].inner_text())
                        if col_name in ["quantity", "price", "value"]:
                            row_data[col_name] = self._parse_number(text)
                        else:
                            row_data[col_name] = text
                
                if row_data.get("ticker"):
                    data.append(row_data)
            
            print(f"✅ Found {len(data)} rows")
            return pd.DataFrame(data)
            
        finally:
            self.close_browser()
    
    def interactive_element_finder(self, url: str):
        """
        Launch browser and help user find the right CSS selectors.
        Useful for setting up a new brokerage.
        """
        try:
            page = self.launch_browser()
            
            print(f"\n🔍 INTERACTIVE ELEMENT FINDER")
            print(f"📍 Navigating to: {url}")
            page.goto(url, wait_until="domcontentloaded")
            
            print("\n" + "=" * 60)
            print("INSTRUCTIONS:")
            print("=" * 60)
            print("1. Log in to your account")
            print("2. Navigate to the holdings/positions page")
            print("3. Open browser DevTools (F12 or right-click → Inspect)")
            print("4. Use the element selector (🔍 icon) to find the table")
            print("5. Note the CSS selector for table rows")
            print("\nCommon selectors to try:")
            print("  - table tbody tr")
            print("  - table.holdings tr")
            print("  - div[data-testid='positions'] tr")
            print("  - .portfolio-table tbody tr")
            print("=" * 60)
            
            self.wait_for_user_login(
                "\nPress ENTER when you've found the selector (browser will close)..."
            )
            
        finally:
            self.close_browser()
    
    @staticmethod
    def _clean_text(text: str) -> str:
        """Clean extracted text."""
        if not text:
            return ""
        # Remove extra whitespace and common prefixes
        text = re.sub(r'\s+', ' ', text).strip()
        return text
    
    @staticmethod
    def _parse_number(text: str) -> Optional[float]:
        """Parse a number from text, handling currency symbols and commas."""
        if not text:
            return None
        # Remove currency symbols, commas, parentheses (negative)
        cleaned = re.sub(r'[$€£¥,\s]', '', text)
        # Handle parentheses as negative
        if cleaned.startswith('(') and cleaned.endswith(')'):
            cleaned = '-' + cleaned[1:-1]
        try:
            return float(cleaned)
        except ValueError:
            return None


def upsert_scraped_holdings(
    df: pd.DataFrame, 
    account_name: str,
    asset_type: str = "Stock"
) -> tuple[int, int, int]:
    """
    Upsert scraped holdings into the database.
    
    Logic:
    - If ticker exists in account: Update quantity and price
    - If ticker doesn't exist: Insert new holding
    
    Args:
        df: DataFrame with columns: ticker, quantity, price, value
        account_name: Name of the account to update
        asset_type: Default asset type for new holdings
        
    Returns:
        Tuple of (inserted, updated, skipped)
    """
    # Ensure account exists
    account_id = db.get_or_create_account(account_name)
    
    # Get existing holdings for this account
    existing = db.get_all_holdings()
    existing_in_account = existing[existing['account_name'] == account_name]
    existing_tickers = set(existing_in_account['ticker'].str.upper())
    
    inserted = 0
    updated = 0
    skipped = 0
    
    for _, row in df.iterrows():
        ticker = str(row.get('ticker', '')).upper().strip()
        quantity = row.get('quantity', 0)
        price = row.get('price', 0)
        
        if not ticker or quantity is None:
            skipped += 1
            continue
        
        if ticker in existing_tickers:
            # Update existing holding
            holding_row = existing_in_account[existing_in_account['ticker'] == ticker].iloc[0]
            holding_id = holding_row['id']
            
            # Keep the original cost_basis, update quantity and current_price
            db.update_holding(
                holding_id=int(holding_id),
                account_id=account_id,
                ticker=ticker,
                quantity=float(quantity),
                cost_basis=float(holding_row['cost_basis']),  # Preserve original
                current_price=float(price) if price else float(holding_row['current_price']),
                asset_type=holding_row['asset_type']
            )
            updated += 1
        else:
            # Insert new holding
            db.add_holding(
                account_id=account_id,
                ticker=ticker,
                quantity=float(quantity),
                cost_basis=float(price) if price else 0,  # Use current price as cost basis for new
                current_price=float(price) if price else 0,
                asset_type=asset_type
            )
            inserted += 1
    
    return inserted, updated, skipped


def run_interactive_scrape():
    """Interactive CLI for running the scraper."""
    print("\n" + "=" * 60)
    print("📊 INVESTTRACK - HOLDINGS SCRAPER")
    print("=" * 60)

    # Show available configs
    print("\nAvailable configurations:")
    print(f"  1. Fidelity (Specialized AG Grid Parser)")
    print(f"  2. Vanguard (Specialized Balance-by-Date Parser)")
    configs = list(EXAMPLE_CONFIGS.keys())
    for i, key in enumerate(configs, 1):
        config = EXAMPLE_CONFIGS[key]
        if key != "fidelity":  # Skip old fidelity config since we have specialized version
            print(f"  {i+2}. {config.name} ({key})")
    print(f"  {len(configs) + 3}. Custom URL/Selector")
    print(f"  {len(configs) + 4}. Interactive Element Finder (help me find selectors)")

    choice = input("\nSelect option: ").strip()
    
    scraper = HoldingsScraper(headless=False)

    try:
        choice_num = int(choice)

        if choice_num == 1:
            # Specialized Fidelity scraper
            df = scraper.scrape_fidelity_holdings()

            if df.empty:
                print("\n❌ No holdings found.")
                return

            # Display results grouped by account
            print("\n" + "=" * 80)
            print("SCRAPED HOLDINGS:")
            print("=" * 80)

            for account_name in df['account_name'].unique():
                account_df = df[df['account_name'] == account_name]
                account_num = account_df.iloc[0]['account_number']
                print(f"\n{account_name} ({account_num})")
                print("-" * 80)
                display_df = account_df[['ticker', 'quantity', 'price', 'value']].copy()
                print(display_df.to_string(index=False))

            print("=" * 80)

            # Process each account separately for database storage
            save = input("\nSave to database? (y/N): ").strip().lower()

            if save == 'y':
                total_inserted = 0
                total_updated = 0
                total_skipped = 0

                for account_name in df['account_name'].unique():
                    account_df = df[df['account_name'] == account_name]
                    account_num = account_df.iloc[0]['account_number']

                    # Use account name + number for database
                    db_account_name = f"{account_name} ({account_num})"

                    inserted, updated, skipped = upsert_scraped_holdings(
                        account_df[['ticker', 'quantity', 'price', 'value']],
                        db_account_name
                    )
                    total_inserted += inserted
                    total_updated += updated
                    total_skipped += skipped
                    print(f"  {db_account_name}: +{inserted} updated:{updated} skipped:{skipped}")

                print(f"\n✅ Database updated!")
                print(f"   Total Inserted: {total_inserted}")
                print(f"   Total Updated: {total_updated}")
                print(f"   Total Skipped: {total_skipped}")
            else:
                print("\n❌ Not saved to database.")

            return

        elif choice_num == 2:
            # Specialized Vanguard scraper
            df = scraper.scrape_vanguard_holdings()

            if df.empty:
                print("\n❌ No holdings found.")
                return

            # Display results grouped by account
            print("\n" + "=" * 80)
            print("SCRAPED HOLDINGS:")
            print("=" * 80)

            if 'account_number' in df.columns:
                # Multi-account display
                for account_num in df['account_number'].unique():
                    account_df = df[df['account_number'] == account_num]
                    account_name = account_df.iloc[0]['account_name']
                    print(f"\n{account_name} ({account_num})")
                    print("-" * 80)
                    display_df = account_df[['ticker', 'quantity', 'price', 'value']].copy()
                    print(display_df.to_string(index=False))
            else:
                # Single account display
                print(df.to_string(index=False))

            print("=" * 80)

            # Save to database
            save = input("\nSave to database? (y/N): ").strip().lower()

            if save == 'y':
                if 'account_number' in df.columns:
                    # Process each account separately for database storage
                    total_inserted = 0
                    total_updated = 0
                    total_skipped = 0

                    for account_num in df['account_number'].unique():
                        account_df = df[df['account_number'] == account_num]
                        account_name = account_df.iloc[0]['account_name']

                        # Use account name + number for database
                        db_account_name = f"{account_name} ({account_num})" if account_num else account_name

                        inserted, updated, skipped = upsert_scraped_holdings(
                            account_df[['ticker', 'quantity', 'price', 'value']],
                            db_account_name
                        )
                        total_inserted += inserted
                        total_updated += updated
                        total_skipped += skipped
                        print(f"  {db_account_name}: +{inserted} updated:{updated} skipped:{skipped}")

                    print(f"\n✅ Database updated!")
                    print(f"   Total Inserted: {total_inserted}")
                    print(f"   Total Updated: {total_updated}")
                    print(f"   Total Skipped: {total_skipped}")
                else:
                    # Single account
                    account_name = input("\nEnter account name for database [Vanguard]: ").strip() or "Vanguard"
                    inserted, updated, skipped = upsert_scraped_holdings(
                        df[['ticker', 'quantity', 'price', 'value']],
                        account_name
                    )
                    print(f"\n✅ Database updated!")
                    print(f"   Inserted: {inserted}")
                    print(f"   Updated: {updated}")
                    print(f"   Skipped: {skipped}")
            else:
                print("\n❌ Not saved to database.")

            return

        elif choice_num == len(configs) + 4:
            # Interactive finder
            url = input("Enter URL: ").strip()
            scraper.interactive_element_finder(url)
            return

        elif choice_num == len(configs) + 3:
            # Custom scrape
            url = input("Enter URL: ").strip()
            row_selector = input("Enter row selector (e.g., 'table tbody tr'): ").strip()
            account_name = input("Enter account name for database: ").strip() or "Scraped Account"

            print("\nColumn indices (0-based):")
            ticker_col = int(input("  Ticker column index [0]: ").strip() or "0")
            qty_col = int(input("  Quantity column index [1]: ").strip() or "1")
            price_col = int(input("  Price column index [2]: ").strip() or "2")

            config = ScraperConfig(
                name="Custom",
                url=url,
                table_selector=row_selector,
                ticker_column=ticker_col,
                quantity_column=qty_col,
                price_column=price_col,
                value_column=price_col,  # Use price column for value if not specified
                skip_header_rows=0,
                account_name=account_name
            )

        elif 3 <= choice_num <= len(configs) + 2:
            # Use predefined config (adjusted for new numbering)
            config_key = configs[choice_num - 3]
            if config_key == "fidelity":
                # Redirect to specialized Fidelity scraper
                print("Note: Using specialized Fidelity AG Grid parser")
                df = scraper.scrape_fidelity_holdings()
                return

            config = EXAMPLE_CONFIGS[config_key]

            # Allow overriding account name
            override = input(f"Account name [{config.account_name}]: ").strip()
            if override:
                config.account_name = override

        else:
            print("Invalid choice.")
            return

        # Run the scrape (for non-Fidelity configs)
        df = scraper.scrape_holdings(config)
        
        if df.empty:
            print("\n❌ No holdings found. Check your selectors.")
            return
        
        # Display results
        print("\n" + "=" * 60)
        print("SCRAPED HOLDINGS:")
        print("=" * 60)
        print(df.to_string(index=False))
        print("=" * 60)
        
        # Confirm before saving
        save = input("\nSave to database? (y/N): ").strip().lower()
        
        if save == 'y':
            inserted, updated, skipped = upsert_scraped_holdings(
                df, 
                config.account_name
            )
            print(f"\n✅ Database updated!")
            print(f"   Inserted: {inserted}")
            print(f"   Updated: {updated}")
            print(f"   Skipped: {skipped}")
        else:
            print("\n❌ Not saved to database.")
    
    except ValueError:
        print("Invalid input.")
    except KeyboardInterrupt:
        print("\n\nCancelled.")
    except Exception as e:
        print(f"\n❌ Error: {e}")


if __name__ == "__main__":
    # Check for command line arguments
    if len(sys.argv) > 1:
        if sys.argv[1] == "--help":
            print("""
InvestTrack Holdings Scraper

Usage:
  python scraper.py              Interactive mode
  python scraper.py --help       Show this help
  python scraper.py --finder     Launch element finder tool

The scraper will:
1. Open a visible browser window
2. Navigate to your brokerage
3. Wait for you to log in manually
4. Scrape the holdings table after you press Enter
5. Save results to the database (with confirmation)
""")
        elif sys.argv[1] == "--finder":
            url = sys.argv[2] if len(sys.argv) > 2 else input("Enter URL: ").strip()
            scraper = HoldingsScraper(headless=False)
            scraper.interactive_element_finder(url)
    else:
        run_interactive_scrape()
