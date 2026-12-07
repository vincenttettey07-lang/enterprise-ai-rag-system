import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from design_system import apply_enterprise_theme


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

ADMIN_APP_URL = os.getenv(
    "ADMIN_APP_URL",
    "http://127.0.0.1:8501",
).rstrip("/")
EMPLOYEE_APP_URL = os.getenv(
    "EMPLOYEE_APP_URL",
    "http://127.0.0.1:8502",
).rstrip("/")

st.set_page_config(
    page_title="Enterprise Knowledge Assistant",
    layout="wide",
)

apply_enterprise_theme()

with st.container(key="landing_hero"):
    st.caption("ENTERPRISE KNOWLEDGE WORKSPACE")
    st.title("Company knowledge, with the right access.")
    st.write(
        "Find trusted answers from your organization’s documents. "
        "Choose the workspace that matches your role."
    )

st.subheader("Choose your workspace")
employee_column, admin_column = st.columns(2, gap="large")

with employee_column:
    with st.container(key="employee_role_card"):
        st.markdown("### Employee workspace")
        st.write(
            "Ask questions about company policies, procedures, "
            "benefits, and internal knowledge."
        )
        st.link_button(
            "Sign in as an employee",
            EMPLOYEE_APP_URL,
            type="primary",
            use_container_width=True,
        )

with admin_column:
    with st.container(key="admin_role_card"):
        st.markdown("### Administrator workspace")
        st.write(
            "Manage people, access, documents, processing, "
            "analytics, and the AI assistant."
        )
        st.link_button(
            "Sign in as an administrator",
            ADMIN_APP_URL,
            use_container_width=True,
        )

st.caption(
    "Employee accounts are invitation-only. Employees choose their own "
    "password during account activation."
)
