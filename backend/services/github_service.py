
import os
import base64
import requests

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlparse, quote
from dotenv import load_dotenv

from backend.analyzers.language_detector import (
    language_from_filename,
    is_generated_file,
)


# ==========================================================
# ENVIRONMENT CONFIGURATION
# ==========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(dotenv_path=ENV_FILE)

# Also support a .env file inside the backend directory.
BACKEND_ENV_FILE = PROJECT_ROOT / "backend" / ".env"

if BACKEND_ENV_FILE.exists():
    load_dotenv(dotenv_path=BACKEND_ENV_FILE)


# ==========================================================
# GITHUB CONFIGURATION
# ==========================================================

GITHUB_API = "https://api.github.com"
RAW_GITHUB = "https://raw.githubusercontent.com"

MAX_FILE_SIZE = 100 * 1024
MAX_TOTAL_SIZE = 10 * 1024 * 1024

MAX_FILES_TO_FETCH = 30
DOWNLOAD_WORKERS = 8

REQUEST_TIMEOUT = 30

ALLOWED_HOSTS = {
    "github.com",
    "www.github.com",
}


# ==========================================================
# DIRECTORIES TO IGNORE
# ==========================================================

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
    "vendor",
}


# ==========================================================
# GITHUB AUTHENTICATION
# ==========================================================

def get_github_token():
    """Return the configured GitHub token."""

    return os.getenv("GITHUB_TOKEN", "").strip()


def get_github_headers():
    """Create authenticated GitHub API headers."""

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "CodeInsight",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    token = get_github_token()

    if token:
        headers["Authorization"] = f"Bearer {token}"

    return headers


def get_github_status():
    """
    Return current GitHub API authentication and rate-limit status.
    """

    response = requests.get(
        f"{GITHUB_API}/rate_limit",
        headers=get_github_headers(),
        timeout=REQUEST_TIMEOUT,
    )

    if response.status_code == 401:
        raise ValueError(
            "GitHub authentication failed. "
            "Your GITHUB_TOKEN is invalid or expired."
        )

    if response.status_code in (403, 429):
        raise ValueError(describe_rate_limit(response))

    response.raise_for_status()

    return response.json()


# ==========================================================
# GITHUB URL VALIDATION
# ==========================================================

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
            "Invalid repository URL."
        )

    return owner, repo


# ==========================================================
# RATE LIMIT HANDLING
# ==========================================================

def describe_rate_limit(response):
    """Build a meaningful GitHub API error message."""

    remaining = response.headers.get(
        "X-RateLimit-Remaining"
    )

    reset = response.headers.get(
        "X-RateLimit-Reset"
    )

    token = get_github_token()

    message = ""

    if remaining == "0":

        message = "GitHub API rate limit reached."

        if reset and reset.isdigit():

            reset_time = datetime.fromtimestamp(
                int(reset),
                tz=timezone.utc,
            ).strftime("%H:%M UTC")

            message += (
                f" The limit resets at {reset_time}."
            )

        if not token:

            message += (
                " Add GITHUB_TOKEN to your project-root "
                ".env file to increase the API limit."
            )

        else:

            message += (
                " Your authenticated API limit has been reached. "
                "Please wait until it resets."
            )

        return message

    if response.status_code == 429:

        return (
            "GitHub is temporarily limiting API requests. "
            "Please wait before trying again."
        )

    if response.headers.get("Retry-After"):

        return (
            "GitHub temporarily restricted requests. "
            "Please retry after "
            f"{response.headers.get('Retry-After')} seconds."
        )

    return (
        "GitHub denied access to this repository. "
        "Check repository permissions and token access."
    )


# ==========================================================
# GITHUB API REQUEST
# ==========================================================

class GitHubRateLimitError(ValueError):
    """Raised when GitHub API rate limits are exhausted."""


def github_get(url: str):
    """Send an authenticated GitHub API request."""

    try:

        response = requests.get(
            url,
            headers=get_github_headers(),
            timeout=REQUEST_TIMEOUT,
        )

        if response.status_code == 401:

            raise ValueError(
                "GitHub authentication failed. "
                "Check whether your GITHUB_TOKEN is valid "
                "and has not expired."
            )

        if response.status_code == 404:

            raise ValueError(
                "Repository not found or you do not have "
                "permission to access it. "
                "For private repositories, check your token permissions."
            )

        if response.status_code in (403, 429):

            message = describe_rate_limit(response)

            if response.headers.get(
                "X-RateLimit-Remaining"
            ) == "0" or response.status_code == 429:

                raise GitHubRateLimitError(message)

            raise ValueError(message)

        response.raise_for_status()

        try:
            return response.json()

        except ValueError:
            raise ValueError(
                "GitHub returned an invalid API response."
            )

    except requests.exceptions.Timeout:

        raise ValueError(
            "GitHub request timed out. Please try again."
        )

    except requests.exceptions.ConnectionError:

        raise ValueError(
            "Unable to connect to GitHub. "
            "Check your internet connection."
        )

    except requests.exceptions.RequestException as exc:

        raise ValueError(
            f"Unable to communicate with GitHub: {exc}"
        )


# ==========================================================
# FILE DOWNLOAD
# ==========================================================

def download_file(
    owner: str,
    repo: str,
    branch: str,
    item: dict,
):
    """
    Download source code as text.

    First attempts raw.githubusercontent.com.
    Falls back to the GitHub blob API.
    Supports private repositories using authentication.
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
            timeout=REQUEST_TIMEOUT,
        )

        if response.status_code == 200:

            return response.content.decode(
                "utf-8-sig"
            )

        if response.status_code == 401:

            raise ValueError(
                "GitHub authentication failed while downloading "
                f"{item['path']}."
            )

    except requests.exceptions.Timeout:

        pass

    except requests.exceptions.RequestException:

        pass

    # ------------------------------------------------------
    # FALLBACK: GITHUB BLOB API
    # ------------------------------------------------------

    blob_url = (
        f"{GITHUB_API}/repos/{owner}/{repo}/"
        f"git/blobs/{item['sha']}"
    )

    blob_data = github_get(blob_url)

    if blob_data.get("encoding") != "base64":

        raise ValueError(
            f"Unsupported encoding for file {item['path']}."
        )

    try:

        decoded_content = base64.b64decode(
            blob_data["content"],
            validate=True,
        )

        return decoded_content.decode("utf-8-sig")

    except (ValueError, UnicodeDecodeError):

        raise ValueError(
            f"Unable to decode source file: {item['path']}."
        )


def safe_download(
    owner: str,
    repo: str,
    branch: str,
    item: dict,
):
    """Return file text or None if an individual file cannot be read."""

    try:

        return download_file(
            owner,
            repo,
            branch,
            item,
        )

    except GitHubRateLimitError:

        raise

    except (
        ValueError,
        UnicodeDecodeError,
        KeyError,
    ):

        return None


# ==========================================================
# FILE FILTERING
# ==========================================================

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
    Check whether a filename belongs to a supported language.
    """

    if is_ignored_path(path):
        return False

    if is_generated_file(path):
        return False

    language = language_from_filename(path)

    return language is not None


# ==========================================================
# FETCH GITHUB REPOSITORY FILES
# ==========================================================

def fetch_repository_files(repo_url: str):
    """
    Fetch supported source files from a GitHub repository.

    Features:
    - Public and private repository support.
    - Multi-language source detection.
    - Authenticated GitHub API requests.
    - Rate-limit handling.
    - File size restrictions.
    - Parallel file downloads.

    Repository source code is downloaded as text.
    It is never executed.
    """

    owner, repo = parse_github_url(repo_url)

    # ------------------------------------------------------
    # 1. FETCH REPOSITORY INFORMATION
    # ------------------------------------------------------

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

    # ------------------------------------------------------
    # 2. FETCH REPOSITORY FILE TREE
    # ------------------------------------------------------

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

    # ------------------------------------------------------
    # 3. IDENTIFY SUPPORTED SOURCE FILES
    # ------------------------------------------------------

    supported_files = []

    skipped_by_size = 0
    python_files_found = 0
    unsupported_files = 0

    for item in tree:

        if item.get("type") != "blob":
            continue

        path = item.get("path", "")

        if not is_supported_source_file(path):

            unsupported_files += 1
            continue

        language = language_from_filename(path)

        if language == "Python":

            python_files_found += 1

        size = item.get("size", 0)

        if size == 0:
            continue

        if size > MAX_FILE_SIZE:

            skipped_by_size += 1
            continue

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

    # ------------------------------------------------------
    # 4. APPLY FILE COUNT LIMIT
    # ------------------------------------------------------

    skipped_by_file_limit = max(
        0,
        len(supported_files) - MAX_FILES_TO_FETCH,
    )

    candidates = supported_files[
        :MAX_FILES_TO_FETCH
    ]

    # ------------------------------------------------------
    # 5. APPLY TOTAL DOWNLOAD SIZE LIMIT
    # ------------------------------------------------------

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

    if not selected:

        raise ValueError(
            "No files could be selected within the "
            "repository download size limit."
        )

    # ------------------------------------------------------
    # 6. DOWNLOAD FILES IN PARALLEL
    # ------------------------------------------------------

    with ThreadPoolExecutor(
        max_workers=DOWNLOAD_WORKERS
    ) as executor:

        contents = list(
            executor.map(
                lambda item: safe_download(
                    owner,
                    repo,
                    default_branch,
                    item,
                ),
                selected,
            )
        )

    # ------------------------------------------------------
    # 7. PREPARE DOWNLOADED FILE RESULTS
    # ------------------------------------------------------

    fetched_files = []

    skipped_by_download_error = 0

    for item, content in zip(
        selected,
        contents,
    ):

        if content is None:

            skipped_by_download_error += 1
            continue

        fetched_files.append({

            "path": item["path"],

            "code": content,

            "size": item.get("size", 0),

            "language": item["language"],

        })

    if not fetched_files:

        raise ValueError(
            "Unable to fetch any readable supported source files."
        )

    # ------------------------------------------------------
    # 8. RETURN REPOSITORY INFORMATION
    # ------------------------------------------------------

    return {

        "repository": repo_info.get("full_name"),

        "description": repo_info.get("description"),

        "default_branch": default_branch,

        # Repository statistics
        "total_files_found": len(supported_files),

        "total_supported_files_found": len(supported_files),

        "total_python_files_found": python_files_found,

        "unsupported_files_skipped": unsupported_files,

        # Download statistics
        "files_fetched": len(fetched_files),

        "files_skipped_by_file_limit":
            skipped_by_file_limit,

        "files_skipped_by_size":
            skipped_by_size,

        "files_skipped_by_total_size":
            skipped_by_total_size,

        "files_skipped_by_download_error":
            skipped_by_download_error,

        # Downloaded source files
        "files": fetched_files,

    }
