import ast
import logging
from pathlib import Path

from utils.models import CallInfo, ClassInfo, FunctionInfo, ImportInfo, ModuleInfo

logger = logging.getLogger(__name__)
_FAILURE_LOG = Path("parse_failures.log")


class PythonASTParser:
    def parse(
        self,
        file_path: str,
        source_code: str,
        content_hash: str = "",
    ) -> ModuleInfo | None:
        try:
            tree = ast.parse(source_code, filename=file_path)
        except SyntaxError as exc:
            logger.warning("Python 파싱 실패: %s - %s", file_path, exc)
            self._log_failure(file_path, str(exc))
            return None

        lines = source_code.splitlines()
        module_name = self._module_name_from_path(file_path)
        package_name = module_name.rsplit(".", 1)[0] if "." in module_name else ""
        module = ModuleInfo(
            file_path=file_path,
            module_name=module_name,
            package_name=package_name,
            content_hash=content_hash,
        )

        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                module.imports.extend(self._parse_import(node))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                function = self._parse_function(node, module_name, lines, is_method=False)
                module.functions[function.name] = function
            elif isinstance(node, ast.ClassDef):
                class_info = self._parse_class(node, module_name, lines)
                module.classes[class_info.name] = class_info

        return module

    def _parse_import(self, node: ast.Import | ast.ImportFrom) -> list[ImportInfo]:
        imports: list[ImportInfo] = []
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(
                    ImportInfo(
                        module=alias.name,
                        names=[],
                        alias=alias.asname or "",
                        line=node.lineno,
                    )
                )
            return imports

        module_name = "." * node.level + (node.module or "")
        for alias in node.names:
            imports.append(
                ImportInfo(
                    module=module_name,
                    names=[alias.name],
                    alias=alias.asname or "",
                    line=node.lineno,
                    is_from_import=True,
                )
            )
        return imports

    def _parse_class(
        self,
        node: ast.ClassDef,
        module_name: str,
        lines: list[str],
    ) -> ClassInfo:
        class_fqn = f"{module_name}.{node.name}"
        class_info = ClassInfo(
            name=node.name,
            bases=[self._expr_name(base) for base in node.bases],
            decorators=[self._expr_name(dec) for dec in node.decorator_list],
            start_line=node.lineno,
            end_line=getattr(node, "end_lineno", node.lineno),
            source_snippet=self._snippet(lines, node.lineno, getattr(node, "end_lineno", node.lineno)),
            fqn=class_fqn,
        )

        for child in node.body:
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                method = self._parse_function(child, module_name, lines, is_method=True, class_name=node.name)
                class_info.methods[method.name] = method

        return class_info

    def _parse_function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        module_name: str,
        lines: list[str],
        is_method: bool,
        class_name: str = "",
    ) -> FunctionInfo:
        qualname = f"{class_name}.{node.name}" if class_name else node.name
        fqn_id = f"{module_name}.{qualname}"
        function = FunctionInfo(
            name=node.name,
            params=self._parse_params(node.args),
            decorators=[self._expr_name(dec) for dec in node.decorator_list],
            is_async=isinstance(node, ast.AsyncFunctionDef),
            is_method=is_method,
            start_line=node.lineno,
            end_line=getattr(node, "end_lineno", node.lineno),
            source_snippet=self._snippet(lines, node.lineno, getattr(node, "end_lineno", node.lineno)),
            id=fqn_id,
            qualname=qualname,
        )
        function.calls = _CallVisitor().collect(node)
        return function

    def _parse_params(self, args: ast.arguments) -> list[str]:
        params = [arg.arg for arg in args.posonlyargs + args.args]
        params.extend(arg.arg for arg in args.kwonlyargs)
        if args.vararg:
            params.append(f"*{args.vararg.arg}")
        if args.kwarg:
            params.append(f"**{args.kwarg.arg}")
        return params

    @staticmethod
    def _module_name_from_path(file_path: str) -> str:
        path = Path(file_path)
        parts = list(path.with_suffix("").parts)
        if parts and parts[-1] == "__init__":
            parts = parts[:-1]
        return ".".join(part for part in parts if part and part != ".")

    @staticmethod
    def _snippet(lines: list[str], start: int, end: int) -> str:
        return "\n".join(lines[max(0, start - 1): min(len(lines), end)])

    @staticmethod
    def _expr_name(node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            parent = PythonASTParser._expr_name(node.value)
            return f"{parent}.{node.attr}" if parent else node.attr
        if isinstance(node, ast.Call):
            return PythonASTParser._expr_name(node.func)
        if isinstance(node, ast.Constant):
            return repr(node.value)
        try:
            return ast.unparse(node)
        except Exception:
            return node.__class__.__name__

    @staticmethod
    def _log_failure(file_path: str, reason: str) -> None:
        try:
            with open(_FAILURE_LOG, "a", encoding="utf-8") as f:
                f.write(f"{file_path}\t{reason}\n")
        except Exception:
            pass


class _CallVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.calls: list[CallInfo] = []
        self._seen: set[str] = set()

    def collect(self, node: ast.AST) -> list[CallInfo]:
        for child in getattr(node, "body", []):
            self.visit(child)
        return self.calls

    def visit_Call(self, node: ast.Call) -> None:
        qualifier, callee_name = self._call_name(node.func)
        key = f"{qualifier}.{callee_name}:{node.lineno}"
        if callee_name and key not in self._seen:
            self._seen.add(key)
            self.calls.append(
                CallInfo(
                    callee_name=callee_name,
                    qualifier=qualifier,
                    line=node.lineno,
                    call_type="method" if qualifier else "function",
                )
            )
        self.generic_visit(node)

    def _call_name(self, node: ast.AST) -> tuple[str, str]:
        if isinstance(node, ast.Name):
            return "", node.id
        if isinstance(node, ast.Attribute):
            return PythonASTParser._expr_name(node.value), node.attr
        return "", PythonASTParser._expr_name(node)
