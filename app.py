"""
InvestTrack - Personal Investment Portfolio Tracker
A Streamlit application for tracking investments across multiple accounts.
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import yfinance as yf
import db
import auth
from migration import needs_migration, migrate_to_encrypted

# ============== Page Configuration ==============
st.set_page_config(
    page_title="InvestTrack",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ============== Authentication Configuration ==============
# User credentials configuration (bcrypt hashed passwords)
credentials = {
    'usernames': {
        'adongara': {
            'name': 'adongara',
            'password': '$2b$12$gEz5uylqqr1e/LG2KOSylOtD5IjWwq0u0Cu.8q3RoQ0Px2leYvHu6'
        }
    }
}

# Check authentication status
is_authenticated, username, name, password = auth.check_authentication()

# Show login form if not authenticated
if not is_authenticated:
    auth.login_form(credentials)
    st.stop()

# ============== Database Initialization with Encryption ==============
try:
    # Check if migration is needed
    if needs_migration(username):
        st.info("🔐 **First-time setup**: Encrypting your database...")
        st.markdown("""
        Your investment data will be encrypted with your password for security.
        This is a one-time process that creates a backup of your data.
        """)

        with st.spinner("Encrypting database..."):
            # Derive encryption key
            from encryption import get_or_create_salt, derive_encryption_key

            salt = get_or_create_salt(username)
            encryption_key = derive_encryption_key(password, salt)

            # Perform migration
            success, error_msg = migrate_to_encrypted(username, encryption_key)

            if success:
                st.success("✅ Database encrypted successfully!")
                st.info("📦 **Backup created**: Your original database has been backed up with a timestamp.")
                st.balloons()

                # Small delay to show success message
                import time
                time.sleep(2)
            else:
                st.error(f"❌ Migration failed: {error_msg}")
                st.warning("""
                **What to do:**
                - Your original database is safe and unchanged
                - Check the error message above
                - Contact support if the issue persists
                """)
                st.stop()

    # Set user's encrypted database
    db.set_user_database(username, password)

    # Initialize schema (creates tables if they don't exist)
    db.init_db()

except db.DatabaseEncryptionError as e:
    st.error(f"🔒 **Cannot decrypt database**")
    st.error(str(e))
    st.warning("""
    **Possible reasons:**
    - Your password may have been changed
    - Database file may be corrupted
    - Wrong user account

    **Your data is safe but encrypted.** If you forgot your password,
    your data cannot be recovered (this is by design for security).
    """)
    st.stop()

except Exception as e:
    st.error(f"❌ **Database initialization failed**")
    st.error(str(e))
    st.stop()

# ============== Sidebar Navigation ==============
st.sidebar.title("📈 InvestTrack")

# Welcome message and logout button
auth.render_sidebar_user_info(name)

st.sidebar.markdown("---")

page = st.sidebar.radio(
    "Navigation",
    ["🏠 Dashboard", "➕ Add Holdings", "🏦 Manage Accounts", "📋 View Data"],
    label_visibility="collapsed"
)

st.sidebar.markdown("---")

# ============== Live Price Refresh (Sidebar) ==============
st.sidebar.subheader("🔄 Live Prices")

if st.sidebar.button("🔄 Refresh Prices", use_container_width=True, help="Fetch latest prices from Yahoo Finance"):
    tickers = db.get_unique_tickers()
    
    if not tickers:
        st.sidebar.warning("No holdings to update.")
    else:
        with st.sidebar:
            with st.spinner(f"Fetching prices for {len(tickers)} tickers..."):
                updated_count = 0
                skipped_tickers = []
                
                for ticker in tickers:
                    try:
                        # Fetch current price using yfinance
                        stock = yf.Ticker(ticker)
                        # Try to get the current price from various sources
                        price = None
                        
                        # Method 1: Try fast_info (fastest)
                        try:
                            price = stock.fast_info.get('lastPrice')
                        except Exception:
                            pass
                        
                        # Method 2: Try info dict
                        if price is None or price == 0:
                            try:
                                info = stock.info
                                price = info.get('currentPrice') or info.get('regularMarketPrice')
                            except Exception:
                                pass
                        
                        # Method 3: Try history (most reliable but slower)
                        if price is None or price == 0:
                            try:
                                hist = stock.history(period="1d")
                                if not hist.empty:
                                    price = hist['Close'].iloc[-1]
                            except Exception:
                                pass
                        
                        if price and price > 0:
                            db.update_prices_by_ticker(ticker, float(price))
                            updated_count += 1
                        else:
                            skipped_tickers.append(ticker)
                    except Exception as e:
                        skipped_tickers.append(ticker)
                
                # Show results
                if updated_count > 0:
                    st.success(f"✅ Updated {updated_count} ticker(s)!")

                if skipped_tickers:
                    st.warning(f"⚠️ Skipped: {', '.join(skipped_tickers)}")

                # Create portfolio snapshot if prices were updated
                if updated_count > 0:
                    try:
                        snapshot_success = db.create_net_worth_snapshot()
                        if snapshot_success:
                            st.info("📸 Portfolio snapshot saved!")
                        else:
                            st.warning("⚠️ Could not save portfolio snapshot.")
                    except Exception as e:
                        print(f"Snapshot creation error: {e}")

                # Force page refresh to update charts
                st.rerun()

st.sidebar.caption("Updates stock prices via Yahoo Finance. Crypto and custom tickers may be skipped.")

st.sidebar.markdown("---")

# ============== CSV Import (Sidebar) ==============
st.sidebar.subheader("📥 Bulk Import")

uploaded_file = st.sidebar.file_uploader(
    "Upload CSV",
    type=['csv'],
    help="CSV with columns: account_name, ticker, quantity, cost_basis",
    label_visibility="collapsed"
)

if uploaded_file is not None:
    try:
        # Parse CSV
        csv_df = pd.read_csv(uploaded_file)
        
        # Validate required columns
        required_cols = ['account_name', 'ticker', 'quantity', 'cost_basis']
        missing_cols = [col for col in required_cols if col not in csv_df.columns]
        
        if missing_cols:
            st.sidebar.error(f"❌ Missing columns: {', '.join(missing_cols)}")
        else:
            # Show preview
            st.sidebar.markdown(f"**Preview:** {len(csv_df)} rows")
            st.sidebar.dataframe(csv_df.head(5), use_container_width=True, hide_index=True)
            
            if st.sidebar.button("📥 Import Holdings", use_container_width=True):
                with st.sidebar:
                    with st.spinner("Importing holdings..."):
                        holdings_to_insert = []
                        accounts_created = set()
                        
                        for _, row in csv_df.iterrows():
                            # Get or create account
                            account_name = str(row['account_name']).strip()
                            account_id = db.get_or_create_account(account_name)
                            
                            if account_name not in db.get_account_names():
                                accounts_created.add(account_name)
                            
                            # Prepare holding data
                            holding = {
                                'account_id': account_id,
                                'ticker': str(row['ticker']).strip(),
                                'quantity': float(row['quantity']),
                                'cost_basis': float(row['cost_basis']),
                                'current_price': float(row.get('current_price', row['cost_basis'])),
                                'asset_type': str(row.get('asset_type', 'Stock')).strip()
                            }
                            holdings_to_insert.append(holding)
                        
                        # Bulk insert
                        success, failed = db.bulk_insert_holdings(holdings_to_insert)
                        
                        # Show results
                        if success > 0:
                            st.success(f"✅ Imported {success} holding(s)!")
                        if failed > 0:
                            st.warning(f"⚠️ Failed to import {failed} row(s).")
                        if accounts_created:
                            st.info(f"📁 Created accounts: {', '.join(accounts_created)}")
                        
                        st.rerun()
                        
    except Exception as e:
        st.sidebar.error(f"❌ Error reading CSV: {str(e)}")

with st.sidebar.expander("📋 CSV Format"):
    st.markdown("""
    **Required columns:**
    - `account_name` - Account name (created if missing)
    - `ticker` - Stock symbol (e.g., AAPL)
    - `quantity` - Number of shares
    - `cost_basis` - Price per share

    **Optional columns:**
    - `current_price` - Current price (defaults to cost_basis)
    - `asset_type` - Stock, IntlStock, ETF, Crypto, etc. (defaults to Stock)
    """)

st.sidebar.markdown("---")

# ============== Browser Scraper (Sidebar) ==============
st.sidebar.subheader("🌐 Browser Scraper")

with st.sidebar.expander("ℹ️ How to Scrape"):
    st.markdown("""
    **Scrape holdings directly from your brokerage website!**
    
    Due to browser automation requirements, run the scraper from your terminal:
    
    ```bash
    python scraper.py
    ```
    
    **How it works:**
    1. A browser window opens
    2. Navigate to your brokerage & log in
    3. Handle any 2FA/MFA prompts
    4. Press Enter when on the holdings page
    5. Data is scraped and saved to the database
    
    **First time setup:**
    ```bash
    pip install playwright
    playwright install chromium
    ```
    
    **Find CSS selectors:**
    ```bash
    python scraper.py --finder
    ```
    
    After scraping, click **Refresh** below to see updated data.
    """)

if st.sidebar.button("🔄 Refresh Data", use_container_width=True, key="refresh_after_scrape"):
    st.rerun()

st.sidebar.markdown("---")
st.sidebar.caption("💡 Tip: Add accounts first, then add your holdings to track your portfolio.")


# ============== Helper Functions ==============
def format_currency(value: float) -> str:
    """Format a number as currency."""
    if value >= 0:
        return f"${value:,.2f}"
    return f"-${abs(value):,.2f}"


def format_percent(value: float) -> str:
    """Format a number as percentage."""
    return f"{value:+.2f}%"


def create_empty_state_message(message: str) -> None:
    """Display a friendly empty state message."""
    st.info(f"📭 {message}")


def render_net_worth_timeline():
    """Render the net worth timeline chart showing portfolio value over time."""
    st.subheader("📈 Net Worth Timeline")

    # Check if we have any snapshots
    snapshot_count = db.get_snapshot_count()

    if snapshot_count == 0:
        st.info("📭 No historical data yet. Click **🔄 Refresh Prices** in the sidebar to start tracking your portfolio over time!")
        return

    if snapshot_count == 1:
        st.info("📊 You have 1 snapshot. Refresh prices again to see your timeline chart!")
        return

    # Date range selector
    date_range_options = {
        "Last 7 Days": 7,
        "Last 30 Days": 30,
        "Last 90 Days": 90,
        "Last 6 Months": 180,
        "Last Year": 365,
        "All Time": 0
    }

    col1, col2 = st.columns([3, 1])
    with col1:
        selected_range = st.selectbox(
            "Time Period",
            options=list(date_range_options.keys()),
            index=2,  # Default to "Last 90 Days"
            key="timeline_date_range"
        )

    days = date_range_options[selected_range]

    # Get timeline data
    timeline_df = db.get_net_worth_timeline(days=days)

    if timeline_df.empty:
        st.warning("⚠️ No data available for the selected time period.")
        return

    # Primary Timeline Chart - Total Net Worth
    st.markdown("#### Total Net Worth Over Time")

    fig_timeline = px.line(
        timeline_df,
        x='snapshot_date',
        y='total_value',
        labels={'snapshot_date': 'Date', 'total_value': 'Net Worth'},
        markers=True
    )

    fig_timeline.update_traces(
        line_color='#1f77b4',
        line_width=3,
        marker=dict(size=8)
    )

    fig_timeline.update_layout(
        xaxis_title="",
        yaxis_title="Net Worth ($)",
        hovermode='x unified',
        margin=dict(t=20, b=20, l=20, r=20),
        yaxis=dict(
            tickformat='$,.0f'
        ),
        xaxis=dict(
            tickformat='%b %d, %Y'
        )
    )

    fig_timeline.update_traces(
        hovertemplate='<b>%{x|%b %d, %Y}</b><br>Net Worth: $%{y:,.2f}<extra></extra>'
    )

    st.plotly_chart(fig_timeline, use_container_width=True)

    # Summary Statistics
    st.markdown("#### Performance Summary")

    if len(timeline_df) >= 2:
        starting_value = timeline_df.iloc[0]['total_value']
        current_value = timeline_df.iloc[-1]['total_value']
        change_value = current_value - starting_value
        change_pct = (change_value / starting_value * 100) if starting_value > 0 else 0

        stat_col1, stat_col2, stat_col3, stat_col4 = st.columns(4)

        with stat_col1:
            st.metric(
                "Starting Value",
                format_currency(starting_value),
                delta=None
            )

        with stat_col2:
            st.metric(
                "Current Value",
                format_currency(current_value),
                delta=None
            )

        with stat_col3:
            st.metric(
                "Change",
                format_currency(change_value),
                delta=f"{change_pct:+.2f}%"
            )

        with stat_col4:
            st.metric(
                "Total Snapshots",
                f"{snapshot_count}",
                delta=None
            )

    # Asset Breakdown Chart (in expander)
    with st.expander("📊 View Asset Type Breakdown Over Time"):
        st.markdown("##### Net Worth by Asset Type")

        # Prepare data for stacked area chart
        asset_types = ['Stock', 'IntlStock', 'ETF', 'Crypto', 'Bond', 'Cash', 'Other']

        # Filter out asset types that have all zeros
        active_assets = []
        for asset in asset_types:
            if timeline_df[asset].sum() > 0:
                active_assets.append(asset)

        if not active_assets:
            st.info("No asset breakdown data available.")
        else:
            # Reshape data for stacked area chart
            breakdown_data = []
            for _, row in timeline_df.iterrows():
                for asset in active_assets:
                    breakdown_data.append({
                        'Date': row['snapshot_date'],
                        'Asset Type': asset,
                        'Value': row[asset]
                    })

            breakdown_df = pd.DataFrame(breakdown_data)

            fig_breakdown = px.area(
                breakdown_df,
                x='Date',
                y='Value',
                color='Asset Type',
                labels={'Date': 'Date', 'Value': 'Value ($)'},
                color_discrete_sequence=px.colors.qualitative.Set2
            )

            fig_breakdown.update_layout(
                xaxis_title="",
                yaxis_title="Value ($)",
                hovermode='x unified',
                margin=dict(t=20, b=20, l=20, r=20),
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=-0.3,
                    xanchor="center",
                    x=0.5
                ),
                yaxis=dict(
                    tickformat='$,.0f'
                ),
                xaxis=dict(
                    tickformat='%b %d, %Y'
                )
            )

            st.plotly_chart(fig_breakdown, use_container_width=True)


# ============== Dashboard Page ==============
def render_dashboard():
    st.title("🏠 Portfolio Dashboard")
    st.markdown("Track your investment performance at a glance.")
    st.markdown("---")
    
    # Get portfolio summary
    summary = db.get_portfolio_summary()
    holdings = db.get_all_holdings()
    
    # Check if we have any data
    if holdings.empty:
        st.markdown("### Welcome to InvestTrack! 🎉")
        create_empty_state_message(
            "Your portfolio is empty. Start by adding an account in **Manage Accounts**, "
            "then add your holdings in **Add Holdings**."
        )
        
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("""
            #### Getting Started:
            1. **Create an Account** - Add your brokerage accounts (401k, IRA, etc.)
            2. **Add Holdings** - Enter your stocks, crypto, and other assets
            3. **Track Performance** - View charts and analytics here
            """)
        with col2:
            st.markdown("""
            #### Supported Asset Types:
            - 📈 **Stock** - U.S. equities
            - 🌍 **IntlStock** - International equities
            - 📊 **ETF** - Exchange-traded funds
            - 🪙 **Crypto** - Cryptocurrencies
            - 🏦 **Bond** - Fixed income securities
            - 💵 **Cash** - Money market, savings
            """)
        return

    # Net Worth Timeline (at top of dashboard)
    render_net_worth_timeline()
    st.markdown("---")

    # KPI Cards
    st.subheader("📊 Key Metrics")
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric(
            label="💰 Total Net Worth",
            value=format_currency(summary["total_value"]),
            delta=format_currency(summary["total_gain_loss"])
        )
    
    with col2:
        stocks_value = (summary["by_type"].get("Stock", 0) +
                       summary["by_type"].get("IntlStock", 0) +
                       summary["by_type"].get("ETF", 0))
        st.metric(
            label="📈 Stocks & ETFs",
            value=format_currency(stocks_value)
        )
    
    with col3:
        crypto_value = summary["by_type"].get("Crypto", 0)
        st.metric(
            label="🪙 Crypto",
            value=format_currency(crypto_value)
        )
    
    with col4:
        cash_value = summary["by_type"].get("Cash", 0) + summary["by_type"].get("Bond", 0)
        st.metric(
            label="💵 Cash & Bonds",
            value=format_currency(cash_value)
        )
    
    st.markdown("---")
    
    # Charts
    st.subheader("📈 Portfolio Analysis")
    
    chart_col1, chart_col2 = st.columns(2)
    
    with chart_col1:
        st.markdown("#### Allocation by Asset Type")
        if summary["by_type"]:
            type_df = pd.DataFrame([
                {"Type": k, "Value": v} 
                for k, v in summary["by_type"].items()
            ])
            fig_pie = px.pie(
                type_df,
                values="Value",
                names="Type",
                hole=0.4,
                color_discrete_sequence=px.colors.qualitative.Set2
            )
            fig_pie.update_traces(textposition='inside', textinfo='percent+label')
            fig_pie.update_layout(
                showlegend=True,
                legend=dict(orientation="h", yanchor="bottom", y=-0.2),
                margin=dict(t=20, b=20, l=20, r=20)
            )
            st.plotly_chart(fig_pie, use_container_width=True)
        else:
            create_empty_state_message("No holdings to display.")
    
    with chart_col2:
        st.markdown("#### Value by Account")
        if summary["by_account"]:
            account_df = pd.DataFrame([
                {"Account": k, "Value": v} 
                for k, v in summary["by_account"].items()
            ])
            fig_bar = px.bar(
                account_df,
                x="Account",
                y="Value",
                color="Account",
                color_discrete_sequence=px.colors.qualitative.Pastel
            )
            fig_bar.update_layout(
                showlegend=False,
                xaxis_title="",
                yaxis_title="Value ($)",
                margin=dict(t=20, b=20, l=20, r=20)
            )
            fig_bar.update_traces(texttemplate='$%{y:,.0f}', textposition='outside')
            st.plotly_chart(fig_bar, use_container_width=True)
        else:
            create_empty_state_message("No accounts to display.")

    # Equity Split Chart (Stock vs IntlStock)
    st.markdown("")  # Spacing
    chart_col3 = st.columns(1)[0]

    with chart_col3:
        st.markdown("#### Equity Split (U.S. vs International)")

        # Calculate equity split
        us_stock_value = summary["by_type"].get("Stock", 0)
        intl_stock_value = summary["by_type"].get("IntlStock", 0)
        total_equity = us_stock_value + intl_stock_value

        if total_equity > 0:
            equity_split_df = pd.DataFrame([
                {"Region": "U.S. Stocks", "Value": us_stock_value},
                {"Region": "International Stocks", "Value": intl_stock_value}
            ])

            # Filter out zero values
            equity_split_df = equity_split_df[equity_split_df['Value'] > 0]

            if not equity_split_df.empty:
                fig_equity = px.pie(
                    equity_split_df,
                    values="Value",
                    names="Region",
                    hole=0.4,
                    color="Region",
                    color_discrete_map={
                        "U.S. Stocks": "#1f77b4",      # Blue for U.S.
                        "International Stocks": "#ff7f0e"  # Orange for International
                    }
                )
                fig_equity.update_traces(textposition='inside', textinfo='percent+label')
                fig_equity.update_layout(
                    showlegend=True,
                    legend=dict(orientation="h", yanchor="bottom", y=-0.2),
                    margin=dict(t=20, b=20, l=20, r=20)
                )
                st.plotly_chart(fig_equity, use_container_width=True)

                # Show summary stats
                us_pct = (us_stock_value / total_equity * 100) if total_equity > 0 else 0
                intl_pct = (intl_stock_value / total_equity * 100) if total_equity > 0 else 0

                summary_col1, summary_col2, summary_col3 = st.columns(3)
                summary_col1.metric("🇺🇸 U.S. Stocks", format_currency(us_stock_value), f"{us_pct:.1f}%")
                summary_col2.metric("🌍 International", format_currency(intl_stock_value), f"{intl_pct:.1f}%")
                summary_col3.metric("📊 Total Equity", format_currency(total_equity))
            else:
                create_empty_state_message("No equity holdings (Stock or IntlStock) to display.")
        else:
            create_empty_state_message("No equity holdings (Stock or IntlStock) to display.")

    # Top Holdings Table
    st.markdown("---")
    st.subheader("🏆 Top Holdings")
    
    top_holdings = holdings.nlargest(5, 'current_value')[
        ['account_name', 'ticker', 'asset_type', 'current_value', 'gain_loss']
    ].copy()
    top_holdings.columns = ['Account', 'Ticker', 'Type', 'Value', 'Gain/Loss']
    top_holdings['Value'] = top_holdings['Value'].apply(format_currency)
    top_holdings['Gain/Loss'] = top_holdings['Gain/Loss'].apply(format_currency)
    
    st.dataframe(top_holdings, use_container_width=True, hide_index=True)


# ============== Add Holdings Page ==============
def render_add_holdings():
    st.title("➕ Add New Holding")
    st.markdown("Add a new investment to your portfolio.")
    st.markdown("---")
    
    # Get available accounts
    accounts = db.get_account_names()
    
    if not accounts:
        st.warning("⚠️ No accounts found. Please create an account first.")
        if st.button("Go to Manage Accounts"):
            st.session_state['nav'] = "🏦 Manage Accounts"
            st.rerun()
        return
    
    with st.form("add_holding_form", clear_on_submit=True):
        st.subheader("Holding Details")
        
        col1, col2 = st.columns(2)
        
        with col1:
            account_name = st.selectbox(
                "Account *",
                options=accounts,
                help="Select the account where this holding is located"
            )
            
            ticker = st.text_input(
                "Asset Name / Ticker *",
                placeholder="e.g., AAPL, BTC, VOO",
                help="Enter the stock symbol or asset name"
            )
            
            asset_type = st.selectbox(
                "Asset Type *",
                options=["Stock", "IntlStock", "ETF", "Crypto", "Bond", "Cash", "Other"],
                help="Select the type of asset"
            )
        
        with col2:
            quantity = st.number_input(
                "Quantity *",
                min_value=0.0,
                step=0.01,
                format="%.4f",
                help="Number of shares or units"
            )
            
            cost_basis = st.number_input(
                "Cost Basis (per unit) *",
                min_value=0.0,
                step=0.01,
                format="%.2f",
                help="Average price paid per share/unit"
            )
            
            current_price = st.number_input(
                "Current Price (per unit) *",
                min_value=0.0,
                step=0.01,
                format="%.2f",
                help="Current market price per share/unit"
            )
        
        st.markdown("---")
        
        # Preview
        if quantity > 0 and cost_basis > 0:
            total_cost = quantity * cost_basis
            current_value = quantity * current_price
            gain_loss = current_value - total_cost
            
            st.markdown("#### Preview")
            prev_col1, prev_col2, prev_col3 = st.columns(3)
            prev_col1.metric("Total Cost", format_currency(total_cost))
            prev_col2.metric("Current Value", format_currency(current_value))
            prev_col3.metric("Gain/Loss", format_currency(gain_loss))
        
        submitted = st.form_submit_button("💾 Add Holding", use_container_width=True)
        
        if submitted:
            if not ticker.strip():
                st.error("❌ Please enter an asset name or ticker.")
            elif quantity <= 0:
                st.error("❌ Quantity must be greater than 0.")
            elif cost_basis <= 0:
                st.error("❌ Cost basis must be greater than 0.")
            else:
                account_id = db.get_account_id_by_name(account_name)
                if account_id:
                    success = db.add_holding(
                        account_id=account_id,
                        ticker=ticker.strip(),
                        quantity=quantity,
                        cost_basis=cost_basis,
                        current_price=current_price if current_price > 0 else cost_basis,
                        asset_type=asset_type
                    )
                    if success:
                        st.success(f"✅ Successfully added {ticker.upper()} to {account_name}!")
                        st.balloons()
                    else:
                        st.error("❌ Failed to add holding. Please try again.")
                else:
                    st.error("❌ Account not found.")


# ============== Manage Accounts Page ==============
def render_manage_accounts():
    st.title("🏦 Manage Accounts")
    st.markdown("Create and manage your investment accounts.")
    st.markdown("---")
    
    # Add new account form
    st.subheader("Create New Account")
    
    with st.form("add_account_form", clear_on_submit=True):
        col1, col2 = st.columns(2)
        
        with col1:
            account_name = st.text_input(
                "Account Name *",
                placeholder="e.g., Fidelity 401k, Coinbase, Schwab IRA"
            )
        
        with col2:
            account_type = st.selectbox(
                "Account Type *",
                options=["Brokerage", "401(k)", "IRA", "Roth IRA", "Crypto Exchange", "Bank", "Other"]
            )
        
        submitted = st.form_submit_button("➕ Create Account", use_container_width=True)
        
        if submitted:
            if not account_name.strip():
                st.error("❌ Please enter an account name.")
            else:
                success = db.add_account(account_name.strip(), account_type)
                if success:
                    st.success(f"✅ Account '{account_name}' created successfully!")
                else:
                    st.error("❌ An account with this name already exists.")
    
    st.markdown("---")
    
    # Display existing accounts
    st.subheader("Existing Accounts")
    
    accounts = db.get_all_accounts()
    
    if accounts.empty:
        create_empty_state_message("No accounts yet. Create your first account above!")
    else:
        # Show accounts with delete option
        for _, account in accounts.iterrows():
            with st.container():
                col1, col2, col3 = st.columns([3, 2, 1])
                
                with col1:
                    st.markdown(f"**{account['name']}**")
                
                with col2:
                    st.caption(f"Type: {account['type']}")
                
                with col3:
                    if st.button("🗑️", key=f"del_acc_{account['id']}", help="Delete account"):
                        db.delete_account(account['id'])
                        st.success(f"Deleted account: {account['name']}")
                        st.rerun()
                
                st.markdown("---")


# ============== View Data Page ==============
def render_view_data():
    st.title("📋 Holdings Data")
    st.markdown("View and manage all your holdings in one place.")
    st.markdown("---")
    
    holdings = db.get_all_holdings()
    
    if holdings.empty:
        create_empty_state_message("No holdings found. Add some holdings to see them here!")
        return
    
    # Summary stats
    total_value = holdings['current_value'].sum()
    total_gain = holdings['gain_loss'].sum()
    num_holdings = len(holdings)
    
    col1, col2, col3 = st.columns(3)
    col1.metric("Total Holdings", num_holdings)
    col2.metric("Total Value", format_currency(total_value))
    col3.metric("Total Gain/Loss", format_currency(total_gain))
    
    st.markdown("---")
    
    # Filters
    st.subheader("🔍 Filter Holdings")
    filter_col1, filter_col2 = st.columns(2)
    
    with filter_col1:
        account_filter = st.multiselect(
            "Filter by Account",
            options=holdings['account_name'].unique().tolist(),
            default=[]
        )
    
    with filter_col2:
        type_filter = st.multiselect(
            "Filter by Asset Type",
            options=holdings['asset_type'].unique().tolist(),
            default=[]
        )
    
    # Apply filters
    filtered = holdings.copy()
    if account_filter:
        filtered = filtered[filtered['account_name'].isin(account_filter)]
    if type_filter:
        filtered = filtered[filtered['asset_type'].isin(type_filter)]
    
    st.markdown("---")

    # Holdings table
    st.subheader("📊 Holdings Table")

    # Sort controls
    sort_col1, sort_col2 = st.columns([3, 1])

    with sort_col1:
        sort_by_options = [
            'account_name',
            'ticker',
            'asset_type',
            'quantity',
            'cost_basis',
            'current_price',
            'current_value',
            'gain_loss'
        ]
        sort_by_labels = [
            'Account',
            'Ticker',
            'Asset Type',
            'Quantity',
            'Cost Basis',
            'Current Price',
            'Value',
            'Gain/Loss'
        ]

        sort_by_col = st.selectbox(
            "Sort by",
            options=sort_by_options,
            format_func=lambda x: sort_by_labels[sort_by_options.index(x)],
            index=6,  # Default to "Value" (current_value)
            key="sort_by_column"
        )

    with sort_col2:
        sort_order = st.selectbox(
            "Order",
            options=['Descending', 'Ascending'],
            index=0,
            key="sort_order"
        )

    # Apply sorting
    if not filtered.empty:
        sort_ascending = (sort_order == 'Ascending')
        filtered = filtered.sort_values(by=sort_by_col, ascending=sort_ascending).reset_index(drop=True)

    # Format for display
    display_df = filtered.copy()
    display_df['cost_basis'] = display_df['cost_basis'].apply(lambda x: f"${x:,.2f}")
    display_df['current_price'] = display_df['current_price'].apply(lambda x: f"${x:,.2f}")
    display_df['current_value'] = display_df['current_value'].apply(lambda x: f"${x:,.2f}")
    display_df['gain_loss'] = display_df['gain_loss'].apply(lambda x: f"${x:+,.2f}")
    display_df['quantity'] = display_df['quantity'].apply(lambda x: f"{x:,.4f}")

    display_df.columns = ['ID', 'Account', 'Ticker', 'Type', 'Quantity',
                          'Cost Basis', 'Current Price', 'Value', 'Gain/Loss']

    st.dataframe(display_df, use_container_width=True, hide_index=True)

    # Export to CSV
    if not filtered.empty:
        st.markdown("")  # Add some spacing

        export_col1, export_col2 = st.columns([3, 1])

        with export_col1:
            st.caption(f"📊 Showing {len(filtered)} holding(s). Export includes current filters and sort order.")

        with export_col2:
            # Prepare CSV data (use unformatted filtered data for proper numeric values)
            csv_export = filtered.copy()
            csv_export.columns = ['ID', 'Account', 'Ticker', 'Type', 'Quantity',
                                  'Cost Basis', 'Current Price', 'Value', 'Gain/Loss']

            # Convert to CSV
            csv_data = csv_export.to_csv(index=False)

            # Generate filename with timestamp
            from datetime import datetime
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"investtrack_holdings_{timestamp}.csv"

            st.download_button(
                label="📥 Export CSV",
                data=csv_data,
                file_name=filename,
                mime="text/csv",
                help="Download filtered holdings as CSV",
                use_container_width=True
            )

    st.markdown("---")

    # Manage holdings section
    st.subheader("🛠️ Manage Holdings")
    
    holding_options = [
        f"{row['id']}: {row['ticker']} ({row['account_name']})" 
        for _, row in filtered.iterrows()
    ]
    
    if holding_options:
        selected_holding = st.selectbox(
            "Select a holding to edit or delete",
            options=holding_options,
            key="manage_holding_select"
        )
        
        if selected_holding:
            holding_id = int(selected_holding.split(":")[0])
            
            # Action buttons
            action_col1, action_col2 = st.columns(2)
            
            with action_col1:
                edit_clicked = st.button("✏️ Edit Holding", use_container_width=True)
            
            with action_col2:
                if st.button("🗑️ Delete Holding", use_container_width=True):
                    db.delete_holding(holding_id)
                    st.success("✅ Holding deleted successfully!")
                    st.rerun()
            
            # Edit form (shown when edit is clicked or already in edit mode)
            if edit_clicked:
                st.session_state['editing_holding_id'] = holding_id
            
            if st.session_state.get('editing_holding_id') == holding_id:
                render_edit_holding_form(holding_id)


def render_edit_holding_form(holding_id: int):
    """Render the edit form for a specific holding."""
    holding = db.get_holding_by_id(holding_id)
    
    if not holding:
        st.error("❌ Holding not found.")
        return
    
    accounts = db.get_account_names()
    asset_types = ["Stock", "IntlStock", "ETF", "Crypto", "Bond", "Cash", "Other"]

    st.markdown("---")
    st.markdown("#### ✏️ Edit Holding")
    
    with st.form(f"edit_holding_form_{holding_id}"):
        col1, col2 = st.columns(2)
        
        with col1:
            # Find current account index
            account_index = accounts.index(holding['account_name']) if holding['account_name'] in accounts else 0
            
            new_account = st.selectbox(
                "Account *",
                options=accounts,
                index=account_index,
                help="Select the account for this holding"
            )
            
            new_ticker = st.text_input(
                "Asset Name / Ticker *",
                value=holding['ticker'],
                help="Enter the stock symbol or asset name"
            )
            
            # Find current asset type index
            type_index = asset_types.index(holding['asset_type']) if holding['asset_type'] in asset_types else 0
            
            new_asset_type = st.selectbox(
                "Asset Type *",
                options=asset_types,
                index=type_index,
                help="Select the type of asset"
            )
        
        with col2:
            new_quantity = st.number_input(
                "Quantity *",
                min_value=0.0,
                value=float(holding['quantity']),
                step=0.01,
                format="%.4f",
                help="Number of shares or units"
            )
            
            new_cost_basis = st.number_input(
                "Cost Basis (per unit) *",
                min_value=0.0,
                value=float(holding['cost_basis']),
                step=0.01,
                format="%.2f",
                help="Average price paid per share/unit"
            )
            
            new_current_price = st.number_input(
                "Current Price (per unit) *",
                min_value=0.0,
                value=float(holding['current_price']),
                step=0.01,
                format="%.2f",
                help="Current market price per share/unit"
            )
        
        # Preview changes
        if new_quantity > 0 and new_cost_basis > 0:
            total_cost = new_quantity * new_cost_basis
            current_value = new_quantity * new_current_price
            gain_loss = current_value - total_cost
            
            st.markdown("##### Preview")
            prev_col1, prev_col2, prev_col3 = st.columns(3)
            prev_col1.metric("Total Cost", format_currency(total_cost))
            prev_col2.metric("Current Value", format_currency(current_value))
            prev_col3.metric("Gain/Loss", format_currency(gain_loss))
        
        # Form buttons
        btn_col1, btn_col2 = st.columns(2)
        
        with btn_col1:
            submitted = st.form_submit_button("💾 Save Changes", use_container_width=True)
        
        with btn_col2:
            cancelled = st.form_submit_button("❌ Cancel", use_container_width=True)
        
        if submitted:
            if not new_ticker.strip():
                st.error("❌ Please enter an asset name or ticker.")
            elif new_quantity <= 0:
                st.error("❌ Quantity must be greater than 0.")
            elif new_cost_basis <= 0:
                st.error("❌ Cost basis must be greater than 0.")
            else:
                new_account_id = db.get_account_id_by_name(new_account)
                if new_account_id:
                    success = db.update_holding(
                        holding_id=holding_id,
                        account_id=new_account_id,
                        ticker=new_ticker.strip(),
                        quantity=new_quantity,
                        cost_basis=new_cost_basis,
                        current_price=new_current_price if new_current_price > 0 else new_cost_basis,
                        asset_type=new_asset_type
                    )
                    if success:
                        st.success(f"✅ Successfully updated {new_ticker.upper()}!")
                        # Clear edit state
                        if 'editing_holding_id' in st.session_state:
                            del st.session_state['editing_holding_id']
                        st.rerun()
                    else:
                        st.error("❌ Failed to update holding. Please try again.")
                else:
                    st.error("❌ Account not found.")
        
        if cancelled:
            if 'editing_holding_id' in st.session_state:
                del st.session_state['editing_holding_id']
            st.rerun()


# ============== Main App Logic ==============
def main():
    if page == "🏠 Dashboard":
        render_dashboard()
    elif page == "➕ Add Holdings":
        render_add_holdings()
    elif page == "🏦 Manage Accounts":
        render_manage_accounts()
    elif page == "📋 View Data":
        render_view_data()


if __name__ == "__main__":
    main()
