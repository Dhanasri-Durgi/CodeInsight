
import json
import os
import subprocess
import sys
import tempfile


# ==========================================
# RUFF CONFIGURATION
# ==========================================

RUFF_TIMEOUT_SECONDS = 15

RUFF_RULES = "E,F,W,B"
RUFF_IGNORED_RULES = "E501"

ERROR_PREFIXES = ("E9", "F63", "F7", "F821", "F822", "F823")


# ==========================================
# COMMON HELPERS
# ==========================================

def get_severity(code):
    """Classify a Ruff rule code."""

    if not code:
        return "Warning"

    if code.startswith(ERROR_PREFIXES):
        return "Error"

    if code.startswith(("E", "W")):
        return "Style"

    return "Warning"


def empty_result(error=None):
    """Return a consistent bug analysis response."""

    return {
        "total_issues": 0,
        "issues": [],
        "summary": "",
        "error": error
    }


def validate_gemini_result(result):
    """
    Validate and normalize the result returned by Gemini.
    Keeps the response compatible with the frontend.
    """

    if not isinstance(result, dict):
        return empty_result("Bug detection returned an invalid response.")

    if result.get("error"):
        return empty_result(str(result["error"]))

    issues = result.get("issues", [])

    if not isinstance(issues, list):
        return empty_result("Bug detection returned an invalid issues list.")

    valid_issues = []

    for issue in issues:

        if not isinstance(issue, dict):
            continue

        valid_issues.append({
            "code": issue.get("code") or "AI-DETECTED",
            "message": issue.get("message") or "No description provided.",
            "line": issue.get("line"),
            "column": issue.get("column"),
            "severity": issue.get("severity") or "Medium",
            "confidence": issue.get("confidence") or "Medium",
            "category": issue.get("category") or "General",
            "explanation": issue.get("explanation") or "",
            "suggestion": issue.get("suggestion") or ""
        })

    summary = result.get("summary")

    if not isinstance(summary, str) or not summary.strip():

        summary = (
            f"Detected {len(valid_issues)} potential issue(s)."
            if valid_issues
            else "No potential issues detected."
        )

    return {
        "total_issues": len(valid_issues),
        "issues": valid_issues,
        "summary": summary,
        "error": None
    }


# ==========================================
# PYTHON BUG DETECTION USING RUFF
# ==========================================

def detect_python_bugs(source_code: str):
    """
    Detect Python code issues using Ruff.

    The submitted source code is analyzed, not executed.
    """

    result = empty_result()
    temp_file = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".py",
            encoding="utf-8",
            delete=False
        ) as file:

            file.write(source_code)
            temp_file = file.name

        process = subprocess.run(
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--isolated",
                "--no-cache",
                "--select",
                RUFF_RULES,
                "--ignore",
                RUFF_IGNORED_RULES,
                "--output-format",
                "json",
                temp_file
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=RUFF_TIMEOUT_SECONDS
        )

        # Ruff return codes:
        # 0 = No issues
        # 1 = Issues found
        # Other = Execution failure

        if process.returncode not in (0, 1):

            stderr = (process.stderr or "").strip()

            if "No module named ruff" in stderr:

                result["error"] = (
                    "Ruff is not installed. "
                    "Run: pip install ruff"
                )

            else:

                first_line = (
                    stderr.splitlines()[0] if stderr else ""
                )

                result["error"] = (
                    f"Ruff failed to run. {first_line}".strip()
                )

            return result

        output = (process.stdout or "").strip()

        if not output:

            if process.returncode == 1:

                result["error"] = (
                    "Ruff returned no readable output."
                )

                return result

            output = "[]"

        issues = json.loads(output)

        for issue in issues:

            location = issue.get("location") or {}
            code = issue.get("code")

            result["issues"].append({
                "code": code,
                "message": issue.get("message"),
                "line": location.get("row"),
                "column": location.get("column"),
                "severity": get_severity(code),
                "confidence": "High",
                "category": "Code Quality",
                "explanation": issue.get("message") or "",
                "suggestion": issue.get("suggestion") or ""
            })

        result["issues"].sort(
            key=lambda item: item["line"] or 0
        )

        result["total_issues"] = len(result["issues"])

        result["summary"] = (
            f"Ruff detected {result['total_issues']} issue(s)."
            if result["total_issues"]
            else "No Ruff issues detected."
        )

    except json.JSONDecodeError:

        result["error"] = (
            "Ruff returned output that could not be read."
        )

    except FileNotFoundError:

        result["error"] = (
            "Python interpreter for Ruff was not found."
        )

    except subprocess.TimeoutExpired:

        result["error"] = (
            "Python bug detection timed out. Please try again."
        )

    except Exception as error:

        print("RUFF ERROR:", repr(error))

        result["error"] = "Python bug detection failed."

    finally:

        if temp_file and os.path.exists(temp_file):

            try:
                os.remove(temp_file)

            except OSError:
                pass

    return result


# ==========================================
# MULTI-LANGUAGE BUG DETECTION
# ==========================================

def detect_bugs(source_code: str, language="Python"):
    """
    Common bug detection entry point.

    Python:
        Uses Ruff.

    Other supported languages:
        Uses Gemini through ai_service.detect_code_bugs().
    """

    if not source_code or not source_code.strip():

        return empty_result(
            "Please provide source code."
        )

    language = str(language or "Unknown").strip()

    # --------------------------------------
    # PYTHON: USE RUFF
    # --------------------------------------

    if language.lower() in ("python", "py", "python3"):

        return detect_python_bugs(source_code)

    # --------------------------------------
    # OTHER LANGUAGES: USE GEMINI
    # --------------------------------------

    try:

        # Import inside the function to avoid circular imports.
        from backend.services.ai_service import detect_code_bugs

        result = detect_code_bugs(
            source_code,
            language=language
        )

        return validate_gemini_result(result)

    except Exception as error:

        print(
            f"GEMINI BUG DETECTION ERROR ({language}):",
            repr(error)
        )

        return empty_result(
            "Bug detection is temporarily unavailable. "
            "Please try again later."
        )
