import streamlit as st


def apply_enterprise_theme() -> None:
    st.markdown(
        """
        <style>
        :root {
            --ink: #172b3a;
            --muted: #627384;
            --line: #dce4e9;
            --surface: #ffffff;
            --canvas: #f4f7f8;
            --accent: #176b67;
            --accent-hover: #115752;
            --accent-soft: #e7f2f1;
        }

        .stApp {
            background: var(--canvas);
            color: var(--ink);
        }

        [data-testid="stHeader"] {
            background: rgba(244, 247, 248, 0.94);
        }

        .block-container {
            max-width: 1440px;
            padding-top: 2rem;
            padding-bottom: 3rem;
        }

        h1, h2, h3, h4 {
            color: var(--ink);
            letter-spacing: -0.025em;
        }

        h1 {
            font-weight: 680;
        }

        [data-testid="stCaptionContainer"] {
            color: var(--muted);
        }

        section[data-testid="stSidebar"] {
            background: #edf2f4;
            border-right: 1px solid var(--line);
        }

        section[data-testid="stSidebar"] > div {
            padding-top: 1.5rem;
        }

        section[data-testid="stSidebar"] h1,
        section[data-testid="stSidebar"] h2,
        section[data-testid="stSidebar"] h3 {
            color: var(--ink);
        }

        [data-testid="stMetric"] {
            background: var(--surface);
            border: 1px solid var(--line);
            border-radius: 12px;
            padding: 1rem 1.1rem;
            box-shadow: 0 2px 6px rgba(23, 43, 58, 0.035);
        }

        [data-testid="stMetricLabel"] {
            color: var(--muted);
            font-weight: 550;
        }

        [data-testid="stMetricValue"] {
            color: var(--ink);
            font-weight: 680;
        }

        [data-testid="stForm"] {
            background: var(--surface);
            border: 1px solid var(--line);
            border-radius: 12px;
            padding: 1.25rem 1.35rem;
        }

        .st-key-admin_login_card,
        .st-key-employee_login_card {
            max-width: 34rem;
            margin: 1.5rem auto 0;
        }

        .st-key-landing_hero {
            max-width: 56rem;
            margin: 2rem auto 3rem;
            padding: clamp(1.5rem, 5vw, 3.5rem);
            border: 1px solid var(--line);
            border-radius: 18px;
            background:
                linear-gradient(125deg, rgba(231, 242, 241, 0.75), transparent 58%),
                var(--surface);
            box-shadow: 0 12px 32px rgba(23, 43, 58, 0.055);
        }

        .st-key-employee_role_card,
        .st-key-admin_role_card {
            height: 100%;
            padding: 1.5rem;
            border: 1px solid var(--line);
            border-radius: 14px;
            background: var(--surface);
            box-shadow: 0 3px 12px rgba(23, 43, 58, 0.035);
        }

        [data-testid="stLinkButton"] a {
            border-radius: 8px;
            font-weight: 600;
        }

        .stButton > button,
        .stFormSubmitButton > button {
            border-radius: 8px;
            font-weight: 600;
            transition: background-color 120ms ease, border-color 120ms ease;
        }

        .stButton > button[kind="primary"],
        .stFormSubmitButton > button[kind="primaryFormSubmit"] {
            background: var(--accent);
            border-color: var(--accent);
            color: #ffffff;
        }

        .stButton > button[kind="primary"]:hover,
        .stFormSubmitButton > button[kind="primaryFormSubmit"]:hover {
            background: var(--accent-hover);
            border-color: var(--accent-hover);
            color: #ffffff;
        }

        [data-testid="stBaseButton-primary"],
        [data-testid="stBaseButton-primaryFormSubmit"],
        [data-testid="stBaseLinkButton-primary"] {
            background: var(--accent) !important;
            border-color: var(--accent) !important;
            color: #ffffff !important;
        }

        [data-testid="stBaseButton-primary"]:hover,
        [data-testid="stBaseButton-primaryFormSubmit"]:hover,
        [data-testid="stBaseLinkButton-primary"]:hover {
            background: var(--accent-hover) !important;
            border-color: var(--accent-hover) !important;
            color: #ffffff !important;
        }

        .stButton > button:not([kind="primary"]),
        .stFormSubmitButton > button:not([kind="primaryFormSubmit"]) {
            background: var(--surface);
            border-color: var(--line);
            color: var(--ink);
        }

        .stButton > button:not([kind="primary"]):hover,
        .stFormSubmitButton > button:not([kind="primaryFormSubmit"]):hover {
            border-color: #9aadb8;
            color: var(--ink);
        }

        [data-testid="stTextInput"] input,
        [data-testid="stTextArea"] textarea,
        [data-testid="stNumberInput"] input,
        [data-testid="stSelectbox"] [role="combobox"] {
            border-radius: 8px;
            border-color: var(--line);
        }

        [data-testid="stTextInput"] input:focus,
        [data-testid="stTextArea"] textarea:focus,
        [data-testid="stNumberInput"] input:focus,
        [data-testid="stSelectbox"] [role="combobox"]:focus {
            border-color: var(--accent);
            box-shadow: 0 0 0 0.15rem rgba(23, 107, 103, 0.16);
        }

        [data-testid="stTabs"] button[aria-selected="true"] {
            color: var(--accent);
            border-bottom-color: var(--accent);
        }

        [data-testid="stDataFrame"],
        [data-testid="stTable"] {
            border: 1px solid var(--line);
            border-radius: 10px;
            overflow: hidden;
        }

        [data-testid="stChatMessage"] {
            border: 1px solid var(--line);
            border-radius: 12px;
            background: var(--surface);
            padding: 0.85rem 1rem;
        }

        [data-testid="stChatInput"] {
            border-color: var(--line);
        }

        [data-testid="stAlert"] {
            border-radius: 10px;
        }

        hr {
            border-color: var(--line);
        }

        @media (max-width: 768px) {
            .block-container {
                padding-top: 1.25rem;
                padding-left: 1rem;
                padding-right: 1rem;
            }

            h1 {
                font-size: clamp(1.75rem, 5vw, 2rem);
                line-height: 1.15;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
