
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from typing import Optional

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
    description="Automatic Code Analysis System",
    version="2.0.0"
)

COMPLEXITY_WORKERS = 3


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
        "md": "Markdown"
    }

    return aliases.get(value.lower(), value)


def resolve_language(language="Auto", filename=None, code=""):
    """
    Determine the programming language.

    Priority:
    1. Manually selected language.
    2. File extension.
    3. Python content detection.
    4. Unknown.
    """

    if language and str(language).strip().lower() not in (
        "auto", "unknown", "none"
    ):
        return normalize_language_name(language)

    if filename:
        detected = language_from_filename(filename)

        if detected and detected != "Unknown":
            return normalize_language_name(detected)

    if code and looks_like_python(code):
        return "Python"

    return "Unknown"


def is_python(language):
    return normalize_language_name(language).lower() == "python"


# ==========================================================
# COMMON ANALYSIS HELPERS
# ==========================================================

def safe_detect_bugs(source_code):
    """Run Ruff safely without stopping the complete analysis."""

    try:
        return detect_bugs(source_code)

    except Exception as error:
        print("RUFF ERROR:", repr(error))

        return {
            "total_issues": 0,
            "issues": [],
            "error": "Ruff analysis failed."
        }


def run_complexity(source_code, label="code", language="Unknown"):
    """Run language-aware complexity analysis."""

    try:
        result = analyze_ai_complexity(
            source_code,
            language=language
        )

        return result, None

    except Exception as error:
        print(
            f"COMPLEXITY ERROR in {label}:",
            repr(error)
        )

        return None, "Complexity analysis failed. Please try again."


def validate_code(code):
    """Check whether source code is empty."""

    if not code or not code.strip():
        raise HTTPException(
            status_code=400,
            detail="Please provide source code."
        )


# ==========================================================
# ROOT AND HEALTH CHECK
# ==========================================================

@app.get("/")
def home():
    return {
        "message": "Welcome to CodeInsight API",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }


# ==========================================================
# 1. CODE STRUCTURE ANALYSIS
# Python only - AST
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

    ast_results = analyze_python_code(request.code)

    return {
        "project": "CodeInsight",
        "language": language,
        "analysis": ast_results
    }


# ==========================================================
# 2. CODE QUALITY ANALYSIS
# Python only - Ruff
# ==========================================================

@app.post("/analyze/bugs")
def analyze_bugs(request: CodeRequest):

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
                "Ruff code quality analysis is currently "
                "available only for Python."
            ),
            "bug_analysis": None
        }

    bug_results = safe_detect_bugs(request.code)

    return {
        "project": "CodeInsight",
        "language": language,
        "bug_analysis": bug_results
    }


# ==========================================================
# 3. COMPLETE CODE ANALYSIS
#
# Python:
# AST + Ruff + Complexity
#
# Other languages:
# Complexity analysis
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

        # Step 1: AST analysis
        ast_results = analyze_python_code(request.code)

        # Stop if Python syntax is invalid
        if not ast_results["valid_syntax"]:

            return {
                "project": "CodeInsight",
                "language": language,
                "status": "Syntax Error",
                "ast_analysis": ast_results,
                "bug_analysis": None,
                "complexity_analysis": None,
                "complexity_error": None,
                "message": (
                    "Fix syntax errors before running "
                    "the remaining analysis."
                )
            }

        # Step 2: Ruff analysis
        bug_results = safe_detect_bugs(request.code)

        # Step 3: Complexity analysis
        complexity_results, complexity_error = run_complexity(
            request.code,
            label="Python code",
            language=language
        )

        return {
            "project": "CodeInsight",
            "language": language,
            "status": "Analysis Completed",
            "analysis_type": "AST + Ruff + Complexity",
            "ast_analysis": ast_results,
            "bug_analysis": bug_results,
            "complexity_analysis": complexity_results,
            "complexity_error": complexity_error
        }

    # ------------------------------------------------------
    # NON-PYTHON ANALYSIS
    # ------------------------------------------------------

    complexity_results, complexity_error = run_complexity(
        request.code,
        label=f"{language} code",
        language=language
    )

    return {
        "project": "CodeInsight",
        "language": language,
        "status": "Analysis Completed",
        "analysis_type": "Language-based analysis",
        "ast_analysis": None,
        "bug_analysis": None,
        "complexity_analysis": complexity_results,
        "complexity_error": complexity_error,
        "message": (
            "Python-specific AST and Ruff checks are not "
            "available for this language. Complexity results "
            "are estimates and should be reviewed."
        )
    }


# ==========================================================
# 4. CODE EXPLANATION
# Supports multiple languages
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

        return {
            "project": "CodeInsight",
            "language": language,
            "explanation": result["explanation"]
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
# Supports multiple languages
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
# Supports multiple languages
# ==========================================================

@app.post("/analyze/complexity")
def analyze_code_complexity(request: CodeRequest):

    validate_code(request.code)

    language = resolve_language(
        request.language,
        request.filename,
        request.code
    )

    try:
        result = analyze_ai_complexity(
            request.code,
            language=language
        )

        return {
            "project": "CodeInsight",
            "language": language,
            **result
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        print("COMPLEXITY ERROR:", repr(error))

        raise HTTPException(
            status_code=502,
            detail="Unable to analyze code complexity."
        )


# ==========================================================
# 7. GITHUB REPOSITORY ANALYSIS
#
# Python files:
# AST + Ruff + Complexity
#
# Other languages:
# Complexity analysis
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

    # Repository statistics
    total_bugs = 0
    valid_python_files = 0
    invalid_python_files = 0
    non_python_files = 0

    complexity_files_analyzed = 0
    complexity_files_failed = 0

    # ------------------------------------------------------
    # STEP 2: PROCESS EACH FILE
    # ------------------------------------------------------

    for file_data in files:

        file_path = file_data.get("path", "unknown")
        source_code = file_data.get("code", "")

        # Use detected language from GitHub service first.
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

            ast_results = analyze_python_code(source_code)

            # Invalid Python syntax
            if not ast_results["valid_syntax"]:

                invalid_python_files += 1

                file_results.append({
                    "file": file_path,
                    "language": language,
                    "source_code": source_code,
                    "status": "Syntax Error",
                    "ast_analysis": ast_results,
                    "bug_analysis": None,
                    "complexity_analysis": None,
                    "complexity_error": None
                })

                continue

            valid_python_files += 1

            # Ruff analysis
            bug_results = safe_detect_bugs(source_code)

            total_bugs += bug_results.get(
                "total_issues", 0
            )

            file_results.append({
                "file": file_path,
                "language": language,
                "source_code": source_code,
                "status": "Analysis Completed",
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

            file_results.append({
                "file": file_path,
                "language": language,
                "source_code": source_code,
                "status": "Analysis Completed",
                "ast_analysis": None,
                "bug_analysis": None,
                "complexity_analysis": None,
                "complexity_error": None
            })

        # Every valid source file gets complexity analysis.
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

            file_results[index]["complexity_analysis"] = result
            file_results[index]["complexity_error"] = error

            if error:
                complexity_files_failed += 1
            else:
                complexity_files_analyzed += 1

    # ------------------------------------------------------
    # STEP 4: REPOSITORY SUMMARY
    # ------------------------------------------------------

    repository_summary = {
        "total_files_analyzed": len(file_results),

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

        "complexity_files_analyzed": complexity_files_analyzed,

        "complexity_files_failed": complexity_files_failed
    }

    # ------------------------------------------------------
    # STEP 5: RETURN COMPLETE REPORT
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

    return {
        "project": "CodeInsight",
        "status": "Repository Analysis Completed",
        "repository": repository,
        "repository_summary": repository_summary,
        "file_results": file_results
    }
