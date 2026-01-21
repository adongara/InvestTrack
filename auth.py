"""
Custom authentication module for InvestTrack.
Handles user login with password capture for database encryption.
"""

import streamlit as st
import bcrypt
from typing import Optional, Tuple


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a plaintext password against a bcrypt hash.

    Args:
        plain_password: Plaintext password to verify
        hashed_password: Bcrypt hashed password

    Returns:
        True if password matches, False otherwise
    """
    try:
        return bcrypt.checkpw(
            plain_password.encode('utf-8'),
            hashed_password.encode('utf-8')
        )
    except Exception:
        return False


def login_form(credentials: dict) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Render a custom login form that captures the plaintext password.

    This is needed because streamlit-authenticator doesn't expose
    the plaintext password, which we need for database encryption.

    Args:
        credentials: Dictionary with user credentials
                    Format: {'usernames': {'username': {'name': ..., 'password': ...}}}

    Returns:
        Tuple of (username, name, password) if login successful, (None, None, None) otherwise
    """
    st.title("🔐 InvestTrack Login")
    st.markdown("---")

    with st.form("login_form"):
        username = st.text_input("Username", key="login_username")
        password = st.text_input("Password", type="password", key="login_password")

        col1, col2, col3 = st.columns([1, 1, 1])
        with col2:
            submit = st.form_submit_button("🔓 Login", use_container_width=True)

        if submit:
            if not username or not password:
                st.error("❌ Please enter both username and password")
                return None, None, None

            # Check if username exists
            if username not in credentials.get('usernames', {}):
                st.error("❌ Username not found")
                return None, None, None

            user_data = credentials['usernames'][username]
            stored_hash = user_data['password']

            # Verify password
            if verify_password(password, stored_hash):
                # Successful login - store in session state
                st.session_state['authenticated'] = True
                st.session_state['username'] = username
                st.session_state['name'] = user_data.get('name', username)
                st.session_state['password'] = password  # CRITICAL: Store for encryption

                # Clear form and trigger rerun
                st.success("✅ Login successful!")
                st.rerun()
            else:
                st.error("❌ Incorrect password")
                return None, None, None

    return None, None, None


def logout():
    """
    Logout the current user and clear session state.
    """
    # Clear all authentication-related session state
    keys_to_clear = ['authenticated', 'username', 'name', 'password']

    for key in keys_to_clear:
        if key in st.session_state:
            del st.session_state[key]

    st.success("✅ Logged out successfully!")
    st.rerun()


def check_authentication() -> Tuple[bool, Optional[str], Optional[str], Optional[str]]:
    """
    Check if user is authenticated.

    Returns:
        Tuple of (is_authenticated, username, name, password)
    """
    is_authenticated = st.session_state.get('authenticated', False)

    if is_authenticated:
        username = st.session_state.get('username')
        name = st.session_state.get('name')
        password = st.session_state.get('password')
        return True, username, name, password

    return False, None, None, None


def render_sidebar_user_info(name: str):
    """
    Render user info and logout button in sidebar.

    Args:
        name: User's display name
    """
    st.sidebar.success(f"👤 Welcome, **{name}**!")

    if st.sidebar.button("🚪 Logout", use_container_width=True):
        # Clear encryption keys before logout
        import db
        db.clear_encryption_key()
        logout()
