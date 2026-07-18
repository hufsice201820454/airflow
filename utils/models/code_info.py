from dataclasses import dataclass, field


@dataclass
class ImportInfo:
    module: str
    names: list[str] = field(default_factory=list)
    alias: str = ""
    line: int = 0
    is_from_import: bool = False


@dataclass
class CallInfo:
    callee_name: str
    qualifier: str = ""
    line: int = 0
    call_type: str = "function"


@dataclass
class FunctionInfo:
    name: str
    params: list[str] = field(default_factory=list)
    decorators: list[str] = field(default_factory=list)
    is_async: bool = False
    is_method: bool = False
    start_line: int = 0
    end_line: int = 0
    source_snippet: str = ""
    calls: list[CallInfo] = field(default_factory=list)

    cyclomatic_complexity: int = 1
    cognitive_complexity: int = 0
    loc: int = 0
    param_count: int = 0
    fan_out: int = 0

    id: str = ""
    qualname: str = ""


@dataclass
class ClassInfo:
    name: str
    bases: list[str] = field(default_factory=list)
    decorators: list[str] = field(default_factory=list)
    methods: dict[str, FunctionInfo] = field(default_factory=dict)
    start_line: int = 0
    end_line: int = 0
    source_snippet: str = ""
    fqn: str = ""


@dataclass
class ModuleInfo:
    file_path: str
    module_name: str
    package_name: str = ""
    imports: list[ImportInfo] = field(default_factory=list)
    functions: dict[str, FunctionInfo] = field(default_factory=dict)
    classes: dict[str, ClassInfo] = field(default_factory=dict)
    content_hash: str = ""


@dataclass
class GraphData:
    nodes: list[dict] = field(default_factory=list)
    edges: list[dict] = field(default_factory=list)
