import json
import os
import subprocess
import sys
import tempfile


RUFF_TIMEOUT_SECONDS = 15

# Rule groups checked by Ruff:
#   E, W = pycodestyle errors and warnings (style)
#   F    = Pyflakes (unused imports and variables, undefined names)
#   B    = flake8-bugbear (likely bugs and design problems)
# Add or remove letters to change what is reported.
RUFF_RULES = "E,F,W,B"

# Line length is not reported because it produces many low-value results.
RUFF_IGNORED_RULES = "E501"

# Rule codes that indicate real errors rather than style or warnings
ERROR_PREFIXES = ("E9", "F63", "F7", "F821", "F822", "F823")


def get_severity(code):
    """Classify a Ruff rule code."""

    if not code:
        return "Warning"

    if code.startswith(ERROR_PREFIXES):
        return "Error"

    if code.startswith(("E", "W")):
        return "Style"

    return "Warning"


def detect_bugs(source_code: str):
    """
    Detect Python code issues using Ruff.
    The submitted code is analyzed, not executed.
    """

    result = {
        "total_issues": 0,
        "issues": [],
        "error": None
    }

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

        # sys.executable runs Ruff from the same Python environment
        # as the backend, so it does not depend on the system PATH.
        # --isolated ignores any ruff configuration files nearby.
        process = subprocess.run(
            [
                sys.executable, "-m", "ruff", "check",
                "--isolated",
                "--no-cache",
                "--select", RUFF_RULES,
                "--ignore", RUFF_IGNORED_RULES,
                "--output-format", "json",
                temp_file
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=RUFF_TIMEOUT_SECONDS
        )

        # Ruff exit codes: 0 = no issues, 1 = issues found, 2 = failure.
        if process.returncode not in (0, 1):

            stderr = (process.stderr or "").strip()

            if "No module named ruff" in stderr:
                result["error"] = (
                    "Ruff is not installed in the Python environment "
                    "running the backend. Run: pip install ruff"
                )

            else:
                first_line = stderr.splitlines()[0] if stderr else ""
                result["error"] = (
                    f"Ruff failed to run. {first_line}".strip()
                )

            return result

        output = (process.stdout or "").strip()

        if not output:

            if process.returncode == 1:
                result["error"] = "Ruff returned no readable output."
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
                "severity": get_severity(code)
            })

        result["issues"].sort(key=lambda item: item["line"] or 0)

        result["total_issues"] = len(result["issues"])

    except json.JSONDecodeError:
        result["error"] = "Ruff returned output that could not be read."

    except FileNotFoundError:
        result["error"] = "Python interpreter for Ruff was not found."

    except subprocess.TimeoutExpired:
        result["error"] = "Bug detection timed out."

    except Exception as error:
        result["error"] = str(error)

    finally:
        if temp_file and os.path.exists(temp_file):
            os.remove(temp_file)

    return result