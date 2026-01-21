"""
Password Hash Generator for InvestTrack Authentication
Use this script to generate bcrypt hashed passwords for new users.
"""

import bcrypt

def generate_password_hash(password: str) -> str:
    """
    Generate a bcrypt hash for the given password.

    Args:
        password: Plain text password

    Returns:
        Hashed password string
    """
    # Generate salt and hash the password
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')

if __name__ == "__main__":
    print("=" * 60)
    print("InvestTrack Password Hash Generator")
    print("=" * 60)
    print()

    while True:
        password = input("Enter password to hash (or 'quit' to exit): ")

        if password.lower() == 'quit':
            print("\nExiting password generator.")
            break

        if not password:
            print("⚠️  Password cannot be empty. Please try again.\n")
            continue

        hashed = generate_password_hash(password)

        print("\n" + "=" * 60)
        print(f"Password: {password}")
        print(f"Hashed:   {hashed}")
        print("=" * 60)
        print("\nCopy this hashed value to app.py credentials configuration.")
        print("Example:")
        print(f"    'password': '{hashed}'")
        print("\n")

    print("\n📝 Instructions for Adding New User:")
    print("=" * 60)
    print("1. Run this script: python generate_password_hash.py")
    print("2. Enter the desired password")
    print("3. Copy the generated hash")
    print("4. Edit app.py and add new user to credentials dict:")
    print("""
    credentials = {
        'usernames': {
            'newusername': {
                'name': 'Display Name',
                'password': 'YOUR_GENERATED_HASH_HERE'
            }
        }
    }
    """)
    print("=" * 60)
