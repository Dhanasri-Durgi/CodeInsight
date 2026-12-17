import io
import zipfile
from datetime import date
from pathlib import PurePosixPath

import streamlit as st

# Must be the first Streamlit command.
st.set_page_config(
    page_title="CodeInsight",
    layout="wide",
    initial_sidebar_state="collapsed"
)

from views.ai_panel import (
    BUTTON_FULL,
    FULL_URL,
    MAX_CODE_CHARS,
    ai_payload,
    display_ai_buttons,
    pill,
    post_json,
    report_heading,
    TABLE_FULL,
)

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
    is_python
)


# ==========================================================
# UPLOAD LIMITS
# ==========================================================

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


# ==========================================================
# SESSION STATE
# ==========================================================

DEFAULT_STATE = {
    "repository_data": None,
    "upload_results": {},
    "paste_result": None,
    "paste_ai_results": {},
    "current_page": "Home"
}

for key, value in DEFAULT_STATE.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ==========================================================
# CUSTOM STYLING
# ==========================================================

st.markdown("""
<style>

:root {
    --navy: #0F2A3D;
    --accent: #0D9488;
    --accent-dark: #0F766E;
    --accent-soft: #E6F6F4;
    --text: #1E293B;
    --muted: #64748B;
    --border: #DCE7E6;
    --surface: #F3F8F8;
}

html, body, [class*="css"], .stApp {
    font-family: "Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    color: var(--text);
}

.stApp {
    background:
        radial-gradient(900px 420px at 50% -80px, #D9F2EE 0%, rgba(217, 242, 238, 0) 70%),
        #FFFFFF;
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

/* ---------- Headings ---------- */

h1, h2, h3, h4, h5 {
    color: var(--navy) !important;
    font-weight: 600;
    letter-spacing: -0.01em;
}

/* ---------- Navbar ---------- */

.brand {
    display: flex;
    align-items: center;
    gap: 12px;
    font-size: 1.8rem;
    font-weight: 750;
    color: var(--navy);
    letter-spacing: -0.02em;
    padding-top: 6px;
}

.brand-mark {
    display: inline-block;
    width: 16px;
    height: 16px;
    border-radius: 4px;
    background: linear-gradient(135deg, #0D9488, #14B8A6);
}

.nav-rule {
    border-bottom: 1px solid var(--border);
    margin: 6px 0 22px 0;
}

[data-testid="stHorizontalBlock"]:has(.brand) button {
    background-color: transparent;
    border: 0;
    border-radius: 0;
    box-shadow: none;
    height: 40px;
}

[data-testid="stHorizontalBlock"]:has(.brand) button[kind="secondary"] {
    color: var(--muted);
}

[data-testid="stHorizontalBlock"]:has(.brand) button[kind="secondary"]:hover {
    background-color: transparent;
    color: var(--navy);
}

[data-testid="stHorizontalBlock"]:has(.brand) button[kind="primary"] {
    color: var(--navy);
    border-bottom: 2px solid var(--accent);
}

[data-testid="stHorizontalBlock"]:has(.brand) button[kind="primary"]:hover {
    background-color: transparent;
    color: var(--accent);
}

/* ---------- Home hero ---------- */

.hero {
    text-align: center;
    padding: 110px 0 28px 0;
}

.hero h1 {
    font-size: 3.6rem;
    font-weight: 800;
    letter-spacing: -0.03em;
    margin-bottom: 18px;
    background: linear-gradient(90deg, #0F2A3D 0%, #0D9488 100%);
    -webkit-background-clip: text;
    background-clip: text;
    color: transparent !important;
}

.hero p {
    color: var(--muted);
    font-size: 1.15rem;
    line-height: 1.6;
    margin: 0 auto;
    max-width: 620px;
}

/* ---------- Page headers ---------- */

.page-header {
    border-bottom: 0;
    padding: 4px 0 8px 0;
    margin-bottom: 8px;
}

.page-header h1 {
    font-size: 2.1rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    margin-bottom: 8px;
}

.page-header p {
    color: var(--muted);
    font-size: 1.02rem;
    max-width: 640px;
    line-height: 1.55;
    margin: 0;
}

/* ---------- Sections ---------- */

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

/* ---------- Cards ---------- */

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
}

.card p {
    color: var(--muted);
    font-size: 0.95rem;
    line-height: 1.55;
    margin: 0;
}

/* ---------- Steps ---------- */

.step {
    border-top: 1px solid var(--border);
    padding-top: 16px;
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
}

.step p {
    color: var(--muted);
    font-size: 0.95rem;
    line-height: 1.55;
    margin: 0;
}

.step-num {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 26px;
    height: 26px;
    border-radius: 50%;
    background: var(--navy);
    color: #FFFFFF;
    font-size: 0.8rem;
    font-weight: 600;
    margin-bottom: 10px;
}

/* ---------- Footer ---------- */

.site-footer {
    border-top: 1px solid var(--border);
    margin-top: 72px;
    padding-top: 28px;
    display: grid;
    grid-template-columns: 2fr 1fr 1fr 1fr;
    gap: 32px;
}

.site-footer h5 {
    font-size: 0.95rem;
    margin: 0 0 10px 0;
}

.site-footer p {
    color: var(--muted);
    font-size: 0.9rem;
    line-height: 1.8;
    margin: 0;
}

.footer-bottom {
    border-top: 1px solid var(--border);
    margin-top: 72px;
    padding: 14px 0 4px 0;
    color: var(--muted);
    font-size: 0.85rem;
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px 16px;
}

/* ---------- Justified explanation text ---------- */

.st-key-opt_explanation p,
.st-key-opt_explanation li,
[class*="st-key-ai_text"] p,
[class*="st-key-ai_text"] li {
    text-align: justify;
    line-height: 1.7;
}

/* ---------- Notes ---------- */

.note {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 10px 14px;
    color: var(--muted);
    font-size: 0.9rem;
    margin: 6px 0 14px 0;
}

/* ---------- Buttons ---------- */

button[kind="primary"],
.stDownloadButton button {
    background-color: var(--accent);
    border: 1px solid var(--accent);
    color: #FFFFFF;
    font-weight: 500;
    border-radius: 6px;
}

button[kind="primary"]:hover,
.stDownloadButton button:hover {
    background-color: var(--accent-dark);
    border-color: var(--accent-dark);
    color: #FFFFFF;
}

button[kind="secondary"] {
    border: 1px solid var(--border);
    border-radius: 6px;
    color: var(--navy);
    background-color: #FFFFFF;
}

button[kind="secondary"]:hover {
    border-color: var(--accent);
    color: var(--accent);
}

/* ---------- Tabs ---------- */

.stTabs [data-baseweb="tab-list"] {
    border-bottom: 1px solid var(--border);
    gap: 6px;
}

.stTabs [data-baseweb="tab"] {
    height: 46px;
    padding: 0 16px;
    color: var(--muted);
    font-weight: 500;
}

.stTabs [data-baseweb="tab"]:hover {
    color: var(--navy);
}

.stTabs [aria-selected="true"] {
    color: var(--accent);
}

.stTabs [data-baseweb="tab-highlight"] {
    background-color: var(--accent);
}

.stTabs [data-baseweb="tab-panel"] {
    padding-top: 26px;
}

/* ---------- Input panels ---------- */

[data-testid="stVerticalBlockBorderWrapper"] {
    border-color: var(--border);
    border-radius: 10px;
}

.panel-title {
    font-size: 1.15rem;
    font-weight: 600;
    color: var(--navy);
    margin: 0 0 2px 0;
}

.panel-hint {
    color: var(--muted);
    font-size: 0.92rem;
    line-height: 1.5;
    margin: 0 0 14px 0;
}

[data-testid="stWidgetLabel"] p {
    color: var(--navy);
    font-weight: 500;
}

[data-baseweb="input"],
[data-baseweb="textarea"],
[data-baseweb="select"] > div {
    background-color: #FFFFFF;
    border-color: var(--border) !important;
    border-radius: 8px;
}

[data-baseweb="input"]:focus-within,
[data-baseweb="textarea"]:focus-within,
[data-baseweb="select"] > div:focus-within {
    border-color: var(--accent) !important;
    box-shadow: 0 0 0 2px rgba(13, 148, 136, 0.20);
}

.stTextArea textarea {
    font-family: Consolas, "SF Mono", Menlo, monospace;
    font-size: 0.9rem;
    line-height: 1.55;
}

/* ---------- File uploader ---------- */

[data-testid="stFileUploaderDropzone"] {
    background: var(--surface);
    border: 1.5px dashed #A9CFCB;
    border-radius: 10px;
}

[data-testid="stFileUploaderDropzone"]:hover {
    border-color: var(--accent);
}

[data-testid="stFileUploaderDropzone"] small {
    display: none !important;
}

[data-testid="stFileUploaderDropzone"] [data-testid="stMarkdownContainer"] {
    display: none !important;
}

/* ---------- Reports ---------- */

.rh {
    margin: 10px 0 8px 0;
}

.rh h2,
.rh h3 {
    margin: 0;
    padding: 0;
}

.rh h2 {
    font-size: 1.6rem;
}

.rh h3 {
    font-size: 1.2rem;
}

.rh-hint {
    color: var(--muted);
    font-size: 0.92rem;
    line-height: 1.5;
    margin: 3px 0 0 0;
}

.rh-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 6px;
}

.pill {
    display: inline-block;
    font-size: 0.8rem;
    font-weight: 500;
    padding: 2px 10px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--muted);
}

.pill-ok {
    color: #146C3B;
    background: #EAF7EF;
    border-color: #BFE3CC;
}

.pill-bad {
    color: #9B1C1C;
    background: #FDEDED;
    border-color: #F3C2C2;
}

/* ---------- Metrics ---------- */

[data-testid="stMetric"] {
    background: transparent;
    border: 0;
    border-top: 1px solid var(--border);
    border-radius: 0;
    padding: 12px 0 4px 0;
}

[data-testid="stMetricLabel"] {
    color: var(--muted);
}

[data-testid="stMetricValue"] {
    color: var(--navy);
    font-size: 1.7rem;
    font-weight: 600;
}

/* ---------- Alerts and expanders ---------- */

[data-testid="stAlert"] {
    border-radius: 8px;
}

[data-testid="stExpander"] {
    border: 1px solid var(--border);
    border-radius: 8px;
    margin-top: 0 !important;
    margin-bottom: 0 !important;
}

[data-testid="stExpander"] summary {
    font-weight: 500;
    color: var(--navy);
}

/* ---------- Code and tables ---------- */

[data-testid="stCode"],
[data-testid="stDataFrame"] {
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
}

.stMarkdown table,
.stMarkdown th,
.stMarkdown td {
    border: 0;
}

.stMarkdown table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.93rem;
}

.stMarkdown th {
    text-align: left;
    color: var(--navy);
    font-weight: 600;
    padding: 10px 12px;
    border-bottom: 1px solid var(--navy);
    background: transparent;
}

.stMarkdown td {
    padding: 10px 12px;
    border-bottom: 1px solid var(--border);
}

/* ---------- Responsive layout ---------- */

@media (max-width: 768px) {
    .site-footer {
        grid-template-columns: 1fr;
        gap: 20px;
    }

    .hero {
        padding-top: 60px;
    }

    .hero h1 {
        font-size: 2.4rem;
    }
}

</style>
""", unsafe_allow_html=True)


# ==========================================================
# SMALL HELPERS
# ==========================================================

def get_safe_file_key(prefix, filename):
    return f"{prefix}_{filename}".replace("/", "_").replace("\\", "_")


# ==========================================================
# DISPLAY ANALYSIS RESULTS
# ==========================================================


def display_results(data, key_prefix):

    if not data:
        st.error("Unable to retrieve analysis results.")
        return

    language = data.get("language", "Unknown")
    python_file = is_python(language)

    ast_result = data.get("ast_analysis") if python_file else None
    bug_result = data.get("bug_analysis")

    meta = pill(language)

    if ast_result:
        if ast_result.get("valid_syntax", False):
            meta += pill("Syntax OK", "ok")
        else:
            meta += pill("Syntax error", "bad")

    report_heading(
        "Code analysis report",
        meta=meta,
        level=2
    )

    if language == "Unknown":
        st.info(
            "The language could not be detected. Choose a language "
            "from the list to enable language-specific checks."
        )

    # ======================================================
    # PYTHON AST ANALYSIS
    # ======================================================

    if python_file:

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

                report_heading("Code structure")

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

    # ======================================================
    # BUG DETECTION FOR ALL LANGUAGES
    # ======================================================

    if python_file:
        report_heading(
            "Code quality and bug detection",
            "Python code quality checks using Ruff."
        )
    else:
        report_heading(
            "Bug detection",
            f"Potential programming issues identified in {language} code."
        )

    if bug_result is None:

        st.info("Bug detection results are not available.")

    elif bug_result.get("error"):

        st.error(
            f"Bug detection could not be completed: "
            f"{bug_result.get('error')}"
        )

    else:

        issues = bug_result.get("issues", [])

        if not isinstance(issues, list):
            issues = []

        total_issues = bug_result.get(
            "total_issues",
            len(issues)
        )

        st.metric(
            "Total issues detected",
            total_issues
        )

        summary = bug_result.get("summary")

        if summary:
            st.write(summary)

        if issues:

            normalized_issues = []

            for issue in issues:

                if not isinstance(issue, dict):
                    continue

                normalized_issues.append({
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
                        issue.get("description", "No description available.")
                    )
                })

            if normalized_issues:

                st.dataframe(
                    normalized_issues,
                    **TABLE_FULL
                )

                # Detailed explanation and suggested correction
                report_heading("Issue details")

                for index, issue in enumerate(issues, start=1):

                    if not isinstance(issue, dict):
                        continue

                    issue_title = issue.get(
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

                    severity = issue.get("severity", "Unknown")

                    with st.expander(
                        f"{index}. {issue_title} "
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

            else:
                st.success(
                    "No code issues were detected."
                )

        else:

            st.success(
                "No code issues were detected."
            )

    # Complexity is displayed only through the
    # Complexity of the code action button.
    # Raw analysis response is intentionally removed.


# ==========================================================
# ZIP FILE HANDLING
# ==========================================================

@st.cache_data(show_spinner=False)
def extract_supported_files_from_zip(zip_bytes):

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

            normalized_name = info.filename.replace("\\", "/")
            path = PurePosixPath(normalized_name)

            if path.is_absolute() or ".." in path.parts:
                continue

            if not path.parts:
                continue

            parts = {part.lower() for part in path.parts}

            if parts & ZIP_SKIP_PARTS:
                continue

            if is_generated_file(normalized_name):
                continue

            language = language_for_filename(normalized_name)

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
                normalized_name,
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


# ==========================================================
# ANALYSIS FOR ONE UPLOADED FILE
# ==========================================================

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

            result = post_json(
                FULL_URL,
                ai_payload(source_code, language, display_name)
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

        display_ai_buttons(
            saved_result["source_code"],
            saved_result["ai_results"],
            file_key,
            display_name,
            language
        )


# ==========================================================
# NAVIGATION
# ==========================================================

PAGES = ["Home", "About"]


def go_to(page_name):
    st.session_state["current_page"] = page_name


def render_navbar():

    columns = st.columns([6, 1, 1])

    with columns[0]:

        st.markdown(
            '<div class="brand">'
            '<span class="brand-mark"></span>'
            'CodeInsight'
            '</div>',
            unsafe_allow_html=True
        )

    for column, page_name in zip(columns[1:], PAGES):

        with column:

            current = st.session_state["current_page"]

            # The Analyze Code page is reached from Home, so keep
            # Home highlighted while the person is on it.
            is_current = (
                current == page_name
                or (page_name == "Home" and current == "Analyze Code")
            )

            st.button(
                page_name,
                key=f"nav_{page_name}",
                type="primary" if is_current else "secondary",
                **BUTTON_FULL,
                on_click=go_to,
                args=(page_name,)
            )

    st.markdown(
        '<div class="nav-rule"></div>',
        unsafe_allow_html=True
    )


# ==========================================================
# LAYOUT HELPERS
# ==========================================================

def section_heading(title, subtitle=""):

    subtitle_html = f"<p>{subtitle}</p>" if subtitle else ""

    st.markdown(
        f'<div class="section"><h2>{title}</h2>'
        f'{subtitle_html}</div>',
        unsafe_allow_html=True
    )


def panel_title(title, hint=""):

    hint_html = (
        f'<p class="panel-hint">{hint}</p>' if hint else ""
    )

    st.markdown(
        f'<div class="panel-title">{title}</div>{hint_html}',
        unsafe_allow_html=True
    )


def item_html(title, text):

    return (
        f'<div class="item"><h4>{title}</h4>'
        f'<p>{text}</p></div>'
    )


def step_html(number, title, text):

    return (
        f'<div class="step"><div class="step-num">{number}</div>'
        f'<h4>{title}</h4><p>{text}</p></div>'
    )


# ==========================================================
# ABOUT PAGE CONTENT
# ==========================================================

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


# ==========================================================
# PAGE: HOME
# ==========================================================

def render_home():

    st.markdown("""
<div class="hero">
<h1>CodeInsight</h1>
<p>Analyze source code in multiple programming languages and
understand its structure, quality, and complexity.<br>
Get clear explanations and optimized versions of your code
in one place.</p>
</div>
""", unsafe_allow_html=True)

    _, center, _ = st.columns([2, 1.2, 2])

    with center:
        st.button(
            "Analyze code",
            key="home_start",
            type="primary",
            on_click=go_to,
            args=("Analyze Code",),
            **BUTTON_FULL
        )


# ==========================================================
# PAGE: ABOUT
# ==========================================================

def render_about():

    st.markdown("""
<div class="page-header">
<h1>About CodeInsight</h1>
<p>CodeInsight is a multi-language code analysis system that
combines programming-language-specific checks with generative
AI-powered insights.</p>
</div>
""", unsafe_allow_html=True)

    st.markdown(
        '<p class="lead">Finding issues, understanding structure, '
        'estimating complexity and improving code usually takes '
        'several separate tools. CodeInsight brings them together '
        'in one place.</p>'
        '<p class="lead-sub">It also helps beginners read unfamiliar '
        'code and see where it could be better.</p>',
        unsafe_allow_html=True
    )

    section_heading(
        "What CodeInsight does",
        "Code analysis capabilities available in one place."
    )

    for start in range(0, len(FEATURES), 4):

        columns = st.columns(4, gap="large")

        for column, (title, text) in zip(
            columns,
            FEATURES[start:start + 4]
        ):

            with column:
                st.markdown(
                    item_html(title, text),
                    unsafe_allow_html=True
                )

    section_heading(
        "How it works",
        "From source code to a detailed analysis report."
    )

    columns = st.columns(4, gap="large")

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

    columns = st.columns(4, gap="large")

    for column, (title, text) in zip(columns, INPUT_METHODS):

        with column:
            st.markdown(
                item_html(title, text),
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
        '<div class="note" style="margin-top:28px">'
        '<strong>Good to know.</strong> '
        'AST and Ruff checks are specific to Python. Other supported '
        'languages use Gemini-based analysis. Generated code and '
        'explanations may contain mistakes and should be reviewed '
        'and tested. Submitted source code is analyzed as text and '
        'is never executed. To provide AI-based features, submitted '
        'code is sent to the Google Gemini API, so do not submit '
        'secrets or confidential code.</div>',
        unsafe_allow_html=True
    )

    section_heading(
        "Try it on your code",
        "Paste a snippet, upload files, or link a public repository."
    )

    st.button(
        "Start analysis",
        key="about_start",
        type="primary",
        on_click=go_to,
        args=("Analyze Code",)
    )


# ==========================================================
# PAGE: ANALYZE CODE
# ==========================================================

def render_analyze():

    tab1, tab2, tab3 = st.tabs([
        "GitHub repository",
        "Upload files",
        "Paste code"
    ])

    # ======================================================
    # TAB 1: GITHUB
    # ======================================================

    with tab1:

        panel_title(
            "Analyze a GitHub repository",
            "Enter the link to a public repository. Up to 30 supported "
            "source files are analyzed."
        )

        with st.container(border=True):

            repo_url = st.text_input(
                "Repository URL",
                placeholder="https://github.com/username/repository",
                key="repo_url_input"
            )

            analyze_repo_clicked = st.button(
                "Analyze repository",
                key="github",
                type="primary"
            )

        if analyze_repo_clicked:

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

    # ======================================================
    # TAB 2: UPLOAD FILES
    # ======================================================

    with tab2:

        panel_title(
            "Upload source code",
            "Upload one or more source files, or a ZIP archive of a "
            "project."
        )

        available_files = []

        with st.container(border=True):

            upload_mode = st.radio(
                "Upload type",
                ["Source files", "ZIP archive"],
                horizontal=True,
                key="upload_mode"
            )

            if upload_mode == "Source files":

                uploaded_files = st.file_uploader(
                    "Upload your source files",
                    type=UPLOAD_EXTENSIONS,
                    accept_multiple_files=True,
                    key="source_upload",
                    label_visibility="collapsed"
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

            else:

                uploaded_zip = st.file_uploader(
                    "Upload your ZIP archive",
                    type=["zip"],
                    key="zip_upload",
                    label_visibility="collapsed"
                )

                if uploaded_zip is not None:

                    zip_files, zip_notes = (
                        extract_supported_files_from_zip(
                            uploaded_zip.getvalue()
                        )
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

        if available_files:

            st.caption(
                f"{len(available_files)} supported source file(s) loaded."
            )

            selected_index = st.selectbox(
                "Select a file to analyze",
                range(len(available_files)),
                format_func=lambda i: (
                    f"{available_files[i][1]} "
                    f"({available_files[i][3]})"
                ),
                key=f"select_file_{upload_mode}"
            )

            file_key, display_name, source_code, language = (
                available_files[selected_index]
            )

            st.divider()

            report_heading(
                display_name,
                meta=pill(language)
            )

            render_file_analysis(
                file_key,
                display_name,
                source_code,
                language
            )

    # ======================================================
    # TAB 3: PASTE CODE
    # ======================================================

    with tab3:

        panel_title(
            "Paste your source code",
            "Choose the language, or leave it on Auto Detect."
        )

        with st.container(border=True):

            language_options = ["Auto Detect"] + LANGUAGE_NAMES

            selected_language = st.selectbox(
                "Programming language",
                language_options,
                key="paste_language"
            )

            pasted_code = st.text_area(
                "Source code",
                height=300,
                placeholder="Paste your source code here...",
                key="pasted_source_code"
            )

            st.caption(
                f"{len(pasted_code):,} of {MAX_CODE_CHARS:,} characters"
            )

            analyze_paste_clicked = st.button(
                "Analyze code",
                key="paste",
                type="primary"
            )

        if analyze_paste_clicked:

            if not pasted_code.strip():

                st.warning("Please enter some source code.")

            elif len(pasted_code) > MAX_CODE_CHARS:

                st.error(
                    f"Code exceeds the maximum limit of "
                    f"{MAX_CODE_CHARS:,} characters."
                )

            else:

                language = (
                    "Auto"
                    if selected_language == "Auto Detect"
                    else selected_language
                )

                with st.spinner("Analyzing your source code..."):

                    result = post_json(
                        FULL_URL,
                        ai_payload(
                            pasted_code,
                            language,
                            "pasted_code"
                        )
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
                    "Select Analyze code to analyze the current text."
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


# ==========================================================
# FOOTER
# ==========================================================

def render_footer():

    st.markdown(
        f'<div class="footer-bottom"><span>{date.today().year} '
        'CodeInsight</span>'
        '<span>Your code is analyzed as text and never executed.</span>'
        '</div>',
        unsafe_allow_html=True
    )


# ==========================================================
# PAGE ROUTER
# ==========================================================

render_navbar()

current_page = st.session_state["current_page"]

if current_page == "Home":
    render_home()
elif current_page == "About":
    render_about()
    render_footer()
else:
    render_analyze()
    render_footer()