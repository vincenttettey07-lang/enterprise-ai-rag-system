import os
import requests
import streamlit as st
from design_system import apply_enterprise_theme

from pathlib import Path
from dotenv import load_dotenv

# ------------------------------------------
# APPLICATION CONFIGURATION
# ------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

load_dotenv(
    PROJECT_ROOT / ".env"
)

API_BASE_URL = os.getenv(
    "API_BASE_URL",
    "http://127.0.0.1:8000"
).rstrip("/")
MAIN_APP_URL = os.getenv(
    "MAIN_APP_URL",
    "http://127.0.0.1:8500",
).rstrip("/")

st.set_page_config(
    page_title="Company AI | Employee",
    layout="wide"
)

apply_enterprise_theme()

# ------------------------------------------
# API COMMUNICATION
# ------------------------------------------

def api_request(
    method: str,
    endpoint: str,
    token: str | None = None,
    **kwargs
):
    """
    Send requests to the FastAPI backend.
    """

    headers = kwargs.pop(
        "headers",
        {}
    ).copy()

    if token:
        headers["Authorization"] = (
            f"Bearer {token}"
        )

    timeout = kwargs.pop(
        "timeout",
        (5, 120)
    )

    try:

        response = requests.request(
            method=method,
            url=f"{API_BASE_URL}{endpoint}",
            headers=headers,
            timeout=timeout,
            **kwargs
        )

        if not response.ok:

            try:
                error_data = response.json()

                detail = error_data.get(
                    "detail",
                    "An API error occurred."
                )

            except ValueError:
                detail = "The server returned an invalid response."

            if response.status_code == 401:
                raise RuntimeError(
                    "Your session has expired. Please sign in again."
                )

            if response.status_code == 403:
                raise RuntimeError(
                    "You are not authorized to access this resource."
                )

            raise RuntimeError(
                f"API error ({response.status_code}): {detail}"
            )

        if not response.content:
            return {}

        return response.json()

    except requests.Timeout as exc:

        raise RuntimeError(
            "The backend request timed out."
        ) from exc

    except requests.ConnectionError as exc:

        raise RuntimeError(
            "Cannot connect to the backend. "
            "Check that FastAPI is running."
        ) from exc

# ------------------------------------------
# SESSION INITIALIZATION
# ------------------------------------------

if "employee_token" not in st.session_state:
    st.session_state.employee_token = None

if "employee_profile" not in st.session_state:
    st.session_state.employee_profile = None

if "active_conversation_id" not in st.session_state:
    st.session_state.active_conversation_id = None

if "loaded_conversation_id" not in st.session_state:
    st.session_state.loaded_conversation_id = None

if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []

def clear_employee_session():

    st.session_state.employee_token = None

    st.session_state.employee_profile = None

    st.session_state.active_conversation_id = None

    st.session_state.loaded_conversation_id = None

    st.session_state.chat_messages = []

# ------------------------------------------
# EMPLOYEE LOGIN
# ------------------------------------------

def login_page():

    st.title("Company AI Knowledge Assistant")

    st.subheader("Employee Sign In")

    st.write(
        "Sign in to ask questions about company "
        "policies, procedures and internal knowledge."
    )

    if st.session_state.pop("invitation_accepted", False):
        st.success(
            "Your account is ready. Sign in with the password you just created."
        )

    st.link_button("Back to workspace selection", MAIN_APP_URL)

    with st.container(key="employee_login_card"):
        with st.form("employee_login_form"):

            email = st.text_input(
                "Email address"
            )

            password = st.text_input(
                "Password",
                type="password"
            )

            submitted = st.form_submit_button(
                "Sign in",
                use_container_width=True,
                type="primary"
            )

    if submitted:

        if not email.strip() or not password:

            st.warning(
                "Enter your email address and password."
            )

            return

        try:

            login_response = api_request(
                "POST",
                "/auth/login",

                data={
                    "username": email.strip().lower(),
                    "password": password
                }
            )

            token = login_response.get(
                "access_token"
            )

            if not token:
                raise RuntimeError(
                    "The server did not return an access token."
                )

            # Verify the authenticated account.
            profile = api_request(
                "GET",
                "/auth/me",
                token=token
            )

            # This portal is strictly for employees.
            if profile.get("role") != "employee":

                st.error(
                    "This portal is for employee accounts. "
                    "Please use the appropriate dashboard."
                )

                return

            st.session_state.employee_token = token

            st.session_state.employee_profile = profile

            st.rerun()

        except Exception as exc:

            st.error(str(exc))


def invitation_setup_page(invitation_token: str):
    st.title("Set up your employee account")
    st.write(
        "Create a password for your company account. Your administrator "
        "will not see or set this password."
    )

    with st.container(key="employee_login_card"):
        with st.form("accept_employee_invitation"):
            password = st.text_input(
                "Create password",
                type="password",
                help="Use at least 12 characters.",
            )
            confirm_password = st.text_input(
                "Confirm password",
                type="password",
            )
            submitted = st.form_submit_button(
                "Activate account",
                type="primary",
                use_container_width=True,
            )

    if not submitted:
        return
    if len(password) < 12:
        st.warning("Use a password with at least 12 characters.")
        return
    if password != confirm_password:
        st.warning("The passwords do not match.")
        return

    try:
        api_request(
            "POST",
            "/auth/invitations/accept",
            json={
                "token": invitation_token,
                "password": password,
            },
        )
        st.session_state["invitation_accepted"] = True
        st.query_params.clear()
        st.rerun()
    except Exception as exc:
        st.error(f"Could not activate this account: {exc}")


# ------------------------------------------
# AUTHENTICATION GATE
# ------------------------------------------

invitation_token = st.query_params.get("invite")
if invitation_token:
    invitation_setup_page(invitation_token)
    st.stop()

if not st.session_state.employee_token:

    login_page()

    st.stop()

# Recheck the account and its current role.
try:

    current_profile = api_request(
        "GET",
        "/auth/me",
        token=st.session_state.employee_token
    )

    if current_profile.get("role") != "employee":

        clear_employee_session()

        st.error(
            "Employee access is required."
        )

        st.stop()

    st.session_state.employee_profile = current_profile

except Exception as exc:

    clear_employee_session()

    st.error(str(exc))

    st.stop()

# CONVERSATION HISTORY
# ------------------------------------------

def load_conversations():

    token = st.session_state.employee_token

    return api_request(
        "GET",
        "/chat/conversations",
        token=token
    )

def load_conversation_messages(
    conversation_id: int
):

    token = st.session_state.employee_token

    response = api_request(
        "GET",
        f"/chat/conversations/{conversation_id}/messages",
        token=token
    )

    return response.get(
        "messages",
        []
    )

def start_new_conversation():

    st.session_state.active_conversation_id = None

    st.session_state.loaded_conversation_id = None

    st.session_state.chat_messages = []

def select_conversation(conversation_id: int):

    st.session_state.active_conversation_id = (
        conversation_id
    )

    st.session_state.loaded_conversation_id = None

    st.session_state.chat_messages = []

def render_sidebar():

    with st.sidebar:

        st.title("Company AI")

        st.caption(
            "Employee workspace"
        )

        profile = st.session_state.employee_profile

        st.write(
            f"Welcome, **{profile.get('full_name', 'Employee')}**"
        )

        st.divider()

        # Start a new conversation.
        if st.button(
            "＋ New conversation",
            use_container_width=True,
            type="primary"
        ):

            start_new_conversation()

            st.rerun()

        st.subheader("Recent conversations")

        # Load conversations belonging to this user.
        try:

            conversations = load_conversations()

            if conversations:

                for conversation in conversations:

                    conversation_id = conversation["id"]

                    title = (
                        conversation.get("title")
                        or "New conversation"
                    )

                    if len(title) > 32:
                        title = title[:32] + "..."

                    is_active = (
                        conversation_id
                        == st.session_state.active_conversation_id
                    )

                    button_label = (
                        f"● {title}"
                        if is_active
                        else title
                    )

                    if st.button(
                        button_label,
                        key=f"conversation_{conversation_id}",
                        use_container_width=True
                    ):

                        select_conversation(
                            conversation_id
                        )

                        st.rerun()

            else:

                st.info(
                    "Your previous conversations will appear here."
                )

        except Exception as exc:

            st.error(
                f"Could not load conversation history: {exc}"
            )

        st.divider()

        if st.button(
            "Refresh history",
            use_container_width=True
        ):

            st.rerun()

        if st.button(
            "Sign out",
            use_container_width=True
        ):

            clear_employee_session()

            st.rerun()

# SOURCE DISPLAY
# ------------------------------------------

def render_sources(sources: list):

    if not sources:
        return

    with st.expander(
        f"📚 View sources ({len(sources)})"
    ):

        for source in sources:

            source_id = source.get(
                "source_id",
                "Unknown"
            )

            document_name = source.get(
                "document_name",
                "Unknown document"
            )

            page_number = source.get(
                "page_number"
            )

            source_label = source.get(
                "source_label"
            )

            excerpt = source.get(
                "excerpt",
                ""
            )

            st.markdown(
                f"**[{source_id}] {document_name}**"
            )

            if page_number is not None:

                st.caption(
                    f"Page {page_number}"
                )

            elif source_label:

                st.caption(
                    source_label
                )

            if excerpt:

                st.write(excerpt)

            st.divider()

# CHAT INTERFACE
# ------------------------------------------

def load_active_conversation():

    conversation_id = (
        st.session_state.active_conversation_id
    )

    if conversation_id is None:
        return

    # Avoid downloading the same conversation
    # repeatedly on every Streamlit rerun.
    if (
        st.session_state.loaded_conversation_id
        == conversation_id
    ):
        return

    messages = load_conversation_messages(
        conversation_id
    )

    st.session_state.chat_messages = messages

    st.session_state.loaded_conversation_id = (
        conversation_id
    )

def render_chat():

    st.title(
        "Company AI Knowledge Assistant"
    )

    st.caption(
        "Ask questions about your company's internal knowledge."
    )

    # Load the selected conversation if necessary.
    try:

        load_active_conversation()

    except Exception as exc:

        st.error(
            f"Could not load this conversation: {exc}"
        )

        return

    messages = st.session_state.chat_messages

    # Welcome screen for a new conversation.
    if not messages:

        st.markdown(
            "### How can I help you today?"
        )

        st.write(
            "Ask me about company policies, procedures, "
            "employee benefits and internal documents."
        )

        st.markdown("**Example questions:**")

        st.markdown(
            """
            - How many annual leave days do employees receive?
            - What is the process for requesting annual leave?
            - What does the company policy say about remote work?
            - Which department handles employee complaints?
            """
        )

    # Display existing conversation messages.
    for message in messages:

        role = message.get("role")

        if role not in ("user", "assistant"):
            continue

        with st.chat_message(role):

            st.markdown(
                message.get("content", "")
            )

            # Show sources for assistant messages.
            if role == "assistant":

                render_sources(
                    message.get("sources") or []
                )

    # Employee message input.
    prompt = st.chat_input(
        "Ask a question about your company..."
    )

    if prompt:

        payload = {
            "message": prompt
        }

        conversation_id = (
            st.session_state.active_conversation_id
        )

        if conversation_id is not None:

            payload["conversation_id"] = (
                conversation_id
            )

        try:

            with st.spinner(
                "Searching company knowledge and preparing your answer..."
            ):

                response = api_request(
                    "POST",
                    "/chat",
                    token=st.session_state.employee_token,
                    json=payload
                )

            # Save the new conversation ID.
            new_conversation_id = response[
                "conversation_id"
            ]

            st.session_state.active_conversation_id = (
                new_conversation_id
            )

            st.session_state.loaded_conversation_id = (
                new_conversation_id
            )

            # Keep the user's original message.
            st.session_state.chat_messages.append({

                "role": "user",

                "content": prompt

            })

            # Save the assistant response and citations.
            st.session_state.chat_messages.append({

                "role": "assistant",

                "content": response["answer"],

                "sources": response.get("sources", [])

            })

            # Refresh the screen and conversation history.
            st.rerun()

        except Exception as exc:

            st.error(
                f"Your message could not be processed: {exc}"
            )

# MAIN APPLICATION
# ------------------------------------------

render_sidebar()

render_chat()