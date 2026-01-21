#!/usr/bin/env python3
"""
Test script for Net Worth Timeline Feature
Tests database functions and data integrity
"""

import sys
import os
from datetime import datetime, timedelta

# Add the current directory to the path
sys.path.insert(0, os.path.dirname(__file__))

import db
import pandas as pd


def test_database_initialization():
    """Test that the database initializes correctly with new table."""
    print("=" * 60)
    print("TEST 1: Database Initialization")
    print("=" * 60)

    try:
        db.init_db()
        print("✓ Database initialized successfully")

        # Verify the table exists
        conn = db.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table' AND name='net_worth_snapshots'
        """)
        result = cursor.fetchone()
        conn.close()

        if result:
            print("✓ net_worth_snapshots table exists")
        else:
            print("✗ net_worth_snapshots table NOT found")
            return False

        # Verify the index exists
        conn = db.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT name FROM sqlite_master
            WHERE type='index' AND name='idx_snapshot_date'
        """)
        result = cursor.fetchone()
        conn.close()

        if result:
            print("✓ idx_snapshot_date index exists")
        else:
            print("✗ idx_snapshot_date index NOT found")
            return False

        return True
    except Exception as e:
        print(f"✗ Error: {e}")
        return False


def test_snapshot_creation():
    """Test creating snapshots."""
    print("\n" + "=" * 60)
    print("TEST 2: Snapshot Creation")
    print("=" * 60)

    try:
        # Create a snapshot
        success = db.create_net_worth_snapshot()

        if success:
            print("✓ Snapshot created successfully")
        else:
            print("✗ Failed to create snapshot")
            return False

        # Verify snapshot was saved
        count = db.get_snapshot_count()
        print(f"✓ Total snapshots in database: {count}")

        if count > 0:
            print("✓ Snapshot count is greater than 0")
        else:
            print("✗ No snapshots found")
            return False

        return True
    except Exception as e:
        print(f"✗ Error: {e}")
        return False


def test_timeline_retrieval():
    """Test retrieving timeline data."""
    print("\n" + "=" * 60)
    print("TEST 3: Timeline Data Retrieval")
    print("=" * 60)

    try:
        # Get all timeline data
        timeline_df = db.get_net_worth_timeline(days=0)

        print(f"✓ Retrieved {len(timeline_df)} snapshot(s)")

        if not timeline_df.empty:
            print("✓ Timeline data is not empty")
            print(f"  Columns: {', '.join(timeline_df.columns.tolist())}")
            print(f"  Latest snapshot date: {timeline_df.iloc[-1]['snapshot_date']}")
            print(f"  Latest total value: ${timeline_df.iloc[-1]['total_value']:,.2f}")
        else:
            print("! Timeline data is empty (this is OK if no holdings exist)")

        # Test date range filtering
        timeline_df_90d = db.get_net_worth_timeline(days=90)
        print(f"✓ 90-day filter returned {len(timeline_df_90d)} snapshot(s)")

        return True
    except Exception as e:
        print(f"✗ Error: {e}")
        return False


def test_data_integrity():
    """Test data integrity and structure."""
    print("\n" + "=" * 60)
    print("TEST 4: Data Integrity Check")
    print("=" * 60)

    try:
        conn = db.get_connection()
        cursor = conn.cursor()

        # Check table structure
        cursor.execute("PRAGMA table_info(net_worth_snapshots)")
        columns = cursor.fetchall()

        expected_columns = [
            'id', 'snapshot_date', 'total_value',
            'Stock', 'IntlStock', 'ETF', 'Crypto', 'Bond', 'Cash', 'Other'
        ]

        actual_columns = [col[1] for col in columns]

        print(f"✓ Table has {len(actual_columns)} columns")

        for expected in expected_columns:
            if expected in actual_columns:
                print(f"  ✓ Column '{expected}' exists")
            else:
                print(f"  ✗ Column '{expected}' missing")
                return False

        # Check for any snapshots
        cursor.execute("SELECT COUNT(*) FROM net_worth_snapshots")
        count = cursor.fetchone()[0]
        print(f"✓ Table contains {count} row(s)")

        conn.close()
        return True
    except Exception as e:
        print(f"✗ Error: {e}")
        return False


def test_portfolio_summary_integration():
    """Test integration with portfolio summary."""
    print("\n" + "=" * 60)
    print("TEST 5: Portfolio Summary Integration")
    print("=" * 60)

    try:
        summary = db.get_portfolio_summary()

        print("✓ Portfolio summary retrieved successfully")
        print(f"  Total Value: ${summary['total_value']:,.2f}")
        print(f"  Total Cost: ${summary['total_cost']:,.2f}")
        print(f"  Total Gain/Loss: ${summary['total_gain_loss']:,.2f}")
        print(f"  Asset Types: {len(summary['by_type'])} type(s)")

        for asset_type, value in summary['by_type'].items():
            print(f"    - {asset_type}: ${value:,.2f}")

        return True
    except Exception as e:
        print(f"✗ Error: {e}")
        return False


def run_all_tests():
    """Run all tests and report results."""
    print("\n")
    print("╔" + "=" * 58 + "╗")
    print("║" + " " * 10 + "NET WORTH TIMELINE FEATURE TEST SUITE" + " " * 10 + "║")
    print("╚" + "=" * 58 + "╝")
    print()

    tests = [
        ("Database Initialization", test_database_initialization),
        ("Snapshot Creation", test_snapshot_creation),
        ("Timeline Retrieval", test_timeline_retrieval),
        ("Data Integrity", test_data_integrity),
        ("Portfolio Summary Integration", test_portfolio_summary_integration),
    ]

    results = []

    for test_name, test_func in tests:
        try:
            result = test_func()
            results.append((test_name, result))
        except Exception as e:
            print(f"\n✗ CRITICAL ERROR in {test_name}: {e}")
            results.append((test_name, False))

    # Print summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)

    passed = sum(1 for _, result in results if result)
    total = len(results)

    for test_name, result in results:
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{status}: {test_name}")

    print("-" * 60)
    print(f"Total: {passed}/{total} tests passed")

    if passed == total:
        print("\n🎉 ALL TESTS PASSED! The Net Worth Timeline feature is working correctly.")
        return True
    else:
        print(f"\n⚠️  {total - passed} test(s) failed. Please review the errors above.")
        return False


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
