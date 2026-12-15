
import io
import zipfile
from datetime import date
from pathlib import PurePosixPath

import streamlit as st
import requests

from views.repository import (
    analyze_repository,
    display_repository_results,
    display_structure_details
)

from views.language_tools import (
    EXTENSION_LANGUAGES,
    LANGUAGE_NAMES,
    language_for_filename,
    is_generated_file,
    highlight_language,
    extension_for,
    is_python
)


# ==========================================
# PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="CodeInsight",
    layout="wide",
    initial_sidebar_state="collapsed"
)


# ==========================================
# API CONFIGURATION
# ==========================================

API_BASE = "https://codeinsight-backend-zgu1.onrender.com"

API_URL = f"{API_BASE}/analyze/full"
EXPLAIN_API_URL = f"{API_BASE}/ai/explain"
OPTIMIZE_API_URL = f"{API_BASE}/ai/optimize"
HEALTH_URL = f"{API_BASE}/health"

ZIP_MAX_FILES = 50
ZIP_MAX_FILE_BYTES = 500_000

ZIP_SKIP_PARTS = {
    "__pycache__", ".git", ".venv", "venv", "env",
    "node_modules", "site-packages", "__MACOSX",
    "build", "dist", ".idea", ".vscode"
}

UPLOAD_EXTENSIONS = sorted(
    extension.lstrip(".")
    for extension in EXTENSION_LANGUAGES
)


# ==========================================
# SESSION STATE
# ==========================================

DEFAULT_STATE = {
    "repository_data": None,
    "upload_results": {},
    "paste_result": None,
    "paste_ai_results": {},
    "original_code": "",
    "current_page": "Analyze Code"
}

for key, value in DEFAULT_STATE.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ==========================================
# CUSTOM STYLING
# ==========================================

st.markdown("""
<style>
:root {
    --navy: #1B2A57;
    --purple: #6D28D9;
    --purple-dark: #5B21B6;
    --text: #1F2937;
    --muted: #6B7280;
    --border: #E2E5EC;
    --surface: #F5F6F9;
}

html, body, [class*="css"], .stApp {
    font-family: "Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    color: var(--text);
}

.stApp {
    background-color: #FFFFFF;
}

#MainMenu,
footer {
    visibility: hidden;
}

[data-testid="stHeader"],
[data-testid="stSidebar"],
[data-testid="collapsedControl"],
[data-testid="stSidebarCollapsedControl"] {
    display: none;
}

.block-container {
    padding-top: 1.2rem;
    padding-bottom: 2rem;
    max-width: 1180px;
}

h1, h2, h3, h4, h5 {
    color: var(--navy) !important;
    font-weight: 600;
    letter-spacing: -0.01em;
}

.brand {
    font-size: 1.35rem;
    font-weight: 700;
    color: var(--navy);
    padding-top: 6px;
    letter-spacing: -0.01em;
}

.nav-rule {
    border-bottom: 1px solid var(--border);
    margin: 10px 0 28px 0;
}

.page-header {
    padding: 8px 0 20px 0;
    margin-bottom: 24px;
    border-bottom: 1px solid var(--border);
}

.page-header h1 {
    font-size: 2rem;
    margin: 0 0 6px 0;
    padding: 0;
}

.page-header p {
    color: var(--muted);
    font-size: 1rem;
    margin: 0;
    max-width: 720px;
    line-height: 1.55;
}

.section {
    margin: 56px 0 18px 0;
}

.section h2 {
    font-size: 1.6rem;
    margin: 0 0 6px 0;
    padding: 0;
}

.section p {
    color: var(--muted);
    margin: 0;
    max-width: 680px;
    line-height: 1.55;
}

.card {
    border: 1px solid var(--border);
    border-radius: 8px;
    background: #FFFFFF;
    padding: 20px 22px;
    min-height: 150px;
    margin-bottom: 16px;
}

.card h4 {
    font-size: 1.05rem;
    margin: 0 0 8px 0;
    padding: 0;
}

.card p {
    color: var(--muted);
    font-size: 0.95rem;
    line-height: 1.55;
    margin: 0;
}

.step {
    border-top: 3px solid var(--navy);
    padding-top: 14px;
    margin-bottom: 16px;
}

.step-label {
    color: var(--muted);
    font-size: 0.85rem;
    margin-bottom: 4px;
}

.step h4 {
    font-size: 1.05rem;
    margin: 0 0 6px 0;
    padding: 0;
}

.step p {
    color: var(--muted);
    font-size: 0.95rem;
    line-height: 1.55;
    margin: 0;
}

.site-footer {
    border-top: 1px solid var(--border);
    margin-top: 64px;
    padding-top: 28px;
    display: grid;
    grid-template-columns: 2fr 1fr 1fr;
    gap: 32px;
}

.site-footer h5 {
    font-size: 0.95rem;
    margin: 0 0 8px 0;
    padding: 0;
}

.site-footer p {
    color: var(--muted);
    font-size: 0.9rem;
    line-height: 1.7;
    margin: 0;
}

.footer-bottom {
    border-top: 1px solid var(--border);
    margin-top: 24px;
    padding: 14px 0 4px 0;
    color: var(--muted);
    font-size: 0.85rem;
}

@media (max-width: 768px) {
    .site-footer {
        grid-template-columns: 1fr;
    }
}

.note {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 10px 14px;
    color: var(--muted);
    font-size: 0.9rem;
    margin: 6px 0 14px 0;
}

button[kind="primary"],
.stDownloadButton button {
    background-color: var(--purple);
    border: 1px solid var(--purple);
    color: #FFFFFF;
    font-weight: 500;
    border-radius: 6px;
}

button[kind="primary"]:hover,
.stDownloadButton button:hover {
    background-color: var(--purple-dark);
    border-color: var(--purple-dark);
    color: #FFFFFF;
}

button[kind="secondary"] {
    border: 1px solid var(--border);
    border-radius: 6px;
    color: var(--navy);
    background-color: #FFFFFF;
}

button[kind="secondary"]:hover {
    border-color: var(--purple);
    color: var(--purple);
}

.stTabs [data-baseweb="tab-list"] {
    border-bottom: 1px solid var(--border);
    gap: 8px;
}

.stTabs [data-baseweb="tab"] {
    color: var(--muted);
    font-weight: 500;
}

.stTabs [aria-selected="true"] {
    color: var(--purple);
}

[data-testid="stMetric"] {
    background: #FFFFFF;
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 12px 16px;
}

[data-testid="stMetricLabel"] {
    color: var(--muted);
}

[data-testid="stMetricValue"] {
    color: var(--navy);
}

hr {
    border-color: var(--border);
}
</style>
""", unsafe_allow_html=True)


# ==========================================
# LANGUAGE HELPERS
# ==========================================

def detect_language(filename, selected_language=None):

    """
    Detect language from filename.
    For pasted code, use the manually selected language.
    """

    if selected_language and selected_language != "Auto Detect":
        return selected_language

    detected = language_for_filename(filename)

    return detected or "Unknown"


def get_download_extension(filename, language):

    """
    Preserve the original extension whenever possible.
    Otherwise use the preferred extension for the language.
    """

    if filename:
        suffix = PurePosixPath(filename).suffix

        if suffix:
            return suffix

    return extension_for(language)


def get_mime_type(language):

    mime_types = {
        "Python": "text/x-python",
        "JavaScript": "text/javascript",
        "TypeScript": "text/typescript",
        "Java": "text/x-java-source",
        "C": "text/x-c",
        "C++": "text/x-c++",
        "C#": "text/plain",
        "HTML": "text/html",
        "CSS": "text/css",
        "SQL": "application/sql",
        "JSON": "application/json",
        "XML": "application/xml",
        "Shell": "text/x-shellscript"
    }

    return mime_types.get(language, "text/plain")


def get_safe_file_key(prefix, filename):

    return f"{prefix}_{filename}".replace("/", "_").replace("\\", "_")


# ==========================================
# BACKEND COMMUNICATION
# ==========================================

def analyze_code(source_code, language="Unknown", filename=""):

    payload = {
        "code": source_code,
        "language": language,
        "filename": filename
    }

    try:
        response = requests.post(
            API_URL,
            json=payload,
            timeout=180
        )

        response.raise_for_status()
        return response.json()

    except requests.exceptions.ConnectionError:
        st.error("Cannot connect to FastAPI. Start the backend first.")

    except requests.exceptions.Timeout:
        st.error("Analysis request timed out.")

    except requests.exceptions.HTTPError:
        try:
            message = response.json().get("detail", response.text)
        except ValueError:
            message = response.text

        st.error(f"Backend error: {message}")

    except requests.exceptions.RequestException as error:
        st.error(f"Request failed: {error}")

    return None


def call_ai_api(
    url,
    source_code,
    language="Unknown",
    filename="",
    timeout=180
):

    payload = {
        "code": source_code,
        "language": language,
        "filename": filename
    }

    try:
        response = requests.post(
            url,
            json=payload,
            timeout=timeout
        )

        response.raise_for_status()
        return response.json()

    except requests.exceptions.ConnectionError:
        st.error("Cannot connect to FastAPI. Start the backend first.")

    except requests.exceptions.Timeout:
        st.error("Gemini request timed out. Please try again.")

    except requests.exceptions.HTTPError:
        try:
            message = response.json().get("detail", response.text)
        except ValueError:
            message = response.text

        st.error(f"Request failed: {message}")

    except requests.exceptions.RequestException as error:
        st.error(f"Request failed: {error}")

    return None


# ==========================================
# CODE EXPLANATION
# ==========================================

def explain_code(source_code, language, filename):

    with st.spinner("Preparing the explanation..."):

        result = call_ai_api(
            EXPLAIN_API_URL,
            source_code,
            language,
            filename
        )

    if result and result.get("explanation"):

        st.success("Code explanation generated.")
        return result["explanation"]

    if result:
        st.error("Gemini did not return an explanation.")

    return None


# ==========================================
# CODE OPTIMIZATION
# ==========================================

def optimize_code(source_code, language, filename):

    with st.spinner("Preparing the optimized code..."):

        result = call_ai_api(
            OPTIMIZE_API_URL,
            source_code,
            language,
            filename
        )

    if result and result.get("optimized_code"):

        st.success("Code optimization completed.")
        return result

    elif result:
        st.error("Gemini did not return optimized code.")

    return None


# ==========================================
# DISPLAY AI RESULTS
# ==========================================

def display_ai_results(
    original_code,
    ai_results,
    file_key,
    display_name,
    language
):

    explanation = ai_results.get("explanation")

    if explanation:

        st.divider()
        st.subheader("Code Explanation")
        st.markdown(explanation)

    optimization = ai_results.get("optimization")

    if optimization:

        st.divider()
        st.subheader("Code Optimization")

        st.markdown("#### Summary")

        st.write(
            optimization.get(
                "summary",
                "No summary available."
            )
        )

        st.markdown("#### Improvements made")

        changes = optimization.get("changes") or []

        if changes:
            for change in changes:
                st.markdown(f"- {change}")
        else:
            st.info("No specific improvements were reported.")

        st.markdown("#### Original and optimized code")

        col1, col2 = st.columns(2)

        optimized_code = optimization.get("optimized_code", "")

        code_language = highlight_language(language)

        with col1:

            st.markdown("**Original code**")

            st.code(
                original_code,
                language=code_language
            )

        with col2:

            st.markdown("**Optimized code**")

            st.code(
                optimized_code,
                language=code_language
            )

        original_name = PurePosixPath(display_name).name

        extension = get_download_extension(
            original_name,
            language
        )

        base_name = PurePosixPath(original_name).stem

        download_name = f"optimized_{base_name}{extension}"

        st.download_button(
            label="Download optimized code",
            data=optimized_code,
            file_name=download_name,
            mime=get_mime_type(language),
            key=f"download_{file_key}",
            type="primary"
        )

        st.warning(
            "Generated code has not been executed or tested. "
            "Review and test it before using it. "
            "Your original source code remains unchanged."
        )


# ==========================================
# AI ACTION BUTTONS
# ==========================================

def display_ai_buttons(
    source_code,
    ai_results,
    file_key,
    display_name,
    language
):

    st.divider()
    st.subheader("Code Assistant")

    st.write(
        f"Understand your {language} code and improve its quality "
        "using Gemini."
    )

    col1, col2 = st.columns(2)

    with col1:

        if st.button(
            "Explain Code",
            key=f"explain_{file_key}",
            use_container_width=True,
            type="primary"
        ):

            explanation = explain_code(
                source_code,
                language,
                display_name
            )

            if explanation:
                ai_results["explanation"] = explanation

    with col2:

        if st.button(
            "Optimize Code",
            key=f"optimize_{file_key}",
            use_container_width=True,
            type="primary"
        ):

            optimization = optimize_code(
                source_code,
                language,
                display_name
            )

            if optimization:
                ai_results["optimization"] = optimization

    display_ai_results(
        source_code,
        ai_results,
        file_key,
        display_name,
        language
    )


# ==========================================
# DISPLAY HELPERS
# ==========================================

def display_bullets(items):

    for item in items or []:
        st.markdown(f"- {item}")


# ==========================================
# COMPLEXITY RESULTS
# ==========================================

def display_complexity_results(complexity):

    if not complexity:
        st.info("Complexity analysis is not available.")
        return

    if complexity.get("error"):

        st.error(complexity["error"])
        return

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

    function_rows = complexity.get("function_complexities") or []

    if function_rows:

        st.markdown("#### Complexity by function")

        st.dataframe(
            [
                {
                    "Function": row.get("name", ""),
                    "Time": row.get("time_complexity", ""),
                    "Space": row.get("space_complexity", "")
                }
                for row in function_rows
            ],
            use_container_width=True
        )

    st.markdown("#### Time complexity explanation")

    st.write(
        complexity.get(
            "time_explanation",
            "No time complexity explanation available."
        )
    )

    st.markdown("#### Space complexity explanation")

    st.write(
        complexity.get(
            "space_explanation",
            "No space complexity explanation available."
        )
    )

    st.markdown("#### Detailed analysis")
    display_bullets(complexity.get("analysis_details"))

    st.markdown("#### Assumptions")
    display_bullets(complexity.get("assumptions"))

    st.markdown("#### Possible improvements")
    display_bullets(complexity.get("improvements"))


# ==========================================
# DISPLAY ANALYSIS RESULTS
# ==========================================

def display_results(data, key_prefix):

    if not data:

        st.error("Unable to retrieve analysis results.")
        return

    st.divider()
    st.subheader("Code Analysis Report")

    language = data.get("language", "Unknown")

    st.write(f"**Programming language:** {language}")

    python_file = is_python(language)

    # --------------------------------------
    # PYTHON-ONLY: AST ANALYSIS
    # --------------------------------------

    if python_file:

        ast_result = data.get("ast_analysis")

        if ast_result:

            if not ast_result.get("valid_syntax", False):

                st.error("Python syntax error detected.")

                error = ast_result.get("syntax_error", {})

                st.write(
                    f"**Error:** {error.get('message', 'Unknown error')}"
                )

                st.write(
                    f"**Line:** {error.get('line') or 'N/A'}"
                )

                st.write(
                    f"**Column:** {error.get('column') or 'N/A'}"
                )

                st.warning(
                    "Review the syntax error before using this code."
                )

            else:

                st.success("No Python syntax errors detected.")

                st.markdown("#### Code structure")

                col1, col2, col3, col4 = st.columns(4)

                col1.metric(
                    "Total lines",
                    ast_result.get("total_lines", 0)
                )

                col2.metric(
                    "Functions and methods",
                    ast_result.get("function_count", 0)
                )

                col3.metric(
                    "Classes",
                    ast_result.get("class_count", 0)
                )

                col4.metric(
                    "Imports",
                    ast_result.get("import_count", 0)
                )

                display_structure_details(ast_result)

        else:

            st.warning(
                "Python AST analysis is not available in this response."
            )

        # ----------------------------------
        # PYTHON-ONLY: RUFF
        # ----------------------------------

        st.divider()
        st.subheader("Code Quality (Ruff)")

        bug_result = data.get("bug_analysis")

        if bug_result and not bug_result.get("error"):

            st.metric(
                "Total code quality issues",
                bug_result.get("total_issues", 0)
            )

            if bug_result.get("issues"):

                st.dataframe(
                    bug_result["issues"],
                    use_container_width=True
                )

            else:

                st.success("No code quality issues detected.")

        elif bug_result:

            st.error(bug_result["error"])

        else:

            st.info("Ruff results are not available.")

    else:

        st.info(
            f"Python-specific AST and Ruff checks are not applied "
            f"to {language}. This language uses Gemini-based analysis."
        )

    # --------------------------------------
    # ALL LANGUAGES: COMPLEXITY
    # --------------------------------------

    st.divider()
    st.subheader("Time and Space Complexity (Estimate)")

    st.markdown(
        '<div class="note">These values are theoretical estimates '
        'generated by Gemini from reading the code. They are not '
        'measured runtime or memory benchmarks.</div>',
        unsafe_allow_html=True
    )

    complexity = data.get("complexity_analysis")

    if complexity:

        display_complexity_results(complexity)

    else:

        complexity_error = data.get("complexity_error")

        if complexity_error:

            st.warning(
                f"{complexity_error} Check the backend terminal "
                "for details and try again."
            )

        else:

            st.info("Complexity analysis is not available.")

    # --------------------------------------
    # RAW RESPONSE
    # --------------------------------------

    st.divider()

    with st.expander("View raw analysis response"):
        st.json(data)


# ==========================================
# ZIP FILE HANDLING
# ==========================================

def extract_supported_files_from_zip(zip_bytes):

    """
    Returns:
        files: list of (filename, source_code, language)
        notes: list of skipped-file messages
    """

    files = []
    notes = []

    try:

        archive = zipfile.ZipFile(io.BytesIO(zip_bytes))

    except zipfile.BadZipFile:

        return [], ["The uploaded file is not a valid ZIP archive."]

    skipped_large = 0
    skipped_encoding = 0
    skipped_limit = 0
    skipped_unsupported = 0

    try:

        for info in archive.infolist():

            if info.is_dir():
                continue

            # Avoid unsafe paths and files outside the archive root.
            path = PurePosixPath(info.filename)

            if path.is_absolute() or ".." in path.parts:
                continue

            if not path.parts:
                continue

            parts = {part.lower() for part in path.parts}

            if parts & ZIP_SKIP_PARTS:
                continue

            if is_generated_file(info.filename):
                continue

            language = language_for_filename(info.name)

            if not language:
                skipped_unsupported += 1
                continue

            if len(files) >= ZIP_MAX_FILES:
                skipped_limit += 1
                continue

            if info.file_size > ZIP_MAX_FILE_BYTES:
                skipped_large += 1
                continue

            try:

                code = archive.read(info).decode("utf-8")

            except UnicodeDecodeError:

                skipped_encoding += 1
                continue

            files.append((
                info.filename,
                code,
                language
            ))

    finally:

        archive.close()

    if skipped_limit:

        notes.append(
            f"Only the first {ZIP_MAX_FILES} supported files were loaded. "
            f"{skipped_limit} additional files were skipped."
        )

    if skipped_large:

        notes.append(
            f"{skipped_large} file(s) were skipped because they exceeded "
            f"{ZIP_MAX_FILE_BYTES // 1000} KB."
        )

    if skipped_encoding:

        notes.append(
            f"{skipped_encoding} file(s) were skipped because they "
            "were not valid UTF-8."
        )

    if skipped_unsupported:

        notes.append(
            f"{skipped_unsupported} unsupported file(s) were ignored."
        )

    return files, notes


# ==========================================
# ANALYSIS FOR ONE UPLOADED FILE
# ==========================================

def render_file_analysis(
    file_key,
    display_name,
    source_code,
    language
):

    saved_result = st.session_state["upload_results"].get(file_key)

    if saved_result:

        if (
            saved_result.get("source_code") != source_code
            or saved_result.get("language") != language
        ):

            del st.session_state["upload_results"][file_key]
            saved_result = None

    with st.expander("View source code", expanded=False):

        st.code(
            source_code,
            language=highlight_language(language)
        )

    if st.button(
        "Analyze this file",
        key=f"analyze_{file_key}",
        type="primary"
    ):

        with st.spinner(f"Analyzing {language} code..."):

            result = analyze_code(
                source_code,
                language,
                display_name
            )

        if result:

            saved_result = {
                "source_code": source_code,
                "language": language,
                "analysis": result,
                "ai_results": {}
            }

            st.session_state["upload_results"][file_key] = saved_result

    if saved_result:

        display_results(
            saved_result["analysis"],
            file_key
        )

        # AI actions are available for all supported languages.

        display_ai_buttons(
            saved_result["source_code"],
            saved_result["ai_results"],
            file_key,
            display_name,
            language
        )


# ==========================================
# NAVIGATION
# ==========================================

PAGES = ["Analyze Code", "About"]


def go_to(page_name):

    st.session_state["current_page"] = page_name


def render_navbar():

    columns = st.columns([5, 1.5, 1.1])

    with columns[0]:

        st.markdown(
            '<div class="brand">CodeInsight</div>',
            unsafe_allow_html=True
        )

    for column, page_name in zip(columns[1:], PAGES):

        with column:

            is_current = (
                st.session_state["current_page"] == page_name
            )

            st.button(
                page_name,
                key=f"nav_{page_name}",
                type="primary" if is_current else "secondary",
                use_container_width=True,
                on_click=go_to,
                args=(page_name,)
            )

    st.markdown(
        '<div class="nav-rule"></div>',
        unsafe_allow_html=True
    )


# ==========================================
# LAYOUT HELPERS
# ==========================================

def section_heading(title, subtitle=""):

    subtitle_html = f"<p>{subtitle}</p>" if subtitle else ""

    st.markdown(
        f'<div class="section"><h2>{title}</h2>'
        f'{subtitle_html}</div>',
        unsafe_allow_html=True
    )


def card_html(title, text):

    return (
        f'<div class="card"><h4>{title}</h4>'
        f'<p>{text}</p></div>'
    )


def step_html(number, title, text):

    return (
        f'<div class="step"><div class="step-label">'
        f'Step {number}</div><h4>{title}</h4>'
        f'<p>{text}</p></div>'
    )


# ==========================================
# ABOUT PAGE CONTENT
# ==========================================

FEATURES = [
    (
        "Multi-language support",
        "Analyze source code from multiple programming languages "
        "through a single platform."
    ),
    (
        "Python code structure",
        "Python AST identifies functions, classes, imports, and "
        "syntax-related information."
    ),
    (
        "Code quality checks",
        "Ruff identifies Python code quality issues, including "
        "unused imports and common programming mistakes."
    ),
    (
        "Complexity estimation",
        "Gemini estimates time and space complexity with explanations, "
        "assumptions, and confidence information."
    ),
    (
        "Code explanation",
        "Get beginner-friendly explanations of source code, "
        "its execution flow, and programming concepts."
    ),
    (
        "Code optimization",
        "Generate an improved version of your source code, "
        "review the changes, and download the result."
    ),
    (
        "Repository analysis",
        "Analyze supported source files from a public GitHub repository."
    ),
    (
        "Multiple input methods",
        "Provide source code using file uploads, ZIP archives, "
        "GitHub repositories, or the code editor."
    )
]

STEPS = [
    (
        "Provide your code",
        "Enter a GitHub repository URL, upload source files or a ZIP "
        "archive, or paste code."
    ),
    (
        "Identify the language",
        "CodeInsight identifies the programming language from the "
        "filename or your language selection."
    ),
    (
        "Analyze the source",
        "Python uses AST and Ruff checks. Other supported languages "
        "use Gemini-based analysis."
    ),
    (
        "Review the report",
        "Read complexity estimates, explanations, and optimized code."
    )
]

INPUT_METHODS = [
    (
        "GitHub repository",
        "Provide a public GitHub repository URL to retrieve and "
        "analyze supported source files."
    ),
    (
        "Source files",
        "Upload one or multiple supported programming-language files."
    ),
    (
        "ZIP archive",
        "Upload a ZIP archive containing supported source files."
    ),
    (
        "Pasted code",
        "Paste code directly into the editor and select or detect "
        "its programming language."
    )
]


# ==========================================
# PAGE: ABOUT
# ==========================================

def render_about():

    st.markdown("""
<div class="page-header">
<h1>About CodeInsight</h1>
<p>CodeInsight is a multi-language code analysis system that
combines programming-language-specific checks with generative
AI-powered insights.</p>
</div>
""", unsafe_allow_html=True)

    st.markdown("""
### The problem

Developers often use several separate tools to identify programming
issues, understand code structure, estimate algorithm complexity,
and improve their implementations.

Beginners may also find it difficult to understand unfamiliar code
and identify possible improvements.

CodeInsight brings these capabilities together in a single platform.
""")

    section_heading(
        "What CodeInsight does",
        "Code analysis capabilities available in one place."
    )

    for start in range(0, len(FEATURES), 4):

        columns = st.columns(4, gap="medium")

        for column, (title, text) in zip(
            columns,
            FEATURES[start:start + 4]
        ):

            with column:

                st.markdown(
                    card_html(title, text),
                    unsafe_allow_html=True
                )

    section_heading(
        "How it works",
        "From source code to a detailed analysis report."
    )

    columns = st.columns(4, gap="medium")

    for number, (column, (title, text)) in enumerate(
        zip(columns, STEPS),
        start=1
    ):

        with column:

            st.markdown(
                step_html(number, title, text),
                unsafe_allow_html=True
            )

    section_heading(
        "Ways to provide your code",
        "Choose the input method that works for you."
    )

    columns = st.columns(4, gap="medium")

    for column, (title, text) in zip(columns, INPUT_METHODS):

        with column:

            st.markdown(
                card_html(title, text),
                unsafe_allow_html=True
            )

    section_heading(
        "Technology",
        "The technologies behind CodeInsight."
    )

    st.markdown("""
| Component | Technology | Role |
|---|---|---|
| Frontend | Streamlit | User interface and report presentation |
| Backend | FastAPI | API endpoints and analysis processing |
| Code structure | Python AST | Python syntax and structure analysis |
| Code quality | Ruff | Python code quality checks |
| Language model | Google Gemini API | Complexity estimates, explanations, and optimization |
| Repositories | GitHub REST API | Source file retrieval |
""")

    st.markdown(
        '<div class="note"><strong>Important limitations.</strong> '
        'AST and Ruff checks are specific to Python. Other supported '
        'languages use Gemini-based analysis. Complexity values are '
        'theoretical estimates, not measured runtime or memory '
        'benchmarks. Generated code and explanations may contain '
        'mistakes and should be reviewed and tested. Submitted source '
        'code is analyzed as text and is never executed.</div>',
        unsafe_allow_html=True
    )

    st.button(
        "Start analysis",
        key="about_start",
        type="primary",
        on_click=go_to,
        args=("Analyze Code",)
    )


# ==========================================
# PAGE: ANALYZE CODE
# ==========================================

def render_analyze():

    st.markdown("""
<div class="page-header">
<h1>Analyze Code</h1>
<p>Analyze source code from multiple programming languages.
Understand your code, estimate complexity, and explore possible
optimizations.</p>
</div>
""", unsafe_allow_html=True)

    status_column, message_column = st.columns([1, 3])

    with status_column:

        check_clicked = st.button(
            "Check backend status",
            key="health_check",
            use_container_width=True
        )

    with message_column:

        if check_clicked:

            try:

                health = requests.get(
                    HEALTH_URL,
                    timeout=5
                )

                health.raise_for_status()

                st.success("Backend is running.")

            except requests.exceptions.RequestException:

                st.error(
                    "Backend is not reachable. "
                    "Start the FastAPI server first."
                )

    tab1, tab2, tab3 = st.tabs([
        "GitHub Repository",
        "Upload Files",
        "Paste Code"
    ])

    # ======================================
    # TAB 1: GITHUB
    # ======================================

    with tab1:

        st.subheader("Analyze a GitHub repository")

        repo_url = st.text_input(
            "GitHub repository URL",
            placeholder="https://github.com/username/repository",
            key="repo_url_input"
        )

        st.markdown(
            '<div class="note">Enter a public GitHub repository URL '
            'to analyze its supported source files.</div>',
            unsafe_allow_html=True
        )

        if st.button(
            "Analyze Repository",
            key="github",
            type="primary"
        ):

            if not repo_url.strip():

                st.warning("Please enter a repository URL.")

            else:

                st.session_state["repository_data"] = None

                with st.spinner(
                    "Fetching repository and analyzing source files..."
                ):

                    result = analyze_repository(repo_url.strip())

                if result:

                    st.session_state["repository_data"] = result

        if st.session_state["repository_data"] is not None:

            display_repository_results(
                st.session_state["repository_data"]
            )

    # ======================================
    # TAB 2: UPLOAD FILES
    # ======================================

    with tab2:

        st.subheader("Upload source code")

        upload_mode = st.radio(
            "Upload type",
            ["Source files", "ZIP archive"],
            horizontal=True,
            key="upload_mode"
        )

        available_files = []

        # ----------------------------------
        # MULTIPLE SOURCE FILES
        # ----------------------------------

        if upload_mode == "Source files":

            uploaded_files = st.file_uploader(
                "Select programming-language files",
                type=UPLOAD_EXTENSIONS,
                accept_multiple_files=True,
                key="source_upload"
            )

            for index, uploaded_file in enumerate(
                uploaded_files or []
            ):

                language = language_for_filename(
                    uploaded_file.name
                )

                if not language:
                    continue

                if is_generated_file(uploaded_file.name):

                    st.warning(
                        f"{uploaded_file.name} was skipped because "
                        "it appears to be a generated or minified file."
                    )

                    continue

                try:

                    source_code = uploaded_file.getvalue().decode(
                        "utf-8"
                    )

                except UnicodeDecodeError:

                    st.error(
                        f"{uploaded_file.name} is not a valid UTF-8 file."
                    )

                    continue

                available_files.append((
                    get_safe_file_key(
                        f"upload_{index}",
                        uploaded_file.name
                    ),
                    uploaded_file.name,
                    source_code,
                    language
                ))

        # ----------------------------------
        # ZIP ARCHIVE
        # ----------------------------------

        else:

            uploaded_zip = st.file_uploader(
                "Select a ZIP archive containing source files",
                type=["zip"],
                key="zip_upload"
            )

            if uploaded_zip is not None:

                zip_files, zip_notes = extract_supported_files_from_zip(
                    uploaded_zip.getvalue()
                )

                for note in zip_notes:
                    st.warning(note)

                for path, code, language in zip_files:

                    available_files.append((
                        get_safe_file_key(
                            f"zip_{uploaded_zip.name}",
                            path
                        ),
                        path,
                        code,
                        language
                    ))

                if not zip_files and not zip_notes:

                    st.info(
                        "No supported programming-language files "
                        "were found in this archive."
                    )

        # ----------------------------------
        # SELECT AND ANALYZE FILE
        # ----------------------------------

        if available_files:

            st.write(
                f"Supported source files loaded: {len(available_files)}"
            )

            file_options = [
                f"{item[1]} ({item[3]})"
                for item in available_files
            ]

            selected_option = st.selectbox(
                "Select a file to analyze",
                file_options,
                key=f"select_file_{upload_mode}"
            )

            selected_index = file_options.index(selected_option)

            selected = available_files[selected_index]

            file_key, display_name, source_code, language = selected

            st.divider()

            st.subheader(display_name)

            st.caption(f"Detected language: {language}")

            render_file_analysis(
                file_key,
                display_name,
                source_code,
                language
            )

    # ======================================
    # TAB 3: PASTE CODE
    # ======================================

    with tab3:

        st.subheader("Paste your source code")

        language_options = ["Auto Detect"] + LANGUAGE_NAMES

        selected_language = st.selectbox(
            "Programming language",
            language_options,
            key="paste_language"
        )

        pasted_code = st.text_area(
            "Source code",
            height=300,
            placeholder=(
                "Paste your source code here..."
            ),
            key="pasted_source_code"
        )

        if st.button(
            "Analyze Code",
            key="paste",
            type="primary"
        ):

            if not pasted_code.strip():

                st.warning("Please enter some source code.")

            else:

                language = selected_language

                if language == "Auto Detect":

                    # The backend can infer Python from code when
                    # language is left as Auto Detect.
                    language = "Auto Detect"

                with st.spinner("Analyzing your source code..."):

                    result = analyze_code(
                        pasted_code,
                        language,
                        "pasted_code"
                    )

                if result:

                    actual_language = result.get(
                        "language",
                        language
                    )

                    st.session_state["paste_result"] = {
                        "source_code": pasted_code,
                        "language": actual_language,
                        "analysis": result
                    }

                    st.session_state["paste_ai_results"] = {}

        saved_paste = st.session_state["paste_result"]

        if saved_paste:

            if saved_paste["source_code"] != pasted_code:

                st.caption(
                    "Showing results for the last analyzed code. "
                    "Select Analyze Code to analyze the current text."
                )

            display_results(
                saved_paste["analysis"],
                "paste_code"
            )

            display_ai_buttons(
                saved_paste["source_code"],
                st.session_state["paste_ai_results"],
                "paste_code",
                "pasted_code",
                saved_paste["language"]
            )


# ==========================================
# FOOTER
# ==========================================

def render_footer():

    st.markdown(
        '<div class="site-footer">'
        '<div><h5>CodeInsight</h5>'
        '<p>Multi-language code analysis. Understand source code, '
        'estimate complexity, and explore possible optimizations.</p></div>'
        '<div><h5>Analysis</h5>'
        '<p>Code structure<br>Code quality<br>Complexity estimates<br>'
        'Explanation and optimization</p></div>'
        '<div><h5>Built with</h5>'
        '<p>Streamlit<br>FastAPI<br>Python AST and Ruff<br>'
        'Google Gemini</p></div>'
        '</div>'
        f'<div class="footer-bottom">{date.today().year} CodeInsight'
        ' | Automatic Code Analysis System</div>',
        unsafe_allow_html=True
    )


# ==========================================
# PAGE ROUTER
# ==========================================

render_navbar()

current_page = st.session_state["current_page"]

if current_page == "About":

    render_about()

else:

    render_analyze()

render_footer()
