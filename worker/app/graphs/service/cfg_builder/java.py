"""Java CFG building service.

This module builds Control Flow Graphs for Java methods by parsing
source code with javalang and walking method bodies.
"""

import hashlib
from typing import Any

import networkx as nx
from javalang.tree import (
    Assignment,
    BinaryOperation,
    BlockStatement,
    Cast,
    ClassCreator,
    ClassDeclaration,
    ForStatement,
    IfStatement,
    InterfaceDeclaration,
    Literal,
    LocalVariableDeclaration,
    MemberReference,
    MethodInvocation,
    ReturnStatement,
    StatementExpression,
    SwitchStatement,
    TernaryExpression,
    This,
    TryStatement,
    WhileStatement,
)
from loguru import logger

from app.graphs.exceptions import PreparedSourceRequiredError
from app.graphs.service.ast_parser import JavaASTParserService
from app.graphs.service.cfg_builder.base import CFGBuilderService
from app.graphs.service.preparer.base import PreparedSource


class JavaCFGBuilderService(CFGBuilderService):
    """Build control flow graphs for Java methods."""

    def build(
        self,
        source_code: str,
        file_path: str,
        prepared: PreparedSource,
    ) -> list[dict[str, Any]]:
        """Build CFGs for all methods in a Java file.

        Args:
            source_code(str): The raw Java source code.
            file_path(str): The file path for metadata/logging purposes.
            prepared(PreparedSource): The `javalang` tree from
                `JavaSourcePreparerService`.

        Returns:
            list[dict[str, Any]]: List of dicts, one per method,
                each containing the CFG representation with nodes,
                edges, and metrics.

        Raises:
            PreparedSourceRequiredError: If `prepared` is `None`.
            Exception: If parsing fails.
        """
        if prepared is None:
            raise PreparedSourceRequiredError(
                f"CFG build needs a prepared source for '{file_path}'"
            )

        tree = prepared

        # Reuse the AST parser to obtain canonical, overload-safe method keys
        # (method:<ownerFQN>#<name>(<paramFQNs>):<retFQN>) without duplicating its
        # type-resolution logic
        key_map = JavaASTParserService().extract_method_keys(tree)

        results: list[dict[str, Any]] = []

        for owner_type, is_interface in (
            (ClassDeclaration, False),
            (InterfaceDeclaration, True),
        ):
            for _, node in tree.filter(owner_type):
                results.extend(
                    self._build_owner_cfgs(
                        node, key_map.get(node.name, []), file_path, is_interface
                    )
                )

        return results

    def _build_owner_cfgs(
        self, node: Any, owner_keys: list[str], file_path: str, is_interface: bool
    ) -> list[dict[str, Any]]:
        """Build CFGs for the methods of a single class or interface.

        Args:
            node(Any): The javalang ClassDeclaration or InterfaceDeclaration node.
            owner_keys(list[str]): The canonical method keys of the owner, in
                declaration order.
            file_path(str): The file path for metadata/logging purposes.
            is_interface(bool): Whether the owner is an interface, whose bodyless
                (abstract) methods are skipped.

        Returns:
            list[dict[str, Any]]: List of dicts, one per built method CFG.
        """
        results: list[dict[str, Any]] = []
        for idx, method in enumerate(node.methods or []):
            if is_interface and not method.body:
                continue
            scope = owner_keys[idx] if idx < len(owner_keys) else ""
            if not scope:
                logger.warning(
                    f"Graphs(CFG Java): CFG skipped, no canonical key for "
                    f"'{node.name}.{method.name}' in '{file_path}'"
                )
                continue
            results.append(self._build_method_cfg(method, scope, file_path))
        return results

    # ------------------------------------------------------------------
    # CFG construction
    # ------------------------------------------------------------------

    def _build_method_cfg(
        self, java_method: Any, scope: str, file_path: str
    ) -> dict[str, Any]:
        """Build a CFG dict for a single method.

        Args:
            java_method(Any): The javalang MethodDeclaration node.
            scope(str): The canonical method key used as the document scope.
            file_path(str): The file path used for node source_ref/stmt_key.

        Returns:
            dict[str, Any]: A dict containing the CFG representation with
                nodes, edges, and metrics.
        """
        method_name = java_method.name

        graph = nx.DiGraph()
        counter = [0]  # mutable counter

        entry = self._add_node(graph, counter, "entry", "ENTRY")
        exit_node = self._add_node(graph, counter, "exit", "EXIT")

        if java_method.body:
            last_nodes = self._process_block(
                graph, counter, java_method.body, entry, exit_node, file_path
            )
            for nid in last_nodes:
                if nid != exit_node:
                    self._add_edge(graph, nid, exit_node)
        else:
            self._add_edge(graph, entry, exit_node)

        # Compute cyclomatic complexity
        edges = graph.number_of_edges()
        nodes = graph.number_of_nodes()
        components = nx.number_weakly_connected_components(graph) if nodes > 0 else 1
        complexity = max(1, edges - nodes + 2 * components) if nodes > 0 else 1

        return {
            "method_name": method_name,
            "scope": scope,
            "nodes": [{"id": nid, **graph.nodes[nid]} for nid in graph.nodes()],
            "edges": [
                {
                    "from": u,
                    "to": v,
                    "label": graph.edges[u, v].get("label", ""),
                }
                for u, v in graph.edges()
            ],
            "metrics": {
                "nodes_count": nodes,
                "edges_count": edges,
                "cyclomatic_complexity": complexity,
            },
        }

    def _add_node(
        self,
        graph: nx.DiGraph,
        counter: list[int],
        node_type: str,
        label: str = "",
        source_ref: dict[str, Any] | None = None,
        stmt_key: str | None = None,
        normalized_text: str | None = None,
    ) -> int:
        """Add a node to the graph with a unique ID and return the ID.

        Args:
            graph(nx.DiGraph): The graph being built.
            counter(list[int]): Mutable node ID counter.
            node_type(str): The type of the node (e.g., "statement", "branch").
            label(str): A human-readable label for the node.
            source_ref(dict[str, Any] | None): Source reference metadata.
            stmt_key(str | None): Canonical statement key (matches the AST).
            normalized_text(str | None): Normalized text for textual joins.

        Returns:
            int: The unique ID of the added node.
        """
        nid = counter[0]
        counter[0] += 1
        metadata: dict[str, Any] = {}
        if source_ref is not None:
            metadata["source_ref"] = source_ref
        if stmt_key is not None:
            metadata["stmt_key"] = stmt_key
        if normalized_text is not None:
            metadata["normalized_text"] = normalized_text
        graph.add_node(nid, id=nid, type=node_type, label=label, metadata=metadata)
        return nid

    def _get_node_line(self, node: Any) -> int | None:
        """Safely extract the line number from a javalang node.

        Args:
            node(Any): A javalang AST node.

        Returns:
            int | None: The line number, or None if unavailable.
        """
        if hasattr(node, "position") and node.position:
            return int(node.position.line)
        return None

    def _compute_stmt_key(self, file_path: str, line: int, kind: str, text: str) -> str:
        """Compute a stable statement key (matches the AST parser).

        Args:
            file_path(str): The file path.
            line(int): The line number.
            kind(str): The statement kind (lowercase).
            text(str): The statement text.

        Returns:
            str: A stable key of the form `stmt:<path>:<line>:<kind>:<hash>`.
        """
        text_hash = hashlib.sha1(
            text.encode("utf-8", errors="replace"), usedforsecurity=False
        ).hexdigest()[:8]
        return f"stmt:{file_path}:{line}:{kind}:{text_hash}"

    def _make_source_ref(self, file_path: str, line: int) -> dict[str, Any]:
        """Build a source_ref dictionary for a single-line node.

        Args:
            file_path(str): The file path.
            line(int): The source line number.

        Returns:
            dict[str, Any]: A source reference dictionary.
        """
        return {"file": file_path, "line_start": line, "line_end": line}

    def _add_statement_node(
        self,
        graph: nx.DiGraph,
        counter: list[int],
        node: Any,
        node_type: str,
        label: str,
        kind: str,
        file_path: str,
    ) -> int:
        """Add a statement/branch node carrying source_ref and stmt_key metadata.

        Args:
            graph(nx.DiGraph): The graph being built.
            counter(list[int]): Mutable node ID counter.
            node(Any): The javalang node used for the source position.
            node_type(str): The CFG node type (e.g., "statement", "branch").
            label(str): A human-readable label (also used as normalized_text).
            kind(str): The statement kind for the stmt_key (e.g., "if", "stmt").
            file_path(str): The file path for source_ref/stmt_key.

        Returns:
            int: The unique ID of the added node.
        """
        line = self._get_node_line(node)
        source_ref = (
            self._make_source_ref(file_path, line) if line is not None else None
        )
        stmt_key = (
            self._compute_stmt_key(file_path, line, kind, label)
            if line is not None
            else None
        )
        return self._add_node(
            graph,
            counter,
            node_type,
            label,
            source_ref=source_ref,
            stmt_key=stmt_key,
            normalized_text=label,
        )

    def _add_edge(self, graph: nx.DiGraph, src: int, dst: int, label: str = "") -> None:
        """Add a directed edge to the graph with an optional label.

        Args:
            graph(nx.DiGraph): The graph being built.
            src(int): The source node ID.
            dst(int): The destination node ID.
            label(str): A human-readable label for the edge (e.g., "true", "false").
        """
        graph.add_edge(src, dst, label=label)

    # ------------------------------------------------------------------
    # Statement processing
    # ------------------------------------------------------------------

    def _process_block(
        self,
        graph: nx.DiGraph,
        counter: list[int],
        statements: list[Any],
        entry_id: int,
        exit_id: int,
        file_path: str,
    ) -> list[int]:
        """Process a block of statements, connecting them in sequence and
        returning the last nodes in the block.

        Args:
            graph(nx.DiGraph): The graph being built.
            counter(list[int]): Mutable node ID counter.
            statements(list[Any]): List of javalang statements in the block.
            entry_id(int): The node ID to connect the block's entry to.
            exit_id(int): The node ID to connect the block's exit to.
            file_path(str): The file path for node source_ref/stmt_key.

        Returns:
            list[int]: List of node IDs that are the last nodes in the block.
        """
        if not statements:
            return [entry_id]

        current = [entry_id]
        for stmt in statements:
            current = self._process_statement(
                graph, counter, stmt, current, exit_id, file_path
            )
        return current

    def _process_statement(
        self,
        graph: nx.DiGraph,
        counter: list[int],
        stmt: Any,
        entry_nodes: list[int],
        exit_id: int,
        file_path: str,
    ) -> list[int]:
        """Process a single statement, adding nodes and edges to the graph as
        needed, and returning the last nodes after processing.

        Args:
            graph(nx.DiGraph): The graph being built.
            counter(list[int]): Mutable node ID counter.
            stmt(Any): The javalang statement to process.
            entry_nodes(list[int]): List of node IDs to connect the statement's
                entry to.
            exit_id(int): The node ID to connect the statement's exit to.
            file_path(str): The file path for node source_ref/stmt_key.

        Returns:
            list[int]: List of node IDs that are the last nodes after processing
                the statement.
        """
        if isinstance(stmt, IfStatement):
            return self._process_if(
                graph, counter, stmt, entry_nodes, exit_id, file_path
            )
        if isinstance(stmt, WhileStatement):
            return self._process_while(
                graph, counter, stmt, entry_nodes, exit_id, file_path
            )
        if isinstance(stmt, ForStatement):
            return self._process_for(
                graph, counter, stmt, entry_nodes, exit_id, file_path
            )
        if isinstance(stmt, TryStatement):
            return self._process_try(
                graph, counter, stmt, entry_nodes, exit_id, file_path
            )
        if isinstance(stmt, SwitchStatement):
            return self._process_switch(
                graph, counter, stmt, entry_nodes, exit_id, file_path
            )
        if isinstance(stmt, ReturnStatement):
            return self._process_return(
                graph, counter, stmt, entry_nodes, exit_id, file_path
            )
        if isinstance(stmt, BlockStatement):
            return self._process_block(
                graph,
                counter,
                stmt.statements,
                entry_nodes[0] if entry_nodes else exit_id,
                exit_id,
                file_path,
            )
        return self._process_simple(graph, counter, stmt, entry_nodes, file_path)

    def _process_if(
        self,
        graph: nx.DiGraph,
        counter: list[int],
        stmt: Any,
        entry_nodes: list[int],
        exit_id: int,
        file_path: str,
    ) -> list[int]:
        """Process an if statement, creating a branch node and connecting then and
        else branches appropriately.

        Args:
            graph(nx.DiGraph): The graph being built.
            counter(list[int]): Mutable node ID counter.
            stmt(Any): The javalang IfStatement to process.
            entry_nodes(list[int]): List of node IDs to connect the statement's
                entry to.
            exit_id(int): The node ID to connect the statement's exit to.
            file_path(str): The file path for node source_ref/stmt_key.

        Returns:
            list[int]: List of node IDs that are the last nodes after processing
                the if statement.
        """
        cond = self._add_statement_node(
            graph,
            counter,
            stmt,
            "branch",
            f"if ({self._label(stmt.condition)})",
            "if",
            file_path,
        )
        for eid in entry_nodes:
            self._add_edge(graph, eid, cond)

        then_last = self._process_statement(
            graph, counter, stmt.then_statement, [cond], exit_id, file_path
        )
        if then_last:
            self._add_edge(graph, cond, then_last[0], "true")

        if stmt.else_statement:
            else_last = self._process_statement(
                graph, counter, stmt.else_statement, [cond], exit_id, file_path
            )
            if else_last:
                self._add_edge(graph, cond, else_last[0], "false")
            return then_last + else_last

        return then_last + [cond]

    def _process_while(
        self,
        graph: nx.DiGraph,
        counter: list[int],
        stmt: Any,
        entry_nodes: list[int],
        exit_id: int,
        file_path: str,
    ) -> list[int]:
        """Process a while statement, creating a branch node and connecting the body
        back to the condition.

        Args:
            graph(nx.DiGraph): The graph being built.
            counter(list[int]): Mutable node ID counter.
            stmt(Any): The javalang WhileStatement to process.
            entry_nodes(list[int]): List of node IDs to connect the statement's
                entry to.
            exit_id(int): The node ID to connect the statement's exit to.
            file_path(str): The file path for node source_ref/stmt_key.

        Returns:
            list[int]: List of node IDs that are the last nodes after processing
                the while statement.
        """
        cond = self._add_statement_node(
            graph,
            counter,
            stmt,
            "branch",
            f"while ({self._label(stmt.condition)})",
            "while",
            file_path,
        )
        for eid in entry_nodes:
            self._add_edge(graph, eid, cond)

        body_last = self._process_statement(
            graph, counter, stmt.body, [cond], exit_id, file_path
        )
        if body_last:
            self._add_edge(graph, cond, body_last[0], "true")
        for nid in body_last:
            self._add_edge(graph, nid, cond, "loop")

        return [cond]

    def _process_for(
        self,
        graph: nx.DiGraph,
        counter: list[int],
        stmt: Any,
        entry_nodes: list[int],
        exit_id: int,
        file_path: str,
    ) -> list[int]:
        """Process a for statement, creating a branch node and connecting
        the body back to the condition.

        Args:
            graph(nx.DiGraph): The graph being built.
            counter(list[int]): Mutable node ID counter.
            stmt(Any): The javalang ForStatement to process.
            entry_nodes(list[int]): List of node IDs to connect the statement's
                entry to.
            exit_id(int): The node ID to connect the statement's exit to.
            file_path(str): The file path for node source_ref/stmt_key.

        Returns:
            list[int]: List of node IDs that are the last nodes after processing
                the for statement.
        """
        ctrl_label = (
            self._label(stmt.control)
            if hasattr(stmt, "control") and stmt.control
            else "..."
        )
        cond = self._add_statement_node(
            graph, counter, stmt, "branch", f"for ({ctrl_label})", "for", file_path
        )
        for eid in entry_nodes:
            self._add_edge(graph, eid, cond)

        body_last = self._process_statement(
            graph, counter, stmt.body, [cond], exit_id, file_path
        )
        if body_last:
            self._add_edge(graph, cond, body_last[0], "true")
        for nid in body_last:
            self._add_edge(graph, nid, cond, "loop")

        return [cond]

    def _process_try(
        self,
        graph: nx.DiGraph,
        counter: list[int],
        stmt: Any,
        entry_nodes: list[int],
        exit_id: int,
        file_path: str,
    ) -> list[int]:
        """Process a try statement, connecting the try block, catch blocks,
        and finally block.

        Args:
            graph(nx.DiGraph): The graph being built.
            counter(list[int]): Mutable node ID counter.
            stmt(Any): The javalang TryStatement to process.
            entry_nodes(list[int]): List of node IDs to connect the statement's
                entry to.
            exit_id(int): The node ID to connect the statement's exit to.
            file_path(str): The file path for node source_ref/stmt_key.

        Returns:
            list[int]: List of node IDs that are the last nodes after processing
                the try statement.
        """
        try_last = self._process_block(
            graph,
            counter,
            stmt.block,
            entry_nodes[0] if entry_nodes else exit_id,
            exit_id,
            file_path,
        )
        last_nodes = list(try_last)

        if stmt.catches:
            for catch in stmt.catches:
                catch_node = self._add_statement_node(
                    graph,
                    counter,
                    catch,
                    "statement",
                    f"catch ({self._catch_type(catch)})",
                    "catch",
                    file_path,
                )
                for eid in entry_nodes:
                    self._add_edge(graph, eid, catch_node, "exception")
                catch_last = self._process_block(
                    graph, counter, catch.block, catch_node, exit_id, file_path
                )
                last_nodes.extend(catch_last)

        if stmt.finally_block:
            finally_node = self._add_statement_node(
                graph, counter, stmt, "statement", "finally", "finally", file_path
            )
            for nid in last_nodes:
                self._add_edge(graph, nid, finally_node)
            return self._process_block(
                graph,
                counter,
                stmt.finally_block,
                finally_node,
                exit_id,
                file_path,
            )

        return last_nodes

    def _catch_type(self, catch: Any) -> str:
        """Get a readable label for the exception type(s) a catch clause handles.

        Args:
            catch(Any): The javalang CatchClause node.

        Returns:
            str: The caught type(s), joined by " | " for multi-catch.
        """
        if hasattr(catch.parameter, "types") and catch.parameter.types:
            return " | ".join(str(t) for t in catch.parameter.types)
        if hasattr(catch.parameter, "type") and hasattr(catch.parameter.type, "name"):
            return str(catch.parameter.type.name)
        return "Exception"

    def _process_switch(
        self,
        graph: nx.DiGraph,
        counter: list[int],
        stmt: Any,
        entry_nodes: list[int],
        exit_id: int,
        file_path: str,
    ) -> list[int]:
        """Process a switch statement, creating a branch node and connecting case
        blocks appropriately.

        Args:
            graph(nx.DiGraph): The graph being built.
            counter(list[int]): Mutable node ID counter.
            stmt(Any): The javalang SwitchStatement to process.
            entry_nodes(list[int]): List of node IDs to connect the statement's
                entry to.
            exit_id(int): The node ID to connect the statement's exit to.
            file_path(str): The file path for node source_ref/stmt_key.

        Returns:
            list[int]: List of node IDs that are the last nodes after processing
                the switch statement.
        """
        switch = self._add_statement_node(
            graph,
            counter,
            stmt,
            "branch",
            f"switch ({self._label(stmt.expression)})",
            "switch",
            file_path,
        )
        for eid in entry_nodes:
            self._add_edge(graph, eid, switch)

        last_nodes: list[int] = []
        for case in stmt.cases:
            if case.case:
                value = self._label(case.case[0])
                case_label = f"case {value}"
                edge_label = f"case:{value}"
            else:
                case_label = "default"
                edge_label = "default"
            case_node = self._add_statement_node(
                graph, counter, case, "statement", case_label, "case", file_path
            )
            self._add_edge(graph, switch, case_node, edge_label)
            if case.statements:
                case_last = self._process_block(
                    graph,
                    counter,
                    case.statements,
                    case_node,
                    exit_id,
                    file_path,
                )
                last_nodes.extend(case_last)
            else:
                last_nodes.append(case_node)

        return last_nodes if last_nodes else [switch]

    def _process_return(
        self,
        graph: nx.DiGraph,
        counter: list[int],
        stmt: Any,
        entry_nodes: list[int],
        exit_id: int,
        file_path: str,
    ) -> list[int]:
        """Process a return statement, creating a return node and connecting it to exit.

        Args:
            graph(nx.DiGraph): The graph being built.
            counter(list[int]): Mutable node ID counter.
            stmt(Any): The javalang ReturnStatement to process.
            entry_nodes(list[int]): List of node IDs to connect the statement's
                entry to.
            exit_id(int): The node ID to connect the statement's exit to.
            file_path(str): The file path for node source_ref/stmt_key.

        Returns:
            list[int]: List of node IDs that are the last nodes after processing
                the return statement (empty since it goes to exit).
        """
        label = "return"
        if stmt.expression:
            label = f"return {self._label(stmt.expression)}"
        ret = self._add_statement_node(
            graph, counter, stmt, "statement", label, "return", file_path
        )
        for eid in entry_nodes:
            self._add_edge(graph, eid, ret)
        self._add_edge(graph, ret, exit_id)
        return []

    def _process_simple(
        self,
        graph: nx.DiGraph,
        counter: list[int],
        stmt: Any,
        entry_nodes: list[int],
        file_path: str,
    ) -> list[int]:
        node = self._add_statement_node(
            graph, counter, stmt, "statement", self._label(stmt), "stmt", file_path
        )
        for eid in entry_nodes:
            self._add_edge(graph, eid, node)
        return [node]

    # ------------------------------------------------------------------
    # Label generation
    # ------------------------------------------------------------------

    def _label(self, stmt: Any) -> str:
        """Get a readable label for a statement or expression.

        Args:
            stmt(Any): The javalang statement or expression to label.

        Returns:
            str: A human-readable label for the statement or expression.
        """
        if stmt is None:
            return ""
        try:
            return self._label_node(stmt)
        except Exception:
            logger.exception(
                f"Graphs(CFG Java): Error generating label for {type(stmt)}"
            )
            return type(stmt).__name__

    def _label_node(self, stmt: Any) -> str:
        """Dispatch label generation on the javalang node type.

        Args:
            stmt(Any): The javalang statement or expression to label (not None).

        Returns:
            str: A human-readable label for the statement or expression, or the
                node's class name for unsupported types.
        """
        # javalang keeps a qualifier (`lignes` in `lignes.add(x)`, `System.out`
        # in `System.out.println(x)`) as a plain string
        if isinstance(stmt, str):
            return stmt
        if isinstance(stmt, MemberReference):
            return self._label_member_reference(stmt)
        if isinstance(stmt, MethodInvocation):
            qualifier = f"{self._label(stmt.qualifier)}." if stmt.qualifier else ""
            return f"{qualifier}{stmt.member}({self._label_args(stmt.arguments)})"
        if isinstance(stmt, Assignment):
            return f"{self._label(stmt.expressionl)} = {self._label(stmt.value)}"
        if isinstance(stmt, BinaryOperation):
            left = self._label(stmt.operandl)
            return f"{left} {stmt.operator} {self._label(stmt.operandr)}"
        if isinstance(stmt, Literal):
            return self._label_literal(stmt.value)
        if isinstance(stmt, This):
            selectors = getattr(stmt, "selectors", None) or []
            return "this" + "".join(self._label_selector(sel) for sel in selectors)
        if isinstance(stmt, StatementExpression):
            return self._label(stmt.expression)
        if isinstance(stmt, LocalVariableDeclaration):
            return self._label_local_var_decl(stmt)
        if isinstance(stmt, ClassCreator):
            args = self._label_args(stmt.arguments)
            return f"new {self._type_name(stmt.type)}({args})"
        if isinstance(stmt, Cast):
            return f"({self._type_name(stmt.type)}) {self._label(stmt.expression)}"
        if isinstance(stmt, TernaryExpression):
            cond = self._label(stmt.condition)
            return (
                f"{cond} ? {self._label(stmt.if_true)} : {self._label(stmt.if_false)}"
            )
        return type(stmt).__name__

    def _label_member_reference(self, stmt: MemberReference) -> str:
        """Get a readable label for a member reference and its selectors.

        Args:
            stmt(MemberReference): The javalang MemberReference to label.

        Returns:
            str: A human-readable label, e.g. `obj.field.call(args)`.
        """
        if stmt.qualifier:
            result = f"{self._label(stmt.qualifier)}.{stmt.member}"
        else:
            result = stmt.member
        selectors = getattr(stmt, "selectors", None) or []
        return result + "".join(
            self._label_selector(sel)
            for sel in selectors
            if isinstance(sel, (MethodInvocation, MemberReference))
        )

    def _label_selector(self, sel: Any) -> str:
        """Get a readable label for one selector of a chained access.

        Args:
            sel(Any): The javalang selector node.

        Returns:
            str: The selector label, prefixed with ".".
        """
        if isinstance(sel, MethodInvocation):
            return f".{sel.member}({self._label_args(sel.arguments)})"
        if isinstance(sel, MemberReference):
            return f".{sel.member}"
        return f".{self._label(sel)}"

    def _label_literal(self, val: Any) -> str:
        """Get a readable label for a literal value.

        javalang keeps the literal as written in the source, quotes included
        (`"x"`, `'c'`, `42`, `1.5f`, `true`, `null`).

        Args:
            val(Any): The javalang Literal value.

        Returns:
            str: The literal label, as written in the source.
        """
        return "null" if val is None else str(val)

    def _label_local_var_decl(self, stmt: LocalVariableDeclaration) -> str:
        """Get a readable label for a local variable declaration.

        Args:
            stmt(LocalVariableDeclaration): The javalang declaration to label.

        Returns:
            str: A label of the form `Type a = init, b`.
        """
        parts = [
            f"{decl.name} = {self._label(decl.initializer)}"
            if decl.initializer
            else decl.name
            for decl in stmt.declarators
        ]
        return f"{self._type_name(stmt.type)} {', '.join(parts)}"

    def _type_name(self, type_node: Any) -> str:
        """Get the simple name of a javalang type node.

        Args:
            type_node(Any): The javalang type node.

        Returns:
            str: The type's name, or its string form when it has none.
        """
        return str(type_node.name) if hasattr(type_node, "name") else str(type_node)

    def _label_args(self, arguments: list[Any] | None) -> str:
        """Get a readable label for a list of method arguments.

        Args:
            arguments(list[Any] | None): List of javalang expressions representing
                method arguments.

        Returns:
            str: A human-readable label for the method arguments, joined by commas.
        """
        if not arguments:
            return ""
        return ", ".join(self._label(arg) for arg in arguments)
