import ast
import textwrap

from utils.models import FunctionInfo, ModuleInfo


class ComplexityAnalyzer:
    def enrich(self, module: ModuleInfo) -> ModuleInfo:
        for function in module.functions.values():
            self._analyze(function)
        for class_info in module.classes.values():
            for method in class_info.methods.values():
                self._analyze(method)
        return module

    def _analyze(self, function: FunctionInfo) -> None:
        source = function.source_snippet or ""
        function.loc = self._count_loc(source)
        function.param_count = len(function.params)
        function.fan_out = len(function.calls)
        function.cyclomatic_complexity = self._calc_cc(source)
        function.cognitive_complexity = self._calc_cognitive(source)

    def _calc_cc(self, source: str) -> int:
        if not source:
            return 1
        try:
            tree = ast.parse(textwrap.dedent(source))
        except SyntaxError:
            return 1

        visitor = _CyclomaticVisitor()
        visitor.visit(tree)
        return max(1, visitor.score)

    def _calc_cognitive(self, source: str) -> int:
        if not source:
            return 0
        try:
            tree = ast.parse(textwrap.dedent(source))
        except SyntaxError:
            return 0

        visitor = _CognitiveVisitor()
        visitor.visit(tree)
        return visitor.score

    @staticmethod
    def _count_loc(source: str) -> int:
        if not source:
            return 0
        loc = 0
        in_multiline_string = False
        for line in source.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith(('"""', "'''")):
                in_multiline_string = not in_multiline_string
                continue
            if in_multiline_string:
                if stripped.endswith(('"""', "'''")):
                    in_multiline_string = False
                continue
            loc += 1
        return loc


class _CyclomaticVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.score = 1

    def visit_If(self, node: ast.If) -> None:
        self.score += 1
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        self.score += 1
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self.score += 1
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        self.score += 1
        self.generic_visit(node)

    def visit_Try(self, node: ast.Try) -> None:
        self.score += len(node.handlers)
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        self.score += max(0, len(node.values) - 1)
        self.generic_visit(node)

    def visit_IfExp(self, node: ast.IfExp) -> None:
        self.score += 1
        self.generic_visit(node)

    def visit_Match(self, node: ast.Match) -> None:
        self.score += len(node.cases)
        self.generic_visit(node)


class _CognitiveVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.score = 0
        self.depth = 0

    def _nested(self, node: ast.AST) -> None:
        self.score += 1 + self.depth
        self.depth += 1
        self.generic_visit(node)
        self.depth -= 1

    def visit_If(self, node: ast.If) -> None:
        self._nested(node)

    def visit_For(self, node: ast.For) -> None:
        self._nested(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self._nested(node)

    def visit_While(self, node: ast.While) -> None:
        self._nested(node)

    def visit_Try(self, node: ast.Try) -> None:
        self._nested(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        self.score += max(0, len(node.values) - 1)
        self.generic_visit(node)
