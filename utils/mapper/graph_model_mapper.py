import logging
from pathlib import Path

from utils.models import ClassInfo, FunctionInfo, GraphData, ModuleInfo

logger = logging.getLogger(__name__)


class GraphModelMapper:
    def map_to_graph(
        self,
        modules: list[ModuleInfo],
        project_id: str = "",
        project_name: str = "",
    ) -> GraphData:
        nodes: list[dict] = []
        edges: list[dict] = []

        class_registry: dict[str, ClassInfo] = {}
        function_registry: dict[str, FunctionInfo] = {}
        for module in modules:
            for class_info in module.classes.values():
                class_registry[class_info.name] = class_info
                class_registry[class_info.fqn] = class_info
                for method in class_info.methods.values():
                    function_registry[method.id] = method
                    function_registry[method.name] = method
            for function in module.functions.values():
                function_registry[function.id] = function
                function_registry[function.name] = function

        if project_id:
            nodes.append({"label": "Project", "id": project_id, "name": project_name})

        for module in modules:
            nodes.extend([self._file_node(module), self._module_node(module)])
            edges.append(
                {
                    "type": "DECLARES",
                    "from_id": module.file_path,
                    "to_id": module.module_name,
                    "from_label": "PythonFile",
                    "to_label": "Module",
                }
            )
            if project_id:
                edges.append(
                    {
                        "type": "CONTAINS",
                        "from_id": project_id,
                        "to_id": module.file_path,
                        "from_label": "Project",
                        "to_label": "PythonFile",
                    }
                )

            for import_info in module.imports:
                import_id = f"import:{import_info.module}:{','.join(import_info.names)}"
                nodes.append(
                    {
                        "label": "Import",
                        "id": import_id,
                        "module": import_info.module,
                        "names": import_info.names,
                        "alias": import_info.alias,
                        "line": import_info.line,
                        "isFromImport": import_info.is_from_import,
                    }
                )
                edges.append(
                    {
                        "type": "IMPORTS",
                        "from_id": module.module_name,
                        "to_id": import_id,
                        "from_label": "Module",
                        "to_label": "Import",
                    }
                )

            for function in module.functions.values():
                nodes.append(self._function_node(function, module, owner_class=""))
                edges.append(
                    {
                        "type": "HAS_FUNCTION",
                        "from_id": module.module_name,
                        "to_id": function.id,
                        "from_label": "Module",
                        "to_label": "Function",
                    }
                )
                self._add_function_edges(function, nodes, edges, function_registry)

            for class_info in module.classes.values():
                nodes.append(self._class_node(class_info, module))
                edges.append(
                    {
                        "type": "HAS_CLASS",
                        "from_id": module.module_name,
                        "to_id": class_info.fqn,
                        "from_label": "Module",
                        "to_label": "Class",
                    }
                )
                self._add_decorator_edges(class_info.fqn, "Class", class_info.decorators, nodes, edges)

                for base in class_info.bases:
                    target = class_registry.get(base)
                    if target:
                        edges.append(
                            {
                                "type": "INHERITS",
                                "from_id": class_info.fqn,
                                "to_id": target.fqn,
                                "from_label": "Class",
                                "to_label": "Class",
                            }
                        )

                for method in class_info.methods.values():
                    nodes.append(self._function_node(method, module, owner_class=class_info.fqn))
                    edges.append(
                        {
                            "type": "HAS_METHOD",
                            "from_id": class_info.fqn,
                            "to_id": method.id,
                            "from_label": "Class",
                            "to_label": "Function",
                        }
                    )
                    self._add_function_edges(method, nodes, edges, function_registry)

        logger.info("그래프 변환 완료: 노드 %d개, 관계 %d개", len(nodes), len(edges))
        return GraphData(nodes=nodes, edges=edges)

    @staticmethod
    def _file_node(module: ModuleInfo) -> dict:
        return {
            "label": "PythonFile",
            "id": module.file_path,
            "path": module.file_path,
            "fileName": Path(module.file_path).name,
            "moduleName": module.module_name,
            "packageName": module.package_name,
            "contentHash": module.content_hash,
        }

    @staticmethod
    def _module_node(module: ModuleInfo) -> dict:
        return {
            "label": "Module",
            "id": module.module_name,
            "name": module.module_name.split(".")[-1],
            "moduleName": module.module_name,
            "packageName": module.package_name,
            "filePath": module.file_path,
        }

    @staticmethod
    def _class_node(class_info: ClassInfo, module: ModuleInfo) -> dict:
        return {
            "label": "Class",
            "fqn": class_info.fqn,
            "name": class_info.name,
            "moduleName": module.module_name,
            "bases": class_info.bases,
            "decorators": class_info.decorators,
            "lineStart": class_info.start_line,
            "lineEnd": class_info.end_line,
            "sourceCode": class_info.source_snippet,
        }

    @staticmethod
    def _function_node(function: FunctionInfo, module: ModuleInfo, owner_class: str) -> dict:
        return {
            "label": "Function",
            "id": function.id,
            "name": function.name,
            "qualname": function.qualname,
            "moduleName": module.module_name,
            "classFqn": owner_class,
            "params": function.params,
            "decorators": function.decorators,
            "isAsync": function.is_async,
            "isMethod": function.is_method,
            "lineStart": function.start_line,
            "lineEnd": function.end_line,
            "cyclomaticComplexity": function.cyclomatic_complexity,
            "cognitiveComplexity": function.cognitive_complexity,
            "loc": function.loc,
            "paramCount": function.param_count,
            "fanOut": function.fan_out,
            "sourceCode": function.source_snippet,
        }

    def _add_function_edges(
        self,
        function: FunctionInfo,
        nodes: list[dict],
        edges: list[dict],
        function_registry: dict[str, FunctionInfo],
    ) -> None:
        self._add_decorator_edges(function.id, "Function", function.decorators, nodes, edges)
        for call in function.calls:
            target = function_registry.get(call.callee_name)
            if target:
                edges.append(
                    {
                        "type": "CALLS",
                        "from_id": function.id,
                        "to_id": target.id,
                        "from_label": "Function",
                        "to_label": "Function",
                        "line": call.line,
                        "qualifier": call.qualifier,
                        "callType": call.call_type,
                    }
                )
                continue

            target_id = f"external-call:{call.qualifier}.{call.callee_name}"
            nodes.append(
                {
                    "label": "ExternalCall",
                    "id": target_id,
                    "name": call.callee_name,
                    "qualifier": call.qualifier,
                }
            )
            edges.append(
                {
                    "type": "CALLS",
                    "from_id": function.id,
                    "to_id": target_id,
                    "from_label": "Function",
                    "to_label": "ExternalCall",
                    "line": call.line,
                    "qualifier": call.qualifier,
                    "callType": call.call_type,
                }
            )

    @staticmethod
    def _add_decorator_edges(
        source_id: str,
        source_label: str,
        decorators: list[str],
        nodes: list[dict],
        edges: list[dict],
    ) -> None:
        for decorator in decorators:
            decorator_id = f"decorator:{decorator}"
            nodes.append({"label": "Decorator", "id": decorator_id, "name": decorator})
            edges.append(
                {
                    "type": "DECORATED_WITH",
                    "from_id": source_id,
                    "to_id": decorator_id,
                    "from_label": source_label,
                    "to_label": "Decorator",
                }
            )
