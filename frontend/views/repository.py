
"""
GitHub repository view for CodeInsight.

Public names used by app.py:
    analyze_repository
    display_repository_results
    display_structure_details
"""

import requests
import streamlit as st

from views.ai_panel import (
    BUTTON_FULL,
    GITHUB_URL,
    WAKE_MESSAGE,
    _headers,
    display_ai_buttons,
    pill,
    report_heading,
    TABLE_FULL,
)

from views.language_tools import highlight_language, is_python


# ==========================================================
# SESSION STATE
# ==========================================================

def initialize_repository_state():

    defaults = {
        "repository_data": None,
        "repository_url": "",
        "selected_repository_file": None,
        "ai_results_by_file": {},
        "_current_repository_url": None,
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


# ==========================================================
# GITHUB REPOSITORY ANALYSIS API
# ==========================================================

def analyze_repository(repo_url):

    initialize_repository_state()

    try:
        response = requests.post(
            GITHUB_URL,
            json={"repo_url": repo_url},
            headers=_headers(),
            timeout=300
        )

    except requests.exceptions.Timeout:
        st.error(
            "Repository analysis timed out. Please try again."
        )
        return None

    except requests.exceptions.ConnectionError:
        st.error(WAKE_MESSAGE)
        return None

    except requests.exceptions.RequestException as error:
        st.error(f"Request error: {error}")
        return None

    if response.status_code == 200:

        try:
            result = response.json()
        except ValueError:
            st.error("The backend returned an invalid response.")
            return None

        st.session_state["repository_url"] = repo_url
        st.session_state["selected_repository_file"] = None
        st.session_state["ai_results_by_file"] = {}
        st.session_state["_current_repository_url"] = repo_url

        return result

    if response.status_code in (502, 503, 504):
        st.error(WAKE_MESSAGE)
        return None

    try:
        message = response.json().get(
            "detail",
            "Unable to analyze repository."
        )
    except ValueError:
        message = response.text

    st.error(f"Repository analysis failed: {message}")

    return None


# ==========================================================
# AST STRUCTURE DISPLAY
# ==========================================================

def docstring_label(value):

    if value is True:
        return "Yes"

    if value is False:
        return "No"

    return ""


def display_structure_details(ast_results):

    if not isinstance(ast_results, dict):
        return

    functions = ast_results.get("functions") or []
    classes = ast_results.get("classes") or []
    imports = ast_results.get("imports") or []

    if not (functions or classes or imports):
        return

    with st.expander(
        "View functions, classes and imports",
        expanded=False
    ):

        if functions:

            st.markdown("**Functions and methods**")

            st.dataframe(
                [
                    {
                        "Name": item.get("name", ""),
                        "Type": item.get("type", "function"),
                        "Line": item.get("line"),
                        "Length (lines)": item.get("lines"),
                        "Arguments": ", ".join(
                            item.get("arguments") or []
                        ),
                        "Docstring": docstring_label(
                            item.get("has_docstring")
                        )
                    }
                    for item in functions
                    if isinstance(item, dict)
                ],
                **TABLE_FULL
            )

        if classes:

            st.markdown("**Classes**")

            st.dataframe(
                [
                    {
                        "Name": item.get("name", ""),
                        "Line": item.get("line"),
                        "Methods": ", ".join(
                            item.get("methods") or []
                        ),
                        "Docstring": docstring_label(
                            item.get("has_docstring")
                        )
                    }
                    for item in classes
                    if isinstance(item, dict)
                ],
                **TABLE_FULL
            )

        if imports:

            st.markdown("**Imports**")

            st.dataframe(
                [
                    {"Module": name}
                    for name in imports
                ],
                **TABLE_FULL
            )


# ==========================================================
# COMMON BUG DETECTION DISPLAY
# ==========================================================

def display_bug_analysis(bug_results, language):

    if is_python(language):

        report_heading(
            "Code quality and bug detection",
            "Python code quality checks using Ruff."
        )

    else:

        report_heading(
            "Bug detection",
            f"Potential programming issues identified in {language} code."
        )

    if bug_results is None:

        st.info(
            "Bug detection results are not available for this file."
        )
        return

    if not isinstance(bug_results, dict):

        st.warning(
            "The bug detection response has an unexpected format."
        )
        return

    if bug_results.get("error"):

        st.error(
            f"Bug detection failed: {bug_results.get('error')}"
        )
        return

    issues = bug_results.get("issues")

    if not isinstance(issues, list):

        st.warning(
            "The backend did not return a valid issue list."
        )
        return

    valid_issues = [
        issue
        for issue in issues
        if isinstance(issue, dict)
    ]

    # Calculate count from actual issue records.
    total_issues = len(valid_issues)

    st.metric(
        "Total issues detected",
        total_issues
    )

    summary = bug_results.get("summary")

    if summary:
        st.write(summary)

    if not valid_issues:

        st.success(
            "No code issues were detected."
        )
        return

    # Issues overview table.

    table_rows = []

    for issue in valid_issues:

        table_rows.append({

            "Issue": issue.get(
                "code",
                issue.get("id", "N/A")
            ),

            "Category": issue.get(
                "category",
                issue.get("type", "General")
            ),

            "Severity": issue.get(
                "severity",
                "Unknown"
            ),

            "Line": issue.get(
                "line",
                issue.get("line_number", "N/A")
            ),

            "Confidence": issue.get(
                "confidence",
                "N/A"
            ),

            "Description": issue.get(
                "message",
                issue.get(
                    "description",
                    "No description available."
                )
            )
        })

    st.dataframe(
        table_rows,
        **TABLE_FULL
    )

    # Detailed issue explanations.

    report_heading("Issue details")

    for index, issue in enumerate(valid_issues, start=1):

        message = issue.get(
            "message",
            issue.get(
                "description",
                f"Potential issue {index}"
            )
        )

        line = issue.get(
            "line",
            issue.get("line_number", "N/A")
        )

        severity = issue.get(
            "severity",
            "Unknown"
        )

        with st.expander(
            f"{index}. {message} "
            f"(Line {line} | {severity})",
            expanded=False
        ):

            category = issue.get(
                "category",
                issue.get("type")
            )

            confidence = issue.get("confidence")

            if category:
                st.write(f"**Category:** {category}")

            st.write(f"**Severity:** {severity}")
            st.write(f"**Line:** {line}")

            if confidence:
                st.write(
                    f"**Confidence:** {confidence}"
                )

            explanation = issue.get("explanation")

            if explanation:
                st.write("**Explanation**")
                st.write(explanation)

            suggestion = issue.get(
                "suggestion",
                issue.get("recommended_fix")
            )

            if suggestion:
                st.write("**Suggested correction**")
                st.write(suggestion)


# ==========================================================
# PYTHON STATIC ANALYSIS
# ==========================================================

def display_static_analysis(selected_data):

    ast_results = selected_data.get("ast_analysis")

    if not isinstance(ast_results, dict):
        return

    report_heading("Code structure")

    if ast_results.get("valid_syntax", True) is False:

        error = ast_results.get("syntax_error") or {}

        st.error(
            f"Error: {error.get('message', 'Unknown error')}"
        )

        st.write(
            f"Line: {error.get('line') or 'N/A'}"
        )

        st.write(
            f"Column: {error.get('column') or 'N/A'}"
        )

    else:

        col1, col2, col3, col4 = st.columns(4)

        col1.metric(
            "Total lines",
            ast_results.get("total_lines", 0)
        )

        col2.metric(
            "Functions and methods",
            ast_results.get("function_count", 0)
        )

        col3.metric(
            "Classes",
            ast_results.get("class_count", 0)
        )

        col4.metric(
            "Imports",
            ast_results.get("import_count", 0)
        )

        display_structure_details(ast_results)


# ==========================================================
# REPOSITORY SUMMARY
# ==========================================================

def display_repository_summary(data):

    repository = data.get("repository") or {}
    summary = data.get("repository_summary") or {}

    report_heading(
        repository.get("name") or "Repository",
        repository.get("description") or "",
        meta=pill(
            f"Branch: {repository.get('default_branch', 'N/A')}"
        ),
        level=2
    )

    col1, col2, col3, col4, col5 = st.columns(5)

    col1.metric(
        "Files analyzed",
        summary.get("total_files_analyzed", 0)
    )

    col2.metric(
        "Python files",
        summary.get("total_python_files_found", 0)
    )

    col3.metric(
        "Python syntax errors",
        summary.get("invalid_python_files", 0)
    )

    col4.metric(
        "Total bug issues",
        summary.get("total_bug_issues", 0)
    )

    col5.metric(
        "Complexity analyses",
        summary.get("complexity_files_analyzed", 0)
    )

    # Complexity status.

    not_applicable = summary.get(
        "complexity_not_applicable_files",
        0
    )

    if not_applicable > 0:

        st.info(
            f"Complexity analysis is not applicable "
            f"to {not_applicable} file(s), such as "
            "HTML, CSS and configuration files."
        )

    complexity_failed = summary.get(
        "complexity_files_failed",
        0
    )

    if complexity_failed > 0:

        st.warning(
            f"Complexity analysis failed for "
            f"{complexity_failed} file(s)."
        )

    bug_failed = summary.get(
        "bug_detection_files_failed",
        0
    )

    if bug_failed > 0:

        st.warning(
            f"Bug detection failed for "
            f"{bug_failed} file(s)."
        )

    st.caption(
        f"{summary.get('total_supported_files_found', 0)} "
        f"supported files found, "
        f"{repository.get('files_fetched', 0)} fetched."
    )

    skipped = [

        (
            "over the file limit",
            repository.get("files_skipped_by_file_limit", 0)
        ),

        (
            "larger than 100 KB",
            repository.get("files_skipped_by_size", 0)
        ),

        (
            "over the total size limit",
            repository.get("files_skipped_by_total_size", 0)
        ),

        (
            "could not be read",
            repository.get("files_skipped_by_download_error", 0)
        ),
    ]

    notes = [
        f"{count} {reason}"
        for reason, count in skipped
        if count
    ]

    if notes:

        st.caption(
            "Files not analyzed: "
            + ", ".join(notes)
            + "."
        )


# ==========================================================
# SELECTED FILE RESULTS
# ==========================================================

def display_repository_results(data):

    initialize_repository_state()

    if not isinstance(data, dict) or not data:

        st.info(
            "No repository analysis results available."
        )
        return

    file_results = data.get("file_results", [])

    if not isinstance(file_results, list) or not file_results:

        st.warning(
            "No supported source files were found in this repository."
        )
        return

    # Preserve existing expander styling.

    st.markdown(
        """
        <style>
        div[data-testid="stExpander"] {
            margin-top: 0 !important;
            margin-bottom: 0 !important;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    # Repository summary.

    display_repository_summary(data)

    st.divider()

    report_heading(
        "File analysis",
        "Select a file to see its report."
    )

    # Keep only valid file entries.

    file_results = [
        item
        for item in file_results
        if isinstance(item, dict) and item.get("file")
    ]

    if not file_results:

        st.warning(
            "No valid file analysis results are available."
        )
        return

    file_options = [
        item["file"]
        for item in file_results
    ]

    repository = data.get("repository") or {}

    repository_name = repository.get(
        "name",
        "repository"
    )

    current_repo_url = st.session_state.get(
        "repository_url",
        ""
    )

    # Reset selection when repository changes.

    if (
        st.session_state.get("_current_repository_url")
        != current_repo_url
    ):

        st.session_state["_current_repository_url"] = (
            current_repo_url
        )

        st.session_state["selected_repository_file"] = (
            file_options[0]
        )

        st.session_state["ai_results_by_file"] = {}

    if (
        st.session_state.get("selected_repository_file")
        not in file_options
    ):

        st.session_state["selected_repository_file"] = (
            file_options[0]
        )

    language_by_file = {
        item["file"]: item.get("language", "Unknown")
        for item in file_results
    }

    selected_file = st.selectbox(
        "Select a file",
        options=file_options,
        format_func=lambda path: (
            f"{path} ({language_by_file[path]})"
        ),
        key="selected_repository_file"
    )

    selected_data = next(
        (
            item
            for item in file_results
            if item["file"] == selected_file
        ),
        None
    )

    if selected_data is None:

        st.error(
            "Unable to load the selected file."
        )
        return

    # Selected file information.

    language = selected_data.get(
        "language",
        "Unknown"
    )

    source_code = selected_data.get(
        "source_code",
        ""
    )

    status = selected_data.get(
        "status",
        "Unknown"
    )

    meta = pill(language)

    if is_python(language):

        if status == "Syntax Error":

            meta += pill(
                "Syntax error",
                "bad"
            )

        else:

            meta += pill(
                "Syntax OK",
                "ok"
            )

    report_heading(
        selected_file,
        meta=meta
    )

    if (
        is_python(language)
        and status == "Syntax Error"
    ):

        st.error(
            "This file contains Python syntax errors."
        )

    # Source code.

    with st.expander(
        "View source code",
        expanded=False
    ):

        st.code(
            source_code,
            language=highlight_language(language)
        )

    # Stop actions for invalid Python.

    if (
        is_python(language)
        and status == "Syntax Error"
    ):

        st.warning(
            "Fix the syntax errors before requesting "
            "complexity analysis, explanation, or optimization."
        )

        return

    # Unique session key for the selected file.

    file_key = (
        f"{current_repo_url}::{repository_name}::{selected_file}"
    ).replace("/", "_")

    # Python AST structure.

    if is_python(language):
        display_static_analysis(selected_data)

    # Bug detection for ALL supported languages.

    display_bug_analysis(
        selected_data.get("bug_analysis"),
        language
    )

    # Complexity, explanation and optimization actions.

    ai_results = (
        st.session_state["ai_results_by_file"]
        .setdefault(file_key, {})
    )

    display_ai_buttons(
        source_code,
        ai_results,
        file_key,
        selected_file,
        language
    )


# ==========================================================
# STANDALONE REPOSITORY PAGE
# ==========================================================

def render_repository_page():

    initialize_repository_state()

    st.title(
        "GitHub Repository Analyzer"
    )

    st.write(
        "Analyze source files from public GitHub repositories."
    )

    st.divider()

    repo_url = st.text_input(
        "GitHub repository URL",
        value=st.session_state["repository_url"],
        placeholder="https://github.com/username/repository"
    )

    if st.button(
        "Analyze Repository",
        **BUTTON_FULL,
        type="primary"
    ):

        if not repo_url.strip():

            st.warning(
                "Please enter a GitHub repository URL."
            )

        else:

            with st.spinner(
                "Fetching repository files and analyzing them. "
                "This may take some time..."
            ):

                result = analyze_repository(
                    repo_url.strip()
                )

            if result is not None:

                st.session_state["repository_data"] = result

                st.success(
                    "Repository analysis completed."
                )

    if st.session_state.get("repository_data"):

        display_repository_results(
            st.session_state["repository_data"]
        )


def repository_page():

    render_repository_page()
