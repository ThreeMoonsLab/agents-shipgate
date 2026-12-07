from __future__ import annotations

import ast
import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any, ClassVar, Literal

from agents_shipgate.core.domain import (
    DOUBT_CONSTRUCTION,
    DOUBT_DEFINITION_IDENTITY,
    DOUBT_IMPORT_SEARCH,
    AgentBindingObservation,
    AuthInfo,
    LoadedToolSource,
    Tool,
    ToolkitScopeBound,
    joined_doubts,
)
from agents_shipgate.core.errors import InputParseError
from agents_shipgate.core.paths import display_path
from agents_shipgate.core.python_source import parse_python
from agents_shipgate.inputs.agent_construction_identity import (
    construction_identities,
    source_construction_label,
)
from agents_shipgate.inputs.builder_calls import (
    BuilderCalls,
    ConstructionContext,
    Invocation,
)
from agents_shipgate.inputs.common import (
    list_input_directory,
    load_text_file,
    resolve_input_path,
    stable_tool_id,
)
from agents_shipgate.inputs.config_trace import trace_config_binding
from agents_shipgate.inputs.coverage import BoundaryCell, SourceCoverage
from agents_shipgate.inputs.list_expressions import (
    Conditions,
    ListCache,
    ListExpressions,
    ListMember,
    shared_lists,
    source_text,
    unread_list_reason,
    unread_parts,
)
from agents_shipgate.inputs.list_expressions import bindings_at as _bindings_at
from agents_shipgate.inputs.list_expressions import (
    leaves_arguments_alone as _leaves_arguments_alone,
)
from agents_shipgate.inputs.list_expressions import read_only_use as _read_only_use
from agents_shipgate.inputs.object_tools import (
    SDK,
    ObjectBinding,
    ObjectTools,
    Unread,
    WrappedFunction,
    object_bindings_rule,
)
from agents_shipgate.inputs.protocol import LoadedAdapterResult
from agents_shipgate.inputs.python_imports import (
    NOT_BOUND,
    ImportResolver,
    PythonModule,
    Resolution,
    ScopeIndex,
    _module_bindings,
    local_binding_detail,
    rebinds_every_name,
    rebound_names,
    reference_spelling,
)
from agents_shipgate.inputs.python_static import (
    dotted_name,
    function_input_schema,
    function_output_schema,
    function_signature,
    parse_python_file,
)
from agents_shipgate.inputs.sdk_agent_clones import clone_plan, is_clone, literal_name_filter
from agents_shipgate.inputs.sdk_guard_dependencies import (
    guard_module_metadata,
    read_guard_dependency,
)
from agents_shipgate.inputs.tool_list_candidates import tool_list_candidates
from agents_shipgate.schemas.coverage_recovery import CoverageRecovery, SourceRecoveryEvidence
from agents_shipgate.schemas.guard_dependencies import GuardDependencyEvidence
from agents_shipgate.schemas.manifest import (
    AgentsShipgateManifest,
    ToolSourceConfig,
)

SDK_MODULES = frozenset({"agents", "openai_agents"})
DEFAULT_FUNCTION_TOOL_DECORATORS = frozenset(
    {"function_tool", "agents.function_tool", "openai_agents.function_tool"}
)
DEFAULT_AGENT_CONSTRUCTORS = frozenset({"Agent", "agents.Agent", "openai_agents.Agent"})


def load_openai_sdk_static_tools(
    source: ToolSourceConfig, manifest: AgentsShipgateManifest | None, base_dir: Path
) -> LoadedToolSource:
    entrypoint = source.path or (manifest.agent.sdk.entrypoint if manifest is not None and manifest.agent.sdk else None)
    if not entrypoint:
        return LoadedToolSource(
            source_id=source.id,
            source_type="openai_agents_sdk",
            warnings=["OpenAI Agents SDK source has no entrypoint"],
        )
    path = resolve_input_path(base_dir, entrypoint)
    if not path.exists():
        warning = f"OpenAI Agents SDK entrypoint not found: {path}"
        ref = display_path(path, base_dir)
        return LoadedToolSource(
            source_id=source.id,
            source_type="openai_agents_sdk",
            warnings=[warning],
            recovery_evidence=[SourceRecoveryEvidence(
                warning=warning, source_id=source.id, source_type="openai_agents_sdk",
                source_ref=ref, path=ref,
                recovery=CoverageRecovery(kind="input_unavailable", reason="sdk_entrypoint_not_found"),
            )],
        )
    decorator_warnings: list[str] = []
    if path.is_dir():
        python_files = [child for child in list_input_directory(path) if child.match("*.py")]
        if not python_files:
            raise InputParseError(f"OpenAI Agents SDK source directory has no Python files: {path}")
        tools: list[Tool] = []
        toolkit_bounds: list[ToolkitScopeBound] = []
        guard_dependencies: list[GuardDependencyEvidence] = []
        for python_file in python_files:
            file_tools, file_bounds, file_guards = _load_python_file(
                python_file, source, base_dir, decorator_warnings
            )
            tools.extend(file_tools)
            toolkit_bounds.extend(file_bounds)
            guard_dependencies.extend(file_guards)
    elif path.suffix.lower() == ".py":
        tools, toolkit_bounds, guard_dependencies = _load_python_file(
            path, source, base_dir, decorator_warnings
        )
        python_files = [path]
    else:
        raise InputParseError(
            f"OpenAI Agents SDK source must be a Python file or directory: {path}"
        )
    (
        binding_warnings,
        binding_observations,
        recovery_evidence,
        imported_tools,
        imported_guards,
    ) = _extract_agent_bindings(tools, python_files, source, base_dir)
    tools = [*tools, *imported_tools]
    guard_dependencies = [*guard_dependencies, *imported_guards]
    return LoadedToolSource(
        source_id=source.id,
        source_type="openai_agents_sdk",
        tools=tools,
        toolkit_bounds=toolkit_bounds,
        binding_observations=binding_observations,
        warnings=[*_toolkit_binding_warnings(toolkit_bounds), *decorator_warnings, *binding_warnings],
        recovery_evidence=recovery_evidence,
        guard_dependencies=guard_dependencies,
    )


def _toolkit_binding_warnings(bounds: list[ToolkitScopeBound]) -> list[str]:
    """Source warnings for toolkit factories whose binding is unreadable.

    An ``unknown`` binding means the constructor's authority-bearing
    argument exists but is not statically traceable — previously that case
    was silently skipped (a fail-open: the factory disappeared from every
    surface). Mirror the ADK dynamic-toolset fix: record a warning so the
    scan routes to review instead of silence. ``config``-bound factories
    stay warning-free — they carry a comparable marker the verify-tier
    config-binding checks own.
    """
    return [
        (
            f"{bound.provider} toolkit constructor {bound.constructor} at "
            f"{bound.source_ref}:{bound.source_line} passes a configuration "
            "that is not statically readable; its effective tool surface "
            "cannot be enumerated or compared. Use a literal configuration "
            "allowlist, bind it from a config file, or declare an explicit "
            "local tool inventory."
        )
        for bound in bounds
        if bound.config_binding == "unknown"
    ]


def _load_python_file(
    path: Path,
    source: ToolSourceConfig,
    base_dir: Path,
    decorator_warnings: list[str],
) -> tuple[list[Tool], list[ToolkitScopeBound], list[GuardDependencyEvidence]]:
    try:
        source_text = load_text_file(path)
        tree = parse_python(source_text, filename=str(path))
    except SyntaxError as exc:
        raise InputParseError(f"Unable to parse OpenAI Agents SDK entrypoint {path}: {exc.msg}") from exc
    except InputParseError as exc:
        message = str(exc).replace(
            "OpenAI Agents SDK Python entrypoint",
            "OpenAI Agents SDK entrypoint",
        )
        raise InputParseError(message) from exc
    ref = display_path(path, base_dir)
    sdk_names = _SdkNames(tree)
    ambiguous: list[ast.expr] = []
    sdk_decorators = _function_tool_decorators(sdk_names, ambiguous=ambiguous)
    decorator_warnings.extend(
        _ambiguous_sdk_decorator(ref, decorator) for decorator in ambiguous
    )
    definitions = [node for node in ast.walk(tree) if _is_function_tool(node, sdk_decorators)]
    tools = [_function_to_tool(node, source, ref, sdk_decorators, sdk_names) for node in definitions]
    source_sha256, source_within_limits = guard_module_metadata(tree, source_text)
    guards = [
        read_guard_dependency(
            tree=tree, source_sha256=source_sha256, source_within_limits=source_within_limits,
            path=path, root=base_dir, tool=tool, definition=node,
        )
        for tool, node in zip(tools, definitions, strict=True)
    ]
    return tools, _detect_toolkit_bounds(tree, ref), guards


def _extract_agent_bindings(
    tools: list[Tool],
    paths: list[Path],
    source: ToolSourceConfig,
    base_dir: Path,
) -> tuple[
    list[str],
    list[AgentBindingObservation],
    list[SourceRecoveryEvidence],
    list[Tool],
    list[GuardDependencyEvidence],
]:
    """Extract exact, local-only ``Agent(..., tools=[...])`` wiring.

    This intentionally resolves only literal lists, names bound to literal
    lists, local function tools, and names or ``module.function`` references
    that repository-local imports lead to a ``@function_tool`` definition
    (#864). Dynamic expressions are preserved as partial evidence instead of
    being guessed, and an import that does not reach a definition inside the
    read scope is named with its reason. The last two return values are the
    function tools those imports reached outside the files this source reads,
    and their guard evidence.
    """

    warnings: list[str] = []
    observations: list[AgentBindingObservation] = []
    recovery_evidence: list[SourceRecoveryEvidence] = []
    tool_by_name = {tool.name: tool for tool in tools}
    tool_by_name.update(
        {
            symbol: tool
            for tool in tools
            if isinstance((symbol := tool.annotations.get("python_symbol")), str)
        }
    )
    imports = _ImportedTools(tools, source, base_dir)
    # What reading one file's lists learns about a module it imports serves
    # every other file of this load (#909 review).
    list_cache = ListCache()
    builder_calls = BuilderCalls(imports.resolver)
    # Tools bound as objects, read only for ``diff --application`` (#910).
    object_rule = object_bindings_rule()
    objects_reader = ObjectTools(SDK, imports.resolver, object_rule) if object_rule is not None else None
    module_sdk_names: dict[int, _SdkNames] = {}

    def module_agent_reads(home: PythonModule, call: ast.Call, keyword: str | None) -> bool:
        names = module_sdk_names.get(id(home.tree))
        if names is None:
            names = module_sdk_names[id(home.tree)] = _SdkNames(home.tree)
        return (
            _agent_reads(names, builder_calls.scopes(home), home.bindings, call, keyword)
            and (not _denotes_agent(names, call)
                 or builder_calls.constructor_issue(home, call) is None)
        )

    for path in paths:
        text = load_text_file(path)
        tree = parse_python_file(path, label="OpenAI Agents SDK")
        source_ref = display_path(path, base_dir)
        module = imports.resolver.entry(path, tree, text)
        if module is not None:
            tree = module.tree
        sdk_names = _SdkNames(tree)
        scopes = ScopeIndex(tree)
        import_aliases: dict[str, str] = {}
        # The call an assignment binds to a plain name: that name is the
        # agent's identity, as it always has been. Any other construction —
        # ``return Agent(...)``, ``self.agent = Agent(...)``, an agent inline in
        # a list — is identified by its literal ``name`` (#876), or by a unique
        # qualified source label when the name is computed (#912). A variable name
        # assigned in more than one function (two builders' local ``agent``) is
        # no identity at all, so those agents take their literal or source label;
        # anywhere else a rename or a move between scopes keeps the identity
        # it had (#876 review).
        assigned: dict[int, str] = {}
        variable_scopes: dict[str, set[int]] = {}
        function_local: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    import_aliases[alias.asname or alias.name] = alias.name
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                target = _assignment_target(node)
                if target and isinstance(node.value, ast.Call):
                    assigned[id(node.value)] = target
                    enclosing = _enclosing_scope(scopes, node)
                    variable_scopes.setdefault(target, set()).add(id(enclosing))
                    if enclosing is not None:
                        function_local.add(id(node.value))
        shared = {name for name, found in variable_scopes.items() if len(found) > 1}
        fallback_identities: dict[int, str] = {}

        def identity_of(
            call: ast.Call,
            assigned: dict[int, str] = assigned,
            function_local: set[int] = function_local,
            shared: set[str] = shared,
            fallback_identities: dict[int, str] = fallback_identities,
        ) -> str | None:
            target, literal = assigned.get(id(call)), _literal_agent_name(call)
            if target in shared and id(call) in function_local:
                return literal or fallback_identities.get(id(call))
            return target or literal or fallback_identities.get(id(call))
        sdk_calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and _denotes_agent(sdk_names, node)]
        lookup = _bindings_at(scopes, module.bindings if module is not None else _module_bindings(tree)[0])

        def receiver_call(receiver: ast.Name, lookup=lookup) -> ast.Call | None:
            found = lookup(receiver.id, receiver)
            value = getattr(found[0][1], "value", None) if len(found) == 1 else None
            return value if isinstance(value, ast.Call) else None

        clone_plans = {
            id(call): plan for call in ast.walk(tree)
            if object_rule is not None and isinstance(call, ast.Call) and is_clone(call)
            if (plan := clone_plan(call, receiver_call, lambda owner, names=sdk_names: _denotes_agent(names, owner))) is not None
        }
        clone_calls = [call for call in ast.walk(tree) if id(call) in clone_plans]
        clone_labels, clone_refusals = construction_identities(
            clone_calls, scopes, source_ref, set(),
        )
        clone_identities: dict[int, str] = {}
        for call in clone_calls:
            plan = clone_plans[id(call)]
            source_identity = identity_of(plan.root)
            label = clone_labels.get(id(call))
            if _literal_agent_name(call) is not None:
                clone_identities[id(call)] = _literal_agent_name(call)
            elif source_identity is not None and label is not None:
                clone_identities[id(call)] = f"{source_identity} clone at {label}"
        unnamed = [call for call in sdk_calls if identity_of(call) is None]
        recovered, identity_refusals = construction_identities(
            unnamed, scopes, source_ref,
            {identity for call in sdk_calls if (identity := identity_of(call)) is not None},
        )
        fallback_identities.update(recovered)
        for call in clone_calls:
            plan = clone_plans[id(call)]
            if id(call) not in clone_identities and id(call) in clone_labels and identity_of(plan.root) is not None:
                clone_identities[id(call)] = f"{identity_of(plan.root)} clone at {clone_labels[id(call)]}"
        direct_identity_of = identity_of

        def identity_of(call: ast.Call, direct=direct_identity_of, clones=clone_identities, plans=clone_plans) -> str | None:
            return clones.get(id(call)) if id(call) in plans else direct(call)

        def field(call: ast.Call, name: str, plans=clone_plans) -> ast.AST | None:
            return plans[id(call)].fields.get(name) if id(call) in plans else _keyword(call, name)
        module_bindings = module.bindings if module is not None else _module_bindings(tree)[0]
        #: Every agent identity this file constructs: a handoff from another
        #: module's list spelled the same would be read as this file's agent.
        local_identities = {
            identity
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and _denotes_agent(sdk_names, node)
            for identity in (identity_of(node),)
            if identity is not None
        }
        lists = ListExpressions(
            ref=source_ref,
            tree=tree,
            scopes=scopes,
            bindings=module_bindings,
            module=module,
            resolver=imports.resolver if module is not None else None,
            agent_reads=lambda call, keyword, sdk_names=sdk_names, scopes=scopes, module_bindings=module_bindings, module=module: module is not None and _agent_reads(
                sdk_names, scopes, module_bindings, call, keyword
            ) and (not _denotes_agent(sdk_names, call)
                   or builder_calls.constructor_issue(module, call) is None),
            cache=list_cache if module is not None else None,
            builder_calls=builder_calls,
            module_agent_reads=module_agent_reads,
        )
        subclasses = _agent_subclasses(tree, sdk_names)
        values = _AgentValues(tree, scopes, module_bindings, sdk_names, subclasses)
        #: ``list binding -> identities`` of agents constructed with that list.
        list_holders: dict[object, set[str]] = {}
        copies: list[ast.Call] = []
        if clone_plans:
            # The SDK shallow copy retains the actual omitted list object,
            # including a constructor literal that has no bound list name.
            def shared_clone_lists(
                expression: ast.AST | None, seen: frozenset[int] = frozenset(), *,
                lookup=lookup, sdk_names=sdk_names, clone_plans=clone_plans,
            ) -> set[object]:
                if expression is None or id(expression) in seen or len(seen) >= 32:
                    return set()
                seen = seen | {id(expression)}
                if isinstance(expression, ast.List):
                    return {("clone_list", id(expression))}
                if isinstance(expression, ast.Name):
                    found = lookup(expression.id, expression)
                    value = getattr(found[0][1], "value", None) if len(found) == 1 else None
                    return shared_clone_lists(value, seen)
                if (isinstance(expression, ast.Attribute) and expression.attr in {"tools", "handoffs", "mcp_servers"}
                        and isinstance(expression.value, ast.Name)):
                    owner = receiver_call(expression.value)
                    if owner is not None and (_denotes_agent(sdk_names, owner) or id(owner) in clone_plans):
                        return shared_clone_lists(field(owner, expression.attr), seen)
                if isinstance(expression, ast.IfExp | ast.BoolOp):
                    members = (expression.body, expression.orelse) if isinstance(expression, ast.IfExp) else expression.values
                    return set().union(*(shared_clone_lists(member, seen) for member in members))
                return set()

            for holder in (*sdk_calls, *clone_calls):
                identity = identity_of(holder)
                if identity is not None:
                    for role in ("tools", "handoffs", "mcp_servers"):
                        expression = field(holder, role)
                        for shared in shared_clone_lists(expression):
                            list_holders.setdefault(shared, set()).add(identity)

        def unread(reason: str, pointer: str, kind: str, path: str = source_ref) -> None:
            # A construction the reader saw but cannot establish is a named
            # limit on this file, never silence: an unobserved agent must not
            # let the comparison read as complete (#876).
            warnings.append(reason)
            recovery_evidence.append(SourceRecoveryEvidence(
                warning=reason, source_id=source.id, source_type="openai_agents_sdk",
                source_ref=pointer, path=path,
                recovery=CoverageRecovery(kind="unresolved", reason=kind),
            ))

        def unread_agent(
            call: ast.Call,
            reason: str,
            kind: str,
            file_observations: list[AgentBindingObservation],
            source_ref: str = source_ref,
            identity_of: Callable[[ast.Call], str | None] = identity_of,
            unread: Callable[..., None] = unread,
            values: _AgentValues = values,
        ) -> None:
            # An agent whose capabilities the reader cannot read is still an
            # agent: a named limit on *it*, so other agents' rows stand.
            pointer = f"{source_ref}:{call.lineno}"
            identity = identity_of(call)
            if identity is None:
                unread(reason, pointer, kind)
                return
            values.constructed[id(call)] = identity
            warnings.append(reason)
            file_observations.append(
                AgentBindingObservation(
                    agent=identity,
                    source_id=source.id,
                    source=source_ref,
                    source_pointer=pointer,
                    tools_complete=False,
                    handoffs_complete=False,
                    issues=[reason],
                )
            )

        file_observations: list[AgentBindingObservation] = []
        construction_sites = [
            (node, context)
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            for context in (
                builder_calls.contexts(module, node)
                if module is not None and _denotes_agent(sdk_names, node)
                else (ConstructionContext(),)
            )
        ]
        for node, context in construction_sites:
            pointer = f"{source_ref}:{node.lineno}"
            if id(node) not in clone_plans and _copy_shape(node) is not None:
                # Whether the receiver is an agent is known only once every
                # construction in the file has been read.
                copies.append(node)
                continue
            func = node.func.value if isinstance(node.func, ast.Subscript) else node.func
            if isinstance(func, ast.Name) and func.id in subclasses:
                unread_agent(
                    node,
                    f"OpenAI Agents SDK agent at {pointer} is built from the subclass "
                    f"{func.id!r} (line {subclasses[func.id]}), whose constructor this "
                    "reader does not read.",
                    "sdk_agent_subclass_unread",
                    file_observations,
                )
                continue
            if not _denotes_agent(sdk_names, node) and id(node) not in clone_plans:
                continue
            call = node
            target = identity_of(call)
            if target is None:
                unread(
                    clone_refusals.get(id(call)) or identity_refusals.get(id(call)) or (
                        f"OpenAI Agents SDK agent constructed at {pointer} has no literal "
                        "name, so it cannot be identified; its tools are not read."
                    ),
                    pointer,
                    "sdk_agent_identity_unresolved",
                )
                continue
            values.constructed[id(call)] = target
            # The list objects this agent may hold: an in-place change through
            # any agent sharing one reaches this one too.
            for shared in shared_lists(
                scopes,
                module_bindings,
                [value for value in (field(call, "tools"), field(call, "handoffs")) if value is not None],
            ):
                list_holders.setdefault(shared, set()).add(target)
            opaque = _opaque_arguments(call)
            if opaque is not None:
                reason = (
                    f"OpenAI Agents SDK agent {target!r} at {pointer} is constructed with "
                    f"{opaque}, so its tools and handoffs are not read."
                )
                warnings.append(reason)
                file_observations.append(
                    AgentBindingObservation(
                        agent=target, source_id=source.id, source=source_ref,
                        source_pointer=pointer, tools_complete=False,
                        handoffs_complete=False, issues=[reason],
                    )
                )
                continue
            tools_expr = field(call, "tools")
            listed = lists.resolve(tools_expr, invocation=context.invocation)
            filtered_name = literal_name_filter(tools_expr) if id(call) in clone_plans else None
            if filtered_name is not None:
                condition = f"the filter `{ast.unparse(tools_expr.generators[0].ifs[0])}` keeps it"
                listed = replace(listed, members=tuple(
                    replace(member, conditions=tuple(item for item in member.conditions if item != condition))
                    for member in listed.members
                ))
            issues: list[str] = list(context.limits)
            warnings.extend(context.limits)
            tools_complete = not context.limits
            constructor_changed = lists.constructor_changed(call, context.invocation)
            constructor_context = lists.constructor_refusal_context(call, context.invocation)
            constructor_issue = builder_calls.constructor_issue(module, call) if module is not None and id(call) not in clone_plans else None
            if id(call) in clone_plans and not lists.clone_fields_unchanged(clone_plans[id(call)]):
                constructor_issue = "the clone's source, method, inherited field or retained handle is not established"
            if constructor_issue is None and constructor_changed:
                constructor_issue = "its builder's constructor or imports may change its capability lists"
                if constructor_context:
                    constructor_issue += ". Additional constructor refusal context: " + "; ".join(constructor_context)
            if constructor_issue is None and lists.constructor_namespace_changed():
                constructor_issue = lists.constructor_namespace_issue or "an agent handle may change or hand on a tool carrying the constructor namespace"
            constructor_issues = {}
            if constructor_issue is not None:
                reason = f"OpenAI Agents SDK agent {target!r} at {pointer}: its constructor identity is not established: {constructor_issue}."
                constructor_issues[pointer] = reason
                issues.append(reason)
                warnings.append(reason)
                tools_complete = False
            if lists.construction_changed(context.invocation, "tools") or lists.construction_changed(context.invocation, "mcp_servers"):
                reason = f"OpenAI Agents SDK agent {target!r}: the caller's returned agent handle may change its tools or MCP servers."
                issues.append(reason)
                warnings.append(reason)
                tools_complete = False
            names: list[str] = []
            locators: dict[str, str] = {}
            tool_issues: dict[str, str] = {}
            #: What each of those reasons doubts (#1146).
            tool_issue_doubts: dict[str, list[str]] = {}
            tool_sites: dict[str, list[str]] = {}
            when = Conditions()
            #: ``name -> payload`` of the tools this agent binds as objects (#910).
            objects: dict[str, dict[str, Any]] = {}
            slots: dict[str, int] = {}
            if listed.unresolved:
                reason = unread_list_reason("OpenAI Agents SDK", target, pointer, listed)
                warnings.append(reason)
                issues.append(reason)
                recovery_evidence.append(SourceRecoveryEvidence(
                    warning=reason, source_id=source.id, source_type="openai_agents_sdk",
                    source_ref=pointer, path=source_ref,
                    recovery=CoverageRecovery(kind="unresolved", reason="sdk_tools_expression_unresolved"),
                ))
                tools_complete = False
            # A refused constructor does not erase the source initializer.
            # Retain its readable members only as candidates, with the same
            # refusal attached to each tool. No ownership proof is relaxed.
            candidates = (
                tool_list_candidates(tools_expr, module, imports.resolver)
                if listed.unresolved and constructor_issue is not None else ()
            )
            if context.invocation is not None:
                for condition in context.invocation.conditions:
                    candidates = tuple(
                        replace(member, conditions=tuple(dict.fromkeys((condition, *member.conditions))))
                        for member in candidates
                    )
            resolved_nodes = {id(member.expr) for member in listed.members}
            candidates = tuple(member for member in candidates if id(member.expr) not in resolved_nodes)
            candidate_nodes = {id(member.expr) for member in candidates}
            # Two different definitions under one tool name: the model
            # sees one name for both, so neither is bound (#879 review).
            duplicated: set[str] = set()
            first_location: dict[str, str] = {}

            def note_sites(
                name: str,
                invocation: Invocation | None,
                *,
                pointer: str = pointer,
                context: ConstructionContext = context,
                tool_sites: dict[str, list[str]] = tool_sites,
            ) -> None:
                # Where the binding is made: the construction, its caller's
                # sites and the returned list's factory call (#964).
                if context.invocation is None and invocation is None:
                    return
                locations = tool_sites.setdefault(name, [])
                for location in (
                    pointer,
                    *(context.invocation.locations if context.invocation else ()),
                    *(invocation.locations if invocation else ()),
                ):
                    if location not in locations:
                        locations.append(location)

            def bind_object(
                found: ObjectBinding,
                conditions: tuple[str, ...],
                invocation: Invocation | None = None,
                *,
                target: str = target,
                pointer: str = pointer,
                objects: dict[str, dict[str, Any]] = objects,
                slots: dict[str, int] = slots,
                names: list[str] = names,
                locators: dict[str, str] = locators,
                tool_issues: dict[str, str] = tool_issues,
                tool_issue_doubts: dict[str, list[str]] = tool_issue_doubts,
                duplicated: set[str] = duplicated,
                issues: list[str] = issues,
                when: Conditions = when,
            ) -> bool:
                # An anonymous server is numbered by its place in the list.
                name = found.name
                if name is None:
                    kind = str(found.identity.get("class"))
                    slots[kind] = slots.get(kind, 0) + 1
                    name = f"{kind}#{slots[kind]}"
                if name in duplicated:
                    return True
                payload = found.payload()
                held = objects.get(name)
                if (held is not None and held["identity"] != payload["identity"]) or name in names:
                    reason = (
                        f"OpenAI Agents SDK agent {target!r} at {pointer} binds two different "
                        f"tools named {name!r}; the model sees one tool name for both, so "
                        "neither is resolved."
                    )
                    warnings.append(reason)
                    issues.append(reason)
                    duplicated.add(name)
                    objects.pop(name, None)
                    names[:] = [item for item in names if item != name]
                    locators.pop(name, None)
                    tool_issues.pop(name, None)
                    tool_issue_doubts.pop(name, None)
                    return False
                objects[name] = payload
                note_sites(name, invocation)
                when.add(name, conditions)
                return True

            for member in (*listed.members, *candidates):
                element = member.expr
                home = member.module if member.module is not None else module
                object_found = (
                    objects_reader.recognize(element, home)
                    if objects_reader is not None and home is not None
                    else None
                )
                if isinstance(object_found, ObjectBinding):
                    if id(member.expr) in candidate_nodes:
                        continue  # This initializer fallback covers function references only.
                    if filtered_name is not None:
                        reason = "The clone filter cannot establish this object tool's runtime name; its display name is not that proof."
                        tools_complete = False
                        issues.append(reason)
                        warnings.append(reason)
                        if object_found.name is not None:
                            tool_issues[object_found.name] = reason
                            tool_issue_doubts[object_found.name] = [DOUBT_DEFINITION_IDENTITY]
                    if not bind_object(object_found, member.conditions, member.invocation):
                        tools_complete = False
                    continue
                if isinstance(object_found, Unread):
                    reason = (
                        f"OpenAI Agents SDK agent {target!r} at {pointer} binds a tool object "
                        f"that is not read: {object_found.reason}."
                    )
                    warnings.append(reason)
                    issues.append(reason)
                    tools_complete = False
                    continue
                reference = reference_spelling(element)
                #: Every caveat of the resolution is an import-search one (#1146).
                search_only = False
                if isinstance(object_found, WrappedFunction):
                    # ``function_tool(f)``: the function it wraps, read as a
                    # decorated one is (#910).
                    tool, detail = imports.wrapped_tool(object_found), None
                    reference = reference or tool.name
                elif reference is None:
                    reason = (
                        f"OpenAI Agents SDK agent {target!r} at {pointer} binds the tool "
                        f"expression `{source_text(element)}`, which is not a reference this "
                        "reader resolves."
                    )
                    warnings.append(reason)
                    issues.append(reason)
                    recovery_evidence.append(SourceRecoveryEvidence(
                        warning=reason, source_id=source.id, source_type="openai_agents_sdk",
                        source_ref=pointer, path=source_ref,
                        recovery=CoverageRecovery(kind="unresolved", reason="sdk_tools_expression_unresolved"),
                    ))
                    tools_complete = False
                    continue
                elif member.module is not None:
                    # A member of a list another module builds: its names are
                    # that module's (#909).
                    resolution = builder_calls.resolve(member.module, element)
                    if resolution.definition is not None and resolution.definition not in resolution.module.tree.body:
                        tool, detail = None, (
                            f"the caller-local tool at {resolution.module.ref}:{resolution.definition.lineno} "
                            "has an enclosing closure, which this increment does not follow"
                        )
                    else:
                        tool, detail = imports.tool_from_resolution(resolution)
                        search_only = resolution.search_only
                else:
                    head = reference.split(".", 1)[0]
                    # Read where the reference is written: a module-level
                    # list's names are the module's, whatever the agent's
                    # enclosing function binds (#879 review).
                    found = scopes.enclosing_bindings(element, head)
                    local = found[0] if found else None
                    statement = scopes.statement_of(local) if local is not None else None
                    if len(found) > 1:
                        tool, detail = None, local_binding_detail(
                            source_ref, head, local, rebound=True
                        )
                    elif (
                        isinstance(local, ast.alias)
                        and module is not None
                        and isinstance(statement, ast.Import | ast.ImportFrom)
                    ):
                        # The builder's own import is the binding its agent
                        # receives: followed like a module-level one.
                        resolution = imports.resolver.resolve_local_import(
                            module, statement, local, reference
                        )
                        tool, detail = imports.tool_from_resolution(resolution)
                        search_only = resolution.search_only
                    elif isinstance(local, ast.FunctionDef | ast.AsyncFunctionDef):
                        # A nested ``@function_tool`` in the building function.
                        tool = imports.by_location.get(f"{source_ref}:{local.lineno}")
                        detail = (
                            None
                            if tool is not None
                            else f"it is the nested function {local.name!r} at "
                            f"{source_ref}:{local.lineno}, which is not decorated with "
                            "the SDK's @function_tool"
                        )
                    elif local is not None:
                        # The function binds the name itself — a local import,
                        # a parameter — so the module's binding is not the one
                        # this agent receives.
                        tool, detail = None, local_binding_detail(source_ref, head, local)
                    else:
                        tool, detail, search_only = imports.tool_for(
                            reference, module, source_ref, tool_by_name, import_aliases
                        )
                if tool is None:
                    reason = (
                        f"OpenAI Agents SDK agent {target!r} at {pointer} binds "
                        f"unresolved tool {reference!r}"
                        + (f": {detail}." if detail else ".")
                    )
                    warnings.append(reason)
                    issues.append(reason)
                    tools_complete = False
                    if member.module is None:
                        names.append(import_aliases.get(reference, reference))
                        when.add(names[-1], member.conditions)
                        # Bound by name only: a same-named definition is a
                        # guess at which one is bound, as the Google ADK
                        # reader records it (#879 review, #1146).
                        tool_issues[names[-1]] = reason
                        tool_issue_doubts[names[-1]] = [DOUBT_DEFINITION_IDENTITY]
                    continue
                if filtered_name is not None and tool.name != filtered_name:
                    continue
                locator = f"{tool.source_ref}#{tool.name}" if tool.source_ref else None
                if tool.name in duplicated:
                    continue
                bound = locators.get(tool.name)
                if tool.name in objects:
                    # A function and an object under one tool name (#910).
                    bound = f"object:{tool.name}"
                if bound is not None and locator is not None and bound != locator:
                    reason = (
                        f"OpenAI Agents SDK agent {target!r} at {pointer} binds two "
                        f"different functions named {tool.name!r} "
                        f"({first_location.get(tool.name, bound.split('#', 1)[0])} and "
                        f"{tool.source_location}); the model sees one tool name for "
                        "both, so neither is resolved."
                    )
                    warnings.append(reason)
                    issues.append(reason)
                    tools_complete = False
                    duplicated.add(tool.name)
                    names[:] = [name for name in names if name != tool.name]
                    locators.pop(tool.name, None)
                    tool_issues.pop(tool.name, None)
                    tool_issue_doubts.pop(tool.name, None)
                    objects.pop(tool.name, None)
                    continue
                names.append(tool.name)
                note_sites(tool.name, member.invocation)
                when.add(tool.name, member.conditions)
                if locator is not None:
                    locators[tool.name] = locator
                    first_location.setdefault(tool.name, tool.source_location or locator)
                if detail:
                    # Named, never established: code that runs first is
                    # not read (#879 review).
                    reason = (
                        f"OpenAI Agents SDK agent {target!r} at {pointer} binds "
                        f"{tool.name!r} ({tool.source_location}), but {detail}; the "
                        "definition read for it is not established as the one bound."
                    )
                    warnings.append(reason)
                    tool_issues[tool.name] = reason
                    # Only which file an import search reaches is a
                    # whole-program doubt; any other caveat doubts the
                    # definition read (#1146).
                    tool_issue_doubts[tool.name] = [
                        DOUBT_IMPORT_SEARCH if search_only else DOUBT_DEFINITION_IDENTITY
                    ]
                if id(member.expr) in candidate_nodes:
                    reason = (
                        f"The source initializer names {tool.name!r}, but its binding is not established: "
                        f"{constructor_issue}; {unread_list_reason('OpenAI Agents SDK', target, pointer, listed)}"
                    )
                    tool_issue_doubts.update(joined_doubts(tool_issues, tool_issue_doubts, (tool.name,), DOUBT_CONSTRUCTION))
                    # Machinery that can rebind this name in the agent's
                    # module doubts the definition too (#1146 review).
                    tool_issue_doubts.update(joined_doubts(
                        tool_issues, tool_issue_doubts,
                        rebound_names(constructor_issue, module.ref if module is not None else None, (tool.name,)),
                        DOUBT_DEFINITION_IDENTITY,
                    ))
                    tool_issues[tool.name] = "; ".join(filter(None, (tool_issues.get(tool.name), reason)))
            handoff_list = lists.resolve(field(call, "handoffs"), invocation=context.invocation)
            handoffs_complete = not context.limits and constructor_issue is None
            if lists.construction_changed(context.invocation, "handoffs"):
                reason = f"OpenAI Agents SDK agent {target!r}: the caller's returned agent handle may change its handoffs."
                issues.append(reason)
                warnings.append(reason)
                handoffs_complete = False
            handoff_names: list[str] = []
            #: ``name -> why`` for a handoff target named on a guess (#1146 review).
            handoff_issues: dict[str, str] = {}
            handoff_when = Conditions()
            if handoff_list.unresolved:
                reason = (
                    f"OpenAI Agents SDK agent {target!r} has dynamic handoffs at {pointer}. "
                    f"Not read: {unread_parts(handoff_list)}."
                )
                warnings.append(reason)
                issues.append(reason)
                handoffs_complete = False
            for member in handoff_list.members:
                if context.invocation is not None and member.module is not None:
                    handoffs_complete = False
                    reason = f"OpenAI Agents SDK agent {target!r} has a caller-supplied handoff target in {member.module.ref} whose construction surface is not read by this increment."
                    issues.append(reason)
                    warnings.append(reason)
                    continue
                identity, why_not = _handoff_identity(
                    member,
                    scopes=scopes,
                    aliases=import_aliases,
                    identity_of=identity_of,
                    sdk_names=sdk_names,
                    resolver=imports.resolver if module is not None else None,
                    local_identities=local_identities,
                    module_bindings=module_bindings,
                )
                if identity is None:
                    reason = (
                        f"OpenAI Agents SDK agent {target!r} at {pointer} hands off to "
                        f"`{source_text(member.expr)}`, which is not resolved to an agent: {why_not}."
                    )
                    warnings.append(reason)
                    issues.append(reason)
                    handoffs_complete = False
                    # A refused identity still names this source's possible
                    # edge. Keep only an actual local Name from the same
                    # captured module; this never makes its identity complete.
                    if module is not None and member.module is module and isinstance(member.expr, ast.Name):
                        handoff_names.append(member.expr.id)
                        handoff_when.add(member.expr.id, member.conditions)
                        # Which agent it is was refused: a doubt about this
                        # handoff's target, not only its list (#1146 review).
                        handoff_issues[member.expr.id] = reason
                    continue
                if why_not:
                    reason = (
                        f"OpenAI Agents SDK agent {target!r} at {pointer} hands off to "
                        f"`{source_text(member.expr)}`, but {why_not}; the agent named for it is not "
                        "established as the one handed off to."
                    )
                    # For the comparison only: ``scan`` reads the edge as it did.
                    handoff_issues[identity] = reason
                handoff_names.append(identity)
                handoff_when.add(identity, member.conditions)
            if objects_reader is not None and module is None and field(call, "mcp_servers") is not None:
                reason = (
                    f"OpenAI Agents SDK agent {target!r} at {pointer} has MCP servers this "
                    "reader does not read outside the selected scope."
                )
                warnings.append(reason)
                issues.append(reason)
                tools_complete = False
            if objects_reader is not None and module is not None:
                # ``mcp_servers=[...]``: each server is a binding of the agent's
                # (#910). Read only for the comparison; ``scan`` does not read
                # the keyword.
                servers = lists.resolve(field(call, "mcp_servers"), invocation=context.invocation)
                if servers.unresolved:
                    reason = (
                        f"OpenAI Agents SDK agent {target!r} at {pointer} has MCP servers it reads "
                        f"only in part. Not read: {unread_parts(servers)}."
                    )
                    warnings.append(reason)
                    issues.append(reason)
                    tools_complete = False
                for member in servers.members:
                    home = member.module if member.module is not None else module
                    server = objects_reader.recognize(member.expr, home)
                    if isinstance(server, ObjectBinding) and server.identity.get("kind") == "mcp_server":
                        if not bind_object(server, member.conditions, member.invocation):
                            tools_complete = False
                        continue
                    spelled = reference_spelling(member.expr)
                    reason = (
                        f"OpenAI Agents SDK agent {target!r} at {pointer} binds the MCP server "
                        + (f"`{spelled}`" if spelled else f"at {home.ref}:{member.expr.lineno}")
                        + ", which is not one this reader identifies"
                        + (f": {server.reason}." if isinstance(server, Unread) else ".")
                    )
                    warnings.append(reason)
                    issues.append(reason)
                    tools_complete = False
            if constructor_issue is not None:
                # Every binding of an agent whose constructor is not proved,
                # a tool bound as an object included (#910, #964).
                tool_issue_doubts.update(joined_doubts(tool_issues, tool_issue_doubts, (*names, *objects), DOUBT_CONSTRUCTION))
                # A wildcard import, reflective namespace access or
                # exec-style machinery in the agent's own module, or a module
                # it imports a tool's name from that is not read, can rebind
                # that name too: a doubt about the definition (#1146 review).
                tool_issue_doubts.update(joined_doubts(
                    tool_issues, tool_issue_doubts,
                    rebound_names(constructor_issue, module.ref if module is not None else None, (*names, *objects)),
                    DOUBT_DEFINITION_IDENTITY,
                ))
                tool_issues.update({name: "; ".join(filter(None, [tool_issues.get(name),
                                   f"the constructor identity is not established: {constructor_issue}"]))
                                    for name in (*names, *objects)})
            tool_conditions = when.only_when(duplicated)
            settings: dict[str, str] = {}
            settings_issues: list[str] = []
            if id(call) in clone_plans and constructor_issue is None:
                if clone_plans[id(call)].settings_unread:
                    settings_issues.append("A model override may change inherited model settings; that SDK decision was not read.")
                behavior = field(call, "tool_use_behavior")
                if isinstance(behavior, ast.Constant) and behavior.value in {"run_llm_again", "stop_on_first_tool"}:
                    settings["tool_use_behavior"] = behavior.value
                elif behavior is not None:
                    settings_issues.append("The clone's tool_use_behavior setting is outside the recognized literal values.")
                model_settings = field(call, "model_settings")
                if (isinstance(model_settings, ast.Call)
                        and sdk_names.denotes(dotted_name(model_settings.func), model_settings, "ModelSettings", {"ModelSettings"})):
                    choice = _keyword(model_settings, "tool_choice")
                    if isinstance(choice, ast.Constant) and choice.value in {"required", "none", "auto"}:
                        settings["tool_choice"] = choice.value
                if model_settings is not None and "tool_choice" not in settings:
                    settings_issues.append("The clone's model settings do not supply a recognized inline SDK tool_choice literal.")
            file_observations.append(
                AgentBindingObservation(
                    agent=target,
                    source_id=source.id,
                    source=source_ref,
                    source_pointer=pointer,
                    tool_names=names,
                    object_bindings=objects,
                    tool_locators=locators,
                    tool_issues=tool_issues,
                    tool_issue_doubts={name: kinds for name, kinds in tool_issue_doubts.items() if name in tool_issues},
                    tool_conditions=tool_conditions,
                    tool_sites={name: locations for name, locations in tool_sites.items() if name in locators or name in objects},
                    handoff_names=handoff_names,
                    handoff_issues=handoff_issues,
                    handoff_sites={name: list(dict.fromkeys((pointer, *context.invocation.locations)))
                                   for name in handoff_names} if context.invocation else {},
                    handoff_conditions=handoff_when.only_when(),
                    tools_complete=tools_complete,
                    handoffs_complete=handoffs_complete,
                    issues=issues,
                    constructor_issues=constructor_issues,
                    # A cause that can rebind any name in this agent's module (#1147 review).
                    constructor_rebinds_any=rebinds_every_name(constructor_issue, module.ref if module is not None else None),
                    # The builders whose parameters supply its lists, and the
                    # calls that did (#1148).
                    supplying_builders=list(context.invocation.builders) if context.invocation else [],
                    supplying_calls=list(context.invocation.locations) if context.invocation else [],
                    agent_settings=settings,
                    agent_settings_issues=settings_issues,
                    source_construction_labels=[label] if id(call) in clone_plans
                    and (label := source_construction_label(call, scopes, source_ref)) is not None else [],
                )
            )
        for node in copies:
            clone_of = _capability_rebinding_copy(
                node, lambda receiver, node=node, values=values: values.is_agent(receiver, node)
            )
            if clone_of is None:
                continue
            pointer = f"{source_ref}:{node.lineno}"
            unread_agent(
                node,
                f"OpenAI Agents SDK agent copy at {pointer} ({clone_of}) is not read: "
                "it passes its own tools, handoffs or MCP servers.",
                "sdk_agent_clone_unread",
                file_observations,
            )
        # A change to an agent's tools, handoffs or MCP servers after it is
        # constructed — ``agent.tools.append(x)``, ``self.agent.tools = [...]``,
        # ``setattr(agent, "tools", ...)``, a handle ``t = agent.tools`` — is a
        # limit on the agent the changed value is, read in the scope of the
        # change. A value the reader cannot identify is a limit on the file;
        # one it can prove is not an agent is nothing (#876 review).
        unattributed = False
        limited: set[str] = set()
        for receiver, site in _capability_changes(tree, scopes=scopes, escapes=object_rule is not None):
            owner = values.owner(receiver, site)
            # One limit per agent, and one for the file: the first site names it.
            if owner is None or (owner is True and unattributed) or owner in limited:
                continue
            if isinstance(owner, str):
                limited.add(owner)
            pointer = f"{source_ref}:{site.lineno}"
            if owner is True:
                unattributed = True
                unread(
                    f"OpenAI Agents SDK tools, handoffs or MCP servers are changed at "
                    f"{pointer} on a value this reader cannot identify; the agents "
                    f"constructed in {source_ref} are not established.",
                    pointer,
                    "sdk_capability_change_unattributed",
                )
                continue
            reason = (
                f"OpenAI Agents SDK agent {owner!r} has its tools, handoffs or MCP "
                f"servers changed after construction at {pointer}, which this reader "
                "does not follow."
            )
            warnings.append(reason)
            # Changed in place (not re-assigned): every agent built from the same
            # list object holds the change too (#876 review).
            reached = {owner}
            if not _reassigns(site):
                for holders in list_holders.values():
                    if owner in holders:
                        reached |= holders
            for observation in file_observations:
                if observation.agent in reached:
                    observation.tools_complete = False
                    observation.handoffs_complete = False
                    if reason not in observation.issues:
                        observation.issues.append(reason)
        # One identity constructed twice in a file — ``if premium: return
        # Agent(name="Quote", ...)`` / ``else: return Agent(name="Quote", ...)``
        # — is merged by the binding graph into one agent. Its tools cannot be
        # attributed to either construction, so the agent is incomplete rather
        # than silently the union of both (#876 review). Constructions that
        # bind exactly the same tools and handoffs are the same agent either way.
        sites: dict[str, list[str]] = {}
        shapes: dict[str, set[tuple[object, ...]]] = {}
        for observation in file_observations:
            sites.setdefault(observation.agent, []).append(observation.source_pointer or source_ref)
            shapes.setdefault(observation.agent, set()).add(
                (
                    tuple(observation.tool_names),
                    tuple(sorted(observation.tool_locators.items())),
                    tuple(observation.handoff_names),
                    tuple(
                        sorted(
                            (name, json.dumps(payload["identity"], sort_keys=True))
                            for name, payload in observation.object_bindings.items()
                        )
                    ),
                    tuple(sorted((k, tuple(v)) for k, v in observation.tool_conditions.items())),
                    tuple(
                        sorted((k, tuple(v)) for k, v in observation.handoff_conditions.items())
                    ),
                    tuple(sorted(observation.agent_settings.items())),
                    tuple(observation.agent_settings_issues),
                    observation.tools_complete,
                    observation.handoffs_complete,
                    tuple(observation.issues),
                )
            )
        for identity, pointers in sites.items():
            if len(pointers) < 2:
                continue
            if len(shapes[identity]) == 1 and not next(iter(shapes[identity]))[-1]:
                # The same agent either way: one observation, not two that the
                # comparison would read as an ambiguous identity.
                first = next(o for o in file_observations if o.agent == identity)
                for other in file_observations:
                    if other.agent == identity:
                        first.source_construction_labels = list(dict.fromkeys(
                            (*first.source_construction_labels, *other.source_construction_labels)
                        ))
                        for name, locations in other.tool_sites.items():
                            first.tool_sites[name] = list(dict.fromkeys((*first.tool_sites.get(name, []), *locations)))
                        for name, locations in other.handoff_sites.items():
                            first.handoff_sites[name] = list(dict.fromkeys((*first.handoff_sites.get(name, []), *locations)))
                file_observations = [
                    o for o in file_observations if o.agent != identity or o is first
                ]
                continue
            caller_locations = list(dict.fromkeys(
                location for observation in file_observations if observation.agent == identity
                for locations in (*observation.tool_sites.values(), *observation.handoff_sites.values())
                for location in locations
            ))
            reason = (
                f"OpenAI Agents SDK agent {identity!r} is constructed more than once in "
                f"{source_ref} ({', '.join(caller_locations or pointers)}); "
                "its tools are not attributed to either construction."
            )
            warnings.append(reason)
            for observation in file_observations:
                if observation.agent == identity:
                    observation.tools_complete = False
                    observation.handoffs_complete = False
                    if reason not in observation.issues:
                        observation.issues.append(reason)
        fallback_names = set(fallback_identities.values()) | {identity for call in clone_calls
                            if _literal_agent_name(call) is None and (identity := clone_identities.get(id(call))) is not None}
        for observation in file_observations:
            observation.source_identity_fallback = observation.agent in fallback_names
        observations.extend(file_observations)
    return (
        list(dict.fromkeys(warnings)),
        observations,
        recovery_evidence,
        imports.new_tools,
        imports.new_guards,
    )


class _ImportedTools:
    """Function tools a source's ``tools=[...]`` lists reach through imports.

    One per source load, so a definition two agent modules import is one tool,
    and a definition this source already read from its own files is that tool
    rather than a second observation of it.
    """

    def __init__(self, tools: list[Tool], source: ToolSourceConfig, base_dir: Path) -> None:
        self.source = source
        self.base_dir = base_dir
        self.resolver = ImportResolver(base_dir)
        self.by_location = {tool.source_location: tool for tool in tools}
        #: ``(source_ref, python_symbol) -> tool``, first seen wins: a lookup
        #: per reference, not a scan of every tool (#879 review).
        self.by_symbol: dict[tuple[str | None, object], Tool] = {}
        for tool in tools:
            self.by_symbol.setdefault((tool.source_ref, tool.annotations.get("python_symbol")), tool)
        self.new_tools: list[Tool] = []
        self.new_guards: list[GuardDependencyEvidence] = []
        #: ``(location, name override, options) -> tool`` for ``function_tool(f)`` (#910).
        self.by_wrapper: dict[tuple[str, str | None, str | None], Tool] = {}

    def tool_for(
        self,
        reference: str,
        module: PythonModule | None,
        source_ref: str,
        tool_by_name: dict[str, Tool],
        import_aliases: dict[str, str],
    ) -> tuple[Tool | None, str | None, bool]:
        """The tool ``reference`` binds, or None and why not; see
        :meth:`tool_from_resolution` for a tool that comes with a reason.
        Last, whether every caveat of that reason is an import-search one
        (#1146)."""

        local = self.by_symbol.get((source_ref, reference))
        if module is None:
            if local is not None:
                return local, None, False
            # A module outside the read scope: the previous name reading holds.
            return tool_by_name.get(import_aliases.get(reference, reference)), None, False
        bindings = module.bindings.get(reference, [])
        if (
            local is not None
            and len(bindings) == 1
            and bindings[0].top_level
            and isinstance(bindings[0].node, ast.FunctionDef | ast.AsyncFunctionDef)
            and f"{source_ref}:{bindings[0].node.lineno}" == local.source_location
        ):
            return local, None, False
        # Anything else the module binds under this name — an import, an
        # assignment, a conditional ``def`` — is what a module-level agent
        # receives, not a same-named function nested elsewhere (#879 review).
        resolution = self.resolver.resolve(module, reference)
        if resolution.reason == NOT_BOUND:
            return None, f"{reference!r} is not bound at module level in {module.ref}", False
        return (*self.tool_from_resolution(resolution), resolution.search_only)

    def wrapped_tool(self, wrapped: WrappedFunction) -> Tool:
        """The function ``function_tool(f)`` wraps, as one tool per definition
        and name (#910): read as a decorated definition would be."""

        node, defining = wrapped.definition, wrapped.module
        location = f"{defining.ref}:{node.lineno}"
        key = (location, wrapped.name_override, wrapped.options_sha256)
        tool = self.by_wrapper.get(key)
        if tool is None:
            tool = _function_to_tool(node, self.source, defining.ref, set(), _SdkNames(defining.tree))
            if wrapped.name_override:
                tool = tool.model_copy(
                    update={
                        "id": stable_tool_id(wrapped.name_override),
                        "name": wrapped.name_override,
                        "function_signature": function_signature(
                            wrapped.name_override, tool.parameters, node
                        ),
                    }
                )
            tool.extraction["wrapped_by"] = f"function_tool at {wrapped.location}"
            if wrapped.options_sha256 is not None:
                tool.extraction["wrapper_options_sha256"] = wrapped.options_sha256
            self.by_wrapper[key] = tool
            self.new_tools.append(tool)
            source_sha256, within_limits = guard_module_metadata(defining.tree, defining.text)
            self.new_guards.append(
                read_guard_dependency(
                    tree=defining.tree,
                    source_sha256=source_sha256,
                    source_within_limits=within_limits,
                    path=defining.path,
                    root=self.base_dir,
                    tool=tool,
                    definition=node,
                )
            )
        if wrapped.resolution is not None:
            evidence = wrapped.resolution.evidence()
            recorded = tool.extraction.setdefault("import_resolutions", [])
            if evidence not in recorded:
                recorded.append(evidence)
        return tool

    def tool_from_resolution(self, resolution: Resolution) -> tuple[Tool | None, str | None]:
        """The tool one import resolution reached, or None and why not.

        A tool comes with a reason too when the resolution carries a caveat:
        code that runs before the name is used is not read, so the binding is
        named and never established (#879 review).
        """

        if not resolution.resolved:
            return None, resolution.detail
        node, defining = resolution.definition, resolution.module
        assert node is not None and defining is not None
        location = f"{defining.ref}:{node.lineno}"
        tool = self.by_location.get(location)
        if tool is None:
            sdk_names = _SdkNames(defining.tree)
            ambiguous: list[ast.expr] = []
            sdk_decorators = _function_tool_decorators(sdk_names, ambiguous=ambiguous)
            if not _is_function_tool(node, sdk_decorators):
                for decorator in ambiguous:
                    if decorator in node.decorator_list:
                        return None, _ambiguous_sdk_decorator(defining.ref, decorator)
                return None, (
                    f"it resolves to {node.name!r} at {location}, which is not "
                    "decorated with the SDK's @function_tool"
                )
            tool = _function_to_tool(node, self.source, defining.ref, sdk_decorators, sdk_names)
            # Minted from an import: another source that reads that module
            # observes the same definition, and the catalog keeps one (#879).
            tool.extraction["imported_definition"] = True
            self.by_location[location] = tool
            self.by_symbol.setdefault((tool.source_ref, tool.annotations.get("python_symbol")), tool)
            self.new_tools.append(tool)
            source_sha256, within_limits = guard_module_metadata(
                defining.tree, defining.text
            )
            self.new_guards.append(
                read_guard_dependency(
                    tree=defining.tree,
                    source_sha256=source_sha256,
                    source_within_limits=within_limits,
                    path=defining.path,
                    root=self.base_dir,
                    tool=tool,
                    definition=node,
                )
            )
        evidence = resolution.evidence()
        recorded = tool.extraction.setdefault("import_resolutions", [])
        if evidence not in recorded:
            recorded.append(evidence)
        return tool, "; ".join(resolution.caveats) or None


def _agent_reads(
    sdk_names: _SdkNames,
    scopes: ScopeIndex,
    module_bindings: dict[str, list[Any]],
    call: ast.Call,
    keyword: str | None,
) -> bool:
    """Whether ``call`` builds an agent, or a copy of one, that reads its list argument.

    The spelling proves nothing (#909 review): ``.clone`` counts only on a name
    bound to the SDK's ``Agent``, and ``replace`` only when it is the standard
    library's ``dataclasses``/``copy`` function.
    """

    if keyword not in {"tools", "handoffs", "mcp_servers"}:
        return False
    if sdk_names.denotes(dotted_name(call.func), call, "Agent", DEFAULT_AGENT_CONSTRUCTORS):
        return True
    if is_clone(call):
        lookup = _bindings_at(scopes, module_bindings)
        def receiver_call(receiver: ast.Name) -> ast.Call | None:
            found = lookup(receiver.id, receiver)
            value = getattr(found[0][1], "value", None) if len(found) == 1 else None
            return value if isinstance(value, ast.Call) else None
        return clone_plan(call, receiver_call, lambda owner: _denotes_agent(sdk_names, owner)) is not None
    name = dotted_name(call.func)
    if name not in {"replace", "dataclasses.replace", "copy.replace"}:
        return False
    head = name.split(".", 1)[0]
    found = _bindings_at(scopes, module_bindings)(head, call)
    if len(found) != 1 or not isinstance(found[0][0], ast.alias):
        return False
    alias, statement = found[0]
    if head == "replace":
        return (
            isinstance(statement, ast.ImportFrom)
            and not statement.level
            and statement.module in {"dataclasses", "copy"}
            and alias.name == "replace"
        )
    return isinstance(statement, ast.Import) and alias.name == head and alias.asname is None


def _handoff_identity(
    member: ListMember,
    *,
    scopes: ScopeIndex,
    aliases: dict[str, str],
    identity_of: Callable[[ast.Call], str | None],
    sdk_names: _SdkNames,
    resolver: ImportResolver | None,
    local_identities: set[str],
    module_bindings: dict[str, list[Any]] | None = None,
) -> tuple[str | None, str]:
    """The agent identity one handoff list member names, or why it names none.

    A member written in the module being read keeps the reader's rule: a name
    its scope binds to an agent it constructs is that agent's identity (#876
    review); any other name is spelled through ``from`` import aliases. A
    member of a list another module builds is followed into that module, to
    the name its construction is assigned to (#909). A name bound more than
    once returns its identity with the reason it is a guess (#1146 review).
    """

    item = member.expr
    if not isinstance(item, ast.Name):
        return None, "it is not a name"
    if member.module is None:
        found = scopes.enclosing_bindings(item, item.id)
        statement = scopes.statement_of(found[0]) if len(found) == 1 else None
        value = getattr(statement, "value", None)
        if (
            isinstance(found[0] if found else None, ast.Name)
            and isinstance(value, ast.Call)
            and (_denotes_agent(sdk_names, value) or is_clone(value))
        ):
            identity = identity_of(value)
            if identity is not None:
                return identity, ""
        bound = found or [binding.node for binding in (module_bindings or {}).get(item.id, [])]
        if len(bound) > 1:
            # Named, never established: which binding runs is not read, so the
            # agent spelled the same is a guess (#1146 review). The second
            # value is the reason beside a returned identity.
            lines = sorted({node.lineno for node in bound if hasattr(node, "lineno")})
            return aliases.get(item.id, item.id), (
                f"{item.id!r} is bound more than once"
                + (f" (lines {', '.join(map(str, lines))})" if lines else "")
            )
        return aliases.get(item.id, item.id), ""
    if resolver is None:
        return None, f"it is written in {member.module.ref}, and imports are not followed here"
    resolution = resolver.resolve(member.module, item.id)
    name = next(
        (step["name"] for step in reversed(resolution.steps) if step.get("binding") == "value"),
        None,
    )
    if isinstance(resolution.value, ast.Call) and name is not None and not resolution.caveats:
        if name in local_identities:
            return None, (
                f"`{name}` in {member.module.ref} has the name of an agent this module builds, "
                "so which agent it is is not established"
            )
        return name, ""
    return None, (
        f"`{item.id}` in {member.module.ref} does not end at an assignment of a construction"
        + (f" ({resolution.detail})" if resolution.detail else "")
        + (f" ({'; '.join(resolution.caveats)})" if resolution.caveats else "")
    )


def _denotes_agent(sdk_names: _SdkNames, node: ast.AST) -> bool:
    """Whether ``node`` — a call, or a class base — names the SDK's ``Agent``.

    ``Agent[Context](...)`` parameterizes the class before calling it; the
    subscript does not change which class is constructed.
    """
    func = node.func if isinstance(node, ast.Call) else node
    if isinstance(func, ast.Subscript):
        func = func.value
    return sdk_names.denotes(dotted_name(func), node, "Agent", DEFAULT_AGENT_CONSTRUCTORS) is True


def _literal_agent_name(call: ast.Call) -> str | None:
    """The ``name`` an unassigned ``Agent(...)`` is constructed with."""

    value = _keyword(call, "name")
    if value is None and call.args:
        value = call.args[0]
    return _const_str(value) if isinstance(value, ast.expr) else None


#: Keywords that give an agent copy capabilities of its own.
_CAPABILITY_KEYWORDS = frozenset({"tools", "handoffs", "mcp_servers"})
#: Methods that change a list in place.
_LIST_MUTATORS = frozenset({"append", "extend", "insert", "remove", "pop", "clear"})


#: Spellings of ``replace`` that copy a dataclass with changed fields.
_REPLACE_FUNCTIONS = frozenset({"replace", "dataclasses.replace", "copy.replace"})


def _copy_shape(call: ast.Call) -> tuple[ast.expr, str, bool] | None:
    """``(receiver, kind, explicit)`` for ``x.clone(...)`` / ``replace(x, ...)`` passing capabilities.

    ``explicit``: a ``tools=`` / ``handoffs=`` / ``mcp_servers=`` keyword, as
    opposed to only ``**`` unpacking, which could carry anything or nothing.
    """

    keywords = {keyword.arg for keyword in call.keywords}
    explicit = bool(keywords & _CAPABILITY_KEYWORDS)
    if not explicit and None not in keywords:
        return None
    func = call.func
    if isinstance(func, ast.Attribute) and func.attr == "clone":
        return func.value, "clone", explicit
    name = dotted_name(func)
    if name in _REPLACE_FUNCTIONS and call.args:
        return call.args[0], "copy.replace" if name == "copy.replace" else "dataclasses.replace", explicit
    return None


def _capability_rebinding_copy(
    call: ast.Call, is_agent: Callable[[ast.expr], bool | None] | None = None
) -> str | None:
    """``x.clone(tools=...)`` or ``replace(x, tools=...)``: a copy with its own capabilities.

    A copy that passes none of them keeps the original's tools, which the
    original's own rows already compare, so it is not a limit (#876 review).
    ``is_agent`` answers for the receiver: a value proven not to be an agent
    (``Settings()``) is never a copy, and one that passes only ``**`` is a copy
    only when the receiver is proven to be one.
    """

    shape = _copy_shape(call)
    if shape is None:
        return None
    receiver, kind, explicit = shape
    verdict = is_agent(receiver) if is_agent is not None else None
    if verdict is False or (not explicit and verdict is not True):
        return None
    return kind


def _capability_changes(
    tree: ast.Module,
    capabilities: frozenset[str] = _CAPABILITY_KEYWORDS,
    *,
    scopes: ScopeIndex | None = None,
    escapes: bool = False,
) -> list[tuple[ast.expr, ast.stmt | ast.Call]]:
    """``(receiver, site)`` wherever a module changes an object's capability list.

    Assigning, extending or deleting ``x.tools`` (or its items), calling a list
    method on it, ``setattr`` / ``delattr`` by name, and a handle on it
    (``t = x.tools``, ``t = getattr(x, "tools")``) that is itself changed
    later in its scope. A plain read — ``len(request.tools)``,
    ``tools = request.tools`` that is only read — changes nothing (#876 review).

    With ``escapes`` (``diff --application`` only, #1249 review), also where
    the list escapes into something this reader does not model as reading it
    (:func:`_capability_escapes`).
    """

    scopes = scopes or ScopeIndex(tree)
    bindings_at = _bindings_at(scopes, _module_bindings(tree)[0])

    def changed_handle(statement: ast.stmt) -> bool:
        target = _assignment_target(statement) if isinstance(statement, ast.Assign | ast.AnnAssign) else None
        if target is None:
            return True
        scope = _enclosing_function(scopes, statement) or tree
        defining = statement.targets[0] if isinstance(statement, ast.Assign) else statement.target
        # The handle's own assignment aside, every use of it must be a read.
        for node in ast.walk(scope):
            if not isinstance(node, ast.Name) or node.id != target or node is defining:
                continue
            if not isinstance(node.ctx, ast.Load) or not _read_only_use(
                node, scopes.parents, lambda call, *_: _leaves_arguments_alone(call, bindings_at)
            ):
                return True
        return False

    def reflective(call: ast.Call, names: frozenset[str]) -> bool:
        return (
            isinstance(call.func, ast.Name)
            and call.func.id in names
            and len(call.args) >= 2
            and isinstance(call.args[1], ast.Constant)
            and call.args[1].value in capabilities
        )

    changes: list[tuple[ast.expr, ast.stmt | ast.Call]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign | ast.AugAssign | ast.AnnAssign | ast.Delete):
            targets = node.targets if isinstance(node, ast.Assign | ast.Delete) else [node.target]
            for target in targets:
                if isinstance(target, ast.Subscript):
                    target = target.value
                if isinstance(target, ast.Attribute) and target.attr in capabilities:
                    changes.append((target.value, node))
            value = node.value if isinstance(node, ast.Assign | ast.AnnAssign) else None
            if isinstance(value, ast.Attribute) and value.attr in capabilities:
                if changed_handle(node):
                    changes.append((value.value, node))
            elif isinstance(value, ast.Call) and reflective(value, frozenset({"getattr"})):
                if changed_handle(node):
                    changes.append((value.args[0], node))
        elif isinstance(node, ast.Call):
            func = node.func
            if (
                isinstance(func, ast.Attribute)
                and func.attr in _LIST_MUTATORS
                and isinstance(func.value, ast.Attribute)
                and func.value.attr in capabilities
            ):
                changes.append((func.value.value, node))
            elif reflective(node, frozenset({"setattr", "delattr"})):
                changes.append((node.args[0], node))
    return changes + (_capability_escapes(tree, capabilities, scopes, bindings_at) if escapes else [])


#: Methods that set or delete an attribute by name, called on the object
#: (``x.__setattr__("tools", v)``) or through a class (``object.__setattr__(x, "tools", v)``).
_BY_NAME_SETTERS = frozenset({"__setattr__", "__delattr__"})
#: Calls the reader models when they name a capability attribute: ``getattr``
#: reaches the list (followed like any other spelling of it), ``hasattr`` only
#: asks, and ``setattr`` / ``delattr`` are changes :func:`_capability_changes` records.
_NAMING_CALLS = frozenset({"getattr", "hasattr", "setattr", "delattr"})
#: Mapping methods that hand out the value stored under their first argument.
_ENTRY_METHODS = frozenset({"get", "pop", "setdefault"})


def _namespace_of(node: ast.AST) -> ast.expr | None:
    """The object whose attribute namespace ``node`` is (``x.__dict__``, ``vars(x)``); else None."""

    if isinstance(node, ast.Attribute) and node.attr == "__dict__":
        return node.value
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "vars" and len(node.args) == 1:
        return node.args[0]
    return None


def _capability_list(node: ast.AST, capabilities: frozenset[str]) -> ast.expr | None:
    """The object whose capability list ``node`` reaches, however it is spelled; else None.

    ``x.tools``, ``getattr(x, "tools")``, and an entry of ``x.__dict__`` or
    ``vars(x)`` (a subscript, ``.get``, ``.pop``, ``.setdefault``) under any
    key but a constant naming another attribute.
    """

    if isinstance(node, ast.Attribute) and node.attr in capabilities:
        return node.value
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr":
        named = len(node.args) >= 2 and isinstance(node.args[1], ast.Constant)
        return node.args[0] if named and node.args[1].value in capabilities else None
    if isinstance(node, ast.Subscript):
        namespace, key = node.value, node.slice
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _ENTRY_METHODS:
        namespace, key = node.func.value, node.args[0] if node.args else None
    else:
        return None
    other = key is None or (isinstance(key, ast.Constant) and key.value not in capabilities)
    return None if other else _namespace_of(namespace)


def _capability_escapes(
    tree: ast.Module,
    capabilities: frozenset[str],
    scopes: ScopeIndex,
    bindings_at: Any,
) -> list[tuple[ast.expr, ast.stmt | ast.Call]]:
    """``(receiver, site)`` wherever a capability list escapes what the reader models (#1249 review).

    One rule: the list (:func:`_capability_list`, every spelling of it) or the
    object's attribute namespace (``x.__dict__``, ``vars(x)``) going anywhere
    the reader does not recognise as only reading it — a call it is handed to
    (``operator.delitem(x.tools, 0)``, ``list.remove(x.tools, t)``,
    ``drop(x.tools)``), a method reached on it (``x.tools.__delitem__(0)``,
    ``x.__dict__.update(...)``), a store through the namespace, a value it
    becomes — and a capability attribute set by name (``__setattr__``) or named
    as data to a call the reader does not model (``operator.attrgetter("tools")``).
    What :func:`_capability_changes` already follows — a list method on
    ``x.tools``, a handle ``t = x.tools`` — is left to it.
    """

    def call_reads(call: ast.Call, *_: object) -> bool:
        return _string_method(call) or _leaves_arguments_alone(call, bindings_at)

    # ``import svc.app.tools`` makes ``svc.app.tools`` a module, not a list.
    modules = {
        ".".join(alias.name.split(".")[: depth + 1])
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
        if alias.asname is None
        for depth in range(alias.name.count(".") + 1)
    }
    found: list[tuple[ast.expr, ast.stmt | ast.Call]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign | ast.AugAssign | ast.AnnAssign | ast.Delete):
            targets = node.targets if isinstance(node, ast.Assign | ast.Delete) else [node.target]
            found.extend((receiver, node) for receiver in _namespace_targets(targets, capabilities)[:1])
            continue
        if isinstance(node, ast.Call):
            receiver = _named_capability(node, capabilities, scopes.parents, call_reads)
            if receiver is not None:
                found.append((receiver, node))
                continue
        if isinstance(node, ast.Attribute) and dotted_name(node) in modules:
            continue
        receiver = _capability_list(node, capabilities)
        if receiver is None:
            receiver = _namespace_of(node)
        if receiver is not None and _escapes(node, capabilities, scopes.parents, call_reads):
            found.append((receiver, _statement_of(node, scopes.parents)))
    return found


def _named_capability(
    call: ast.Call, capabilities: frozenset[str], parents: dict[ast.AST, ast.AST], call_reads: Any
) -> ast.expr | None:
    """What a call that names a capability attribute as data may change; else None.

    ``x.__setattr__("tools", v)`` and ``object.__setattr__(x, "tools", v)``
    change ``x``'s; any other call the reader does not model that is handed the
    name (``operator.attrgetter("tools")(x)``) may reach the list of what it is
    applied to, or of its receiver, or of a value this read cannot name.
    """

    func = call.func
    if isinstance(func, ast.Attribute) and func.attr in _BY_NAME_SETTERS:
        return _set_by_name(call, capabilities)
    values = [*call.args, *(keyword.value for keyword in call.keywords)]
    if not any(isinstance(value, ast.Constant) and value.value in capabilities for value in values):
        return None
    modelled = isinstance(func, ast.Name) and func.id in _NAMING_CALLS
    if modelled or _capability_list(call, capabilities) is not None or call_reads(call):
        return None
    applied = parents.get(call)
    if isinstance(applied, ast.Call) and applied.func is call and applied.args:
        return applied.args[0]
    return func.value if isinstance(func, ast.Attribute) else call


def _set_by_name(call: ast.Call, capabilities: frozenset[str]) -> ast.expr | None:
    """The object whose capability list ``x.__setattr__("tools", v)`` or ``object.__setattr__(x, "tools", v)`` sets."""

    args = call.args

    def names(index: int) -> bool:
        return len(args) > index and isinstance(args[index], ast.Constant) and args[index].value in capabilities

    if names(0):
        return call.func.value if isinstance(call.func, ast.Attribute) else None
    return args[0] if names(1) else None


def _namespace_targets(targets: list[ast.expr], capabilities: frozenset[str]) -> list[ast.expr]:
    """The objects whose capability list an assignment or ``del`` reaches through ``__dict__`` or ``vars``."""

    found: list[ast.expr] = []
    for target in targets:
        for spelled in (target, target.value if isinstance(target, ast.Subscript) else None):
            receiver = _capability_list(spelled, capabilities) if isinstance(spelled, ast.Subscript) else None
            if receiver is not None:
                found.append(receiver)
                break
    return found


def _escapes(node: ast.expr, capabilities: frozenset[str], parents: dict[ast.AST, ast.AST], call_reads: Any) -> bool:
    """Whether this load of a capability list or namespace goes anywhere the reader does not recognise as reading it.

    A list method on ``x.tools`` and a handle ``t = x.tools`` or
    ``t = getattr(x, "tools")`` are followed by :func:`_capability_changes`;
    a namespace entry is a capability list of its own (:func:`_capability_list`).
    """

    if not isinstance(getattr(node, "ctx", ast.Load()), ast.Load):
        return False
    parent = parents.get(node)
    reached = _capability_list(node, capabilities) is not None
    attribute = isinstance(node, ast.Attribute)
    getter = isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr"
    if reached and (attribute or getter) and isinstance(parent, ast.Assign | ast.AnnAssign) and parent.value is node:
        return False
    if (
        reached
        and attribute
        and isinstance(parent, ast.Attribute)
        and parent.attr in _LIST_MUTATORS
        and isinstance(parents.get(parent), ast.Call)
    ):
        return False
    if _capability_list(parent, capabilities) is not None and getattr(parent, "value", None) is node:
        return False  # ``x.__dict__["tools"]``: the entry is the list, judged on its own
    if isinstance(parent, ast.Call) and parent.func is node:
        return False
    return not _read_only_use(node, parents, call_reads)


def _string_method(call: ast.Call) -> bool:
    """A method of a string literal (``", ".join(x.tools)``): it only reads what it is handed."""

    receiver = call.func.value if isinstance(call.func, ast.Attribute) else None
    return isinstance(receiver, ast.JoinedStr) or (isinstance(receiver, ast.Constant) and isinstance(receiver.value, str))


def _statement_of(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> ast.stmt | ast.Call:
    """The call that consumes ``node``, else the statement it is in.

    Every expression of a parsed module is inside a statement, and
    ``parents`` maps every node of it.
    """

    current = parents[node]
    while not isinstance(current, ast.Call | ast.stmt):
        current = parents[current]
    return current


#: Constructors whose result is never an agent.
_NON_AGENT_CONSTRUCTORS = frozenset(
    {
        "dict",
        "list",
        "set",
        "tuple",
        "object",
        "SimpleNamespace",
        "types.SimpleNamespace",
        "defaultdict",
        "collections.defaultdict",
        "OrderedDict",
        "collections.OrderedDict",
    }
)
_NON_AGENT_LITERALS = (
    ast.Constant,
    ast.List,
    ast.Tuple,
    ast.Set,
    ast.Dict,
    ast.JoinedStr,
    ast.Lambda,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)


class _AgentValues:
    """What a name holds where it is used, as far as agents go (#876 review)."""

    def __init__(
        self,
        tree: ast.Module,
        scopes: ScopeIndex,
        module_bindings: dict[str, list[Any]],
        sdk_names: _SdkNames,
        subclasses: dict[str, int],
    ) -> None:
        self.scopes = scopes
        self.module_bindings = module_bindings
        self.sdk_names = sdk_names
        self.subclasses = subclasses
        #: ``id(call) -> identity`` of every agent construction the reader read.
        self.constructed: dict[int, str] = {}
        self._class_attributes: dict[int, dict[str, list[ast.expr]]] = {}
        self.classes = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
        self.functions = {
            node.name: node
            for node in tree.body
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        }

    def value_of(self, name: str, site: ast.AST) -> ast.expr | None:
        """The value ``name`` is bound to once, seen from ``site``; else None."""

        found = self.scopes.enclosing_bindings(site, name)
        if found:
            if len(found) != 1 or not isinstance(found[0], ast.Name):
                return None
            statement = self.scopes.statement_of(found[0])
        else:
            bindings = self.module_bindings.get(name, [])
            if (
                len(bindings) != 1
                or not bindings[0].top_level
                or not isinstance(bindings[0].node, ast.Name)
            ):
                return None
            statement = bindings[0].statement
        if isinstance(statement, ast.Assign | ast.AnnAssign) and _assignment_target(statement) == name:
            return statement.value
        return None

    def is_agent(self, expr: ast.expr, site: ast.AST) -> bool | None:
        """True: an agent; False: provably not one; None: unknown."""

        if isinstance(expr, ast.Name):
            value = self.value_of(expr.id, site)
            if value is None:
                return None
            expr = value
        if isinstance(expr, _NON_AGENT_LITERALS):
            return False
        if isinstance(expr, ast.Call):
            if id(expr) in self.constructed or _denotes_agent(self.sdk_names, expr):
                return True
            if self.returned_agent(expr) is not None:
                return True
            if self._not_an_agent(expr):
                return False
        return None

    def _not_an_agent(self, call: ast.Call) -> bool:
        if isinstance(call.func, ast.Call):
            # ``type("P", (), {})()``: a class made on the spot, from no base
            # that could be an agent. Any other call of a call is unknown.
            maker = call.func
            return (
                dotted_name(maker.func) == "type"
                and len(maker.args) >= 2
                and isinstance(maker.args[1], ast.Tuple)
                and not maker.args[1].elts
            )
        name = dotted_name(call.func)
        if name in _NON_AGENT_CONSTRUCTORS:
            return True
        return name in self.classes and name not in self.subclasses

    def returned_agent(self, call: ast.Call) -> str | None:
        """The one observed agent a module-level function's every ``return`` gives back."""

        name = dotted_name(call.func)
        function = self.functions.get(name) if name else None
        if function is None:
            return None
        identities: set[str] = set()
        stack: list[ast.AST] = list(function.body)
        while stack:
            node = stack.pop()
            if isinstance(node, _SCOPE_NODES):
                continue
            if isinstance(node, ast.Return):
                value = node.value
                if isinstance(value, ast.Name):
                    value = self.value_of(value.id, node)
                if not isinstance(value, ast.Call) or id(value) not in self.constructed:
                    return None
                identities.add(self.constructed[id(value)])
            stack.extend(ast.iter_child_nodes(node))
        return identities.pop() if len(identities) == 1 else None

    def owner(self, receiver: ast.expr, site: ast.AST) -> str | bool | None:
        """The agent a capability change reaches: its identity, None, or True (unknown)."""

        if isinstance(receiver, ast.Name) and receiver.id in {"self", "cls"}:
            # The instance's own list: an agent only when the class is an
            # agent subclass, whose instances are already a named limit.
            return None
        if (
            isinstance(receiver, ast.Attribute)
            and isinstance(receiver.value, ast.Name)
            and receiver.value.id in {"self", "cls"}
        ):
            assigned = self._self_attribute_values(receiver.attr, site)
            identities = {self.constructed.get(id(value)) for value in assigned}
            if assigned and None not in identities and len(identities) == 1:
                return identities.pop()
            return True
        if isinstance(receiver, ast.Name):
            value = self.value_of(receiver.id, site)
            if value is None:
                return True
            if isinstance(value, ast.Call):
                if id(value) in self.constructed:
                    return self.constructed[id(value)]
                returned = self.returned_agent(value)
                if returned is not None:
                    return returned
            return None if self.is_agent(value, site) is False else True
        return True

    def _self_attribute_values(self, attr: str, site: ast.AST) -> list[ast.expr]:
        current = self.scopes.parents.get(site)
        while current is not None and not isinstance(current, ast.ClassDef):
            current = self.scopes.parents.get(current)
        if current is None:
            return []
        values = self._class_attributes.get(id(current))
        if values is None:
            # One walk per class, not one per change site (#876 review).
            values = {}
            for node in ast.walk(current):
                if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    for target in targets:
                        if (
                            isinstance(target, ast.Attribute)
                            and isinstance(target.value, ast.Name)
                            and target.value.id in {"self", "cls"}
                        ):
                            values.setdefault(target.attr, []).append(node.value)
            self._class_attributes[id(current)] = values
        return values.get(attr, [])


#: Capability attributes of either supported framework's agents.
_CENSUS_CAPABILITIES = frozenset({"tools", "handoffs", "mcp_servers", "sub_agents"})
#: Attribute names whose use makes a module worth reading for capability changes:
#: a list reached through ``__dict__`` or set by name counts too (#1249 review).
_CENSUS_TOUCHES = _CENSUS_CAPABILITIES | _BY_NAME_SETTERS | {"__dict__"}


@dataclass(frozen=True)
class ModuleCensus:
    """What a module no reader reads as an SDK source could do to an agent."""

    #: Lines of ``x.clone(tools=...)`` / ``replace(x, tools=...)`` copies.
    copies: list[int]
    #: ``(line, constructor)`` where an object this module can reach from the
    #: scope has its capability lists changed. ``constructor`` is the
    #: ``(module tail, class)`` a receiver was built from by an import, so the
    #: comparison can drop one that is plainly not an agent.
    changes: list[tuple[int, tuple[str, str] | None]]
    #: SDK ``Agent`` subclasses the module defines, by name, with their line.
    subclasses: dict[str, int]
    #: Every identifier the module's code spells (names, attributes, imports),
    #: so a use of a subclass is found in code, never in a string or comment.
    identifiers: frozenset[str] = frozenset()
    #: ``(module tail, name)`` for each ``from … import name``; ``*`` for a
    #: wildcard. With ``modules``, how a use names another module's class.
    imported: frozenset[tuple[str, str]] = frozenset()
    #: Tails of the modules imported whole (``import app.core``, ``from app import core``).
    modules: frozenset[str] = frozenset()
    #: Every class the module defines at top level.
    classes: frozenset[str] = frozenset()

    def uses(self, name: str, defining: str) -> bool:
        """Whether this module's code uses ``name`` from the module at ``defining``."""

        tail = _module_tail(defining)
        if (tail, name) in self.imported:
            return True
        return name in self.identifiers and (tail in self.modules or (tail, "*") in self.imported)

    def reexports(self, name: str, defining: str) -> bool:
        """Whether ``name`` from ``defining`` is in this module's namespace for others."""

        tail = _module_tail(defining)
        return (tail, name) in self.imported or (tail, "*") in self.imported


def _module_tail(path: str) -> str:
    posix = PurePosixPath(path)
    return posix.parent.name if posix.name == "__init__.py" else posix.stem


def _touches_capabilities(node: ast.AST) -> bool:
    """Whether ``node`` may reach an object's capability list, so its module is read for changes.

    ``x.tools``, ``x.__dict__``, ``x.__setattr__``, a capability named as data
    (``operator.attrgetter("tools")``, #1249 review), and ``setattr`` /
    ``delattr`` / ``getattr`` / ``vars``.
    """

    if isinstance(node, ast.Attribute):
        return node.attr in _CENSUS_TOUCHES
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str) and node.value in _CENSUS_CAPABILITIES
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"setattr", "delattr", "getattr", "vars"}
    )


def census_module(
    tree: ast.Module,
    text: str,
    local_modules: frozenset[str] = frozenset(),
    *,
    read_as_sdk: bool = False,
    read_as_adk: bool = False,
) -> ModuleCensus:
    """The capability-changing constructs of one module, for the comparison (#876 review).

    A copy of a value not proven to be something else, a change to the
    capability list of an object this module imports from the scope
    (``agent.quote_agent.tools.append(...)``), and SDK ``Agent`` subclasses.
    A change on a local object or a parameter of a module that never imports
    the SDK is left out: it is almost always another library's ``.tools``. A
    module read as an SDK source is read for its copies and changes by the
    reader itself, so only its subclasses and identifiers are collected here.

    One walk collects what every module needs; the rest runs only where that
    walk found something to read.
    """

    names: set[str] = set()
    imported: set[tuple[str, str]] = set()
    modules: set[str] = set()
    imports_scope = False
    touches_capabilities = False
    for node in ast.walk(tree):
        touches_capabilities = touches_capabilities or _touches_capabilities(node)
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.ImportFrom):
            # Only an import from the scope can name the scope's classes: a
            # vendor module of the same stem is not ``app/core.py``.
            local = bool(node.level) or (node.module or "").split(".", 1)[0] in local_modules
            imports_scope = imports_scope or local
            tail = (node.module or "").rsplit(".", 1)[-1]
            for alias in node.names:
                names.update(part for part in (alias.name, alias.asname) if part)
                if local:
                    if tail:
                        imported.add((tail, alias.name))
                    modules.add(alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                names.update(part for part in (alias.name.rsplit(".", 1)[-1], alias.asname) if part)
                if alias.name.split(".", 1)[0] in local_modules:
                    imports_scope = True
                    modules.add(alias.name.rsplit(".", 1)[-1])
    identifiers_of = {
        "identifiers": frozenset(names),
        "imported": frozenset(imported),
        "modules": frozenset(modules),
        "classes": frozenset(node.name for node in tree.body if isinstance(node, ast.ClassDef)),
    }
    subclasses: dict[str, int] = {}
    sdk_names: _SdkNames | None = None
    if "Agent" in text:
        sdk_names = _SdkNames(tree)
        subclasses = _agent_subclasses(tree, sdk_names)
    wants_copies = not read_as_sdk and ("clone(" in text or "replace(" in text)
    # A module that imports nothing from the scope cannot reach its agents; its
    # ``.tools`` are another library's. One that does can reach them through
    # any value — an alias, a loop, a parameter, a call's result — so only a
    # value proven not to be an agent is left out (#876 review).
    # A Google ADK source constructs its own agents, and its reader does not
    # follow a change to them after construction, so it is read like one.
    wants_changes = (
        not read_as_sdk and touches_capabilities and (imports_scope or read_as_adk)
    )
    if not wants_copies and not wants_changes:
        return ModuleCensus([], [], subclasses, **identifiers_of)
    scopes = ScopeIndex(tree)
    bindings = _module_bindings(tree)[0]
    copies: list[int] = []
    if wants_copies:
        values = _AgentValues(tree, scopes, bindings, sdk_names or _SdkNames(tree), subclasses)
        copies = sorted(
            node.lineno
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and _capability_rebinding_copy(
                node, lambda receiver, node=node: values.is_agent(receiver, node)
            )
            is not None
        )

    changes: list[tuple[int, tuple[str, str] | None]] = []
    if wants_changes:
        values = _AgentValues(tree, scopes, bindings, sdk_names or _SdkNames(tree), subclasses)

        def constructor(receiver: ast.expr, site: ast.AST) -> tuple[str, str] | None:
            value = (
                values.value_of(receiver.id, site) if isinstance(receiver, ast.Name) else None
            )
            if not isinstance(value, ast.Call) or not isinstance(value.func, ast.Name):
                return None
            for item in bindings.get(value.func.id, []):
                statement = item.statement
                if isinstance(statement, ast.ImportFrom) and isinstance(item.node, ast.alias):
                    return ((statement.module or "").rsplit(".", 1)[-1], item.node.name)
            return None

        changes = sorted(
            {
                (site.lineno, constructor(receiver, site))
                for receiver, site in _capability_changes(tree, _CENSUS_CAPABILITIES, scopes=scopes, escapes=True)
                if values.owner(receiver, site) is not None
            },
            key=lambda item: item[0],
        )
    return ModuleCensus(copies, changes, subclasses, **identifiers_of)


def _reassigns(site: ast.AST) -> bool:
    """Whether a capability change gives the agent a new list rather than changing its own."""

    if isinstance(site, ast.Assign | ast.AnnAssign):
        targets = site.targets if isinstance(site, ast.Assign) else [site.target]
        return all(isinstance(target, ast.Attribute) for target in targets)
    return isinstance(site, ast.Call) and isinstance(site.func, ast.Name) and site.func.id in {
        "setattr",
        "delattr",
    }


def _enclosing_scope(scopes: ScopeIndex, node: ast.AST) -> ast.AST | None:
    """The function or class body ``node`` is in; None at module level."""

    current = scopes.parents.get(node)
    while current is not None and not isinstance(current, ast.Module):
        if isinstance(current, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            return current
        current = scopes.parents.get(current)
    return None


def _enclosing_function(scopes: ScopeIndex, node: ast.AST) -> ast.AST | None:
    current = scopes.parents.get(node)
    while current is not None and not isinstance(current, ast.Module | ast.ClassDef):
        if isinstance(current, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            return current
        current = scopes.parents.get(current)
    return None


def _agent_subclasses(tree: ast.Module, sdk_names: _SdkNames) -> dict[str, int]:
    """Classes in this module that subclass the SDK's ``Agent``, transitively.

    ``Dyn = type("Dyn", (Agent,), {})`` makes one too (#876 review).
    """

    classes: list[tuple[str, list[ast.expr], int]] = [
        (node.name, list(node.bases), node.lineno)
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
    ]
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, ast.Call)
            and dotted_name(node.value.func) == "type"
            and len(node.value.args) >= 2
            and isinstance(node.value.args[1], ast.Tuple)
        ):
            classes.append((node.targets[0].id, list(node.value.args[1].elts), node.lineno))
    found: dict[str, int] = {}
    changed = True
    while changed:
        changed = False
        for name, bases, line in classes:
            if name in found:
                continue
            for base in bases:
                inner = base.value if isinstance(base, ast.Subscript) else base
                if _denotes_agent(sdk_names, base) or (
                    isinstance(inner, ast.Name) and inner.id in found
                ):
                    found[name] = line
                    changed = True
                    break
    return found


def _opaque_arguments(call: ast.Call) -> str | None:
    """Arguments that can carry ``tools`` or ``handoffs`` the reader cannot see."""

    if any(keyword.arg is None for keyword in call.keywords):
        return "keyword unpacking (**)"
    if len(call.args) > 1 or any(isinstance(arg, ast.Starred) for arg in call.args):
        return "positional arguments after its name"
    return None


def _assignment_target(node: ast.Assign | ast.AnnAssign) -> str | None:
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return targets[0].id if len(targets) == 1 and isinstance(targets[0], ast.Name) else None


def _keyword(call: ast.Call, name: str) -> ast.AST | None:
    return next((item.value for item in call.keywords if item.arg == name), None)


_SCOPE_NODES = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.Lambda,
    ast.ClassDef,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)


class _SdkNames:
    """Which spellings, where they are used, denote the SDK's own symbols.

    ``livekit.agents`` also exports ``Agent`` and ``function_tool``, so the
    spelling alone proves nothing. A spelling's head is resolved where Python
    resolves it: the nearest enclosing scope that binds it, with class bodies
    skipped from code nested inside them and ``global``/``nonlocal`` obeyed,
    so an import in a sibling function never decides this use. If that scope
    imports the head, every import there must come from the absolute
    ``agents``/``openai_agents`` package; if it binds the head only otherwise
    (a parameter, an assignment, a local ``def``), it is not the SDK's. A head
    no scope binds keeps the default spellings' terminal-name reading, unless
    a wildcard from another module could supply it.
    """

    def __init__(self, tree: ast.Module) -> None:
        self.module = tree
        self.scope_of: dict[int, ast.AST] = {}
        self.parent: dict[int, ast.AST | None] = {id(tree): None}
        self.bindings: dict[int, dict[str, list[str | None]]] = {}
        self.declared: dict[int, dict[str, str]] = {}
        self.foreign_wildcard = False
        self.sdk_wildcard = False
        self.direct_sdk_wildcard = False
        direct_statements = set(tree.body)
        # Decorators, defaults, class bases and a comprehension's first
        # iterable are evaluated in the scope that encloses their owner.
        enclosing: dict[int, ast.AST] = {}
        stack: list[tuple[ast.AST, ast.AST]] = [(tree, tree)]
        while stack:
            node, scope = stack.pop()
            scope = enclosing.get(id(node), scope)
            self.scope_of[id(node)] = scope
            inner = scope
            if isinstance(node, _SCOPE_NODES):
                self.parent[id(node)] = scope
                inner = node
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    self._bind(scope, node.name)
                if isinstance(node, ast.ClassDef):
                    outer = [*node.decorator_list, *node.bases, *node.keywords]
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                    arguments = [
                        *node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs,
                        node.args.vararg, node.args.kwarg,
                    ]
                    outer = [
                        *getattr(node, "decorator_list", []),
                        *(argument.annotation for argument in arguments if argument and argument.annotation),
                        *node.args.defaults,
                        *(default for default in node.args.kw_defaults if default),
                    ]
                else:
                    outer = [node.generators[0].iter]
                enclosing.update((id(item), scope) for item in outer)
            elif isinstance(node, ast.ImportFrom):
                module = "." * node.level + (node.module or "")
                for alias in node.names:
                    if alias.name == "*":
                        if _is_sdk_path(module):
                            self.sdk_wildcard = True
                            self.direct_sdk_wildcard |= node in direct_statements
                        else:
                            self.foreign_wildcard = True
                    else:
                        path = f"{module}.{alias.name}" if node.module else module + alias.name
                        self._bind(scope, alias.asname or alias.name, path)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    head = alias.name.split(".", 1)[0]
                    bound, path = (alias.asname, alias.name) if alias.asname else (head, head)
                    self._bind(scope, bound, path)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                self._bind(scope, node.id)
            elif isinstance(node, ast.arg):
                self._bind(scope, node.arg)
            elif isinstance(node, ast.ExceptHandler) and node.name:
                self._bind(scope, node.name)
            elif isinstance(node, (ast.Global, ast.Nonlocal)):
                kind = "global" if isinstance(node, ast.Global) else "nonlocal"
                self.declared.setdefault(id(scope), {}).update(dict.fromkeys(node.names, kind))
            stack.extend((child, inner) for child in ast.iter_child_nodes(node))

    def _bind(self, scope: ast.AST, name: str, path: str | None = None) -> None:
        self.bindings.setdefault(id(scope), {}).setdefault(name, []).append(path)

    def _resolve(self, name: str, node: ast.AST) -> list[str | None] | None:
        scope: ast.AST | None = self.scope_of.get(id(node), self.module)
        start = scope
        while scope is not None:
            declared = self.declared.get(id(scope), {}).get(name)
            if declared == "global":
                return self.bindings.get(id(self.module), {}).get(name)
            if declared is None and (scope is start or not isinstance(scope, ast.ClassDef)):
                bound = self.bindings.get(id(scope), {}).get(name)
                if bound is not None:
                    return bound
            scope = self.parent.get(id(scope))
        return None

    def denotes(
        self,
        spelling: str | None,
        node: ast.AST,
        symbol: str,
        defaults: frozenset[str],
        *,
        track_ambiguity: bool = False,
    ) -> bool | None:
        """Read an SDK symbol, optionally retaining unresolved provenance.

        Agent construction has a downstream ownership proof. Keep recognizing
        candidates with a proven SDK import and a competing assignment there
        so the ownership proof can show why the construction was withheld.
        """
        if not spelling:
            return False
        head, _, rest = spelling.partition(".")
        bound = self._resolve(head, node)
        if bound is None:
            if spelling not in defaults:
                return False
            if track_ambiguity and self.sdk_wildcard and (
                self.foreign_wildcard or not self.direct_sdk_wildcard
            ):
                return None
            return not self.foreign_wildcard
        matches = [
            bool(
                path
                and _is_sdk_path(path)
                and (f"{path}.{rest}" if rest else path).rsplit(".", 1)[-1] == symbol
            )
            for path in bound
            if path is not None or track_ambiguity
        ]
        if matches and all(matches):
            return True
        return None if track_ambiguity and any(matches) else False


def _is_sdk_path(path: str) -> bool:
    return not path.startswith(".") and path.split(".", 1)[0] in SDK_MODULES


def _function_tool_decorators(
    names: _SdkNames, *, ambiguous: list[ast.expr]
) -> set[int]:
    """Resolve each decorator where it is evaluated."""
    decorators = set()
    for node in ast.walk(names.module):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        for decorator in node.decorator_list:
            match = names.denotes(
                _decorator_name(decorator), decorator, "function_tool", DEFAULT_FUNCTION_TOOL_DECORATORS,
                track_ambiguity=True,
            )
            if match:
                decorators.add(id(decorator))
            elif match is None:
                ambiguous.append(decorator)
    return decorators


def _ambiguous_sdk_decorator(ref: str, decorator: ast.expr) -> str:
    return (
        f"OpenAI Agents SDK tool decorator at {ref}:{decorator.lineno} "
        "has an ambiguous import or rebinding. Use an explicit, unconditional SDK import "
        "and keep the decorator name bound to it."
    )


def _is_function_tool(node: ast.AST, sdk_decorators: set[int]) -> bool:
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return False
    return any(id(decorator) in sdk_decorators for decorator in node.decorator_list)


def _decorator_name(decorator: ast.AST) -> str | None:
    if isinstance(decorator, ast.Call):
        return _decorator_name(decorator.func)
    return dotted_name(decorator)


def _function_to_tool(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    source: ToolSourceConfig,
    source_ref: str,
    sdk_decorators: set[int],
    sdk_names: _SdkNames,
) -> Tool:
    tool_name = _tool_name(node, sdk_decorators)
    input_schema, parameters = function_input_schema(node, injected=_sdk_context(node, sdk_names))
    description = _description(node, sdk_decorators) or ast.get_docstring(node)
    return Tool(
        id=stable_tool_id(tool_name),
        name=tool_name,
        description=description,
        source_type="sdk_function",
        source_id=source.id,
        source_ref=source_ref,
        source_location=f"{source_ref}:{node.lineno}",
        input_schema=input_schema,
        output_schema=function_output_schema(node),
        parameters=parameters,
        function_signature=function_signature(tool_name, parameters, node),
        annotations={"python_symbol": node.name},
        auth=AuthInfo(source="sdk_static"),
        extraction_confidence="medium",
        extraction={"method": "openai_agents_sdk_ast", "confidence": "medium"},
    )


def _sdk_context(node: ast.FunctionDef | ast.AsyncFunctionDef, names: _SdkNames) -> ast.arg | None:
    positional = node.args.posonlyargs + node.args.args
    if not positional or (annotation := positional[0].annotation) is None:
        return None
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        spelling = annotation.value.partition("[")[0].strip()
    else:
        spelling = dotted_name(annotation.value if isinstance(annotation, ast.Subscript) else annotation)
    for symbol in ("RunContextWrapper", "ToolContext"):
        if names.denotes(spelling, annotation, symbol, frozenset({symbol}), track_ambiguity=True):
            return positional[0]
    return None


def _tool_name(node: ast.FunctionDef | ast.AsyncFunctionDef, sdk_decorators: set[int]) -> str:
    return _decorator_kwarg_string(node, sdk_decorators, "name_override") or node.name


def _description(
    node: ast.FunctionDef | ast.AsyncFunctionDef, sdk_decorators: set[int]
) -> str | None:
    return _decorator_kwarg_string(node, sdk_decorators, "description_override")


def _decorator_kwarg_string(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    sdk_decorators: set[int],
    kwarg_name: str,
) -> str | None:
    for decorator in node.decorator_list:
        call = decorator if isinstance(decorator, ast.Call) else None
        if not call or id(call) not in sdk_decorators:
            continue
        for keyword in call.keywords:
            if keyword.arg != kwarg_name or not isinstance(keyword.value, ast.Constant):
                continue
            value = keyword.value.value
            if isinstance(value, str) and value:
                return value
    return None


# ---------------------------------------------------------------------------
# Agent-toolkit scope bounds
# ---------------------------------------------------------------------------
#
# Some agent toolkits expose their tools through a runtime factory
# (``*toolkit.get_tools()``) the static extractor cannot enumerate, but the
# *constructor* takes a statically-parseable permission allowlist. We capture
# that allowlist so the verifier can diff it base-vs-head and catch a silent
# broadening (the allowlist removed or widened) even when the individual tools
# stay opaque. See ``core.domain.ToolkitScopeBound`` and the
# ``SHIP-VERIFY-CAPABILITY-SCOPE-BROADENED`` check.
#
# Known agent-toolkit constructors, grouped by the top-level module they are
# imported from. A symbol only counts when it is actually imported from the
# provider's package (resolved through this file's import aliases below), so an
# unrelated local symbol that happens to share the name is NOT matched, and an
# aliased import (``import StripeAgentToolkit as SAT``) IS. Both the class
# constructor and the async factory map to the same provider so a base→head
# switch between them still matches.
_TOOLKIT_MODULES: dict[str, dict[str, str]] = {
    "stripe_agent_toolkit": {
        "StripeAgentToolkit": "stripe",
        "create_stripe_agent_toolkit": "stripe",
    },
}


def _detect_toolkit_bounds(tree: ast.Module, ref: str) -> list[ToolkitScopeBound]:
    name_map, module_aliases = _toolkit_alias_maps(tree)
    if not name_map and not module_aliases:
        return []
    bounds: list[ToolkitScopeBound] = []
    captured: set[int] = set()
    # Assignments first so we can attach the Python binding name, which keys
    # the bound per-instance (see core.toolkit_scope.policy_key_for).
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        else:
            continue
        call = _unwrap_toolkit_call(value)
        if call is None:
            continue
        bound = _bound_from_toolkit_call(
            call, tree, ref, _first_assign_name(targets), name_map, module_aliases
        )
        if bound is not None:
            bounds.append(bound)
            captured.add(id(call))
    # Bare/inline toolkit constructions not bound to a name.
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or id(node) in captured:
            continue
        bound = _bound_from_toolkit_call(node, tree, ref, None, name_map, module_aliases)
        if bound is not None:
            bounds.append(bound)
    return bounds


def _toolkit_alias_maps(
    tree: ast.Module,
) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    """Resolve local names to known toolkit constructors via the file's imports.

    Returns ``(name_map, module_aliases)``:

    - ``name_map``: local call name → ``(provider, symbol)`` for
      ``from <toolkit_module> import <Symbol> [as <local>]`` (handles aliases).
    - ``module_aliases``: local module alias → top-level toolkit package for
      ``import <toolkit_module>[.sub] [as <alias>]``, so a later
      ``alias.Symbol(...)`` attribute call resolves.

    Only imports whose top-level package is a known toolkit module contribute,
    so an unrelated symbol that merely shares a constructor name is ignored.
    """
    name_map: dict[str, tuple[str, str]] = {}
    module_aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            symbols = _toolkit_symbols_for_module(node.module)
            if symbols is None:
                continue
            for alias in node.names:
                provider = symbols.get(alias.name)
                if provider is not None:
                    name_map[alias.asname or alias.name] = (provider, alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".", 1)[0] in _TOOLKIT_MODULES:
                    module_aliases[alias.asname or alias.name] = alias.name.split(".", 1)[0]
    return name_map, module_aliases


def _toolkit_symbols_for_module(module: str | None) -> dict[str, str] | None:
    if not module:
        return None
    return _TOOLKIT_MODULES.get(module.split(".", 1)[0])


def _resolve_toolkit_call(
    call: ast.Call,
    name_map: dict[str, tuple[str, str]],
    module_aliases: dict[str, str],
) -> tuple[str, str] | None:
    """Resolve a call node to ``(provider, constructor)`` via the import maps.

    Matches a bare ``Name`` against ``name_map`` (covers plain and aliased
    ``from`` imports) and an ``Attribute`` against ``module_aliases`` or a
    fully-qualified ``stripe_agent_toolkit…`` path. Returns ``None`` for calls
    that do not resolve to a known toolkit constructor.
    """
    func = call.func
    if isinstance(func, ast.Name):
        return name_map.get(func.id)
    if isinstance(func, ast.Attribute):
        base = dotted_name(func.value)
        if not base:
            return None
        base_top = base.split(".", 1)[0]
        top = module_aliases.get(base_top) or (base_top if base_top in _TOOLKIT_MODULES else None)
        if top is not None:
            provider = _TOOLKIT_MODULES.get(top, {}).get(func.attr)
            if provider is not None:
                return (provider, func.attr)
    return None


def _unwrap_toolkit_call(value: ast.expr) -> ast.Call | None:
    if isinstance(value, ast.Await):
        value = value.value
    return value if isinstance(value, ast.Call) else None


def _first_assign_name(targets: list[ast.expr]) -> str | None:
    for target in targets:
        if isinstance(target, ast.Name):
            return target.id
        if isinstance(target, ast.Attribute):
            return target.attr
    return None


def _bound_from_toolkit_call(
    call: ast.Call,
    tree: ast.Module,
    ref: str,
    binding: str | None,
    name_map: dict[str, tuple[str, str]],
    module_aliases: dict[str, str],
) -> ToolkitScopeBound | None:
    resolved = _resolve_toolkit_call(call, name_map, module_aliases)
    if resolved is None:
        return None
    provider, constructor = resolved
    parser = _CONFIG_PARSERS.get(provider)
    parsed = parser(call) if parser is not None else (False, [])
    if isinstance(parsed, tuple):
        bounded, scopes = parsed
        return ToolkitScopeBound(
            provider=provider,
            constructor=constructor,
            bounded=bounded,
            scopes=sorted(scopes),
            binding=binding,
            source_ref=ref,
            source_line=getattr(call, "lineno", None),
            config_binding="literal" if bounded else "absent",
        )
    # The authority-bearing argument is present but not a literal. Trace it
    # conservatively (docs/engineering/config-bound-capability-detection.md):
    # a name bound from a config read becomes a ``config``-bound marker the
    # verify diff can compare base-vs-head; anything else is ``unknown`` — a
    # marker + source warning (never silence, mirroring the ADK dynamic-
    # toolset fail-open fix) that no removal check ever fires on.
    trace = trace_config_binding(
        parsed, tree=tree, line=getattr(call, "lineno", 0)
    )
    return ToolkitScopeBound(
        provider=provider,
        constructor=constructor,
        bounded=False,
        scopes=[],
        binding=binding,
        source_ref=ref,
        source_line=getattr(call, "lineno", None),
        config_binding=trace.binding,
        config_path=trace.config_path,
    )


def _parse_stripe_configuration(
    call: ast.Call,
) -> tuple[bool, list[str]] | ast.expr:
    """Read the Stripe ``configuration={"actions": {...}}`` allowlist.

    Returns ``(bounded, scopes)``:

    - No ``configuration`` keyword, OR a ``configuration`` dict with no
      ``actions`` key → ``(False, [])``. The Stripe toolkit mounts its FULL
      surface when ``actions`` is absent, so this is *unbounded*, not "bounded
      to no tools" — otherwise a base ``actions={…}`` → head
      ``configuration={"context": …}`` migration would read as a narrowing and
      escape the gate.
    - ``configuration`` (or its ``actions``) present but not a dict literal →
      the offending *expression* (the authority-bearing argument), which the
      caller traces for a config binding instead of silently skipping.
    - ``actions`` is a dict literal → ``(True, scopes)`` with each truthy
      ``resource:verb`` flattened. An explicit empty ``actions={}`` is
      ``(True, [])`` — explicitly bounded to no tools.
    """
    config = _keyword_value(call, "configuration")
    if config is None:
        return (False, [])
    if not isinstance(config, ast.Dict):
        return config
    actions = _dict_get(config, "actions")
    if actions is None:
        return (False, [])
    if not isinstance(actions, ast.Dict):
        return actions
    scopes: list[str] = []
    for resource_key, resource_value in zip(actions.keys, actions.values, strict=False):
        resource = _const_str(resource_key)
        if resource is None:
            continue
        if isinstance(resource_value, ast.Dict):
            for verb_key, verb_value in zip(
                resource_value.keys, resource_value.values, strict=False
            ):
                verb = _const_str(verb_key)
                if verb is not None and _is_truthy_const(verb_value):
                    scopes.append(f"{resource}:{verb}")
        elif _is_truthy_const(resource_value):
            scopes.append(f"{resource}:*")
    return (True, scopes)


# Per-provider configuration parsers. Provider detection (imports) is kept
# separate from config-shape parsing so a future provider with a different
# allowlist shape only adds a parser here.
_CONFIG_PARSERS = {"stripe": _parse_stripe_configuration}


def _keyword_value(call: ast.Call, name: str) -> ast.expr | None:
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    return None


def _dict_get(node: ast.Dict, name: str) -> ast.expr | None:
    for key, value in zip(node.keys, node.values, strict=False):
        if _const_str(key) == name:
            return value
    return None


def _const_str(node: ast.expr | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _is_truthy_const(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and bool(node.value) is True


class OpenAISDKAdapter:
    """``ToolSourceAdapter`` wrapping :func:`load_openai_sdk_static_tools`."""

    source_type: ClassVar[str] = "openai_agents_sdk"
    scope: ClassVar[Literal["per_source", "per_scan"]] = "per_source"
    artifact_class: ClassVar[type | None] = None

    coverage: ClassVar[SourceCoverage] = SourceCoverage(
        adapter="openai_agents_sdk",
        label="OpenAI Agents SDK (Python)",
        reads=(
            "Python modules parsed with `ast` and never imported."
        ),
        cells=(
            BoundaryCell(
                shape="export_artifact",
                status="not_applicable",
                reads=(
                    "This input declares no reviewed inventory of its own; a "
                    "committed export is configured as its own `mcp` or `openapi` "
                    "source."
                ),
            ),
            BoundaryCell(
                shape="literal_registration",
                status="extracted",
                reads=(
                    "A module-level function decorated with `@function_tool`, read "
                    "for its name, docstring, and annotated parameters — including "
                    "one an agent's `tools=[...]` reaches through a "
                    "repository-local import inside the read directory."
                ),
                emits=("sdk_function",),
                ceiling="medium",
            ),
            BoundaryCell(
                shape="factory",
                status="not_extracted",
                reads=(
                    "A recognised agent-toolkit constructor records a "
                    "statically-parsed least-privilege scope bound and a warning. "
                    "Naming the actions it returns would mean running it."
                ),
                raises=("SHIP-SCOPE-TOOLKIT-UNBOUNDED",),
            ),
            BoundaryCell(
                shape="dynamic_construction",
                status="not_extracted",
                reads=(
                    "`tools=<expression>` that is not a literal list of readable "
                    "names records a binding warning; whatever the expression would "
                    "have produced never enters the catalog."
                ),
            ),
        ),
    )

    def load(
        self,
        source: ToolSourceConfig | None,
        base_dir: Path,
        manifest: AgentsShipgateManifest,
    ) -> LoadedAdapterResult:
        assert source is not None, "per_source adapter requires a source"
        return LoadedAdapterResult(
            tool_sources=[load_openai_sdk_static_tools(source, manifest, base_dir)]
        )
