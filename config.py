import os


def get_secret(name):
    """Get a secret from an environment variable or Streamlit secrets."""
    value = os.environ.get(name)
    if value:
        return value

    try:
        import streamlit as st
        return st.secrets[name]
    except Exception:
        raise RuntimeError(f"Missing secret {name}. Add it to .streamlit/secrets.toml.")