
import os
import base64
import requests

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlparse, quote
from dotenv import load_dotenv

from backend.analyzers.language_detector import (
    language_from_filename,
    is_generated_file,
)

load_dotenv()


# ==========================================
# GITHUB CONFIGURATION
# ==========================================

GITHUB_API = "https://api.github.com"
RAW_GITHUB = "https://raw.githubusercontent.com"

# File size limits
MAX_FILE_SIZE = 100 * 1024
MAX_TOTAL_SIZE = 10 * 1024 * 1024

# Maximum files analyzed per repository
MAX_FILES_TO_FETCH = 30

# Parallel downloads
DOWNLOAD_WORKERS = 8

ALLOWED_HOSTS = {
    "github.com",
    "www.github.com"
}


# ==========================================
# DIRECTORIES TO IGNORE
# ==========================================

IGNORED_DIRECTORIES = {
    ".git",
    "__pycache__",
    "venv",
    ".venv",
    "venv_old",
    "env",
    "node_modules",
    "site-packages",
    "build",
    "dist",
    ".idea",
    ".vscode",
    "coverage",
    ".next",
    ".nuxt",
    "target",
    "vendor"
}


# ==========================================
# GITHUB URL VALIDATION
# ==========================================

def parse_github_url(repo_url: str):
    """Validate GitHub URL and extract owner and repository."""

    if not repo_url or not repo_url.strip():
        raise ValueError(
            "Please provide a GitHub repository URL."
        )

    parsed = urlparse(repo_url.strip())

    if (
        parsed.scheme != "https"
        or parsed.hostname not in ALLOWED_HOSTS
        or parsed.port not in (None, 443)
        or parsed.username
        or parsed.password
    ):
        raise ValueError(
            "Only valid HTTPS GitHub repository URLs are supported."
        )

    if parsed.query or parsed.fragment:
        raise ValueError(
            "Please provide a clean GitHub repository URL."
        )

    parts = [
        part
        for part in parsed.path.strip("/").split("/")
        if part
    ]

    if len(parts) != 2:
        raise ValueError(
            "Invalid repository URL. Expected: "
            "https://github.com/owner/repository"
        )

    owner, repo = parts
    repo = repo.removesuffix(".git")

    if not owner or not repo:
        raise ValueError(
            "Invalid GitHub repository URL."
        )

    return owner, repo


# ==========================================
# GITHUB AUTHENTICATION
# ==========================================

def get_github_headers():
    """Create GitHub API headers."""

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "CodeInsight"
    }

    token = os.getenv("GITHUB_TOKEN")

    if token:
        headers["Authorization"] = f"Bearer {token}"

    return headers


# ==========================================
# RATE LIMIT HANDLING
# ==========================================

def describe_rate_limit(response):
    """Build a clear message for a 403 response."""

    remaining = response.headers.get(
        "X-RateLimit-Remaining"
    )

    reset = response.headers.get(
        "X-RateLimit-Reset"
    )

    if remaining == "0":

        message = "GitHub API rate limit reached."

        if reset and reset.isdigit():

            reset_time = datetime.fromtimestamp(
                int(reset),
                tz=timezone.utc
            ).strftime("%H:%M UTC")

            message += (
                f" The limit resets at {reset_time}."
            )

        if not os.getenv("GITHUB_TOKEN"):

            message += (
                " Add a GITHUB_TOKEN to the .env file "
                "to raise the limit."
            )

        return message

    return (
        "GitHub denied access to this repository. "
        "It may be private or restricted."
    )


# ==========================================
# GITHUB API REQUEST
# ==========================================

def github_get(url: str):
    """Send request to GitHub API and handle errors."""

    try:

        response = requests.get(
            url,
            headers=get_github_headers(),
            timeout=30
        )

        if response.status_code == 404:
            raise ValueError(
                "Repository not found or you do not "
                "have permission to access it."
            )

        if response.status_code == 401:
            raise ValueError(
                "GitHub authentication failed. "
                "Check your GitHub token."
            )

        if response.status_code in (403, 429):
            raise ValueError(
                describe_rate_limit(response)
            )

        response.raise_for_status()

        return response.json()

    except requests.exceptions.Timeout:

        raise ValueError(
            "GitHub request timed out. Please try again."
        )

    except requests.exceptions.RequestException:

        raise ValueError(
            "Unable to communicate with GitHub. "
            "Please try again."
        )


# ==========================================
# FILE DOWNLOAD
# ==========================================

def download_file(
    owner: str,
    repo: str,
    branch: str,
    item: dict
):
    """
    Download one source file as text.

    Try raw.githubusercontent.com first.
    Use GitHub blob API as a fallback.
    """

    raw_url = (
        f"{RAW_GITHUB}/{quote(owner)}/{quote(repo)}/"
        f"{quote(branch, safe='/')}/"
        f"{quote(item['path'], safe='/')}"
    )

    try:

        response = requests.get(
            raw_url,
            headers=get_github_headers(),
            timeout=30
        )

        if response.status_code == 200:

            return response.content.decode(
                "utf-8-sig"
            )

    except requests.exceptions.RequestException:
        pass

    # Fallback: GitHub blob API
    blob_url = (
        f"{GITHUB_API}/repos/{owner}/{repo}/"
        f"git/blobs/{item['sha']}"
    )

    blob_data = github_get(blob_url)

    if blob_data.get("encoding") != "base64":

        raise ValueError(
            "Unsupported file encoding."
        )

    decoded_content = base64.b64decode(
        blob_data["content"]
    )

    return decoded_content.decode("utf-8-sig")


def safe_download(
    owner: str,
    repo: str,
    branch: str,
    item: dict
):
    """Return file text or None if the file cannot be read."""

    try:

        return download_file(
            owner,
            repo,
            branch,
            item
        )

    except (
        ValueError,
        UnicodeDecodeError,
        KeyError
    ):

        return None


# ==========================================
# FILE FILTERING
# ==========================================

def is_ignored_path(path: str):
    """Check whether a file belongs to an ignored directory."""

    directories = set(
        path.split("/")[:-1]
    )

    return bool(
        directories.intersection(
            IGNORED_DIRECTORIES
        )
    )


def is_supported_source_file(path: str):
    """
    Check whether the filename belongs to a language
    supported by language_detector.py.
    """

    if is_ignored_path(path):
        return False

    if is_generated_file(path):
        return False

    language = language_from_filename(path)

    return language is not None


# ==========================================
# FETCH GITHUB REPOSITORY FILES
# ==========================================

def fetch_repository_files(repo_url: str):
    """
    Fetch supported source files from a GitHub repository.

    Supports languages configured in language_detector.py.

    Repository source code is downloaded as text.
    It is never executed.
    """

    owner, repo = parse_github_url(repo_url)

    # --------------------------------------
    # 1. Fetch repository information
    # --------------------------------------

    repo_info = github_get(
        f"{GITHUB_API}/repos/{owner}/{repo}"
    )

    default_branch = repo_info.get(
        "default_branch"
    )

    if not default_branch:

        raise ValueError(
            "Could not identify the repository's default branch."
        )

    # --------------------------------------
    # 2. Fetch repository file tree
    # --------------------------------------

    tree_url = (
        f"{GITHUB_API}/repos/{owner}/{repo}/git/trees/"
        f"{quote(default_branch, safe='')}?recursive=1"
    )

    tree_data = github_get(tree_url)

    if tree_data.get("truncated"):

        raise ValueError(
            "Repository is too large for GitHub's "
            "recursive tree response. Please try a smaller repository."
        )

    tree = tree_data.get("tree", [])

    # --------------------------------------
    # 3. Identify supported source files
    # --------------------------------------

    supported_files = []
    skipped_by_size = 0
    python_files_found = 0
    unsupported_files = 0

    for item in tree:

        if item.get("type") != "blob":
            continue

        path = item.get("path", "")

        # Ignore unsupported languages and generated files.
        if not is_supported_source_file(path):

            unsupported_files += 1
            continue

        language = language_from_filename(path)

        if language == "Python":
            python_files_found += 1

        # Ignore empty files.
        size = item.get("size", 0)

        if size == 0:
            continue

        # Skip files larger than the individual limit.
        if size > MAX_FILE_SIZE:

            skipped_by_size += 1
            continue

        # Keep detected language for later processing.
        item = item.copy()
        item["language"] = language

        supported_files.append(item)

    supported_files.sort(
        key=lambda item: item["path"].lower()
    )

    if not supported_files:

        raise ValueError(
            "No eligible supported source files were found "
            "in this repository."
        )

    # --------------------------------------
    # 4. Apply file-count limit
    # --------------------------------------

    skipped_by_file_limit = max(
        0,
        len(supported_files) - MAX_FILES_TO_FETCH
    )

    candidates = supported_files[
        :MAX_FILES_TO_FETCH
    ]

    # --------------------------------------
    # 5. Apply total download-size limit
    # --------------------------------------

    selected = []

    total_size = 0
    skipped_by_total_size = 0

    for item in candidates:

        file_size = item.get("size", 0)

        if total_size + file_size > MAX_TOTAL_SIZE:

            skipped_by_total_size += 1
            continue

        selected.append(item)

        total_size += file_size

    # --------------------------------------
    # 6. Download files in parallel
    # --------------------------------------

    with ThreadPoolExecutor(
        max_workers=DOWNLOAD_WORKERS
    ) as executor:

        contents = list(
            executor.map(
                lambda item: safe_download(
                    owner,
                    repo,
                    default_branch,
                    item
                ),
                selected
            )
        )

    # --------------------------------------
    # 7. Prepare downloaded file results
    # --------------------------------------

    fetched_files = []

    skipped_by_download_error = 0

    for item, content in zip(
        selected,
        contents
    ):

        if content is None:

            skipped_by_download_error += 1
            continue

        fetched_files.append({
            "path": item["path"],
            "code": content,
            "size": item.get("size", 0),
            "language": item["language"]
        })

    if not fetched_files:

        raise ValueError(
            "Unable to fetch any readable supported source files."
        )

    # --------------------------------------
    # 8. Return repository information
    # --------------------------------------

    return {

        "repository": repo_info.get("full_name"),

        "description": repo_info.get("description"),

        "default_branch": default_branch,

        # New multi-language statistics
        "total_files_found": len(supported_files),

        "total_supported_files_found": len(supported_files),

        "total_python_files_found": python_files_found,

        "unsupported_files_skipped": unsupported_files,

        # Existing response fields
        "files_fetched": len(fetched_files),

        "files_skipped_by_file_limit":
            skipped_by_file_limit,

        "files_skipped_by_size":
            skipped_by_size,

        "files_skipped_by_total_size":
            skipped_by_total_size,

        "files_skipped_by_download_error":
            skipped_by_download_error,

        "files": fetched_files
    }
