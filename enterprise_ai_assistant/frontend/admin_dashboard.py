import os
from pathlib import Path
from urllib.parse import quote

import requests
import streamlit as st

from dotenv import load_dotenv
from design_system import apply_enterprise_theme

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
EMPLOYEE_APP_URL = os.getenv(
    "EMPLOYEE_APP_URL",
    "http://127.0.0.1:8502",
).rstrip("/")
MAIN_APP_URL = os.getenv(
    "MAIN_APP_URL",
    "http://127.0.0.1:8500",
).rstrip("/")

st.set_page_config(
    page_title="Company AI | Admin",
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
    Send an authenticated request to FastAPI.
    """

    headers = kwargs.pop(
        "headers",
        {}
    ).copy()

    if token:
        headers["Authorization"] = (
            f"Bearer {token}"
        )

    try:

        timeout = kwargs.pop(
            "timeout",
            (5, 120)
        )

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
                    "You do not have administrator permission."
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
            "Cannot connect to the FastAPI server. "
            "Check that the backend is running."
        ) from exc

# ------------------------------------------
# SESSION INITIALIZATION
# ------------------------------------------

if "admin_token" not in st.session_state:
    st.session_state.admin_token = None

if "admin_profile" not in st.session_state:
    st.session_state.admin_profile = None

if "admin_chat_conversation_id" not in st.session_state:
    st.session_state.admin_chat_conversation_id = None

if "admin_chat_messages" not in st.session_state:
    st.session_state.admin_chat_messages = []

def clear_admin_session():

    st.session_state.admin_token = None

    st.session_state.admin_profile = None
    st.session_state.admin_chat_conversation_id = None
    st.session_state.admin_chat_messages = []
    st.session_state["admin_chat_selection"] = None

# ------------------------------------------
# ADMINISTRATOR LOGIN
# ------------------------------------------

def login_page():

    st.title("Company AI Knowledge Assistant")

    st.subheader("Administrator Sign In")

    st.write(
        "Sign in to manage company documents, "
        "background jobs and system analytics."
    )

    st.link_button("Back to workspace selection", MAIN_APP_URL)

    with st.container(key="admin_login_card"):
        with st.form("admin_login_form"):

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

            # FastAPI OAuth2PasswordRequestForm
            # expects username and password fields.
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

            # Verify the actual account role.
            profile = api_request(
                "GET",
                "/auth/me",
                token=token
            )

            if profile.get("role") != "admin":

                st.error(
                    "This dashboard requires an administrator account."
                )

                return

            st.session_state.admin_token = token

            st.session_state.admin_profile = profile

            st.success(
                "Administrator authentication successful."
            )

            st.rerun()

        except Exception as exc:

            st.error(str(exc))

# ------------------------------------------
# AUTHENTICATION GATE
# ------------------------------------------

if not st.session_state.admin_token:

    login_page()

    st.stop()

# Revalidate the account on dashboard loads.
try:

    current_profile = api_request(
        "GET",
        "/auth/me",
        token=st.session_state.admin_token
    )

    if current_profile.get("role") != "admin":

        clear_admin_session()

        st.error(
            "Administrator permission is required."
        )

        st.stop()

    st.session_state.admin_profile = current_profile

except Exception as exc:

    clear_admin_session()

    st.error(str(exc))

    st.stop()

# DOCUMENT MANAGEMENT
# ------------------------------------------

def documents_page():

    st.title("Document Management")

    st.caption(
        "Upload and manage the company's searchable knowledge."
    )

    token = st.session_state.admin_token

    # --------------------------------------
    # UPLOAD SECTION
    # --------------------------------------

    st.subheader("Upload Company Documents")

    uploaded_files = st.file_uploader(
        "Select company documents",

        type=[
            "pdf",
            "docx",
            "txt",
            "png",
            "jpg",
            "jpeg",
            "webp",
            "tif",
            "tiff"
        ],

        accept_multiple_files=True
    )

    visibility = st.selectbox(
        "Document visibility",

        options=[
            "all_employees",
            "admin_only",
            "selected_departments",
            "selected_roles",
            "departments_and_roles",
        ],

        format_func=lambda value: (
            "All employees and administrators"
            if value == "all_employees"
            else "Administrators only"
            if value == "admin_only"
            else "Selected departments"
            if value == "selected_departments"
            else "Selected roles"
            if value == "selected_roles"
            else "Departments AND roles"
        ),
    )
    department_lookup = {}
    role_lookup = {}
    try:
        departments = api_request("GET", "/admin/departments", token=token)
        department_lookup = {department["name"]: department["id"] for department in departments}
        roles = api_request("GET", "/admin/roles", token=token)
        role_lookup = {role["name"]: role["id"] for role in roles if role["is_active"]}
    except Exception as exc:
        st.error(f"Could not load access options: {exc}")

    selected_departments = []
    if visibility in ("selected_departments", "departments_and_roles"):
        selected_departments = st.multiselect(
            "Authorized departments",
            options=list(department_lookup),
        )

    selected_roles = []
    if visibility in ("selected_roles", "departments_and_roles"):
        selected_roles = st.multiselect(
            "Authorized custom roles",
            options=list(role_lookup),
        )

    if st.button(
        "Upload and queue processing",
        type="primary",
        disabled=not uploaded_files
    ):

        for uploaded_file in uploaded_files:

            st.write(
                f"Uploading: {uploaded_file.name}"
            )

            try:

                # 1. Upload the original document.
                upload_data = [
                    ("visibility", visibility)
                ]

                upload_data.extend(
                    [
                        ("department_ids", str(department_lookup[name]))
                        for name in selected_departments
                    ]
                )
                upload_data.extend(
                    [
                        ("role_ids", str(role_lookup[name]))
                        for name in selected_roles
                    ]
                )
                upload_response = api_request(
                    "POST",
                    "/admin/documents",
                    token=token,
                    data=upload_data,
                    files={
                        "file": (
                            uploaded_file.name,
                            uploaded_file.getvalue(),
                            uploaded_file.type
                            or "application/octet-stream"
                        )
                    },
                    timeout=(5, 180)
                )

                document_id = upload_response["id"]

                st.success(
                    f"Uploaded {uploaded_file.name} "
                    f"(Document ID: {document_id})"
                )

                # 2. Queue background processing.
                job_response = api_request(
                    "POST",
                    f"/admin/documents/{document_id}/process",
                    token=token
                )

                st.info(
                    f"Processing job: "
                    f"{job_response['job_id']} "
                    f"({job_response['job_status']})"
                )

            except Exception as exc:

                st.error(
                    f"Could not upload or queue "
                    f"{uploaded_file.name}: {exc}"
                )

        st.success(
            "Upload operation completed. "
            "Check the processing jobs section for progress."
        )

    st.divider()

    # --------------------------------------
    # DOCUMENT LIST
    # --------------------------------------

    st.subheader("Company Documents")

    if st.button("Refresh documents"):

        st.rerun()

    try:

        documents = api_request(
            "GET",
            "/admin/documents",
            token=token
        )

        if not documents:

            st.info(
                "No documents have been uploaded yet."
            )

            return

        # Summary cards
        total_documents = len(documents)

        ready_documents = sum(
            1
            for document in documents
            if document["status"] == "ready"
        )

        failed_documents = sum(
            1
            for document in documents
            if document["status"] == "failed"
        )

        col1, col2, col3 = st.columns(3)

        col1.metric(
            "Total documents",
            total_documents
        )

        col2.metric(
            "Ready for search",
            ready_documents
        )

        col3.metric(
            "Failed processing",
            failed_documents
        )

        # Document records
        for document in documents:

            document_id = document["id"]

            with st.expander(
                f"{document['original_filename']} "
                f"— {document['status'].upper()}"
            ):

                left, right = st.columns(2)

                with left:

                    st.write(
                        f"**Document ID:** {document_id}"
                    )

                    st.write(
                        f"**Type:** {document['file_type']}"
                    )

                    st.write(
                        f"**Size:** "
                        f"{document['file_size_bytes']:,} bytes"
                    )

                    st.write(
                        f"**Uploaded by user:** "
                        f"{document['uploaded_by']}"
                    )

                with right:

                    st.write(
                        f"**Visibility:** "
                        f"{document['visibility']}"
                    )

                    st.write(
                        f"**Status:** "
                        f"{document['status']}"
                    )

                    st.write(
                        f"**Uploaded:** "
                        f"{document['created_at']}"
                    )

                if document["status"] == "ready":

                    st.success(
                        "This document is ready for retrieval."
                    )

                elif document["status"] == "processing":

                    st.info(
                        "This document is currently processing."
                    )

                else:

                    if st.button(
                        "Queue or retry processing",
                        key=f"process_{document_id}"
                    ):

                        try:

                            job = api_request(
                                "POST",
                                f"/admin/documents/{document_id}/process",
                                token=token
                            )

                            st.success(
                                f"Job {job['job_id']} "
                                f"has been scheduled."
                            )

                            st.rerun()

                        except Exception as exc:

                            st.error(str(exc))

                        st.divider()

                st.divider()

                st.write("**Document access permissions**")

                try:
                    departments = api_request(
                        "GET",
                        "/admin/departments",
                        token=token
                    )
                    department_lookup = {
                        department["name"]: department["id"]
                        for department in departments
                    }
                    roles = api_request("GET", "/admin/roles", token=token)
                    role_lookup = {
                        role["name"]: role["id"]
                        for role in roles
                        if role["is_active"]
                    }
                    current_permissions = api_request(
                        "GET",
                        f"/admin/documents/{document_id}/permissions",
                        token=token,
                    )

                    visibility_options = [
                        "all_employees",
                        "selected_departments",
                        "selected_roles",
                        "departments_and_roles",
                        "admin_only",
                    ]
                    selected_visibility = st.selectbox(
                        "Document visibility",
                        options=visibility_options,
                        index=visibility_options.index(document["visibility"]),
                        format_func=lambda value: {
                            "all_employees": "All employees",
                            "selected_departments": "Selected departments",
                            "selected_roles": "Selected roles",
                            "departments_and_roles": "Departments AND roles",
                            "admin_only": "Administrators only",
                        }[value],
                        key=f"visibility_{document_id}",
                    )

                    department_names_by_id = {
                        department_id: name
                        for name, department_id in department_lookup.items()
                    }
                    selected_department_names = [
                        department_names_by_id[department_id]
                        for department_id in current_permissions["department_ids"]
                        if department_id in department_names_by_id
                    ]
                    selected_departments = []
                    if selected_visibility in ("selected_departments", "departments_and_roles"):
                        selected_departments = st.multiselect(
                            "Authorized departments",
                            options=list(department_lookup),
                            default=[name for name in selected_department_names if name in department_lookup],
                            key=f"departments_{document_id}",
                        )

                    role_names_by_id = {role_id: name for name, role_id in role_lookup.items()}
                    selected_role_names = [
                        role_names_by_id[role_id]
                        for role_id in current_permissions["role_ids"]
                        if role_id in role_names_by_id
                    ]
                    selected_roles = []
                    if selected_visibility in ("selected_roles", "departments_and_roles"):
                        selected_roles = st.multiselect(
                            "Authorized custom roles",
                            options=list(role_lookup),
                            default=[name for name in selected_role_names if name in role_lookup],
                            key=f"roles_{document_id}",
                        )

                    if st.button(
                        "Save access permissions",
                        key=f"permissions_{document_id}"
                    ):
                        selected_ids = [
                            department_lookup[name]
                            for name in selected_departments
                        ]
                        selected_role_ids = [
                            role_lookup[name]
                            for name in selected_roles
                        ]
                        result = api_request(
                            "PATCH",
                            f"/admin/documents/{document_id}/permissions",
                            token=token,
                            json={
                                "visibility": selected_visibility,
                                "department_ids": selected_ids,
                                "role_ids": selected_role_ids,
                            }
                        )
                        if result["vector_metadata_synchronized"]:
                            st.success(
                                result["message"]
                            )
                        else:
                            st.warning(
                                "Permissions were saved in the "
                                "database, but vector metadata "
                                "synchronization is pending."
                            )
                        st.rerun()

                except Exception as exc:

                    st.error(
                        f"Could not manage permissions: {exc}"
                    )

                st.divider()
                st.write("**Document lifecycle**")

                replacement = st.file_uploader(
                    "Upload a replacement version",
                    type=["pdf", "docx", "txt", "png", "jpg", "jpeg", "webp", "tif", "tiff"],
                    key=f"replacement_{document_id}",
                )
                if st.button(
                    "Queue replacement",
                    key=f"replace_{document_id}",
                    disabled=replacement is None,
                ):
                    try:
                        result = api_request(
                            "POST",
                            f"/admin/documents/{document_id}/replace",
                            token=token,
                            files={
                                "file": (
                                    replacement.name,
                                    replacement.getvalue(),
                                    replacement.type or "application/octet-stream",
                                )
                            },
                            timeout=(5, 180),
                        )
                        st.success(
                            f"Replacement queued as version {result['version_number']}."
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

                if st.button(
                    "View version history",
                    key=f"history_{document_id}",
                ):
                    try:
                        history = api_request(
                            "GET",
                            f"/admin/documents/{document_id}/versions",
                            token=token,
                        )
                        for version in history["versions"]:
                            st.write(
                                f"v{version['version_number']} — "
                                f"{version['status']} — "
                                f"{'current' if version['is_current'] else 'not current'}"
                            )
                    except Exception as exc:
                        st.error(str(exc))

                if st.button(
                    "Soft-delete this document group",
                    key=f"delete_{document_id}",
                ):
                    try:
                        result = api_request(
                            "POST",
                            f"/admin/documents/{document_id}/delete",
                            token=token,
                        )
                        st.success(result["message"])
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    except Exception as exc:

        st.error(
            f"Could not load documents: {exc}"
        )

# BACKGROUND PROCESSING JOBS
# ------------------------------------------

def processing_jobs_page():

    st.title("Document Processing Jobs")

    st.caption(
        "Monitor background document ingestion."
    )

    token = st.session_state.admin_token

    status_filter = st.selectbox(
        "Filter by job status",

        options=[
            "all",
            "queued",
            "running",
            "succeeded",
            "failed"
        ]
    )

    if st.button("Refresh jobs"):

        st.rerun()

    endpoint = "/admin/jobs"

    if status_filter != "all":

        endpoint += (
            f"?job_status={status_filter}"
        )

    try:

        jobs = api_request(
            "GET",
            endpoint,
            token=token
        )

        if not jobs:

            st.info(
                "No background jobs found."
            )

            return

        # Summary metrics
        total_jobs = len(jobs)

        running_jobs = sum(
            1 for job in jobs
            if job["status"] == "running"
        )

        queued_jobs = sum(
            1 for job in jobs
            if job["status"] == "queued"
        )

        failed_jobs = sum(
            1 for job in jobs
            if job["status"] == "failed"
        )

        col1, col2, col3, col4 = st.columns(4)

        col1.metric("Jobs shown", total_jobs)

        col2.metric("Running", running_jobs)

        col3.metric("Queued", queued_jobs)

        col4.metric("Failed", failed_jobs)

        st.divider()

        # Display each job.
        for job in jobs:

            with st.container(border=True):

                header1, header2 = st.columns(
                    [3, 1]
                )

                with header1:

                    st.markdown(
                        f"**Job #{job['id']}**"
                    )

                    st.caption(
                        f"Type: {job['job_type']}"
                    )

                    st.caption(
                        f"Resource: "
                        f"{job['resource_type']} "
                        f"{job['resource_id']}"
                    )

                with header2:

                    st.write(
                        job["status"].upper()
                    )

                progress = int(
                    job.get("progress", 0)
                )

                st.progress(
                    min(max(progress, 0), 100)
                )

                st.write(
                    f"**Stage:** {job['stage']}"
                )

                st.write(
                    f"**Progress:** {progress}%"
                )

                st.write(
                    f"**Attempts:** "
                    f"{job['attempts']} / "
                    f"{job['max_attempts']}"
                )

                if job.get("last_error"):

                    st.error(
                        "Last error: "
                        f"{job['last_error']}"
                    )

                if job["status"] == "succeeded":

                    st.success(
                        "Processing completed successfully."
                    )

                elif job["status"] == "failed":

                    st.error(
                        "This job failed. "
                        "Check its error information."
                    )

                if job["status"] == "failed":
                    if st.button("Retry job", key=f"retry_job_{job['id']}"):
                        try:
                            api_request(
                                "POST",
                                f"/admin/jobs/{job['id']}/retry",
                                token=token,
                            )
                            st.success("Job queued for retry.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

                elif job["status"] == "queued":
                    if st.button("Cancel queued job", key=f"cancel_job_{job['id']}"):
                        try:
                            api_request(
                                "POST",
                                f"/admin/jobs/{job['id']}/cancel",
                                token=token,
                            )
                            st.success("Queued job cancelled.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

    except Exception as exc:

        st.error(
            f"Could not retrieve processing jobs: {exc}"
        )

# ANALYTICS PAGE
# ------------------------------------------

def analytics_page():

    st.title("System Analytics")

    st.caption(
        "Monitor AI model usage and system activity."
    )

    token = st.session_state.admin_token

    if st.button("Refresh analytics"):
        st.rerun()

    try:

        analytics = api_request(
            "GET",
            "/admin/analytics/overview",
            token=token
        )

        usage = analytics["model_usage"]

        # Main metrics
        col1, col2 = st.columns(2)

        col1.metric(
            "Total model calls",
            usage["total_calls"]
        )

        col2.metric(
            "Average model latency",
            f"{usage['average_latency_ms']:.2f} ms"
        )

        col1, col2, col3 = st.columns(3)

        col1.metric(
            "Input tokens",
            f"{usage['input_tokens']:,}"
        )

        col2.metric(
            "Output tokens",
            f"{usage['output_tokens']:,}"
        )

        col3.metric(
            "Total tokens",
            f"{usage['total_tokens']:,}"
        )

        st.divider()

        st.subheader("Model Operations")

        operations = analytics.get(
            "operations",
            []
        )

        if operations:

            st.dataframe(
                operations,
                use_container_width=True,
                hide_index=True
            )

        else:

            st.info(
                "No model usage records are available yet."
            )

        st.divider()

        st.subheader("Security and Audit Activity")

        st.metric(
            "Recorded failed audit actions",
            analytics["failed_audit_actions"]
        )

        events = analytics.get(
            "recent_audit_events",
            []
        )

        if events:

            display_events = [
                {
                    "User ID": event["actor_user_id"],
                    "Action": event["action"],
                    "Resource": event["resource_type"],
                    "Resource ID": event["resource_id"],
                    "Outcome": event["outcome"],
                    "Date": event["created_at"]
                }
                for event in events
            ]

            st.dataframe(
                display_events,
                use_container_width=True,
                hide_index=True
            )

        else:

            st.info(
                "No audit events have been recorded yet."
            )

    except Exception as exc:

        st.error(
            f"Could not load analytics: {exc}"
        )

# ADMIN OVERVIEW
# ------------------------------------------

def overview_page():

    st.title("Administrator Dashboard")

    profile = st.session_state.admin_profile

    st.write(
        f"Welcome, **{profile.get('full_name', 'Administrator')}**"
    )

    st.caption(
        "Manage your company's internal AI knowledge system."
    )

    token = st.session_state.admin_token

    try:

        documents = api_request(
            "GET",
            "/admin/documents",
            token=token
        )

        jobs = api_request(
            "GET",
            "/admin/jobs",
            token=token
        )

        ready_documents = sum(
            1
            for doc in documents
            if doc["status"] == "ready"
        )

        processing_jobs = sum(
            1
            for job in jobs
            if job["status"] == "running"
        )

        queued_jobs = sum(
            1
            for job in jobs
            if job["status"] == "queued"
        )

        failed_jobs = sum(
            1
            for job in jobs
            if job["status"] == "failed"
        )

        col1, col2 = st.columns(2)

        col1.metric(
            "Total documents",
            len(documents)
        )

        col2.metric(
            "Documents ready",
            ready_documents
        )

        col1, col2, col3 = st.columns(3)

        col1.metric(
            "Running jobs",
            processing_jobs
        )

        col2.metric(
            "Queued jobs",
            queued_jobs
        )

        col3.metric(
            "Failed jobs",
            failed_jobs
        )

        st.divider()

        st.subheader("Recent Background Jobs")

        if jobs:

            recent_jobs = [
                {
                    "Job ID": job["id"],
                    "Type": job["job_type"],
                    "Status": job["status"],
                    "Stage": job["stage"],
                    "Progress": f"{job['progress']}%"
                }
                for job in jobs[:5]
            ]

            st.dataframe(
                recent_jobs,
                use_container_width=True,
                hide_index=True
            )

        else:

            st.info(
                "No background jobs have been created."
            )

    except Exception as exc:

        st.error(
            f"Could not load dashboard overview: {exc}"
        )

# USER, ROLE, AND DEPARTMENT MANAGEMENT
# ------------------------------------------

def users_page():
    st.title("People and access")
    st.caption(
        "Invite employees to create their own password, then manage their "
        "account access here."
    )
    token = st.session_state.admin_token

    departments = api_request("GET", "/admin/departments", token=token)
    roles = api_request("GET", "/admin/roles", token=token)
    department_lookup = {department["name"]: department["id"] for department in departments}
    role_lookup = {role["name"]: role["id"] for role in roles if role["is_active"]}

    tab_invite, tab_manage = st.tabs(["Invite employee", "Existing accounts"])

    with tab_invite:
        st.info(
            "You will receive a one-time invitation link to share with the "
            "employee. They set their own password. Reissuing an invitation "
            "invalidates the previous link."
        )
        with st.form("invite_employee"):
            full_name = st.text_input("Full name")
            email = st.text_input("Work email")
            department_name = st.selectbox("Department", ["None"] + list(department_lookup))
            role_options = list(role_lookup)
            default_role_index = (
                role_options.index("Employee")
                if "Employee" in role_options
                else 0
            )
            role_name = st.selectbox(
                "Access role",
                role_options,
                index=default_role_index,
            ) if role_options else None
            submitted = st.form_submit_button(
                "Create invitation",
                type="primary",
                disabled=not role_options,
            )

        if submitted:
            if not full_name.strip() or not email.strip():
                st.warning("Full name and work email are required.")
            else:
                try:
                    invitation = api_request(
                        "POST",
                        "/admin/users/invitations",
                        token=token,
                        json={
                            "full_name": full_name.strip(),
                            "email": email.strip(),
                            "department_id": None if department_name == "None" else department_lookup[department_name],
                            "custom_role_id": role_lookup.get(role_name),
                        },
                    )
                    invite_url = (
                        f"{EMPLOYEE_APP_URL}/?invite="
                        f"{quote(invitation['token'], safe='')}"
                    )
                    st.success(
                        f"Invitation created for {invitation['email']}."
                    )
                    st.caption(
                        f"Expires {invitation['expires_at']}. Copy and share "
                        "this link using your organization's trusted channel."
                    )
                    st.code(invite_url, language=None)
                    st.link_button(
                        "Preview invitation",
                        invite_url,
                    )
                except Exception as exc:
                    st.error(str(exc))

    with tab_manage:
        search = st.text_input("Search users by name or email")
        users = api_request("GET", "/admin/users", token=token)
        filtered = [
            user for user in users
            if search.lower() in user["full_name"].lower() or search.lower() in user["email"].lower()
        ]
        for user in filtered:
            with st.expander(f"{user['full_name']} — {user['email']}"):
                st.write(f"**System role:** {user['role']}")
                st.write(f"**Status:** {'Active' if user['is_active'] else 'Inactive'}")
                department_names = {department_id: name for name, department_id in department_lookup.items()}
                role_names = {role_id: name for name, role_id in role_lookup.items()}
                department_name = st.selectbox(
                    "Department",
                    ["None"] + list(department_lookup),
                    index=(
                        list(department_lookup).index(department_names[user["department_id"]])
                        + 1
                        if user["department_id"] in department_names
                        else 0
                    ),
                    key=f"user_department_{user['id']}",
                )
                role_name = st.selectbox(
                    "Custom role",
                    list(role_lookup),
                    index=(
                        list(role_lookup).index(role_names[user["custom_role_id"]])
                        if user.get("custom_role_id") in role_names
                        else 0
                    ),
                    key=f"user_role_{user['id']}",
                )
                active = st.toggle(
                    "Account active",
                    value=user["is_active"],
                    key=f"user_active_{user['id']}",
                )
                if st.button("Save changes", key=f"save_user_{user['id']}"):
                    try:
                        api_request(
                            "PATCH",
                            f"/admin/users/{user['id']}",
                            token=token,
                            json={
                                "department_id": None if department_name == "None" else department_lookup[department_name],
                                "custom_role_id": role_lookup[role_name],
                                "is_active": active,
                            },
                        )
                        st.success("User updated.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))


def roles_page():
    st.title("Roles and Permissions")
    token = st.session_state.admin_token

    tab_create, tab_manage = st.tabs(["Create role", "Manage roles"])
    with tab_create:
        name = st.text_input("Role name")
        description = st.text_area("Description")
        if st.button("Create role", type="primary"):
            try:
                api_request(
                    "POST",
                    "/admin/roles",
                    token=token,
                    json={"name": name, "description": description},
                )
                st.success("Role created.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    with tab_manage:
        permissions = api_request("GET", "/admin/permissions", token=token)
        permission_codes = [permission["code"] for permission in permissions]
        roles = api_request("GET", "/admin/roles", token=token)
        for role in roles:
            with st.expander(role["name"]):
                st.write(role["description"] or "No description")
                if role["is_system_role"]:
                    st.caption("Protected system role")
                role_permission_data = api_request(
                    "GET",
                    f"/admin/roles/{role['id']}/permissions",
                    token=token,
                )

                selected = st.multiselect(
                    "Assigned permissions",
                    options=permission_codes,
                    default=role_permission_data["permission_codes"],
                    key=f"permissions_role_{role['id']}",
                )
                if st.button("Save permissions", key=f"save_role_{role['id']}"):
                    try:
                        api_request(
                            "PUT",
                            f"/admin/roles/{role['id']}/permissions",
                            token=token,
                            json={"permission_codes": selected},
                        )
                        st.success("Permissions updated.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

                if not role["is_system_role"]:
                    active = st.toggle(
                        "Role active",
                        value=role["is_active"],
                        key=f"role_active_{role['id']}",
                    )
                    if st.button("Apply status", key=f"role_status_{role['id']}"):
                        try:
                            api_request(
                                "PATCH",
                                f"/admin/roles/{role['id']}/status",
                                token=token,
                                json={"is_active": active},
                            )
                            st.success("Role status updated.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))


def departments_page():
    st.title("Department Management")
    token = st.session_state.admin_token

    tab_create, tab_manage = st.tabs(["Create department", "Existing departments"])
    with tab_create:
        name = st.text_input("Department name")
        code = st.text_input("Department code")
        description = st.text_area("Description")
        if st.button("Create department", type="primary"):
            try:
                api_request(
                    "POST",
                    "/admin/departments",
                    token=token,
                    json={"name": name, "code": code, "description": description},
                )
                st.success("Department created.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    with tab_manage:
        departments = api_request(
            "GET",
            "/admin/departments?include_inactive=true",
            token=token,
        )
        for department in departments:
            with st.expander(department["name"]):
                st.write(f"**Code:** {department['code']}")
                st.write(f"**Status:** {'Active' if department['is_active'] else 'Inactive'}")
                name = st.text_input(
                    "Department name",
                    value=department["name"],
                    key=f"department_name_{department['id']}",
                )
                code = st.text_input(
                    "Department code",
                    value=department["code"],
                    key=f"department_code_{department['id']}",
                )
                description = st.text_area(
                    "Description",
                    value=department["description"] or "",
                    key=f"department_description_{department['id']}",
                )
                if st.button("Save department", key=f"save_department_{department['id']}"):
                    try:
                        api_request(
                            "PATCH",
                            f"/admin/departments/{department['id']}",
                            token=token,
                            json={
                                "name": name,
                                "code": code,
                                "description": description,
                            },
                        )
                        st.success("Department updated.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

                active = st.toggle(
                    "Department active",
                    value=department["is_active"],
                    key=f"department_active_{department['id']}",
                )
                if st.button("Apply status", key=f"department_status_{department['id']}"):
                    try:
                        api_request(
                            "PATCH",
                            f"/admin/departments/{department['id']}/status",
                            token=token,
                            json={"is_active": active},
                        )
                        st.success("Department status updated.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))


def admin_chat_page():
    token = st.session_state.admin_token
    st.title("AI Assistant")
    st.caption(
        "Ask questions grounded in company documents you are authorized to access."
    )

    try:
        conversations = api_request(
            "GET",
            "/chat/conversations",
            token=token,
        )
    except Exception as exc:
        st.error(f"Could not load conversation history: {exc}")
        return

    conversation_lookup = {
        conversation["id"]: conversation
        for conversation in conversations
    }
    active_id = st.session_state.admin_chat_conversation_id
    if active_id is not None and active_id not in conversation_lookup:
        active_id = None
        st.session_state.admin_chat_conversation_id = None
        st.session_state.admin_chat_messages = []

    control_column, _ = st.columns([1, 3])
    with control_column:
        if st.button(
            "New conversation",
            type="primary",
            use_container_width=True,
        ):
            st.session_state.admin_chat_conversation_id = None
            st.session_state.admin_chat_messages = []
            st.session_state["admin_chat_selection"] = None
            st.rerun()

    options = [None, *conversation_lookup]
    labels = {
        conversation_id: (
            conversation_lookup[conversation_id].get("title")
            or "New conversation"
        )
        for conversation_id in conversation_lookup
    }
    if (
        "admin_chat_selection" not in st.session_state
        or st.session_state["admin_chat_selection"] not in options
    ):
        st.session_state["admin_chat_selection"] = active_id

    selected_id = st.selectbox(
        "Recent conversations",
        options,
        index=(
            options.index(active_id)
            if active_id in options
            else 0
        ),
        format_func=lambda value: (
            "Start a new conversation"
            if value is None
            else labels.get(value, "Conversation")
        ),
        key="admin_chat_selection",
    )

    if selected_id != st.session_state.admin_chat_conversation_id:
        st.session_state.admin_chat_conversation_id = selected_id
        if selected_id is None:
            st.session_state.admin_chat_messages = []
        else:
            try:
                response = api_request(
                    "GET",
                    f"/chat/conversations/{selected_id}/messages",
                    token=token,
                )
                st.session_state.admin_chat_messages = response.get(
                    "messages",
                    [],
                )
            except Exception as exc:
                st.error(f"Could not load this conversation: {exc}")
                return

    messages = st.session_state.admin_chat_messages
    if not messages:
        st.markdown("### What would you like to understand?")
        st.write(
            "Ask about company policies, procedures, or other internal "
            "documents. Answers use the same permission-aware search as "
            "employee conversations."
        )

    for message in messages:
        role = message.get("role")
        if role not in ("user", "assistant"):
            continue
        with st.chat_message(role):
            st.markdown(message.get("content", ""))
            sources = message.get("sources") or []
            if role == "assistant" and sources:
                with st.expander(f"Sources ({len(sources)})"):
                    for source in sources:
                        st.markdown(
                            f"**[{source.get('source_id', 'Source')}] "
                            f"{source.get('document_name', 'Company document')}**"
                        )
                        if source.get("page_number") is not None:
                            st.caption(f"Page {source['page_number']}")
                        elif source.get("source_label"):
                            st.caption(source["source_label"])
                        if source.get("excerpt"):
                            st.write(source["excerpt"])

    prompt = st.chat_input("Ask about company knowledge...")
    if not prompt:
        return

    payload = {"message": prompt}
    if st.session_state.admin_chat_conversation_id is not None:
        payload["conversation_id"] = (
            st.session_state.admin_chat_conversation_id
        )

    try:
        with st.spinner("Searching company knowledge..."):
            response = api_request(
                "POST",
                "/chat",
                token=token,
                json=payload,
            )
        st.session_state.admin_chat_conversation_id = response[
            "conversation_id"
        ]
        st.session_state["admin_chat_selection"] = response[
            "conversation_id"
        ]
        st.session_state.admin_chat_messages.extend(
            [
                {"role": "user", "content": prompt},
                {
                    "role": "assistant",
                    "content": response["answer"],
                    "sources": response.get("sources", []),
                },
            ]
        )
        st.rerun()
    except Exception as exc:
        st.error(f"Your message could not be processed: {exc}")


# ------------------------------------------
# MAIN NAVIGATION
# ------------------------------------------

st.sidebar.title("Company AI")

st.sidebar.caption(
    "Administrator workspace"
)

st.sidebar.divider()

profile = st.session_state.admin_profile

st.sidebar.write(
    f"**{profile.get('full_name', 'Administrator')}**"
)

st.sidebar.caption(
    profile.get("email", "")
)

selected_page = st.sidebar.radio(
    "Navigation",

    [
        "Overview",
        "AI Assistant",
        "Users",
        "Roles",
        "Departments",
        "Documents",
        "Processing Jobs",
        "Analytics"
    ]
)

st.sidebar.divider()

if st.sidebar.button(
    "Sign out",
    use_container_width=True
):

    clear_admin_session()

    st.rerun()

if selected_page == "Overview":

    overview_page()

elif selected_page == "AI Assistant":

    admin_chat_page()

elif selected_page == "Users":

    users_page()

elif selected_page == "Roles":

    roles_page()

elif selected_page == "Departments":

    departments_page()

elif selected_page == "Documents":

    documents_page()

elif selected_page == "Processing Jobs":

    processing_jobs_page()

elif selected_page == "Analytics":

    analytics_page()