import ast
import hashlib
import json
import keyword
import logging
import math
import operator
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

LOG = logging.getLogger("uvicorn.error")
MAX_TEXT = 4000
MAX_NUMBER = 10**12
KINDS = {"string": str, "integer": int, "number": (int, float), "boolean": bool}
FUNCTIONS = {
    "abs": abs, "round": round, "len": len, "min": min, "max": max, "str": str,
    "lower": lambda text: text.lower(),
    "upper": lambda text: text.upper(),
    "strip": lambda text: text.strip(),
    "contains": lambda text, part: part in text,
}
BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
          ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}
UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg, ast.Not: operator.not_}
COMPARE = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
           ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge}
EXPRESSION_NODES = (
    ast.Constant, ast.Name, ast.Load, ast.UnaryOp, ast.BinOp, ast.IfExp, ast.Call, ast.Compare,
    ast.BoolOp, ast.And, ast.Or, ast.List, ast.Dict, ast.Subscript, ast.Slice,
    *BINARY, *UNARY, *COMPARE,
)


class Parameter(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    name: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,23}$")]
    type: Literal["string", "integer", "number", "boolean"]
    description: Annotated[str, Field(min_length=1, max_length=180)]


class CreateSkill(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    name: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{1,39}$")]
    description: Annotated[str, Field(min_length=1, max_length=400)]
    parameters: list[Parameter] = Field(max_length=8)
    source: Annotated[str, Field(min_length=1, max_length=6000)] = Field(
        description="Python-Code: genau def run(parameter, ...): gefolgt von genau einem return mit reinem Ausdruck."
    )


def bounded(value):
    if type(value) is str and len(value) <= MAX_TEXT:
        return value
    if type(value) in {int, float} and abs(value) <= MAX_NUMBER and math.isfinite(value):
        return value
    if value is None or type(value) is bool:
        return value
    raise ValueError("Text oder Zahl überschreitet das Skill-Limit, oder der Typ wird nicht unterstützt.")


def validate(spec):
    names = [param.name for param in spec.parameters]
    if len(set(names)) != len(names) or any(keyword.iskeyword(name) or name in FUNCTIONS for name in names):
        raise ValueError("Parameternamen müssen eindeutig sein und dürfen keine reservierten Namen verwenden.")
    try:
        tree = ast.parse(spec.source)
        compile(tree, f"<custom_{spec.name}>", "exec")
    except SyntaxError as error:
        raise ValueError(f"Python-Syntaxfehler in Zeile {error.lineno}: {error.msg}") from error
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        raise ValueError("Der Skill braucht genau eine Funktion def run(...).")
    function = tree.body[0]
    args = function.args
    if (function.name != "run" or function.decorator_list or function.returns or function.type_params
            or args.posonlyargs or args.kwonlyargs or args.defaults or args.vararg or args.kwarg
            or [item.arg for item in args.args] != names or any(item.annotation for item in args.args)
            or len(function.body) != 1 or not isinstance(function.body[0], ast.Return) or function.body[0].value is None):
        raise ValueError("Erwartet wird def run mit den deklarierten Parametern und einem einzelnen return-Ausdruck.")
    body = function.body[0].value
    nodes = list(ast.walk(body))
    if len(nodes) > 160 or any(not isinstance(node, EXPRESSION_NODES) for node in nodes):
        raise ValueError("Nur begrenzte, nebenwirkungsfreie Python-Ausdrücke sind zulässig.")
    call_names = {id(node.func) for node in nodes if isinstance(node, ast.Call)}
    for node in nodes:
        if isinstance(node, ast.Constant):
            bounded(node.value)
        elif isinstance(node, ast.Name) and node.id not in names and not (id(node) in call_names and node.id in FUNCTIONS):
            raise ValueError(f"Unbekannter Name: {node.id}.")
        elif isinstance(node, ast.Call) and (not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS or node.keywords):
            raise ValueError("Erlaubt sind nur die dokumentierten reinen Hilfsfunktionen.")
        elif isinstance(node, ast.Dict) and any(not isinstance(key, ast.Constant) or type(key.value) is not str for key in node.keys):
            raise ValueError("Ergebnisobjekte benötigen feste Textschlüssel.")
    return body


def evaluate(node, arguments):
    def value(child):
        return evaluate(child, arguments)

    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return arguments[node.id]
    if isinstance(node, ast.IfExp):
        return value(node.body if value(node.test) else node.orelse)
    if isinstance(node, ast.BoolOp):
        result = None
        for child in node.values:
            result = value(child)
            if bool(result) == isinstance(node.op, ast.Or):
                break
        return result
    if isinstance(node, ast.List):
        return [value(child) for child in node.elts]
    if isinstance(node, ast.Dict):
        return {key.value: value(child) for key, child in zip(node.keys, node.values, strict=True)}
    if isinstance(node, ast.Compare):
        left = value(node.left)
        for op, child in zip(node.ops, node.comparators, strict=True):
            right = value(child)
            if not COMPARE[type(op)](left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.Call):
        values = [value(child) for child in node.args]
        if node.func.id == "round" and len(values) == 2 and (type(values[1]) is not int or abs(values[1]) > 12):
            raise ValueError("round unterstützt höchstens zwölf Dezimalstellen.")
        return bounded(FUNCTIONS[node.func.id](*values))
    if isinstance(node, ast.UnaryOp):
        return bounded(UNARY[type(node.op)](value(node.operand)))
    if isinstance(node, ast.BinOp):
        left, right = value(node.left), value(node.right)
        if isinstance(node.op, ast.Add) and type(left) is str and type(right) is str:
            return bounded(left + right)
        if type(left) not in {int, float} or type(right) not in {int, float}:
            raise ValueError("Rechenoperatoren erwarten Zahlen. Text kann mit + verbunden werden.")
        return bounded(BINARY[type(node.op)](left, right))
    if isinstance(node, ast.Subscript):
        data = value(node.value)
        if type(data) is not str:
            raise ValueError("Index und Bereich sind nur für Text vorgesehen.")
        index = node.slice
        if isinstance(index, ast.Slice):
            index = slice(*(value(child) if child is not None else None for child in (index.lower, index.upper, index.step)))
        else:
            index = value(index)
        return bounded(data[index])
    raise ValueError("Unbekannter Python-Ausdruck.")


@dataclass(frozen=True)
class Skill:
    spec: CreateSkill
    body: ast.expr

    @property
    def name(self):
        return f"custom_{self.spec.name}"

    def schema(self):
        properties = {}
        for param in self.spec.parameters:
            info = {"type": param.type, "description": param.description}
            if param.type == "string":
                info["maxLength"] = MAX_TEXT
            if param.type in {"integer", "number"}:
                info.update(minimum=-MAX_NUMBER, maximum=MAX_NUMBER)
            properties[param.name] = info
        return {"type": "function", "function": {"name": self.name, "description": self.spec.description,
                "parameters": {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}}}

    def run(self, raw):
        if not isinstance(raw, str) or len(raw) > 40000:
            raise ValueError("Skill-Argumente fehlen oder sind zu groß.")
        arguments = json.loads(raw)
        if not isinstance(arguments, dict) or set(arguments) != {item.name for item in self.spec.parameters}:
            raise ValueError("Skill-Argumente stimmen nicht mit dem freigegebenen Schema überein.")
        for item in self.spec.parameters:
            expected = KINDS[item.type]
            if type(arguments[item.name]) not in (expected if isinstance(expected, tuple) else (expected,)):
                raise ValueError(f"Ungültiger Typ für {item.name}.")
            bounded(arguments[item.name])
        try:
            result = evaluate(self.body, arguments)
        except (ArithmeticError, IndexError, TypeError) as error:
            raise ValueError("Die Eingaben konnten mit diesem Skill nicht verarbeitet werden.") from error
        if len(json.dumps(result, ensure_ascii=False)) > 12000:
            raise ValueError("Das Skill-Ergebnis ist zu groß.")
        return result


class SkillRegistry:
    def __init__(self, directory: Path, database: Path):
        self.directory = directory
        self.database = database
        self.lock = RLock()
        self.loaded = {}
        directory.mkdir(parents=True, exist_ok=True)
        database.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS approved(name TEXT PRIMARY KEY, digest TEXT, metadata TEXT)")
            for name, digest, metadata in db.execute("SELECT name,digest,metadata FROM approved"):
                try:
                    spec = CreateSkill.model_validate_json(metadata)
                    skill = Skill(spec, validate(spec))
                    if skill.name != name:
                        raise ValueError("Skill-Dateiname weicht von der Freigabe ab.")
                    source = (directory / f"{name}.py").read_bytes()
                    if hashlib.sha256(source).hexdigest() != digest or source != self.encode(spec):
                        raise ValueError("Quelldatei weicht von der Freigabe ab.")
                    self.loaded[name] = skill
                except (OSError, ValueError):
                    LOG.warning("Ein lokal abgelegter Skill wurde übersprungen.")

    @staticmethod
    def encode(spec):
        return (spec.source.rstrip() + "\n").encode("utf-8")

    def get(self, name):
        return self.loaded.get(name)

    def schemas(self):
        with self.lock:
            return [skill.schema() for skill in self.loaded.values()]

    def draft(self, spec):
        skill = Skill(spec, validate(spec))
        if self.get(skill.name) or (self.directory / f"{skill.name}.py").exists():
            raise ValueError("Ein Skill mit diesem Namen existiert bereits.")
        return skill

    def activate(self, skill):
        source = self.encode(skill.spec)
        path = self.directory / f"{skill.name}.py"
        with self.lock:
            if skill.name in self.loaded or len(self.loaded) >= 50:
                raise ValueError("Skill-Name belegt oder maximal 50 Skills aktiv.")
            if self.directory.is_symlink() or self.directory.is_junction():
                raise ValueError("Der Skill-Ordner darf keine Verknüpfung sein.")
            created = False
            try:
                with path.open("xb") as file:
                    created = True
                    file.write(source)
                with closing(sqlite3.connect(self.database)) as db, db:
                    db.execute("INSERT INTO approved VALUES(?,?,?)",
                               (skill.name, hashlib.sha256(source).hexdigest(), skill.spec.model_dump_json()))
            except Exception:
                if created:
                    path.unlink()
                raise
            self.loaded[skill.name] = skill
        return {"name": skill.name, "file": str(path), "status": "Syntax geprüft und live aktiviert."}
