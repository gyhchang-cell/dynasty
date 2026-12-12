"""Bounded evaluation of selected release class methods in a Python fixture.

This deliberately small instruction reader supports only the code exercised here.
Unknown instructions, calls and bootstrap methods fail the fixture.
"""
from dataclasses import dataclass, field
from functools import cache
from hashlib import sha256
import operator
import re
import struct


PARSER_SHA256 = "56c6f2f127bb7473afb24e0432554fad9b8d51117a80e57bb345081d0b496024"


@dataclass(eq=False)
class Object:
    type_name: str
    fields: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Method:
    owner: str
    name: str
    descriptor: str

    @classmethod
    def from_reference(cls, reference):
        return cls(*reference.split(" / "))

    @property
    def arguments(self):
        return arguments(self.descriptor)


@cache
def arguments(descriptor):
    parameters = descriptor[1:descriptor.index(")")]
    return tuple(re.findall(r"\[*L[^;]+;|\[*[ZBCSIJFD]", parameters))


@dataclass
class CompiledClass:
    scope: dict

    @classmethod
    def read(cls, decoder, data):
        scope = {"data": data, "print": lambda _: None}
        exec(decoder, scope)
        if scope["i"] != len(data):
            raise ValueError("Class contained unread bytes")
        return cls(scope)

    def constant(self, index):
        tag, *value = self.scope["cp"][index]
        if tag in (3, 5):
            return int.from_bytes(bytes.fromhex(value[0]), "big", signed=True)
        if tag in (4, 6):
            return struct.unpack(">f" if tag == 4 else ">d", bytes.fromhex(value[0]))[0]
        if tag in (7, 8):
            return self.scope["sym"](index)
        raise ValueError(f"Unsupported constant pool entry {tag}")

    def method_body(self, method):
        row, = (
            m for m in self.scope["methods"]
            if m["name"] == method.name and m["descriptor"] == method.descriptor
        )
        return row["instructions"]

    def allocate(self, name):
        return Object(name, {
            f["name"]: None if f["descriptor"][0] in "L[" else 0
            for f in self.scope["fields"]
        })


OPCODES = {
    "ldc": 0x12, "ldc_w": 0x13, "areturn": 0xB0, "return": 0xB1,
    "getstatic": 0xB2, "putstatic": 0xB3, "getfield": 0xB4, "putfield": 0xB5, "invokevirtual": 0xB6,
    "invokespecial": 0xB7, "invokestatic": 0xB8, "invokeinterface": 0xB9,
    "invokedynamic": 0xBA, "new": 0xBB, "checkcast": 0xC0, "dup": 0x59,
}


def integer_remainder(left, right):
    remainder = abs(left) % abs(right)
    return -remainder if left < 0 else remainder


BINARY = {
    0x60: operator.add, 0x61: operator.add, 0x63: operator.add, 0x64: operator.sub, 0x65: operator.sub,
    0x67: operator.sub, 0x6B: operator.mul, 0x6F: operator.truediv,
    0x70: integer_remainder, 0x71: operator.mod, 0x78: operator.lshift,
    0x7E: operator.and_, 0x80: operator.or_,
}
COMPARISONS = (operator.eq, operator.ne, operator.lt, operator.ge, operator.gt, operator.le)


def pop_arguments(stack, count):
    if not count:
        return []
    values = stack[-count:]
    if len(values) != count:
        raise ValueError("Bytecode stack underflow")
    del stack[-count:]
    return values


def read_decoder(path):
    data = path.read_bytes()
    if sha256(data).hexdigest() != PARSER_SHA256:
        raise ValueError("Class decoder pin has changed")
    original = "p=Path(sys.argv[1]);data=p.read_bytes();i=0"
    source = data.decode()
    if source.count(original) != 1:
        raise ValueError("Cannot adapt class decoder to memory input")
    return compile(source.replace(original, "i=0"), str(path), "exec")


class Evaluator:
    def __init__(self, classes, adapter):
        self.classes = classes
        self.adapter = adapter
        self.hits = set()

    @cache
    def program(self, method):
        return {
            row["offset"]: (
                OPCODES[row["op"]] if row["op"] in OPCODES else int(row["op"][3:], 16),
                bytes.fromhex(row["operands_hex"]),
                row.get("constant"),
            )
            for row in self.classes[method.owner].method_body(method)
        }

    def new(self, owner):
        if owner in self.classes:
            return self.classes[owner].allocate(owner)
        return self.adapter.new(owner)

    def invoke(self, method, receiver, values):
        if method.owner in self.classes and self.adapter.evaluate(method):
            return self.run(method, receiver, values)
        return self.adapter.invoke(method, receiver, values)

    def dynamic(self, cls, index, stack):
        tag, bootstrap, name_type = cls.scope["cp"][index]
        if tag != 18:
            raise ValueError("Expected an invocation constant")
        _, _, descriptor = cls.scope["sym"](name_type).partition(" / ")
        captured = pop_arguments(stack, len(arguments(descriptor)))
        recipe = cls.scope["boot"][bootstrap]
        name = recipe["handle"].split(" / ")[1]

        if name == "makeConcatWithConstants":
            template, = recipe["arguments"]
            parts = template.split("\x01")
            if len(parts) != len(captured) + 1 or "\x02" in template:
                raise ValueError("Unsupported string-concatenation recipe")
            return parts[0] + "".join(f"{value}{part}" for value, part in zip(captured, parts[1:]))

        if name != "metafactory":
            raise ValueError(f"Unknown bootstrap {name}")
        authority, reference = recipe["arguments"][1].removeprefix("handle ").split(" ", 1)
        method = Method.from_reference(reference)
        if authority == "6":
            return lambda *values: self.invoke(method, None, [*captured, *values])
        if authority == "5":
            return lambda *values: self.invoke(method, captured[0], [*captured[1:], *values])
        if authority == "8":
            def construct(*values):
                instance = self.new(method.owner)
                self.invoke(method, instance, [*captured, *values])
                return instance

            return construct
        raise ValueError(f"Unsupported method handle {authority}")

    def run(self, method, receiver, values):
        loc = {} if receiver is None else {0: receiver}
        slot = int(receiver is not None)
        for typ, value in zip(method.arguments, values, strict=True):
            loc[slot] = value
            slot += 2 if typ in ("J", "D") else 1
        return self.execute(method, loc, 0)

    def execute(self, method, loc, pc, stop_before=None):
        self.hits.add((method.owner, method.name))
        cls = self.classes[method.owner]
        stack = []
        body = self.program(method)
        for _ in range(10000):
            if pc == stop_before:
                if stack:
                    raise ValueError(f"Non-empty stack at slice exit in {method}")
                return None
            op, raw, ref = body[pc]
            next_pc = pc + 1 + len(raw)
            u = int.from_bytes(raw, "big")
            s = int.from_bytes(raw, "big", signed=True)
            if op == 0x01:
                stack.append(None)
            elif 0x02 <= op <= 0x08:
                stack.append(op - 3)
            elif op in (0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F):
                stack.append(op - (9 if op < 0x0B else 0x0B if op < 0x0E else 0x0E))
            elif op in (0x10, 0x11):
                stack.append(s)
            elif op in (0x12, 0x13, 0x14):
                stack.append(cls.constant(u))
            elif 0x15 <= op <= 0x19:
                stack.append(loc[u])
            elif 0x1A <= op <= 0x2D:
                stack.append(loc[(op - 0x1A) % 4])
            elif 0x36 <= op <= 0x3A:
                loc[u] = stack.pop()
            elif 0x3B <= op <= 0x4E:
                loc[(op - 0x3B) % 4] = stack.pop()
            elif op == 0x57:
                stack.pop()
            elif op == 0x59:
                stack.append(stack[-1])
            elif op in BINARY:
                right = stack.pop()
                stack.append(BINARY[op](stack.pop(), right))
            elif op == 0x84:
                loc[raw[0]] += int.from_bytes(raw[1:], "big", signed=True)
            elif op in (0x85, 0x87, 0x88):
                stack.append((float if op == 0x87 else int)(stack.pop()))
            elif op in (0x94, 0x95, 0x96, 0x97, 0x98):
                right, left = stack.pop(), stack.pop()
                if left != left or right != right:
                    stack.append(1 if op in (0x96, 0x98) else -1)
                else:
                    stack.append((left > right) - (left < right))
            elif 0x99 <= op <= 0xA7:
                if self.branch(op, stack):
                    next_pc = pc + s
            elif 0xAC <= op <= 0xB0:
                return stack.pop()
            elif op == 0xB1:
                return None
            elif op == 0xB2:
                stack.append(self.adapter.static(*ref.split(" / ")))
            elif op == 0xB3:
                self.adapter.put_static(*ref.split(" / "), stack.pop())
            elif op == 0xB4:
                stack.append(stack.pop().fields[ref.split(" / ")[1]])
            elif op == 0xB5:
                value = stack.pop()
                stack.pop().fields[ref.split(" / ")[1]] = value
            elif 0xB6 <= op <= 0xB9:
                callee = Method.from_reference(ref)
                values = pop_arguments(stack, len(callee.arguments))
                instance = None if op == 0xB8 else stack.pop()
                result = self.invoke(callee, instance, values)
                if not callee.descriptor.endswith(")V"):
                    stack.append(result)
            elif op == 0xBA:
                stack.append(self.dynamic(cls, int.from_bytes(raw[:2], "big"), stack))
            elif op == 0xBB:
                stack.append(self.new(ref))
            elif op == 0xC0:
                if stack[-1] is not None and not self.adapter.instance_of(stack[-1], ref):
                    raise TypeError(f"Bad cast to {ref}")
            elif op == 0xC1:
                stack.append(self.adapter.instance_of(stack.pop(), ref))
            elif op in (0xC6, 0xC7):
                if (stack.pop() is None) == (op == 0xC6):
                    next_pc = pc + s
            else:
                raise ValueError(f"Unsupported opcode {op:02x} in {method} at {pc}")
            pc = next_pc
        raise RuntimeError(f"Instruction limit exceeded in {method}")

    @staticmethod
    def branch(op, stack):
        if op == 0xA7:
            return True
        if op < 0x9F:
            return COMPARISONS[op - 0x99](stack.pop(), 0)
        right, left = stack.pop(), stack.pop()
        if op >= 0xA5:
            return (left is right) == (op == 0xA5)
        return COMPARISONS[op - 0x9F](left, right)

