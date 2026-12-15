
import os


# ==========================================================
# LANGUAGE MAPPING
# ==========================================================

EXTENSION_LANGUAGES = {
    ".py": "Python",
    ".pyw": "Python",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".hh": "C++",
    ".cs": "C#",
    ".go": "Go",
    ".rs": "Rust",
    ".php": "PHP",
    ".rb": "Ruby",
    ".swift": "Swift",
    ".scala": "Scala",
    ".dart": "Dart",
    ".r": "R",
    ".lua": "Lua",
    ".pl": "Perl",
    ".pm": "Perl",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".ps1": "PowerShell",
    ".bat": "Batch",
    ".cmd": "Batch",
    ".sql": "SQL",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".less": "Less",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".hs": "Haskell",
    ".ex": "Elixir",
    ".exs": "Elixir",
    ".erl": "Erlang",
    ".clj": "Clojure",
    ".groovy": "Groovy",
    ".jl": "Julia",
    ".f90": "Fortran",
    ".vb": "Visual Basic",
    ".pas": "Pascal",
    ".ml": "OCaml",
    ".fs": "F#",
    ".zig": "Zig",
    ".nim": "Nim",
    ".sol": "Solidity",
    ".tf": "Terraform",
    ".proto": "Protocol Buffers",
    ".graphql": "GraphQL",
    ".gql": "GraphQL",
    ".cbl": "COBOL",
    ".asm": "Assembly",
}

SPECIAL_FILENAMES = {
    "dockerfile": "Dockerfile",
    "makefile": "Makefile",
    "cmakelists.txt": "CMake",
}


# ==========================================================
# LANGUAGE SELECTOR
# ==========================================================

LANGUAGE_NAMES = sorted(
    set(EXTENSION_LANGUAGES.values())
    | set(SPECIAL_FILENAMES.values())
)


# ==========================================================
# SYNTAX HIGHLIGHTING
# ==========================================================

HIGHLIGHT_NAMES = {
    "C++": "cpp",
    "C#": "csharp",
    "F#": "fsharp",
    "Shell": "bash",
    "Batch": "batch",
    "Visual Basic": "vbnet",
    "Protocol Buffers": "protobuf",
    "Terraform": "hcl",
    "Vue": "html",
    "Svelte": "html",
    "Assembly": "nasm",
    "SCSS": "scss",
    "CMake": "cmake",
    "Dockerfile": "docker",
    "Makefile": "makefile",
}


# ==========================================================
# PREFERRED EXTENSIONS
# ==========================================================

PREFERRED_EXTENSIONS = {
    "Python": ".py",
    "JavaScript": ".js",
    "TypeScript": ".ts",
    "Java": ".java",
    "Kotlin": ".kt",
    "C": ".c",
    "C++": ".cpp",
    "C#": ".cs",
    "Go": ".go",
    "Rust": ".rs",
    "PHP": ".php",
    "Ruby": ".rb",
    "Swift": ".swift",
    "Scala": ".scala",
    "Dart": ".dart",
    "R": ".r",
    "Lua": ".lua",
    "Perl": ".pl",
    "Shell": ".sh",
    "PowerShell": ".ps1",
    "Batch": ".bat",
    "SQL": ".sql",
    "HTML": ".html",
    "CSS": ".css",
    "SCSS": ".scss",
    "Less": ".less",
    "Vue": ".vue",
    "Svelte": ".svelte",
    "Haskell": ".hs",
    "Elixir": ".ex",
    "Erlang": ".erl",
    "Clojure": ".clj",
    "Groovy": ".groovy",
    "Julia": ".jl",
    "Fortran": ".f90",
    "Visual Basic": ".vb",
    "Pascal": ".pas",
    "OCaml": ".ml",
    "F#": ".fs",
    "Zig": ".zig",
    "Nim": ".nim",
    "Solidity": ".sol",
    "Terraform": ".tf",
    "Protocol Buffers": ".proto",
    "GraphQL": ".graphql",
    "COBOL": ".cbl",
    "Assembly": ".asm",
    "Dockerfile": "",
    "Makefile": "",
    "CMake": ".txt",
}


# ==========================================================
# LANGUAGE DETECTION
# ==========================================================

def language_for_filename(filename):
    """Identify a programming language from a filename."""

    if not filename:
        return None

    name = os.path.basename(filename).lower()

    if name in SPECIAL_FILENAMES:
        return SPECIAL_FILENAMES[name]

    extension = os.path.splitext(name)[1]

    return EXTENSION_LANGUAGES.get(extension)


# ==========================================================
# GENERATED FILE DETECTION
# ==========================================================

def is_generated_file(filename):
    """Identify common minified files that should be skipped."""

    if not filename:
        return False

    name = os.path.basename(filename).lower()

    return (
        ".min." in name
        or name.endswith(".map")
    )


# ==========================================================
# CODE VIEWER LANGUAGE
# ==========================================================

def highlight_language(language):
    """Return a language identifier for Streamlit code highlighting."""

    if not language:
        return None

    language = language.strip()

    if language.lower() in ("unknown", "text", "plain text"):
        return None

    return HIGHLIGHT_NAMES.get(
        language,
        language.lower().replace(" ", "")
    )


# ==========================================================
# FILE EXTENSION FOR DOWNLOAD
# ==========================================================

def extension_for(language):
    """Return a preferred file extension for the selected language."""

    if not language:
        return ".txt"

    return PREFERRED_EXTENSIONS.get(language, ".txt")


# ==========================================================
# PYTHON LANGUAGE CHECK
# ==========================================================

def is_python(language):
    """Check whether the selected language is Python."""

    return bool(
        language
        and language.strip().lower() == "python"
    )
