import ast


def _annotation_str(node: ast.expr | None) -> str | None:
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:
        return None


class CodeParser(ast.NodeVisitor):
    def __init__(self, file_path: str):
        self.file_path = file_path
        self.functions = []
        self.classes = []
        self.calls = []
        self.imports = []
        self.globals = []
        self.current_function = None
        self.current_class = None

    def visit_ClassDef(self, node):
        self.current_class = node.name
        inherits = []
        for b in node.bases:
            try:
                inherits.append(ast.unparse(b))
            except Exception:
                if isinstance(b, ast.Name):
                    inherits.append(b.id)
                elif isinstance(b, ast.Attribute):
                    inherits.append(b.attr)
        methods = []
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = [a.arg for a in item.args.args]
                methods.append(f"{item.name}({', '.join(args)})")
        try:
            code_snippet = ast.unparse(node)
        except Exception:
            code_snippet = node.name
        max_snip = 12000
        if len(code_snippet) > max_snip:
            code_snippet = code_snippet[:max_snip] + "\n... [truncated]"
        self.classes.append({
            "name": node.name,
            "file_path": self.file_path,
            "start_line": node.lineno,
            "end_line": getattr(node, "end_lineno", node.lineno),
            "inherits_from": inherits,
            "docstring": ast.get_docstring(node),
            "methods_list": methods,
            "code_snippet": code_snippet,
        })
        self.generic_visit(node)
        self.current_class = None

    def _record_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self.current_function = node.name
        try:
            function_code = ast.unparse(node)
        except Exception:
            function_code = node.name
        params_typed: list[dict[str, str]] = []
        for a in node.args.args:
            ann = _annotation_str(a.annotation)
            params_typed.append({
                "name": a.arg,
                "type": ann if ann else "Any",
            })
        arg_parts: list[str] = []
        for p in params_typed:
            if p["type"] != "Any":
                arg_parts.append(f"{p['name']}: {p['type']}")
            else:
                arg_parts.append(p["name"])
        ret_str = _annotation_str(node.returns) if node.returns else None
        prefix = "async " if isinstance(node, ast.AsyncFunctionDef) else ""
        signature = f"{prefix}{node.name}({', '.join(arg_parts)})"
        if ret_str:
            signature += f" -> {ret_str}"
        start = node.lineno
        end = getattr(node, "end_lineno", start)
        docstring = ast.get_docstring(node)
        self.functions.append({
            "name": node.name,
            "file_path": self.file_path,
            "parameters": [p["name"] for p in params_typed],
            "parameters_typed": params_typed,
            "class_name": self.current_class,
            "code": function_code,
            "signature": signature,
            "docstring": docstring,
            "start_line": start,
            "end_line": end,
            "returns": ret_str,
        })
        self.generic_visit(node)
        self.current_function = None

    def visit_FunctionDef(self, node):
        self._record_function(node)

    def visit_AsyncFunctionDef(self, node):
        self._record_function(node)

    def visit_Call(self, node):
        callee = None
        if isinstance(node.func, ast.Name):
            callee = node.func.id
        elif isinstance(node.func, ast.Attribute):
            callee = node.func.attr
        if callee and self.current_function:
            self.calls.append({
                "caller": self.current_function,
                "callee": callee,
                "file_path": self.file_path,
            })
        self.generic_visit(node)

    def visit_Import(self, node):
        for alias in node.names:
            self.imports.append(alias.name)

    def visit_ImportFrom(self, node):
        if node.module:
            self.imports.append(node.module)

    def visit_Assign(self, node):
        if self.current_function is None:
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self.globals.append({
                        "name": target.id,
                        "file_path": self.file_path,
                    })
        self.generic_visit(node)


def parse_file(file_path: str) -> dict | None:
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read())
    except Exception as e:
        print(f"Error parsing {file_path}: {e}")
        return None

    parser = CodeParser(file_path)
    parser.visit(tree)
    return {
        "functions": parser.functions,
        "classes": parser.classes,
        "calls": parser.calls,
        "imports": parser.imports,
        "globals": parser.globals,
        "module_docstring": ast.get_docstring(tree),
    }
