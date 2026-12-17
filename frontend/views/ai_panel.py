
"""
Shared helpers for CodeInsight views.

Used by both app.py (uploads / pasted code) and views/repository.py
(GitHub repositories), so the two flows cannot drift apart.
"""

import os
from html import escape
from pathlib import Path, PurePosixPath

import requests
import streamlit as st

from views.language_tools import extension_for, highlight_language


# ==========================================================
# CONFIGURATION
# ==========================================================

def _secret(name, default=""):
    """
    Read settings in this order:
    1. Environment variables
    2. Streamlit secrets.toml
    3. Default value
    """

    value = os.getenv(name)

    if value:
        return value

    secret_files = (
        Path.home() / ".streamlit" / "secrets.toml",
        Path.cwd() / ".streamlit" / "secrets.toml",
    )

    if any(path.exists() for path in secret_files):
        try:
            return st.secrets.get(name, default)
        except Exception:
            pass

    return default


API_BASE = _secret(
    "API_BASE",
    "https://codeinsight-backend-zgu1.onrender.com"
).rstrip("/")

API_KEY = _secret("API_KEY", "")

FULL_URL = f"{API_BASE}/analyze/full"
GITHUB_URL = f"{API_BASE}/analyze/github"
COMPLEXITY_URL = f"{API_BASE}/analyze/complexity"
EXPLAIN_URL = f"{API_BASE}/ai/explain"
OPTIMIZE_URL = f"{API_BASE}/ai/optimize"
HEALTH_URL = f"{API_BASE}/health"

MAX_CODE_CHARS = 100_000

WAKE_MESSAGE = (
    "The analysis service is unavailable or still waking up. "
    "This can take up to a minute. Please try again shortly."
)

MIME_TYPES = {
    "Python": "text/x-python",
    "JavaScript": "text/javascript",
    "TypeScript": "text/typescript",
    "Java": "text/x-java-source",
    "C": "text/x-c",
    "C++": "text/x-c++",
    "HTML": "text/html",
    "CSS": "text/css",
    "SQL": "application/sql",
    "Shell": "text/x-shellscript",
}

SPECIAL_BASENAMES = {
    "Dockerfile",
    "Makefile",
    "CMakeLists.txt"
}

BUTTON_FULL = {"use_container_width": True}
TABLE_FULL = {"use_container_width": True}


# ==========================================================
# BACKEND COMMUNICATION
# ==========================================================

def _headers():
    return {"X-API-Key": API_KEY} if API_KEY else {}


def post_json(url, payload, timeout=180):
    """
    Send a POST request to the backend.

    Returns the JSON response on success.
    Displays the actual backend error on failure.
    """

    code = payload.get("code")

    if code is not None and len(code) > MAX_CODE_CHARS:
        st.error(
            f"This file is too long to analyze "
            f"(limit: {MAX_CODE_CHARS:,} characters)."
        )
        return None

    try:
        response = requests.post(
            url,
            json=payload,
            headers=_headers(),
            timeout=timeout
        )

    except requests.exceptions.Timeout:
        st.error(
            "The analysis request timed out. Please try again."
        )
        return None

    except requests.exceptions.ConnectionError:
        st.error(
            "Cannot connect to the backend. "
            "Please check whether the service is running."
        )
        return None

    except requests.exceptions.RequestException as error:
        st.error(f"Request failed: {error}")
        return None

    if response.status_code == 200:
        try:
            return response.json()

        except ValueError:
            st.error("The backend returned an invalid response.")
            return None

    # Extract the actual error returned by FastAPI.
    try:
        error_data = response.json()

        if isinstance(error_data, dict):
            message = error_data.get(
                "detail",
                response.text
            )
        else:
            message = response.text

    except ValueError:
        message = response.text

    if response.status_code in (502, 503, 504):
        st.error(
            f"Backend analysis error ({response.status_code}): "
            f"{message}"
        )
        return None

    st.error(
        f"Request failed ({response.status_code}): {message}"
    )

    return None


def check_backend():
    """Check whether the backend is available."""

    try:
        response = requests.get(
            HEALTH_URL,
            headers=_headers(),
            timeout=60
        )

        response.raise_for_status()
        return True

    except requests.exceptions.RequestException:
        return False


def ai_payload(source_code, language, filename):
    """Build a common request payload for backend endpoints."""

    return {
        "code": source_code,
        "language": language or "Auto",
        "filename": filename or None
    }


# ==========================================================
# DOWNLOAD HELPERS
# ==========================================================

def get_mime_type(language):
    return MIME_TYPES.get(language, "text/plain")


def optimized_filename(display_name, language):
    """Generate a filename with the correct extension."""

    original = PurePosixPath(display_name or "code").name

    if original in SPECIAL_BASENAMES:
        return f"{original}.optimized"

    path = PurePosixPath(original)
    suffix = path.suffix or extension_for(language)

    return f"optimized_{path.stem}{suffix}"


# ==========================================================
# SMALL DISPLAY HELPERS
# ==========================================================

def display_bullets(items):
    """Display lists and dictionaries as bullet points."""

    if not items:
        return

    if isinstance(items, dict):
        for name, value in items.items():
            st.markdown(f"- **{name}:** {value}")
        return

    if isinstance(items, list):
        for item in items:
            st.markdown(f"- {item}")
        return

    st.write(items)


def report_heading(title, hint="", meta="", level=3):
    """Display a consistent report heading."""

    hint_html = (
        f'<p class="rh-hint">{escape(str(hint))}</p>'
        if hint else ""
    )

    meta_html = (
        f'<div class="rh-meta">{meta}</div>'
        if meta else ""
    )

    st.markdown(
        f'<div class="rh">'
        f'<h{level}>{escape(str(title))}</h{level}>'
        f'{meta_html}{hint_html}'
        f'</div>',
        unsafe_allow_html=True
    )


def pill(text, kind="neutral"):
    """Create a small status label."""

    return (
        f'<span class="pill pill-{kind}">'
        f'{escape(str(text))}'
        f'</span>'
    )


def readable_column():
    """Use the full width of the page for text."""

    return st.container()


# ==========================================================
# COMPLEXITY ANALYSIS DISPLAY
# ==========================================================

def display_complexity_results(complexity):
    """
    Display detailed time and space complexity results.
    """

    if not complexity:
        st.info("Complexity analysis is not available.")
        return

    if not isinstance(complexity, dict):
        st.error("Unexpected complexity response format.")
        return

    if complexity.get("error"):
        st.error(complexity["error"])
        return

    report_heading("Time and space complexity")

    # Main complexity metrics
    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Time complexity",
        complexity.get("time_complexity", "N/A")
    )

    col2.metric(
        "Space complexity",
        complexity.get("space_complexity", "N/A")
    )

    col3.metric(
        "Confidence",
        complexity.get("confidence", "N/A")
    )

    # Time complexity explanation
    report_heading("Time complexity details", level=3)

    with readable_column():
        st.write(
            complexity.get(
                "time_explanation",
                complexity.get(
                    "time_complexity_explanation",
                    "No time complexity explanation available."
                )
            )
        )

    st.divider()

    # Space complexity explanation
    report_heading("Space complexity details", level=3)

    with readable_column():
        st.write(
            complexity.get(
                "space_explanation",
                complexity.get(
                    "space_complexity_explanation",
                    "No space complexity explanation available."
                )
            )
        )

    # Function-level complexity
    function_rows = complexity.get("function_complexities") or []

    if isinstance(function_rows, list) and function_rows:

        st.divider()

        report_heading("Function-level complexity", level=3)

        rows = []

        for row in function_rows:

            if not isinstance(row, dict):
                continue

            rows.append({
                "Function": row.get("name", ""),
                "Time complexity": row.get("time_complexity", ""),
                "Space complexity": row.get("space_complexity", "")
            })

        if rows:
            st.dataframe(
                rows,
                **TABLE_FULL
            )

    # Additional analysis sections
    note_sections = [
        ("Detailed analysis", "analysis_details"),
        ("Assumptions", "assumptions"),
        ("Possible improvements", "improvements")
    ]

    for title, key in note_sections:

        value = complexity.get(key)

        if value:

            st.divider()

            report_heading(title, level=3)

            with readable_column():
                display_bullets(value)


# ==========================================================
# CODE EXPLANATION
# ==========================================================

def display_explanation(explanation):
    """Display the generated code explanation."""

    report_heading("Code explanation")

    if isinstance(explanation, dict):
        explanation = explanation.get(
            "explanation",
            explanation
        )

    if isinstance(explanation, dict):
        st.json(explanation)
        return

    with readable_column():
        st.markdown(str(explanation))


# ==========================================================
# CODE OPTIMIZATION
# ==========================================================

# ==========================================================
# CODE OPTIMIZATION
# Replace the whole existing display_optimization() function
# in views/ai_panel.py with this one.
# ==========================================================

def display_optimization(
    optimization,
    original_code,
    display_name,
    file_key,
    language
):
    """Display a side-by-side comparison, the reasoning and a download."""

    report_heading(
        "Code optimization",
        "Compare your original code with the optimized version."
    )

    if not optimization:
        st.info("No optimization result available.")
        return

    if not isinstance(optimization, dict):
        st.error("Unexpected optimization response format.")
        return

    optimized_code = optimization.get("optimized_code", "")

    if not optimized_code:
        st.info("No optimized code was returned.")
        return

    code_language = highlight_language(language)

    # ------------------------------------------------------
    # Comparison (the only code section)
    # ------------------------------------------------------

    col1, col2 = st.columns(2, gap="medium")

    with col1:
        st.markdown("**Original**")
        st.code(
            original_code,
            language=code_language
        )

    with col2:
        st.markdown("**Optimized**")
        st.code(
            optimized_code,
            language=code_language
        )

    # ------------------------------------------------------
    # Explanation that justifies the changes
    # ------------------------------------------------------

    summary = optimization.get("summary")
    changes = optimization.get("changes") or []

    report_heading(
        "Why these changes",
        "What was improved and the reason behind each change."
    )

    # The key gives this container the CSS class
    # st-key-opt_explanation, which justifies the text.
    with st.container(key="opt_explanation"):

        if summary:
            st.markdown(summary)

        if changes:
            display_bullets(changes)

        if not summary and not changes:
            st.info("No explanation was provided for these changes.")

    st.download_button(
        label="Download optimized code",
        data=optimized_code,
        file_name=optimized_filename(
            display_name,
            language
        ),
        mime=get_mime_type(language),
        key=f"download_{file_key}",
        type="primary"
    )

    st.warning(
        "Generated code has not been executed or tested. "
        "Review and test it before using it. "
        "Your original source code remains unchanged."
    )

# ==========================================================
# CODE ASSISTANT
# COMPLEXITY + EXPLANATION + OPTIMIZATION
# ==========================================================

def display_ai_buttons(
    source_code,
    ai_results,
    file_key,
    display_name,
    language
):
    """
    Display three independent actions.

    1. Complexity of the Code
    2. Explain Code
    3. Optimize Code

    Only the currently selected action's result is displayed.
    """

    if not isinstance(ai_results, dict):
        ai_results = {}

    st.divider()

    report_heading(
        "Code assistant",
        f"Understand your {language} code and explore possible improvements."
    )

    # Three action buttons
    complexity_col, explain_col, optimize_col = st.columns(3)

    # ------------------------------------------------------
    # COMPLEXITY BUTTON
    # ------------------------------------------------------

    with complexity_col:

        if st.button(
            "Complexity of the Code",
            key=f"complexity_{file_key}",
            **BUTTON_FULL,
            type="primary"
        ):

            ai_results["selected_action"] = "complexity"

            # Clear previous result before making a new request.
            ai_results["complexity"] = None

            with st.spinner(
                "Analyzing time and space complexity..."
            ):

                result = post_json(
                    COMPLEXITY_URL,
                    ai_payload(
                        source_code,
                        language,
                        display_name
                    )
                )

            if result is not None:

                # The backend may return the complexity fields
                # directly or inside complexity_analysis.
                complexity = result.get(
                    "complexity_analysis",
                    result
                )

                if isinstance(complexity, dict):

                    ai_results["complexity"] = complexity

                else:

                    ai_results["complexity"] = {
                        "error": (
                            "Unexpected complexity response format."
                        )
                    }

            else:

                ai_results["complexity"] = {
                    "error": (
                        "Complexity analysis request failed. "
                        "Please check the backend and try again."
                    )
                }

    # ------------------------------------------------------
    # EXPLAIN CODE BUTTON
    # ------------------------------------------------------

    with explain_col:

        if st.button(
            "Explain Code",
            key=f"explain_{file_key}",
            **BUTTON_FULL,
            type="primary"
        ):

            ai_results["selected_action"] = "explanation"
            ai_results["explanation"] = None

            with st.spinner("Preparing the explanation..."):

                result = post_json(
                    EXPLAIN_URL,
                    ai_payload(
                        source_code,
                        language,
                        display_name
                    )
                )

            if result is not None:

                explanation = result.get("explanation")

                if explanation:

                    ai_results["explanation"] = explanation

                else:

                    ai_results["explanation"] = None

                    st.error(
                        "The service did not return an explanation."
                    )

    # ------------------------------------------------------
    # OPTIMIZE CODE BUTTON
    # ------------------------------------------------------

    with optimize_col:

        if st.button(
            "Optimize Code",
            key=f"optimize_{file_key}",
            **BUTTON_FULL,
            type="primary"
        ):

            ai_results["selected_action"] = "optimization"
            ai_results["optimization"] = None

            with st.spinner("Preparing optimized code..."):

                result = post_json(
                    OPTIMIZE_URL,
                    ai_payload(
                        source_code,
                        language,
                        display_name
                    )
                )

            if result is not None:

                if result.get("optimized_code"):

                    ai_results["optimization"] = result

                else:

                    ai_results["optimization"] = None

                    st.error(
                        "The service did not return optimized code."
                    )

    # ======================================================
    # DISPLAY ONLY THE SELECTED ACTION RESULT
    # ======================================================

    selected_action = ai_results.get("selected_action")

    # ------------------------------------------------------
    # COMPLEXITY RESULT
    # ------------------------------------------------------

    if selected_action == "complexity":

        st.divider()

        complexity = ai_results.get("complexity")

        if complexity is not None:

            display_complexity_results(complexity)

        else:

            st.info(
                "Complexity analysis could not be completed. "
                "Please try again."
            )

    # ------------------------------------------------------
    # EXPLANATION RESULT
    # ------------------------------------------------------

    elif selected_action == "explanation":

        st.divider()

        explanation = ai_results.get("explanation")

        if explanation:

            display_explanation(explanation)

        else:

            st.info(
                "No explanation is currently available."
            )

    # ------------------------------------------------------
    # OPTIMIZATION RESULT
    # ------------------------------------------------------

    elif selected_action == "optimization":

        st.divider()

        optimization = ai_results.get("optimization")

        if optimization:

            display_optimization(
                optimization,
                source_code,
                display_name,
                file_key,
                language
            )

        else:

            st.info(
                "No optimization result is currently available."
            )
