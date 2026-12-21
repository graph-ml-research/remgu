"""Regression tests for the project's class-based Python source convention."""

import ast
import inspect
import re
import unittest
from pathlib import Path


class TestCodeStructure(unittest.TestCase):
    """Keep functions inside classes and limit each Python file to one class."""

    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parents[2]
        cls.python_files = [
            path for folder in ("src", "tests", "examples")
            for path in (cls.project_root / folder).rglob("*.py")
        ]

    def test_python_files_do_not_define_functions_outside_classes(self):
        violations = []
        for path in self.python_files:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            parents = {}
            for parent in ast.walk(tree):
                for child in ast.iter_child_nodes(parent):
                    parents[child] = parent
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                parent = parents.get(node)
                inside_class = False
                while parent is not None:
                    if isinstance(parent, ast.ClassDef):
                        inside_class = True
                        break
                    parent = parents.get(parent)
                if not inside_class:
                    violations.append(f"{path.relative_to(self.project_root)}:{node.lineno}:{node.name}")
        self.assertEqual(violations, [], "Functions must be declared inside classes")

    def test_python_functions_are_not_nested(self):
        """Reject function definitions nested inside other functions or methods."""
        violations = []
        for path in self.python_files:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

            pending = [(tree, 0)]
            while pending:
                node, function_depth = pending.pop()
                current_depth = function_depth
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if function_depth:
                        violations.append(
                            f"{path.relative_to(self.project_root)}:{node.lineno}:{node.name}"
                        )
                    current_depth += 1
                pending.extend((child, current_depth) for child in ast.iter_child_nodes(node))
        self.assertEqual(violations, [], "Functions must not be nested inside other functions")

    def test_python_files_define_at_most_one_class(self):
        violations = []
        for path in self.python_files:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
            if len(classes) > 1:
                violations.append(f"{path.relative_to(self.project_root)}: {len(classes)} classes")
        self.assertEqual(violations, [], "Each Python file may contain at most one class")

    def test_python_filenames_do_not_start_with_underscore(self):
        violations = [
            str(path.relative_to(self.project_root))
            for path in self.python_files
            if path.name.startswith("_") and path.name != "__init__.py"
        ]
        self.assertEqual(violations, [], "Only __init__.py may start with an underscore")

    def test_multiline_docstrings_are_physically_multiline_in_source(self):
        """Require multiline documentation to use readable multiline source literals."""
        violations = []
        for path in self.python_files:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                body = getattr(node, "body", [])
                if not body or not isinstance(body[0], ast.Expr):
                    continue
                value = body[0].value
                if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
                    continue
                if "\n" in value.value and body[0].lineno == body[0].end_lineno:
                    violations.append(f"{path.relative_to(self.project_root)}:{node.lineno}")
        self.assertEqual(
            violations,
            [],
            "Multiline docstrings must occupy multiple physical source lines",
        )

    def test_production_classes_and_functions_document_their_purpose_and_parameters(self):
        source_files = (self.project_root / "src").rglob("*.py")
        violations = []
        for path in source_files:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    if not ast.get_docstring(node):
                        violations.append(f"{path}:{node.lineno}: class {node.name} has no purpose docstring")
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    doc = ast.get_docstring(node)
                    if not doc:
                        violations.append(f"{path}:{node.lineno}: function {node.name} has no docstring")
                        continue
                    parameters = [arg.arg for arg in node.args.posonlyargs + node.args.args + node.args.kwonlyargs
                                  if arg.arg not in ("self", "cls")]
                    if node.args.vararg:
                        parameters.append("*" + node.args.vararg.arg)
                    if node.args.kwarg:
                        parameters.append("**" + node.args.kwarg.arg)
                    for parameter in parameters:
                        if not any(line.startswith(f"    {parameter}:") for line in doc.splitlines()):
                            violations.append(f"{path}:{node.lineno}: {node.name} does not document {parameter}")
        self.assertEqual(violations, [], "Production API documentation is incomplete")


    def test_docstrings_do_not_repeat_argument_sections_or_parameters(self):
        """Reject duplicate Args sections and repeated parameter entries."""
        violations = []
        for path in self.python_files:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                body = getattr(node, "body", [])
                if not body or not isinstance(body[0], ast.Expr):
                    continue
                value = body[0].value
                if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
                    continue
                doc_lines = inspect.cleandoc(value.value).splitlines()
                args_sections = [index for index, line in enumerate(doc_lines)
                                 if line.strip() == "Args:"]
                if len(args_sections) > 1:
                    violations.append(f"{path.relative_to(self.project_root)}:{node.lineno}: repeated Args sections")
                for section_index in args_sections:
                    names = set()
                    for line in doc_lines[section_index + 1:]:
                        stripped = line.strip()
                        match = re.match(r"^\s+([*]{0,2}[A-Za-z_]\w*)\s*:", line)
                        if match:
                            name = match.group(1)
                            if name in names:
                                violations.append(
                                    f"{path.relative_to(self.project_root)}:{node.lineno}: repeated parameter {name}"
                                )
                            names.add(name)
                            continue
                        indentation = len(line) - len(line.lstrip())
                        if stripped and stripped.endswith(":") and indentation <= 4:
                            break
        self.assertEqual(violations, [], "Docstrings must not repeat Args sections or parameter entries")

    def test_production_functions_document_their_return_values(self):
        """Require every production function to explain its return value or lack of one."""
        violations = []
        for path in (self.project_root / "src").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                doc = ast.get_docstring(node) or ""
                lines = doc.splitlines()
                return_sections = [index for index, line in enumerate(lines)
                                   if line.strip() in ("Returns:", "Return:")]
                if len(return_sections) != 1:
                    violations.append(f"{path.relative_to(self.project_root)}:{node.lineno}: "
                                      f"{node.name} must have exactly one Returns section")
                    continue
                section = return_sections[0]
                description = next((line.strip() for line in lines[section + 1:] if line.strip()), "")
                if not description:
                    violations.append(f"{path.relative_to(self.project_root)}:{node.lineno}: "
                                      f"{node.name} has an empty Returns section")
        self.assertEqual(violations, [], "Every production function must document its return value")


    def test_python_definition_spacing_follows_pep8(self):
        """Require PEP 8 blank-line spacing between methods and top-level definitions."""
        violations = []
        for path in self.python_files:
            source_lines = path.read_text(encoding="utf-8").splitlines()
            tree = ast.parse("\n".join(source_lines), filename=str(path))
            for node in tree.body:
                if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                start = min([node.lineno] + [item.lineno for item in getattr(node, "decorator_list", [])])
                blank_lines = 0
                index = start - 2
                while index >= 0 and not source_lines[index].strip():
                    blank_lines += 1
                    index -= 1
                if start > 1 and blank_lines < 2:
                    violations.append(f"{path.relative_to(self.project_root)}:{start}: top-level definition needs 2 blank lines")
            for class_node in (node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)):
                methods = [node for node in class_node.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
                previous_end = None
                if class_node.body and isinstance(class_node.body[0], ast.Expr) and isinstance(class_node.body[0].value, ast.Constant) and isinstance(class_node.body[0].value.value, str):
                    previous_end = class_node.body[0].end_lineno
                for method in methods:
                    start = min([method.lineno] + [item.lineno for item in method.decorator_list])
                    if previous_end is not None:
                        blank_lines = 0
                        index = start - 2
                        while index >= previous_end - 1 and not source_lines[index].strip():
                            blank_lines += 1
                            index -= 1
                        if blank_lines < 1:
                            violations.append(f"{path.relative_to(self.project_root)}:{start}: method needs 1 blank line")
                    previous_end = method.end_lineno
        self.assertEqual(violations, [], "Python definitions must follow PEP 8 blank-line spacing")
