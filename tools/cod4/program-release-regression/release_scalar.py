"""Scalar instructions used by newer fixtures without changing prior fixture pins."""

from functools import cache
from operator import mul, neg
from struct import pack, unpack

from release_program import Evaluator


OWNER = "fixture/Scalar"


def float32(value):
    return unpack(">f", pack(">f", value))[0]


class ScalarEvaluator(Evaluator):
    @cache
    def program(self, method):
        # Retain the original instruction length and branch targets.
        aliases = {
            0x67: (0x65, None),  # dsub
            0x77: (0xB8, f"{OWNER} / dneg / (D)D"),
            0x85: (0xB8, f"{OWNER} / i2l / (I)J"),
            0xAF: (0xB0, None),  # dreturn
            0x90: (0xB8, f"{OWNER} / d2f / (D)F"),
            0x6A: (0xB8, f"{OWNER} / fmul / (FF)F"),
        }
        return {
            pc: (aliases[op][0], raw, aliases[op][1]) if op in aliases else (op, raw, reference)
            for pc, (op, raw, reference) in super().program(method).items()
        }

    def invoke(self, method, receiver, values):
        if method.owner != OWNER:
            return super().invoke(method, receiver, values)
        operation = {"dneg": neg, "i2l": int, "d2f": float32, "fmul": lambda a, b: float32(mul(a, b))}
        return operation[method.name](*values)
