"""What a ``core.settings`` function does to its arguments, read from its source (the proposal 3 guard's discovery).

A stored settings value is frozen, so a function handed one that changes it in place raises at the change
(``test_settings_edits_never_change_their_argument.py``). The guard finds such functions by what their code does, not
by their names. For every module-level function this reads the source and follows each parameter through the body:

- a write into an argument (``arg[k] = v``, ``del arg[k]``, ``arg.update(...)``, ``arg += [...]``, ``arg |= {...}``,
  a mutator on a value read out of it, or a call that hands it to a settings function which writes into that
  parameter) is ``writes``: the bug;
- a write into the function's own copy of an argument (``thaw``/``deepcopy``, or a shallow ``dict(arg)``,
  ``{**arg}``, ``arg.copy()``, ``list(arg)``, whose top level it then changes) is ``edits``: an editor, which the guard
  also calls with a frozen input;
- anything else (reading, building fresh values) is neither.

Each value carries tags ``(path, parameter)``. The path's last kind says what the value is to the argument: ``ARG`` the
argument itself, ``IN`` an object inside it, ``TOP`` a shallow copy (its top level is the function's own, its children
the argument's), ``COPY`` a deep copy (or a part of one). Each ``HAS`` before it is a fresh container level: a tuple
``(dict(arg), n)`` is ``(HAS, TOP)``, and indexing it gives back ``(TOP,)``. The walk is flow-sensitive
(``x = thaw(x)`` then ``x[k] = v`` is an edit) and follows calls into other ``core.settings`` functions, including
private helpers and local imports. A nested function or a lambda is walked over the enclosing values (its closure):
once where it is defined, again at each call with the call's arguments, and, handed to another call (``map``, a
``key=``), with that call's other arguments and their items. Calls outside ``core.settings`` are taken as fresh values
with no effect on their arguments. Methods are not walked: the guard covers module-level functions.

Where a write is into the function's own copy but the walk cannot see it (a container that holds copies of every
mapping and the plain scalars beside them), the line carries ``# own copy: <why>`` and its writes are not counted.
"""
from __future__ import annotations

import ast
import importlib
import inspect
import types
from dataclasses import dataclass, field
from typing import Any, Iterable

PACKAGE = "core.settings"

ARG, IN, TOP, COPY, HAS = "arg", "in", "top", "copy", "has"
NOTHING: frozenset = frozenset()
OWN_COPY_MARK = "# own copy:"
_MAX_DEPTH = 4

_MUTATORS = frozenset({
    "update", "pop", "popitem", "setdefault", "clear", "append", "extend", "insert", "remove", "sort", "reverse",
    "add", "discard", "__setitem__", "__delitem__", "__ior__", "__iadd__",
})
_FILLERS = frozenset({"append", "extend", "insert", "update", "setdefault", "add"})   # store their arguments
_NESTED_READS = frozenset({"get", "setdefault", "pop", "popitem", "values", "items", "keys"})
_SHALLOW_BUILTINS = frozenset({"dict", "list", "set", "sorted", "tuple", "frozenset", "reversed", "OrderedDict"})
_HOLDING_BUILTINS = frozenset({"iter", "enumerate", "zip", "filter", "map", "ChainMap"})


def _nested_path(path: tuple) -> tuple:
    """What an object read out of a value with ``path`` is."""
    if path[0] == HAS:
        return path[1:]
    return (COPY,) if path[0] == COPY else (IN,)


def _shallow_path(path: tuple) -> tuple:
    """What a shallow copy of a value with ``path`` is (a fresh holder's copy holds the same parts)."""
    if path[0] == HAS:
        return path
    return (COPY,) if path[0] == COPY else (TOP,)


def _holding_path(path: tuple) -> tuple:
    if path[0] == COPY:
        return path
    return path if len(path) >= _MAX_DEPTH else (HAS, *path)


def _nested(tags: frozenset) -> frozenset:
    return frozenset((_nested_path(path), p) for path, p in tags)


def _shallow(tags: frozenset) -> frozenset:
    return frozenset((_shallow_path(path), p) for path, p in tags)


def _holding(tags: frozenset) -> frozenset:
    return frozenset((_holding_path(path), p) for path, p in tags)


def _copied(tags: frozenset) -> frozenset:
    return frozenset(((COPY,), p) for _path, p in tags)


def _remap_path(path: tuple, passed: tuple) -> tuple:
    """A callee's return ``path`` (relative to its parameter) seen from a caller that passed a value with ``passed``."""
    if path[0] == HAS:
        return _holding_path(_remap_path(path[1:], passed))
    if path[0] == ARG:
        return passed
    if path[0] == IN:
        return _nested_path(passed)
    if path[0] == TOP:
        return _shallow_path(passed)
    return (COPY,)


@dataclass
class Summary:
    """``writes``: parameter -> {line: "top" (the argument's own top level) or "nested" (an object inside it)};
    ``edits``: parameters whose copy it changes; ``returns``: the tags of what it may return."""

    params: tuple[str, ...]
    positional: tuple[str, ...]
    writes: dict[str, dict[int, str]] = field(default_factory=dict)
    edits: set[str] = field(default_factory=set)
    returns: set[tuple[tuple, str]] = field(default_factory=set)


def _merge(*envs: dict) -> dict:
    merged: dict = {}
    for env in envs:
        for name, tags in env.items():
            merged[name] = merged.get(name, NOTHING) | tags
    return merged


class SettingsSources:
    """The summaries of every module-level function in ``core.settings``, read from the modules' sources (and from
    synthetic modules a control adds with ``add_source``)."""

    def __init__(self) -> None:
        self._modules: dict[str, tuple[dict[str, ast.AST], dict[str, Any], frozenset[int]]] = {}
        self._summaries: dict[tuple[str, str], Summary] = {}

    def add_source(self, module_name: str, source: str) -> dict[str, Any]:
        namespace: dict[str, Any] = {"__name__": module_name}
        exec(compile(source, module_name, "exec"), namespace)
        self._modules[module_name] = (self._defs(ast.parse(source)), namespace, self._own_copy_lines(source))
        return namespace

    @staticmethod
    def _own_copy_lines(source: str) -> frozenset[int]:
        return frozenset(number for number, line in enumerate(source.splitlines(), 1) if OWN_COPY_MARK in line)

    @staticmethod
    def _defs(tree: ast.Module) -> dict[str, ast.AST]:
        return {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}

    def _module(self, module_name: str):
        if module_name not in self._modules:
            module = importlib.import_module(module_name)
            source = inspect.getsource(module)
            self._modules[module_name] = (self._defs(ast.parse(source)), vars(module), self._own_copy_lines(source))
        return self._modules[module_name]

    def summary(self, module_name: str, func_name: str) -> Summary | None:
        key = (module_name, func_name)
        if key in self._summaries:
            return self._summaries[key]
        if not (module_name == PACKAGE or module_name.startswith(PACKAGE + ".") or module_name in self._modules):
            return None
        defs, namespace, own_copy_lines = self._module(module_name)
        node = defs.get(func_name)
        if node is None:
            return None
        arguments = node.args
        positional = tuple(a.arg for a in (*arguments.posonlyargs, *arguments.args))
        summary = Summary(params=(*positional, *(a.arg for a in arguments.kwonlyargs)), positional=positional)
        self._summaries[key] = summary              # a recursive call meets this (empty so far) summary
        _FunctionWalk(self, summary, defs, namespace, own_copy_lines).run(node)
        return summary

    def resolve(self, obj: Any) -> tuple[str, str] | None:
        """``(module, name)`` of a settings function object, else None."""
        obj = inspect.unwrap(obj) if callable(obj) else obj
        if not inspect.isfunction(obj):
            return None
        module_name = getattr(obj, "__module__", "") or ""
        if module_name == PACKAGE or module_name.startswith(PACKAGE + ".") or module_name in self._modules:
            return module_name, obj.__name__
        return None


class _FunctionWalk:
    def __init__(self, sources: SettingsSources, summary: Summary, defs: dict, namespace: dict,
                 own_copy_lines: frozenset[int]) -> None:
        self.sources = sources
        self.own_copy_lines = own_copy_lines
        self.summary = summary
        self.defs = defs
        self.namespace = namespace
        self.local_imports: dict[str, tuple[str, str]] = {}
        self.module_name = namespace.get("__name__", "")
        # Nested functions and lambdas bound to a name: walked again at each call with the call's argument tags.
        self.local_callables: dict[str, ast.AST] = {}
        self._active: set[int] = set()                  # local callables being walked (a recursive call stops)
        self._returns: set = summary.returns            # where a ``return`` adds its tags (a local's own set)

    # --- the walk ------------------------------------------------------------------------------------------------
    def run(self, node: ast.AST) -> None:
        env = {name: frozenset({((ARG,), name)}) for name in self.summary.params}
        self._block(node.body, env)

    def _block(self, statements: Iterable[ast.stmt], env: dict) -> dict:
        for statement in statements:
            env = self._statement(statement, env)
        return env

    def _statement(self, node: ast.stmt, env: dict) -> dict:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            value = node.value
            if value is None:
                return env
            self._scan(value, env)
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                self._assign(target, value, env)
            return env
        if isinstance(node, ast.AugAssign):
            self._scan(node.value, env)
            if isinstance(node.target, (ast.Subscript, ast.Attribute)):
                self._scan(node.target.value, env)
                self._write(node.target.value, env, node.lineno)
            elif isinstance(node.target, ast.Name):
                # A list's ``+=`` and a dict's ``|=`` change the object in place: a write into whatever the name holds.
                self._record(env.get(node.target.id, NOTHING), "top", node.lineno)
                self._hold(node.target, self._eval(node.value, env), env)
            return env
        if isinstance(node, ast.Delete):
            for target in node.targets:
                if isinstance(target, (ast.Subscript, ast.Attribute)):
                    self._scan(target.value, env)
                    self._write(target.value, env, node.lineno)
            return env
        if isinstance(node, ast.Return):
            if node.value is not None:
                self._scan(node.value, env)
                self._returns |= self._eval(node.value, env)
            return env
        if isinstance(node, ast.If):
            self._scan(node.test, env)
            return _merge(self._block(node.body, dict(env)), self._block(node.orelse, dict(env)))
        if isinstance(node, (ast.For, ast.AsyncFor)):
            self._scan(node.iter, env)
            items = _nested(self._eval(node.iter, env))
            loop = dict(env)
            for _pass in range(2):
                self._bind(node.target, items, loop)
                loop = _merge(loop, self._block(node.body, dict(loop)))
            return _merge(env, self._block(node.orelse, loop))
        if isinstance(node, ast.While):
            self._scan(node.test, env)
            loop = dict(env)
            for _pass in range(2):
                loop = _merge(loop, self._block(node.body, dict(loop)))
            return _merge(env, self._block(node.orelse, loop))
        if isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                self._scan(item.context_expr, env)
                if item.optional_vars is not None:
                    self._bind(item.optional_vars, NOTHING, env)
            return self._block(node.body, env)
        if isinstance(node, (ast.Try, getattr(ast, "TryStar", ast.Try))):
            body = self._block(node.body, dict(env))
            started = _merge(env, body)
            branches = [self._block(handler.body, dict(started)) for handler in node.handlers]
            done = _merge(self._block(node.orelse, body), *branches, started)
            return self._block(node.finalbody, done)
        if isinstance(node, ast.Match):
            self._scan(node.subject, env)
            return _merge(env, *(self._block(case.body, dict(env)) for case in node.cases))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._walk_local(node, env, {})           # a closure writes into what the enclosing function holds
            self.local_callables[node.name] = node    # and each call walks it again with its arguments
            env[node.name] = NOTHING
            return env
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level == 0 and (module == PACKAGE or module.startswith(PACKAGE + ".")):
                for alias in node.names:
                    self.local_imports[alias.asname or alias.name] = (module, alias.name)
            return env
        for child in ast.iter_child_nodes(node):        # Expr, Raise, Assert and the rest: their calls
            if isinstance(child, ast.expr):
                self._scan(child, env)
        return env

    def _assign(self, target: ast.expr, value: ast.expr, env: dict) -> None:
        if isinstance(target, ast.Name) and isinstance(value, ast.Lambda):
            self.local_callables[target.id] = value
        if isinstance(target, (ast.Subscript, ast.Attribute)):
            self._scan(target.value, env)
            self._write(target.value, env, target.lineno)
            self._hold(target.value, self._eval(value, env), env)
            return
        if (isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List))
                and len(target.elts) == len(value.elts)):
            for part, part_value in zip(target.elts, value.elts):
                self._assign(part, part_value, env)
            return
        self._bind(target, self._eval(value, env), env)

    def _bind(self, target: ast.expr, tags: frozenset, env: dict) -> None:
        if isinstance(target, ast.Name):
            env[target.id] = tags
        elif isinstance(target, (ast.Tuple, ast.List)):
            for part in target.elts:
                self._bind(part, _nested(tags), env)
        elif isinstance(target, ast.Starred):
            self._bind(target.value, _holding(tags), env)
        elif isinstance(target, (ast.Subscript, ast.Attribute)):
            self._write(target.value, env, target.lineno)

    def _hold(self, container: ast.expr, tags: frozenset, env: dict) -> None:
        """A fresh container named ``container`` now holds a value with ``tags``."""
        if isinstance(container, ast.Name) and tags:
            env[container.id] = env.get(container.id, NOTHING) | _holding(tags)

    # --- effects ---------------------------------------------------------------------------------------------------
    def _record(self, tags: frozenset, level: str, line: int) -> None:
        if line in self.own_copy_lines:
            return
        for path, param in tags:
            kind = path[0]
            if kind == ARG:
                self.summary.writes.setdefault(param, {}).setdefault(line, level)
            elif kind == IN or (kind == TOP and level == "nested"):
                self.summary.writes.setdefault(param, {}).setdefault(line, "nested")
            elif kind in (TOP, COPY):
                self.summary.edits.add(param)

    def _write(self, base: ast.expr, env: dict, line: int) -> None:
        self._record(self._eval(base, env), "top", line)

    def _scan(self, node: ast.AST, env: dict) -> None:
        """Every effect inside an expression: calls, walrus bindings, comprehensions' own targets."""
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            inner = dict(env)
            for generator in node.generators:
                self._scan(generator.iter, inner)
                self._bind(generator.target, _nested(self._eval(generator.iter, inner)), inner)
                for condition in generator.ifs:
                    self._scan(condition, inner)
            for part in ((node.key, node.value) if isinstance(node, ast.DictComp) else (node.elt,)):
                self._scan(part, inner)
            return
        if isinstance(node, ast.Lambda):
            inner = dict(env)
            arguments = node.args
            for argument in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs):
                inner[argument.arg] = NOTHING
            self._scan(node.body, inner)
            return
        if isinstance(node, ast.NamedExpr):
            self._scan(node.value, env)
            env[node.target.id] = self._eval(node.value, env)
            return
        for child in ast.iter_child_nodes(node):
            self._scan(child, env)
        if isinstance(node, ast.Call):
            self._call_effects(node, env)

    # --- nested functions and lambdas ------------------------------------------------------------------------------
    @staticmethod
    def _parameters(node: ast.AST) -> list[str]:
        arguments = node.args
        return [a.arg for a in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs,
                                *(a for a in (arguments.vararg, arguments.kwarg) if a is not None))]

    def _walk_local(self, node: ast.AST, env: dict, bindings: dict[str, frozenset]) -> frozenset:
        """Walk a nested function's or lambda's body over the enclosing values (its closure) with its parameters
        bound to ``bindings``; its writes are the enclosing function's. Returns what it may return."""
        if id(node) in self._active:
            return NOTHING
        self._active.add(id(node))
        saved, self._returns = self._returns, set()
        try:
            inner = dict(env)
            for name in self._parameters(node):
                inner[name] = bindings.get(name, NOTHING)
            if isinstance(node, ast.Lambda):
                self._scan(node.body, inner)
                return self._eval(node.body, inner)
            self._block(node.body, inner)
            return frozenset(self._returns)
        finally:
            self._returns = saved
            self._active.discard(id(node))

    def _call_bindings(self, node: ast.AST, call: ast.Call, env: dict) -> dict[str, frozenset]:
        """A local callable's parameters bound to what ``call`` passes them (a starred argument to every positional
        parameter it may fill, extra arguments to ``*args``/``**kwargs``)."""
        arguments = node.args
        positional = [a.arg for a in (*arguments.posonlyargs, *arguments.args)]
        keyword_names = {*positional, *(a.arg for a in arguments.kwonlyargs)}
        bindings: dict[str, frozenset] = {}
        extra = NOTHING
        starred = NOTHING
        for index, argument in enumerate(call.args):
            if isinstance(argument, ast.Starred):
                starred |= _nested(self._eval(argument.value, env))
            elif index < len(positional):
                bindings[positional[index]] = self._eval(argument, env)
            else:
                extra |= self._eval(argument, env)
        for keyword in call.keywords:
            tags = self._eval(keyword.value, env)
            if keyword.arg in keyword_names:
                bindings[keyword.arg] = tags
            else:
                extra |= _nested(tags) if keyword.arg is None else tags
        for name in positional:
            if starred:
                bindings[name] = bindings.get(name, NOTHING) | starred
        for spare in (arguments.vararg, arguments.kwarg):
            if spare is not None:
                bindings[spare.arg] = _holding(extra | starred)
        return bindings

    def _local_callable(self, node: ast.expr) -> ast.AST | None:
        if isinstance(node, ast.Lambda):
            return node
        if isinstance(node, ast.Name):
            return self.local_callables.get(node.id)
        return None

    def _callbacks(self, call: ast.Call, env: dict) -> None:
        """A lambda or nested function handed to another call (``map(lambda d: d.update(...), arg.values())``) is
        called with what that call holds: every parameter is bound to the other arguments and their items (and to the
        object whose method takes it)."""
        arguments = [*call.args, *(k.value for k in call.keywords)]
        callbacks = [node for node in map(self._local_callable, arguments) if node is not None]
        if not callbacks:
            return
        others = frozenset().union(*(self._eval(a, env) for a in arguments if self._local_callable(a) is None))
        if isinstance(call.func, ast.Attribute):
            others |= self._eval(call.func.value, env)
        passed = others | _nested(others)
        for node in callbacks:
            self._walk_local(node, env, {name: passed for name in self._parameters(node)})

    def _call_effects(self, call: ast.Call, env: dict) -> None:
        func = call.func
        self._callbacks(call, env)
        local = self._local_callable(func)
        if local is not None:
            self._walk_local(local, env, self._call_bindings(local, call, env))
            return
        if isinstance(func, ast.Attribute):
            if func.attr in _MUTATORS:
                if isinstance(func.value, ast.Name) and func.value.id in ("dict", "list", "set") and call.args:
                    self._write(call.args[0], env, call.lineno)        # dict.update(target, ...)
                else:
                    self._write(func.value, env, call.lineno)
                if func.attr in _FILLERS:
                    for argument in (*call.args, *(k.value for k in call.keywords)):
                        self._hold(func.value, self._eval(argument, env), env)
        elif isinstance(func, ast.Name) and func.id == "setattr" and call.args:
            self._write(call.args[0], env, call.lineno)
        callee = self._callee(func, env)
        if callee is None:
            return
        summary = self.sources.summary(*callee)
        if summary is None:
            return
        private = callee[1].startswith("_")
        for param, argument in self._arguments(summary, call):
            tags = self._eval(argument, env)
            if param in summary.writes:
                level = "top" if "top" in summary.writes[param].values() else "nested"
                self._record(tags, level, call.lineno)
            if private and param in summary.edits:
                for _path, own in tags:
                    self.summary.edits.add(own)

    @staticmethod
    def _arguments(summary: Summary, call: ast.Call) -> list[tuple[str, ast.expr]]:
        pairs = []
        for index, argument in enumerate(call.args):
            if isinstance(argument, ast.Starred):
                break
            if index < len(summary.positional):
                pairs.append((summary.positional[index], argument))
        for keyword in call.keywords:
            if keyword.arg is not None and keyword.arg in summary.params:
                pairs.append((keyword.arg, keyword.value))
        return pairs

    def _callee(self, func: ast.expr, env: dict) -> tuple[str, str] | None:
        if isinstance(func, ast.Name):
            name = func.id
            if name in env:                               # a parameter or local holding a callable: unknown
                return None
            if name in self.local_imports:
                module_name, attribute = self.local_imports[name]
                try:
                    return self.sources.resolve(getattr(importlib.import_module(module_name), attribute))
                except (ImportError, AttributeError):
                    return None
            if name in self.defs:
                return self.module_name, name
            obj = self.namespace.get(name)
            return self.sources.resolve(obj) if obj is not None else None
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id not in env:
            owner = self.namespace.get(func.value.id)
            if isinstance(owner, types.ModuleType):
                obj = getattr(owner, func.attr, None)
                return self.sources.resolve(obj) if obj is not None else None
        return None

    # --- values ----------------------------------------------------------------------------------------------------
    def _eval(self, node: ast.AST | None, env: dict) -> frozenset:
        if node is None:
            return NOTHING
        if isinstance(node, ast.Name):
            return env.get(node.id, NOTHING)
        if isinstance(node, ast.Subscript):
            base = self._eval(node.value, env)
            return _shallow(base) if isinstance(node.slice, ast.Slice) else _nested(base)
        if isinstance(node, ast.Attribute):
            return _nested(self._eval(node.value, env))
        if isinstance(node, ast.Call):
            return self._call_result(node, env)
        if isinstance(node, ast.IfExp):
            return self._eval(node.body, env) | self._eval(node.orelse, env)
        if isinstance(node, ast.BoolOp):
            return frozenset().union(*(self._eval(value, env) for value in node.values))
        if isinstance(node, (ast.NamedExpr, ast.Starred, ast.Await)):
            return self._eval(node.value, env)
        if isinstance(node, ast.Dict):
            tags = NOTHING
            for key, value in zip(node.keys, node.values):
                tags |= _shallow(self._eval(value, env)) if key is None else _holding(self._eval(value, env))
            return tags
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            tags = NOTHING
            for element in node.elts:
                tags |= (_shallow(self._eval(element.value, env)) if isinstance(element, ast.Starred)
                         else _holding(self._eval(element, env)))
            return tags
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            inner = dict(env)
            for generator in node.generators:
                self._bind(generator.target, _nested(self._eval(generator.iter, inner)), inner)
            produced = node.value if isinstance(node, ast.DictComp) else node.elt
            return _holding(self._eval(produced, inner))
        if isinstance(node, ast.BinOp):
            return _shallow(self._eval(node.left, env) | self._eval(node.right, env))
        return NOTHING

    def _call_result(self, call: ast.Call, env: dict) -> frozenset:
        func = call.func
        local = self._local_callable(func)
        if local is not None:
            return self._walk_local(local, env, self._call_bindings(local, call, env))
        arguments = frozenset().union(*(self._eval(a, env) for a in call.args)) if call.args else NOTHING
        if isinstance(func, ast.Name) and func.id not in env and func.id not in self.defs:
            name = func.id
            if name in ("thaw", "deepcopy"):
                return _copied(arguments)
            if name == "freeze":
                return NOTHING                            # frozen: a change raises at once
            if name in _SHALLOW_BUILTINS:
                keywords = frozenset().union(*(self._eval(k.value, env) for k in call.keywords)) \
                    if call.keywords else NOTHING
                return _shallow(arguments) | _holding(keywords)
            if name in _HOLDING_BUILTINS:
                return _holding(arguments)
            if name == "next" and call.args:
                return _nested(self._eval(call.args[0], env))
            if name == "cast" and len(call.args) == 2:
                return self._eval(call.args[1], env)
        if isinstance(func, ast.Attribute):
            if isinstance(func.value, ast.Name) and func.value.id == "copy" and func.value.id not in env:
                if func.attr == "deepcopy":
                    return _copied(arguments)
                if func.attr == "copy":
                    return _shallow(arguments)
            base = self._eval(func.value, env)
            if base:
                if func.attr in _NESTED_READS:
                    return _nested(base)
                if func.attr == "copy":
                    return _shallow(base)
        callee = self._callee(func, env)
        if callee is None:
            return NOTHING
        summary = self.sources.summary(*callee)
        if summary is None or not summary.returns:
            return NOTHING
        passed = {param: self._eval(argument, env) for param, argument in self._arguments(summary, call)}
        result = NOTHING
        for path, param in summary.returns:
            if param in passed:
                result |= frozenset((_remap_path(path, apath), own) for apath, own in passed[param])
        return result
