#!/usr/bin/env python3
"""
Extract holdings data from Vanguard positions HTML file.
"""

from bs4 import BeautifulSoup
import re
import csv


def clean_currency(value):
    """Remove currency symbols and convert to float."""
    if not value or value == '--' or value == 'N/A':
        return None
    # Remove $, +, commas and convert to float
    cleaned = value.replace('$', '').replace('+', '').replace(',', '').strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def extract_vanguard_holdings(html_file):
    """Extract all holdings from Vanguard positions HTML file."""

    with open(html_file, 'r', encoding='utf-8') as f:
        html_content = f.read()

    soup = BeautifulSoup(html_content, 'html.parser')

    accounts = []
    current_account = None

    # Find all account headers (c11n-accordion__heading)
    account_headers = soup.find_all('span', class_='c11n-accordion__heading')

    # Also look for ticker elements to build a map
    ticker_elements = soup.find_all(attrs={'data-testid': 'byd-ticker'})

    print(f"Found {len(account_headers)} account headers")
    print(f"Found {len(ticker_elements)} ticker elements")

    # If we have account headers, process by account
    if account_headers:
        # Each account is in its own c11n-accordion element
        # Find all accordion elements (one per account)
        account_accordions = soup.find_all('c11n-accordion', class_='c11n-accordion')

        print(f"Found {len(account_accordions)} accordion containers (accounts)")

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

            current_account = {
                'account_name': account_name,
                'account_number': account_number,
                'holdings': []
            }
            accounts.append(current_account)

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

            print(f"Processing {account_name}: {len(section_tickers)} tickers")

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
                            shares = clean_currency(shares_elem.get_text(strip=True))
                        if price_elem:
                            price = clean_currency(price_elem.get_text(strip=True))
                        if value_elem:
                            value = clean_currency(value_elem.get_text(strip=True))

                    current_account['holdings'].append({
                        'ticker': ticker,
                        'shares': shares,
                        'price': price,
                        'value': value
                    })
    else:
        # Fallback: no account headers found, treat as single account
        current_account = {
            'account_name': 'Vanguard',
            'account_number': '',
            'holdings': []
        }
        accounts.append(current_account)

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
                    shares = clean_currency(shares_elem.get_text(strip=True))
                if price_elem:
                    price = clean_currency(price_elem.get_text(strip=True))
                if value_elem:
                    value = clean_currency(value_elem.get_text(strip=True))

            current_account['holdings'].append({
                'ticker': ticker,
                'shares': shares,
                'price': price,
                'value': value
            })

    return accounts


def main():
    """Main function to extract and display holdings."""
    html_file = 'vanguard_positions.html'

    print("Extracting holdings from Vanguard positions...")
    accounts = extract_vanguard_holdings(html_file)

    print(f"\nFound {len(accounts)} accounts\n")
    print("=" * 80)

    for account in accounts:
        print(f"\nAccount: {account['account_name']}")
        if account['account_number']:
            print(f"Account Number: {account['account_number']}")
        print(f"Number of Holdings: {len(account['holdings'])}")
        print("-" * 80)

        if account['holdings']:
            for holding in account['holdings']:
                print(f"\n  Ticker: {holding['ticker']}")
                if holding['shares'] is not None:
                    print(f"  Shares: {holding['shares']:,.2f}")
                else:
                    print(f"  Shares: N/A")
                if holding['price'] is not None:
                    print(f"  Price: ${holding['price']:,.2f}")
                else:
                    print(f"  Price: N/A")
                if holding['value'] is not None:
                    print(f"  Value: ${holding['value']:,.2f}")
                else:
                    print(f"  Value: N/A")
        else:
            print("\n  No holdings in this account")

        print()

    print("=" * 80)

    # Save to CSV file
    output_file = 'vanguard_holdings.csv'
    with open(output_file, 'w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Account Name', 'Account Number', 'Ticker', 'Shares', 'Price', 'Value'])

        for account in accounts:
            if account['holdings']:
                for holding in account['holdings']:
                    writer.writerow([
                        account['account_name'],
                        account['account_number'],
                        holding['ticker'],
                        holding['shares'] if holding['shares'] is not None else '',
                        holding['price'] if holding['price'] is not None else '',
                        holding['value'] if holding['value'] is not None else ''
                    ])
            else:
                # Write account row even if no holdings
                writer.writerow([
                    account['account_name'],
                    account['account_number'],
                    '',
                    '',
                    '',
                    ''
                ])

    print(f"\nData saved to {output_file}")


if __name__ == '__main__':
    main()
