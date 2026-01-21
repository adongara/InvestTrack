#!/usr/bin/env python3
"""
Extract holdings data from Fidelity positions HTML file.
Each account can have multiple holdings with symbol, last price, and current value.
"""

from bs4 import BeautifulSoup
import re
import csv


def clean_currency(value):
    """Remove currency symbols and convert to float."""
    if not value or value == '--':
        return None
    # Remove $, +, commas and convert to float
    cleaned = value.replace('$', '').replace('+', '').replace(',', '')
    try:
        return float(cleaned)
    except ValueError:
        return None


def extract_holdings(html_file):
    """Extract all holdings from Fidelity positions HTML file."""

    with open(html_file, 'r', encoding='utf-8') as f:
        html_content = f.read()

    soup = BeautifulSoup(html_content, 'html.parser')

    # Find the pinned left container (has symbols)
    left_container = soup.find('div', class_='ag-pinned-left-cols-container')
    # Find the center container (has prices and values)
    center_container = soup.find('div', class_='ag-center-cols-container')

    if not left_container or not center_container:
        return []

    # Get all rows from both containers
    left_rows = left_container.find_all('div', {'role': 'row'})
    center_rows = center_container.find_all('div', {'role': 'row'})

    # Create a mapping of row-id to center row data
    center_data = {}
    for row in center_rows:
        row_id = row.get('row-id')
        if row_id:
            center_data[row_id] = row

    accounts = []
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
                        'account_name': account_name.text.strip(),
                        'account_number': account_number.text.strip(),
                        'holdings': []
                    }
                    accounts.append(current_account)
            continue

        # Check if this is a position row (not account total or grand total)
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

            # Extract description
            description_elem = symbol_button.find('p', class_='posweb-cell-symbol-description')
            description = description_elem.text.strip() if description_elem else ''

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
                        last_price = clean_currency(price_span.text.strip())

                # Extract current value
                current_value_cell = center_row.find('div', {'col-id': 'curVal'})
                if current_value_cell:
                    value_span = current_value_cell.find('span', class_='ag-cell-value')
                    if value_span:
                        current_value = clean_currency(value_span.text.strip())

            # Add holding to current account
            holding = {
                'symbol': symbol,
                'description': description,
                'last_price': last_price,
                'current_value': current_value
            }

            current_account['holdings'].append(holding)

    return accounts


def main():
    """Main function to extract and display holdings."""
    html_file = 'fidelity_positions.html'

    print("Extracting holdings from Fidelity positions...")
    accounts = extract_holdings(html_file)

    print(f"\nFound {len(accounts)} accounts\n")
    print("=" * 80)

    for account in accounts:
        print(f"\nAccount: {account['account_name']}")
        print(f"Account Number: {account['account_number']}")
        print(f"Number of Holdings: {len(account['holdings'])}")
        print("-" * 80)

        if account['holdings']:
            for holding in account['holdings']:
                print(f"\n  Symbol: {holding['symbol']}")
                if holding['description']:
                    print(f"  Description: {holding['description']}")
                if holding['last_price'] is not None:
                    print(f"  Last Price: ${holding['last_price']:,.2f}")
                else:
                    print(f"  Last Price: N/A")
                if holding['current_value'] is not None:
                    print(f"  Current Value: ${holding['current_value']:,.2f}")
                else:
                    print(f"  Current Value: N/A")
        else:
            print("\n  No holdings in this account")

        print()

    print("=" * 80)

    # Save to CSV file
    output_file = 'fidelity_holdings.csv'
    with open(output_file, 'w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)

        # Write header
        writer.writerow(['Account Name', 'Account Number', 'Symbol', 'Description', 'Last Price', 'Current Value'])

        # Write data rows
        for account in accounts:
            if account['holdings']:
                for holding in account['holdings']:
                    writer.writerow([
                        account['account_name'],
                        account['account_number'],
                        holding['symbol'],
                        holding['description'],
                        holding['last_price'] if holding['last_price'] is not None else '',
                        holding['current_value'] if holding['current_value'] is not None else ''
                    ])
            else:
                # Write account row even if no holdings
                writer.writerow([
                    account['account_name'],
                    account['account_number'],
                    '',
                    'No holdings',
                    '',
                    ''
                ])

    print(f"\nData saved to {output_file}")


if __name__ == '__main__':
    main()
