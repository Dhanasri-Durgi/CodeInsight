import ast
import os
import warnings


# File extension -> language name.
# Keep this in sync with frontend/views/language_tools.py.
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
    ".cbl": "COBOL",
    ".asm": "Assembly"
}

# Files recognized by their full name instead of an extension
SPECIAL_FILENAMES = {
    "dockerfile": "Dockerfile",
    "makefile": "Makefile",
    "cmakelists.txt": "CMake"
}

# Values that mean "detect the language automatically"
AUTO_VALUES = {"", "auto", "auto-detect", "autodetect", "auto detect"}

LANGUAGE_ALIASES = {
    "py": "Python",
    "python3": "Python",
    "js": "JavaScript",
    "ts": "TypeScript",
    "cpp": "C++",
    "csharp": "C#",
    "golang": "Go"
}


def language_from_filename(filename):
    """Return the language for a file name, or None if it is not recognized."""

    if not filename:
        return None

    name = os.path.basename(filename).lower()

    if name in SPECIAL_FILENAMES:
        return SPECIAL_FILENAMES[name]

    extension = os.path.splitext(name)[1]

    return EXTENSION_LANGUAGES.get(extension)


def is_generated_file(filename):
    """Minified files are skipped because they are not meant to be read."""

    return ".min." in os.path.basename(filename).lower()


def normalize_language(name):
    """Clean a language name supplied by the user."""

    cleaned = (name or "").strip()

    return LANGUAGE_ALIASES.get(cleaned.lower(), cleaned)


def is_auto(name):
    return (name or "").strip().lower() in AUTO_VALUES


def looks_like_python(code):
    """
    Return True when the code parses as Python AND contains clear
    Python statements. Short ambiguous text, such as a single call or
    an assignment, is left for the language model to identify.
    """

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(code)

    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False

    strong_nodes = (
        ast.FunctionDef,
        ast.AsyncFunctionDef,
        ast.ClassDef,
        ast.Import,
        ast.ImportFrom,
        ast.For,
        ast.While,
        ast.If,
        ast.With,
        ast.Try
    )

    return any(isinstance(node, strong_nodes) for node in ast.walk(tree))