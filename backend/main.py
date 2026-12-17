
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from backend.analyzers.ast_analyzer import analyze_python_code
from backend.analyzers.bug_detector import detect_bugs

from backend.analyzers.language_detector import (
    language_from_filename,
    looks_like_python
)

from backend.services.ai_service import (
    explain_code,
    optimize_code,
    analyze_complexity as analyze_ai_complexity
)

from backend.services.github_service import fetch_repository_files


# ==========================================================
# APPLICATION CONFIGURATION
# ==========================================================

app = FastAPI(
    title="CodeInsight API",
    description="Automatic Multi-Language Code Analysis System",
    version="2.4.0"
)

COMPLEXITY_WORKERS = 3


# ==========================================================
# LANGUAGES WITHOUT ALGORITHMIC COMPLEXITY
# ==========================================================

NON_ALGORITHMIC_LANGUAGES = {
    "HTML",
    "CSS",
    "SCSS",
    "JSON",
    "YAML",
    "XML",
    "TOML",
    "INI",
    "Markdown"
}


# ==========================================================
# REQUEST MODELS
# ==========================================================

class CodeRequest(BaseModel):
    code: str = Field(..., min_length=1)
    language: Optional[str] = "Auto"
    filename: Optional[str] = None


class GitHubRepoRequest(BaseModel):
    repo_url: str


# ==========================================================
# LANGUAGE DETECTION
# ==========================================================

def normalize_language_name(language):
    """Normalize common language names and aliases."""

    if not language:
        return "Unknown"

    value = str(language).strip()

    aliases = {
        "py": "Python",
        "python3": "Python",
        "js": "JavaScript",
        "jsx": "JavaScript",
        "ts": "TypeScript",
        "tsx": "TypeScript",
        "cpp": "C++",
        "cxx": "C++",
        "cc": "C++",
        "c#": "C#",
        "cs": "C#",
        "golang": "Go",
        "kt": "Kotlin",
        "rb": "Ruby",
        "rs": "Rust",
        "sh": "Shell",
        "bash": "Shell",
        "yml": "YAML",
        "md": "Markdown",
        "html5": "HTML",
        "css3": "CSS"
    }

    return aliases.get(value.lower(), value)


def detect_sql_code(code):
    """Identify common SQL statements."""

    if not code or not code.strip():
        return False

    sql_pattern = re.compile(
        r"\b("
        r"SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM|"
        r"CREATE\s+TABLE|ALTER\s+TABLE|DROP\s+TABLE|"
        r"CREATE\s+DATABASE|DROP\s+DATABASE|"
        r"TRUNCATE\s+TABLE|WITH\s+\w+"
        r")\b",
        re.IGNORECASE
    )

    return bool(sql_pattern.search(code))


def resolve_language(language="Auto", filename=None, code=""):
    """
    Determine the programming language.

    Priority:
    1. Manually selected language.
    2. File extension.
    3. SQL detection.
    4. Python detection.
    5. Unknown.
    """

    if language and str(language).strip().lower() not in (
        "auto", "unknown", "none"
    ):
        return normalize_language_name(language)

    if filename:

        detected = language_from_filename(filename)

        if detected and detected != "Unknown":
            return normalize_language_name(detected)

    if detect_sql_code(code):
        return "SQL"

    if code and looks_like_python(code):
        return "Python"

    return "Unknown"


def is_python(language):
    return normalize_language_name(language).lower() == "python"


def is_non_algorithmic_language(language):
    """Check whether algorithmic complexity applies to this file type."""

    return normalize_language_name(language).upper() in {
        item.upper()
        for item in NON_ALGORITHMIC_LANGUAGES
    }


# ==========================================================
# RESPONSE HELPERS
# ==========================================================

def empty_bug_result(error=None):
    return {
        "total_issues": 0,
        "issues": [],
        "summary": "",
        "error": error
    }


def normalize_bug_result(result):
    """Normalize bug detection results."""

    if not isinstance(result, dict):
        return empty_bug_result(
            "Bug detection returned an invalid response."
        )

    issues = result.get("issues", [])

    if not isinstance(issues, list):
        return empty_bug_result(
            "Bug detection returned an invalid issues list."
        )

    error = result.get("error")

    summary = str(result.get("summary") or "")

    if not summary and not error:
        summary = (
            f"Detected {len(issues)} potential issue(s)."
            if issues
            else "No issues detected."
        )

    return {
        "total_issues": len(issues),
        "issues": issues,
        "summary": summary,
        "error": error
    }


def safe_detect_bugs(source_code, language="Unknown"):
    """Run language-aware bug detection safely."""

    if not source_code or not source_code.strip():
        return empty_bug_result("Please provide source code.")

    try:

        result = detect_bugs(
            source_code,
            language=language
        )

        return normalize_bug_result(result)

    except Exception as error:

        print(
            f"BUG DETECTION ERROR ({language}):",
            repr(error)
        )

        return empty_bug_result(
            "Bug detection failed. Please try again."
        )


# ==========================================================
# COMPLEXITY ANALYSIS
# ==========================================================

def not_applicable_complexity(language):
    """
    Return a deterministic response for file types
    that do not define algorithmic execution.
    """

    return {
        "time_complexity": "Not Applicable",
        "space_complexity": "Not Applicable",

        "time_complexity_explanation": (
            f"{language} is a declarative, markup, styling, "
            "or data/configuration format. It does not define "
            "an algorithm whose execution time can be expressed "
            "using Big-O notation."
        ),

        "space_complexity_explanation": (
            f"{language} does not define an algorithm whose "
            "auxiliary memory usage can be measured using "
            "Big-O notation."
        ),

        "function_complexities": [],

        "analysis_details": (
            "Algorithmic time and space complexity analysis "
            "is not applicable to this file type. Browser "
            "rendering, parsing, and application memory usage "
            "depend on the consuming software and input."
        ),

        "assumptions": [
            "The submitted file is treated as a static "
            "markup, styling, or data/configuration file."
        ],

        "improvements": [],

        "confidence": "High",

        "status": "Not Applicable"
    }


def run_complexity(
    source_code,
    label="code",
    language="Unknown"
):
    """Run and validate complexity analysis."""

    # Do not send static file types to Gemini for Big-O analysis.
    if is_non_algorithmic_language(language):

        return not_applicable_complexity(language), None

    try:

        result = analyze_ai_complexity(
            source_code,
            language=language
        )

        if not isinstance(result, dict):
            raise ValueError(
                "Complexity analysis returned an invalid response."
            )

        return result, None

    except Exception as error:

        print(
            f"COMPLEXITY ERROR in {label}:",
            repr(error)
        )

        return (
            None,
            "Complexity analysis failed. Please try again."
        )


def validate_code(code):
    """Reject empty source code."""

    if not code or not code.strip():
        raise HTTPException(
            status_code=400,
            detail="Please provide source code."
        )


def get_python_ast(source_code):
    """Run Python AST analysis safely."""

    try:

        result = analyze_python_code(source_code)

        if not isinstance(result, dict):
            raise ValueError("Invalid AST response.")

        return result

    except Exception as error:

        print("PYTHON AST ERROR:", repr(error))

        return {
            "valid_syntax": False,
            "error": "Python structure analysis failed."
        }


def get_analysis_status(bug_results, complexity_results):
    """
    Determine the overall analysis status.
    """

    bug_failed = bool(
        bug_results and bug_results.get("error")
    )

    complexity_failed = complexity_results is None

    if bug_failed and complexity_failed:
        return "Analysis Failed"

    if bug_failed or complexity_failed:
        return "Partially Completed"

    return "Analysis Completed"


# ==========================================================
# ROOT AND HEALTH CHECK
# ==========================================================

@app.get("/")
def home():

    return {
        "message": "Welcome to CodeInsight API",
        "status": "running",
        "version": "2.4.0"
    }


@app.get("/health")
def health_check():

    return {
        "status": "healthy"
    }


# ==========================================================
# 1. CODE STRUCTURE ANALYSIS
# ==========================================================

@app.post("/analyze/code")
def analyze_code(request: CodeRequest):

    validate_code(request.code)

    language = resolve_language(
        request.language,
        request.filename,
        request.code
    )

    if not is_python(language):

        return {
            "project": "CodeInsight",
            "language": language,
            "message": (
                "AST structure analysis is currently available "
                "only for Python code."
            ),
            "analysis": None
        }

    ast_results = get_python_ast(request.code)

    return {
        "project": "CodeInsight",
        "language": language,
        "analysis": ast_results
    }


# ==========================================================
# 2. BUG DETECTION
# ==========================================================

@app.post("/analyze/bugs")
def analyze_bugs(request: CodeRequest):

    validate_code(request.code)

    language = resolve_language(
        request.language,
        request.filename,
        request.code
    )

    bug_results = safe_detect_bugs(
        request.code,
        language=language
    )

    failed = bool(bug_results.get("error"))

    return {
        "project": "CodeInsight",
        "language": language,
        "status": (
            "Bug Detection Failed"
            if failed
            else "Analysis Completed"
        ),
        "bug_analysis": bug_results
    }


# ==========================================================
# 3. COMPLETE CODE ANALYSIS
# ==========================================================

@app.post("/analyze/full")
def full_code_analysis(request: CodeRequest):

    validate_code(request.code)

    language = resolve_language(
        request.language,
        request.filename,
        request.code
    )

    # ------------------------------------------------------
    # PYTHON ANALYSIS
    # ------------------------------------------------------

    if is_python(language):

        ast_results = get_python_ast(request.code)

        bug_results = safe_detect_bugs(
            request.code,
            language=language
        )

        if not ast_results.get("valid_syntax", False):

            return {
                "project": "CodeInsight",
                "language": language,
                "status": "Syntax Error",
                "analysis_type": "AST + Ruff + Complexity",
                "ast_analysis": ast_results,
                "bug_analysis": bug_results,
                "complexity_analysis": None,
                "complexity_error": (
                    "Fix Python syntax errors before "
                    "running complexity analysis."
                )
            }

        complexity_results, complexity_error = run_complexity(
            request.code,
            label="Python code",
            language=language
        )

        status = get_analysis_status(
            bug_results,
            complexity_results
        )

        return {
            "project": "CodeInsight",
            "language": language,
            "status": status,
            "analysis_type": "AST + Ruff + Complexity",
            "ast_analysis": ast_results,
            "bug_analysis": bug_results,
            "complexity_analysis": complexity_results,
            "complexity_error": complexity_error
        }

    # ------------------------------------------------------
    # NON-PYTHON ANALYSIS
    # ------------------------------------------------------

    bug_results = safe_detect_bugs(
        request.code,
        language=language
    )

    complexity_results, complexity_error = run_complexity(
        request.code,
        label=f"{language} code",
        language=language
    )

    status = get_analysis_status(
        bug_results,
        complexity_results
    )

    return {
        "project": "CodeInsight",
        "language": language,
        "status": status,
        "analysis_type": "Gemini Bug Detection + Complexity",
        "ast_analysis": None,
        "bug_analysis": bug_results,
        "complexity_analysis": complexity_results,
        "complexity_error": complexity_error
    }


# ==========================================================
# 4. CODE EXPLANATION
# ==========================================================

@app.post("/ai/explain")
def explain_source_code(request: CodeRequest):

    validate_code(request.code)

    language = resolve_language(
        request.language,
        request.filename,
        request.code
    )

    try:

        result = explain_code(
            request.code,
            language=language
        )

        if not isinstance(result, dict):
            raise ValueError("Invalid explanation response.")

        return {
            "project": "CodeInsight",
            "language": language,
            "explanation": result.get("explanation", "")
        }

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:

        print("EXPLANATION ERROR:", repr(error))

        raise HTTPException(
            status_code=502,
            detail="Unable to explain the submitted code."
        )


# ==========================================================
# 5. CODE OPTIMIZATION
# ==========================================================

@app.post("/ai/optimize")
def optimize_source_code(request: CodeRequest):

    validate_code(request.code)

    language = resolve_language(
        request.language,
        request.filename,
        request.code
    )

    try:

        result = optimize_code(
            request.code,
            language=language
        )

        if not isinstance(result, dict):
            raise ValueError("Invalid optimization response.")

        return {
            "project": "CodeInsight",
            "language": language,
            "optimized_code": result.get("optimized_code", ""),
            "changes": result.get("changes", []),
            "summary": result.get("summary", "")
        }

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:

        print("OPTIMIZATION ERROR:", repr(error))

        raise HTTPException(
            status_code=502,
            detail="Unable to optimize the submitted code."
        )


# ==========================================================
# 6. COMPLEXITY ANALYSIS
# ==========================================================

@app.post("/analyze/complexity")
def analyze_code_complexity(request: CodeRequest):

    validate_code(request.code)

    language = resolve_language(
        request.language,
        request.filename,
        request.code
    )

    result, error = run_complexity(
        request.code,
        label=f"{language} code",
        language=language
    )

    if error:

        raise HTTPException(
            status_code=502,
            detail=error
        )

    return {
        "project": "CodeInsight",
        "language": language,
        **result
    }


# ==========================================================
# 7. GITHUB REPOSITORY ANALYSIS
# ==========================================================

@app.post("/analyze/github")
def analyze_github_repository(request: GitHubRepoRequest):

    # ------------------------------------------------------
    # STEP 1: FETCH REPOSITORY FILES
    # ------------------------------------------------------

    try:

        repository_data = fetch_repository_files(
            request.repo_url
        )

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:

        print("GITHUB FETCH ERROR:", repr(error))

        raise HTTPException(
            status_code=502,
            detail="Unable to fetch the GitHub repository."
        )

    files = repository_data.get("files", [])

    if not files:

        raise HTTPException(
            status_code=404,
            detail="No supported source files were found."
        )

    file_results = []
    complexity_indices = []

    total_bugs = 0

    valid_python_files = 0
    invalid_python_files = 0
    non_python_files = 0

    complexity_files_analyzed = 0
    complexity_files_failed = 0
    complexity_not_applicable_files = 0

    bug_detection_files_failed = 0

    # ------------------------------------------------------
    # STEP 2: PROCESS EACH FILE
    # ------------------------------------------------------

    for file_data in files:

        file_path = file_data.get("path", "unknown")
        source_code = file_data.get("code", "")

        if not source_code or not source_code.strip():
            continue

        language = file_data.get("language") or resolve_language(
            language="Auto",
            filename=file_path,
            code=source_code
        )

        language = normalize_language_name(language)

        # ----------------------------------------------
        # PYTHON FILE
        # ----------------------------------------------

        if is_python(language):

            ast_results = get_python_ast(source_code)

            bug_results = safe_detect_bugs(
                source_code,
                language=language
            )

            if bug_results.get("error"):
                bug_detection_files_failed += 1
            else:
                total_bugs += bug_results.get("total_issues", 0)

            if not ast_results.get("valid_syntax", False):

                invalid_python_files += 1

                file_results.append({
                    "file": file_path,
                    "language": language,
                    "source_code": source_code,
                    "status": "Syntax Error",
                    "ast_analysis": ast_results,
                    "bug_analysis": bug_results,
                    "complexity_analysis": None,
                    "complexity_error": (
                        "Fix syntax errors before complexity analysis."
                    )
                })

                continue

            valid_python_files += 1

            file_results.append({
                "file": file_path,
                "language": language,
                "source_code": source_code,
                "status": "Analysis Pending",
                "ast_analysis": ast_results,
                "bug_analysis": bug_results,
                "complexity_analysis": None,
                "complexity_error": None
            })

        # ----------------------------------------------
        # NON-PYTHON FILE
        # ----------------------------------------------

        else:

            non_python_files += 1

            bug_results = safe_detect_bugs(
                source_code,
                language=language
            )

            if bug_results.get("error"):
                bug_detection_files_failed += 1
            else:
                total_bugs += bug_results.get("total_issues", 0)

            file_results.append({
                "file": file_path,
                "language": language,
                "source_code": source_code,
                "status": "Analysis Pending",
                "ast_analysis": None,
                "bug_analysis": bug_results,
                "complexity_analysis": None,
                "complexity_error": None
            })

        complexity_indices.append(len(file_results) - 1)

    # ------------------------------------------------------
    # STEP 3: COMPLEXITY ANALYSIS
    # ------------------------------------------------------

    def analyze_one_file(index):

        entry = file_results[index]

        return run_complexity(
            entry["source_code"],
            label=entry["file"],
            language=entry["language"]
        )

    if complexity_indices:

        with ThreadPoolExecutor(
            max_workers=COMPLEXITY_WORKERS
        ) as executor:

            outcomes = list(
                executor.map(
                    analyze_one_file,
                    complexity_indices
                )
            )

        for index, (result, error) in zip(
            complexity_indices,
            outcomes
        ):

            entry = file_results[index]

            entry["complexity_analysis"] = result
            entry["complexity_error"] = error

            if error:

                complexity_files_failed += 1

            else:

                complexity_files_analyzed += 1

                if result.get("status") == "Not Applicable":
                    complexity_not_applicable_files += 1

            entry["status"] = get_analysis_status(
                entry["bug_analysis"],
                result
            )

    # ------------------------------------------------------
    # STEP 4: REPOSITORY SUMMARY
    # ------------------------------------------------------

    total_analyzed = len(file_results)

    syntax_error_files = invalid_python_files

    failed_files = sum(
        1
        for entry in file_results
        if entry["status"] == "Analysis Failed"
    )

    partially_completed_files = sum(
        1
        for entry in file_results
        if entry["status"] == "Partially Completed"
    )

    completed_files = sum(
        1
        for entry in file_results
        if entry["status"] == "Analysis Completed"
    )

    repository_summary = {
        "total_files_analyzed": total_analyzed,

        "total_python_files_found": repository_data.get(
            "total_python_files_found", 0
        ),

        "total_supported_files_found": repository_data.get(
            "total_supported_files_found",
            len(files)
        ),

        "valid_python_files": valid_python_files,

        "invalid_python_files": invalid_python_files,

        "non_python_files": non_python_files,

        "total_bug_issues": total_bugs,

        "bug_detection_files_failed": bug_detection_files_failed,

        "complexity_files_analyzed": complexity_files_analyzed,

        "complexity_not_applicable_files": (
            complexity_not_applicable_files
        ),

        "complexity_files_failed": complexity_files_failed,

        "completed_files": completed_files,

        "partially_completed_files": partially_completed_files,

        "failed_files": failed_files,

        "syntax_error_files": syntax_error_files
    }

    # ------------------------------------------------------
    # STEP 5: REPOSITORY OVERALL STATUS
    # ------------------------------------------------------

    if total_analyzed == 0:

        overall_status = "Analysis Failed"

    elif completed_files == total_analyzed:

        overall_status = "Repository Analysis Completed"

    elif (
        failed_files == total_analyzed
        and partially_completed_files == 0
        and completed_files == 0
    ):

        overall_status = "Repository Analysis Failed"

    else:

        overall_status = "Repository Analysis Partially Completed"

    # ------------------------------------------------------
    # STEP 6: REPOSITORY INFORMATION
    # ------------------------------------------------------

    repository = {
        "name": repository_data.get("repository"),

        "description": repository_data.get("description"),

        "default_branch": repository_data.get("default_branch"),

        "files_fetched": repository_data.get(
            "files_fetched", len(files)
        ),

        "files_skipped_by_file_limit": repository_data.get(
            "files_skipped_by_file_limit", 0
        ),

        "files_skipped_by_size": repository_data.get(
            "files_skipped_by_size", 0
        ),

        "files_skipped_by_total_size": repository_data.get(
            "files_skipped_by_total_size", 0
        ),

        "files_skipped_by_download_error": repository_data.get(
            "files_skipped_by_download_error", 0
        ),

        "unsupported_files_skipped": repository_data.get(
            "unsupported_files_skipped", 0
        )
    }

    # ------------------------------------------------------
    # STEP 7: RETURN COMPLETE REPORT
    # ------------------------------------------------------

    return {
        "project": "CodeInsight",

        "status": overall_status,

        "repository": repository,

        "repository_summary": repository_summary,

        "file_results": file_results
    }
