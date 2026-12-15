import ast
import warnings


def get_arguments(args):
    """Return every argument name of a function, including *args and **kwargs."""

    names = [arg.arg for arg in args.posonlyargs]
    names += [arg.arg for arg in args.args]

    if args.vararg:
        names.append("*" + args.vararg.arg)

    names += [arg.arg for arg in args.kwonlyargs]

    if args.kwarg:
        names.append("**" + args.kwarg.arg)

    return names


class StructureCollector(ast.NodeVisitor):
    """Collect functions, classes and imports from a parsed program."""

    def __init__(self):
        self.functions = []
        self.classes = []
        self.imports = []

        # Tracks whether the code being visited is inside a
        # class ("class") or a function ("function")
        self._scope = []

    # ------------------------------------------
    # Functions and methods
    # ------------------------------------------

    def _visit_function(self, node):

        parent = self._scope[-1] if self._scope else None

        if parent == "class":
            kind = "method"
        elif parent == "function":
            kind = "nested function"
        else:
            kind = "function"

        end_line = getattr(node, "end_lineno", None) or node.lineno

        self.functions.append({
            "name": node.name,
            "line": node.lineno,
            "lines": end_line - node.lineno + 1,
            "type": kind,
            "arguments": get_arguments(node.args),
            "has_docstring": ast.get_docstring(node) is not None
        })

        self._scope.append("function")
        self.generic_visit(node)
        self._scope.pop()

    visit_FunctionDef = _visit_function
    visit_AsyncFunctionDef = _visit_function

    # ------------------------------------------
    # Classes
    # ------------------------------------------

    def visit_ClassDef(self, node):

        self.classes.append({
            "name": node.name,
            "line": node.lineno,
            "methods": [
                child.name
                for child in node.body
                if isinstance(
                    child,
                    (ast.FunctionDef, ast.AsyncFunctionDef)
                )
            ],
            "has_docstring": ast.get_docstring(node) is not None
        })

        self._scope.append("class")
        self.generic_visit(node)
        self._scope.pop()

    # ------------------------------------------
    # Imports
    # ------------------------------------------

    def visit_Import(self, node):

        for alias in node.names:
            self.imports.append(alias.name)

    def visit_ImportFrom(self, node):

        # Leading dots show relative imports, for example ".models"
        self.imports.append("." * node.level + (node.module or ""))


def analyze_python_code(source_code: str):
    """
    Analyze Python source code using the AST module.
    Does not execute the submitted code.
    """

    result = {
        "valid_syntax": False,
        "syntax_error": None,
        "total_lines": len(source_code.splitlines()),
        "functions": [],
        "classes": [],
        "imports": [],
        "function_count": 0,
        "class_count": 0,
        "import_count": 0
    }

    # Step 1: Parse the source code
    try:
        # Parsing never runs the code. Warnings about things such as
        # invalid escape sequences are hidden to keep the log clean.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(source_code)

    except SyntaxError as error:
        result["syntax_error"] = {
            "message": error.msg,
            "line": error.lineno,
            "column": error.offset
        }
        return result

    except (ValueError, RecursionError, MemoryError) as error:

        # For example: null bytes in the source, or extremely
        # deeply nested expressions
        if isinstance(error, ValueError):
            message = str(error)
        else:
            message = "The code is too deeply nested to analyze."

        result["syntax_error"] = {
            "message": message,
            "line": None,
            "column": None
        }
        return result

    result["valid_syntax"] = True

    # Step 2: Traverse the AST
    collector = StructureCollector()
    collector.visit(tree)

    result["functions"] = sorted(
        collector.functions,
        key=lambda item: item["line"]
    )

    result["classes"] = sorted(
        collector.classes,
        key=lambda item: item["line"]
    )

    result["imports"] = collector.imports

    # Step 3: Calculate counts
    # function_count includes methods and nested functions.
    result["function_count"] = len(result["functions"])
    result["class_count"] = len(result["classes"])
    result["import_count"] = len(result["imports"])

    return result