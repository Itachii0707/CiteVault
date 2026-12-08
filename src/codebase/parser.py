"""Code-aware chunking: Python stdlib AST + offline Tree-sitter AST + line-window fallback."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from functools import lru_cache
from typing import Any


@dataclass(frozen=True)
class CodeChunk:
    """One retrievable slice of a repository source file with exact 1-based line coordinates."""

    content: str
    file_path: str
    language: str
    symbol_name: str
    symbol_type: str  # "module_header" | "class" | "function" | "method" | "interface" | "struct" | "block"
    start_line: int
    end_line: int
    parser_kind: str  # "python_ast" | "tree_sitter" | "line_window" | "line_window_fallback"


def _slice_lines(lines: list[str], start_line: int, end_line: int) -> str:
    """Return 1-based inclusive line slice."""
    lo = max(1, start_line) - 1
    hi = min(len(lines), end_line)
    return "\n".join(lines[lo:hi])


def _split_long_span(
    lines: list[str],
    *,
    file_path: str,
    language: str,
    symbol_name: str,
    symbol_type: str,
    start_line: int,
    end_line: int,
    parser_kind: str,
    max_chars: int,
) -> list[CodeChunk]:
    """Split a large line span into budget-bounded CodeChunks preserving line numbers."""
    full_text = _slice_lines(lines, start_line, end_line)
    if len(full_text) <= max_chars:
        if not full_text.strip():
            return []
        return [
            CodeChunk(
                content=f"# {file_path}:{start_line}-{end_line} ({symbol_type} {symbol_name})\n{full_text}",
                file_path=file_path,
                language=language,
                symbol_name=symbol_name,
                symbol_type=symbol_type,
                start_line=start_line,
                end_line=end_line,
                parser_kind=parser_kind,
            )
        ]

    chunks: list[CodeChunk] = []
    cur_start = start_line
    cur_lines: list[str] = []
    cur_len = 0
    for line_no in range(start_line, end_line + 1):
        line_text = lines[line_no - 1]
        added = len(line_text) + (1 if cur_lines else 0)
        if cur_lines and cur_len + added > max_chars:
            body = "\n".join(cur_lines)
            if body.strip():
                chunks.append(
                    CodeChunk(
                        content=f"# {file_path}:{cur_start}-{line_no - 1} ({symbol_type} {symbol_name})\n{body}",
                        file_path=file_path,
                        language=language,
                        symbol_name=symbol_name,
                        symbol_type=symbol_type,
                        start_line=cur_start,
                        end_line=line_no - 1,
                        parser_kind=parser_kind,
                    )
                )
            cur_start = line_no
            cur_lines = [line_text]
            cur_len = len(line_text)
        else:
            cur_lines.append(line_text)
            cur_len += added

    if cur_lines:
        body = "\n".join(cur_lines)
        if body.strip():
            chunks.append(
                CodeChunk(
                    content=f"# {file_path}:{cur_start}-{end_line} ({symbol_type} {symbol_name})\n{body}",
                    file_path=file_path,
                    language=language,
                    symbol_name=symbol_name,
                    symbol_type=symbol_type,
                    start_line=cur_start,
                    end_line=end_line,
                    parser_kind=parser_kind,
                )
            )
    return chunks


def _node_start_line(node: ast.stmt) -> int:
    """Include decorators in the starting line when present."""
    decorators = getattr(node, "decorator_list", None) or []
    if decorators:
        return min(d.lineno for d in decorators)
    return node.lineno


def parse_python_ast(source: str, file_path: str, max_chars: int = 1600) -> list[CodeChunk]:
    """Extract module header, classes, methods, and functions via Python's ``ast`` module."""
    lines = source.splitlines()
    if not lines:
        return []
    try:
        tree = ast.parse(source, filename=file_path)
    except SyntaxError:
        return _line_window_chunks(
            source,
            file_path=file_path,
            language="python",
            max_chars=max_chars,
            parser_kind="line_window_fallback",
        )

    chunks: list[CodeChunk] = []
    covered_ranges: list[tuple[int, int]] = []

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = _node_start_line(node)
            end = node.end_lineno or start
            covered_ranges.append((start, end))
            chunks.extend(
                _split_long_span(
                    lines,
                    file_path=file_path,
                    language="python",
                    symbol_name=node.name,
                    symbol_type="function",
                    start_line=start,
                    end_line=end,
                    parser_kind="python_ast",
                    max_chars=max_chars,
                )
            )
        elif isinstance(node, ast.ClassDef):
            start = _node_start_line(node)
            end = node.end_lineno or start
            covered_ranges.append((start, end))
            full_class = _slice_lines(lines, start, end)
            if len(full_class) <= max_chars:
                chunks.extend(
                    _split_long_span(
                        lines,
                        file_path=file_path,
                        language="python",
                        symbol_name=node.name,
                        symbol_type="class",
                        start_line=start,
                        end_line=end,
                        parser_kind="python_ast",
                        max_chars=max_chars,
                    )
                )
            else:
                methods = [
                    child
                    for child in node.body
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                header_end = (_node_start_line(methods[0]) - 1) if methods else end
                if header_end >= start:
                    chunks.extend(
                        _split_long_span(
                            lines,
                            file_path=file_path,
                            language="python",
                            symbol_name=node.name,
                            symbol_type="class",
                            start_line=start,
                            end_line=header_end,
                            parser_kind="python_ast",
                            max_chars=max_chars,
                        )
                    )
                for method in methods:
                    m_start = _node_start_line(method)
                    m_end = method.end_lineno or m_start
                    chunks.extend(
                        _split_long_span(
                            lines,
                            file_path=file_path,
                            language="python",
                            symbol_name=f"{node.name}.{method.name}",
                            symbol_type="method",
                            start_line=m_start,
                            end_line=m_end,
                            parser_kind="python_ast",
                            max_chars=max_chars,
                        )
                    )

    uncovered_lines: list[tuple[int, str]] = []
    for idx, line in enumerate(lines, start=1):
        if any(lo <= idx <= hi for lo, hi in covered_ranges):
            continue
        if line.strip():
            uncovered_lines.append((idx, line))

    if uncovered_lines:
        first_line = uncovered_lines[0][0]
        last_line = uncovered_lines[-1][0]
        header_body = "\n".join(text for _, text in uncovered_lines)
        if len(header_body) <= max_chars:
            chunks.insert(
                0,
                CodeChunk(
                    content=f"# {file_path}:{first_line}-{last_line} (module_header)\n{header_body}",
                    file_path=file_path,
                    language="python",
                    symbol_name="<module>",
                    symbol_type="module_header",
                    start_line=first_line,
                    end_line=last_line,
                    parser_kind="python_ast",
                ),
            )
        else:
            chunks.extend(
                _line_window_chunks(
                    header_body,
                    file_path=file_path,
                    language="python",
                    max_chars=max_chars,
                    parser_kind="python_ast",
                    start_offset=first_line - 1,
                )
            )

    return chunks


# --------------------------------------------------------------------------- #
# Tree-sitter multi-language AST extraction                                   #
# --------------------------------------------------------------------------- #


@lru_cache(maxsize=8)
def _ts_parser(language: str) -> Any | None:
    """Return a cached Tree-sitter Parser for supported offline grammars, or None."""
    try:
        from tree_sitter import Language, Parser

        if language == "javascript":
            import tree_sitter_javascript as mod

            return Parser(Language(mod.language()))
        if language == "typescript":
            import tree_sitter_typescript as mod

            return Parser(Language(mod.language_typescript()))
        if language == "tsx":
            import tree_sitter_typescript as mod

            return Parser(Language(mod.language_tsx()))
        if language == "java":
            import tree_sitter_java as mod

            return Parser(Language(mod.language()))
        if language == "c":
            import tree_sitter_c as mod

            return Parser(Language(mod.language()))
        if language == "cpp":
            import tree_sitter_cpp as mod

            return Parser(Language(mod.language()))
    except Exception:
        return None
    return None


_TS_SYMBOL_MAP: dict[str, str] = {
    "function_declaration": "function",
    "generator_function_declaration": "function",
    "function_definition": "function",
    "method_definition": "method",
    "method_declaration": "method",
    "constructor_declaration": "method",
    "class_declaration": "class",
    "class_specifier": "class",
    "interface_declaration": "interface",
    "type_alias_declaration": "interface",
    "enum_declaration": "class",
    "record_declaration": "class",
    "struct_specifier": "struct",
}


def _node_text(node: Any, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _extract_c_cpp_func_name(node: Any, source_bytes: bytes) -> str:
    decl = node.child_by_field_name("declarator")
    while decl is not None:
        if decl.type in ("identifier", "field_identifier", "qualified_identifier"):
            return _node_text(decl, source_bytes)
        next_decl = decl.child_by_field_name("declarator")
        if next_decl is None:
            for ch in decl.children:
                if ch.type in ("identifier", "field_identifier", "qualified_identifier"):
                    return _node_text(ch, source_bytes)
            break
        decl = next_decl
    return "<anonymous>"


def _extract_ts_symbol_name(node: Any, source_bytes: bytes) -> str:
    name_node = node.child_by_field_name("name")
    if name_node is not None:
        return _node_text(name_node, source_bytes)
    if node.type == "function_definition":
        return _extract_c_cpp_func_name(node, source_bytes)
    return "<anonymous>"


def _collect_ts_symbols(
    node: Any,
    source_bytes: bytes,
    lines: list[str],
    *,
    file_path: str,
    language: str,
    max_chars: int,
    parent_class: str | None = None,
) -> list[CodeChunk]:
    """Recursively collect top-level and class-member AST symbols."""
    out: list[CodeChunk] = []

    if node.type == "export_statement":
        for child in node.children:
            if child.type in _TS_SYMBOL_MAP or child.type in ("lexical_declaration", "variable_declaration"):
                out.extend(
                    _collect_ts_symbols(
                        child,
                        source_bytes,
                        lines,
                        file_path=file_path,
                        language=language,
                        max_chars=max_chars,
                        parent_class=parent_class,
                    )
                )
        return out

    if node.type in ("lexical_declaration", "variable_declaration"):
        for child in node.children:
            if child.type == "variable_declarator":
                name_node = child.child_by_field_name("name")
                val_node = child.child_by_field_name("value")
                if name_node is not None and val_node is not None and val_node.type in (
                    "arrow_function",
                    "function_expression",
                    "function",
                ):
                    sym = _node_text(name_node, source_bytes)
                    start = node.start_point.row + 1
                    end = node.end_point.row + 1
                    out.extend(
                        _split_long_span(
                            lines,
                            file_path=file_path,
                            language=language,
                            symbol_name=sym,
                            symbol_type="function",
                            start_line=start,
                            end_line=end,
                            parser_kind="tree_sitter",
                            max_chars=max_chars,
                        )
                    )
        return out

    sym_type = _TS_SYMBOL_MAP.get(node.type)
    if sym_type is not None:
        raw_name = _extract_ts_symbol_name(node, source_bytes)
        sym_name = f"{parent_class}.{raw_name}" if parent_class and sym_type == "method" else raw_name
        start = node.start_point.row + 1
        end = node.end_point.row + 1

        if sym_type in ("class", "interface", "struct"):
            full_len = len(_slice_lines(lines, start, end))
            if full_len <= max_chars:
                out.extend(
                    _split_long_span(
                        lines,
                        file_path=file_path,
                        language=language,
                        symbol_name=sym_name,
                        symbol_type=sym_type,
                        start_line=start,
                        end_line=end,
                        parser_kind="tree_sitter",
                        max_chars=max_chars,
                    )
                )
                return out
            # Large class: emit methods individually and fall back if body has no methods
            body_node = node.child_by_field_name("body")
            method_chunks: list[CodeChunk] = []
            if body_node is not None:
                for child in body_node.children:
                    method_chunks.extend(
                        _collect_ts_symbols(
                            child,
                            source_bytes,
                            lines,
                            file_path=file_path,
                            language=language,
                            max_chars=max_chars,
                            parent_class=sym_name,
                        )
                    )
            if method_chunks:
                return method_chunks

        out.extend(
            _split_long_span(
                lines,
                file_path=file_path,
                language=language,
                symbol_name=sym_name,
                symbol_type=sym_type,
                start_line=start,
                end_line=end,
                parser_kind="tree_sitter",
                max_chars=max_chars,
            )
        )
        return out

    # Descend into namespaces / translation units / program / class_body wrappers
    for child in node.children:
        out.extend(
            _collect_ts_symbols(
                child,
                source_bytes,
                lines,
                file_path=file_path,
                language=language,
                max_chars=max_chars,
                parent_class=parent_class,
            )
        )
    return out


def parse_tree_sitter_ast(
    source: str,
    file_path: str,
    language: str,
    max_chars: int = 1600,
) -> list[CodeChunk]:
    """Parse JS/TS/TSX/Java/C/C++ source with Tree-sitter AST, preserving line ranges."""
    parser = _ts_parser(language)
    if parser is None:
        return _line_window_chunks(
            source,
            file_path=file_path,
            language=language,
            max_chars=max_chars,
            parser_kind="line_window_fallback",
        )

    source_bytes = source.encode("utf-8", errors="replace")
    tree = parser.parse(source_bytes)
    lines = source.splitlines()
    if not lines:
        return []

    if tree.root_node.has_error and tree.root_node.child_count == 0:
        return _line_window_chunks(
            source,
            file_path=file_path,
            language=language,
            max_chars=max_chars,
            parser_kind="line_window_fallback",
        )

    chunks = _collect_ts_symbols(
        tree.root_node,
        source_bytes,
        lines,
        file_path=file_path,
        language=language,
        max_chars=max_chars,
    )
    if not chunks:
        return _line_window_chunks(
            source,
            file_path=file_path,
            language=language,
            max_chars=max_chars,
            parser_kind="line_window",
        )
    return chunks


def _line_window_chunks(
    source: str,
    *,
    file_path: str,
    language: str,
    max_chars: int = 1600,
    overlap_lines: int = 4,
    parser_kind: str = "line_window",
    start_offset: int = 0,
) -> list[CodeChunk]:
    """Split source text by line budget while keeping exact 1-based line ranges."""
    lines = source.splitlines()
    if not lines:
        return []

    chunks: list[CodeChunk] = []
    idx = 0
    while idx < len(lines):
        cur_lines: list[str] = []
        cur_len = 0
        start_idx = idx
        while idx < len(lines):
            line = lines[idx]
            added = len(line) + (1 if cur_lines else 0)
            if cur_lines and cur_len + added > max_chars:
                break
            cur_lines.append(line)
            cur_len += added
            idx += 1

        body = "\n".join(cur_lines)
        if body.strip():
            s_line = start_offset + start_idx + 1
            e_line = start_offset + idx
            chunks.append(
                CodeChunk(
                    content=f"// {file_path}:{s_line}-{e_line} ({language})\n{body}",
                    file_path=file_path,
                    language=language,
                    symbol_name=file_path.rsplit("/", 1)[-1],
                    symbol_type="block",
                    start_line=s_line,
                    end_line=e_line,
                    parser_kind=parser_kind,
                )
            )

        if idx < len(lines) and overlap_lines > 0:
            next_idx = max(start_idx + 1, idx - overlap_lines)
            idx = next_idx

    return chunks


_TREE_SITTER_LANGUAGES = frozenset({"javascript", "typescript", "tsx", "java", "c", "cpp"})


def parse_code_file(
    source: str,
    file_path: str,
    language: str,
    max_chars: int = 1600,
) -> list[CodeChunk]:
    """Parse a source file using Python AST, Tree-sitter AST, or line windows."""
    if language == "python":
        return parse_python_ast(source, file_path=file_path, max_chars=max_chars)
    if language in _TREE_SITTER_LANGUAGES:
        return parse_tree_sitter_ast(source, file_path=file_path, language=language, max_chars=max_chars)
    return _line_window_chunks(
        source,
        file_path=file_path,
        language=language,
        max_chars=max_chars,
        parser_kind="line_window",
    )


def _strip_quotes(raw: str) -> str:
    text = raw.strip()
    if len(text) >= 2 and text[0] in ("'", '"', "`") and text[-1] == text[0]:
        return text[1:-1]
    return text


def _collect_ts_imports(node: Any, source_bytes: bytes, out: list[str]) -> None:
    if node.type == "import_statement":
        src = node.child_by_field_name("source")
        if src is not None:
            spec = _strip_quotes(_node_text(src, source_bytes))
            if spec:
                out.append(spec)
    elif node.type == "export_statement":
        src = node.child_by_field_name("source")
        if src is not None:
            spec = _strip_quotes(_node_text(src, source_bytes))
            if spec:
                out.append(spec)
    elif node.type == "call_expression":
        fn = node.child_by_field_name("function")
        args = node.child_by_field_name("arguments")
        if fn is not None and args is not None:
            fn_name = _node_text(fn, source_bytes).strip()
            if fn_name in ("require", "import"):
                for arg in args.children:
                    if arg.type == "string":
                        spec = _strip_quotes(_node_text(arg, source_bytes))
                        if spec:
                            out.append(spec)
                        break

    for child in node.children:
        _collect_ts_imports(child, source_bytes, out)


def extract_file_imports(source: str, file_path: str, language: str) -> list[str]:
    """Extract ordered unique import/require specifiers for Python and JS/TS files."""
    raw_specs: list[str] = []

    if language == "python":
        try:
            tree = ast.parse(source, filename=file_path)
        except SyntaxError:
            return []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name:
                        raw_specs.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                prefix = "." * node.level
                if node.module:
                    raw_specs.append(f"{prefix}{node.module}")
                elif node.level > 0:
                    for alias in node.names:
                        if alias.name and alias.name != "*":
                            raw_specs.append(f"{prefix}{alias.name}")
    elif language in ("javascript", "typescript", "tsx"):
        parser = _ts_parser(language)
        if parser is None:
            return []
        source_bytes = source.encode("utf-8", errors="replace")
        tree = parser.parse(source_bytes)
        _collect_ts_imports(tree.root_node, source_bytes, raw_specs)

    seen: set[str] = set()
    unique: list[str] = []
    for spec in raw_specs:
        cleaned = spec.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            unique.append(cleaned)
    return unique


def resolve_import_target(
    source_file: str,
    target_module: str,
    language: str,
    indexed_paths: set[str],
) -> str | None:
    """Resolve an import specifier to a relative repository file path, or None if external."""
    import posixpath

    src_dir = posixpath.dirname(source_file.replace("\\", "/"))

    if language == "python":
        if target_module.startswith("."):
            dots = len(target_module) - len(target_module.lstrip("."))
            mod_part = target_module[dots:]
            base_dir = src_dir
            for _ in range(max(0, dots - 1)):
                base_dir = posixpath.dirname(base_dir)
            rel_mod = mod_part.replace(".", "/")
            base_path = posixpath.normpath(posixpath.join(base_dir, rel_mod)) if rel_mod else base_dir
        else:
            base_path = target_module.replace(".", "/")

        candidates = [
            f"{base_path}.py",
            f"{base_path}/__init__.py",
        ]
        # Handle `from package.module import Symbol` stored as module path
        if "/" in base_path:
            parent_base = base_path.rsplit("/", 1)[0]
            candidates.append(f"{parent_base}.py")
        for cand in candidates:
            normalized = cand.lstrip("./")
            if normalized in indexed_paths:
                return normalized
        return None

    if language in ("javascript", "typescript", "tsx"):
        candidates_base: list[str] = []
        if target_module.startswith("./") or target_module.startswith("../"):
            candidates_base.append(posixpath.normpath(posixpath.join(src_dir, target_module)))
        elif target_module.startswith("@/"):
            suffix = target_module[2:]
            candidates_base.extend([f"src/{suffix}", f"frontend/src/{suffix}", suffix])
        else:
            return None

        exts = ("", ".ts", ".tsx", ".js", ".jsx", "/index.ts", "/index.tsx", "/index.js", "/index.jsx")
        for base in candidates_base:
            cleaned = base.lstrip("./")
            for ext in exts:
                cand = f"{cleaned}{ext}"
                if cand in indexed_paths:
                    return cand
        return None

    return None
