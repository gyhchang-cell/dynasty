"""Exercise the released wrapper-reset and wall-cache branches on a same-tick re-grab."""

from functools import cache
from hashlib import sha256
import json
from math import radians
from zipfile import ZipFile

from archive import HERE, REBUILD, RELEASE, read, ref
from controllers import PARSER, read_decoder
from release_program import OPCODES, CompiledClass, Method, Object
from run_jinwu_stun_expiry import ARRAY, ClockVM


BODY = "com/dynasty/blueprint/TemplateMob"
KIND = BODY + "$Kind"
MODEL = "com/dynasty/blueprint/client/TemplateMobModel"
OWNER = "com/dynasty/blueprint/client/TemplateSecondaryMotion"
MOTION = OWNER + "$Motion"
BONE = "software/bernie/geckolib/cache/object/GeoBone"
APPLY = Method(OWNER, "apply", f"(L{MODEL};L{BODY};F)V")
RESET = Method(OWNER, "reset", f"(L{MODEL};Ljava/lang/String;)V")
PARTS = ("shoulder", "elbow", "wrist", "thigh", "knee", "ankle")
SIDES = ("right", "left")
BONES = [f"{side}_climb_{part}" for side in SIDES for part in PARTS]
CACHE_FIELDS = ("ik", "ikY", "ikZ")
ENTRY, EXIT = 1822, 2015


class FixtureVM(ClockVM):
    @cache
    def program(self, method):
        if method == APPLY:
            body = {
                row["offset"]: (OPCODES[row["op"]] if row["op"] in OPCODES else int(row["op"][3:], 16),
                                bytes.fromhex(row["operands_hex"]), row.get("constant"))
                for row in self.classes[OWNER].method_body(method)
                if ENTRY <= row["offset"] < EXIT
            }
        else:
            body = super().program(method)
        aliases = {0x30: ARRAY + " / get / (Ljava/lang/Object;I)Ljava/lang/Object;",
                   0x32: ARRAY + " / get / (Ljava/lang/Object;I)Ljava/lang/Object;",
                   0x68: "fixture/Grip / multiply / (II)I"}
        return {pc: (0xb8, raw, aliases[op]) if op in aliases else (op, raw, reference)
                for pc, (op, raw, reference) in body.items()}


class ModelInputs:
    def __init__(self, binary, original_angles, new_angles):
        self.kind = Object(KIND)
        self.mob = Object(BODY, {"face": "south"})
        self.bones = {n: Object(BONE) for n in BONES}
        self.later_pose = new_angles
        self.model = Object(MODEL)
        self.motion = Object(MOTION, {"face": "south", "stance": [True, False, False, True], **original_angles})
        self.vm = FixtureVM({OWNER: binary}, self)
        self.solve_calls = 0

    @staticmethod
    def evaluate(method):
        return (method.name in {"set", "reset", "lambda$apply$3"}
                or method.name.startswith(("lambda$set$", "lambda$reset$")))

    def static(self, owner, name, descriptor):
        if owner == KIND and name == "BEAST":
            return self.kind
        return {"SIDES": SIDES, "IK_PARTS": PARTS}[name]

    def invoke(self, method, receiver, values):
        owner, name = method.owner, method.name
        if owner == BODY:
            return {"kind": self.kind, "m_6147_": self.mob.fields["face"] is not None,
                    "climbFace": self.mob.fields["face"], "skillId": 0}[name]
        if owner == "java/util/Arrays" and name == "fill":
            values[0][:] = [values[1]]*len(values[0])
            return None
        if owner == ARRAY and name == "get":
            return values[0][values[1]]
        if owner == "fixture/Grip" and name == "multiply":
            return values[0]*values[1]
        if owner == MODEL and name == "getBone":
            return self.bones[values[0]]
        if owner == "java/util/Optional" and name == "ifPresent":
            return values[0](receiver)
        if owner == BONE and name.startswith("set"):
            receiver.fields[name.removeprefix("set")] = values[0]
            return None
        if owner == OWNER and name == "solveClimb":
            self.solve_calls += 1
            self.motion.fields["face"] = self.mob.fields["face"]
            self.motion.fields.update({k: angles.copy() for k,angles in self.later_pose.items()})
            return None
        raise ValueError(f"Unexpected grip method {method}")

    def frame(self, face, new_tick):
        self.mob.fields["face"] = face
        for name in BONES:
            self.vm.run(RESET, None, [self.model, name])
        local = {0: self.model, 1: self.mob, 2: 0.0, 5: self.motion, 6: 100 if not new_tick else 101, 8: new_tick}
        self.vm.execute(APPLY, local, ENTRY, stop_before=EXIT)
        return {"face_input": face, "advance_input": new_tick, "cached_face": self.motion.fields["face"],
                "solve_calls_total": self.solve_calls,
                "applied_wrapper_euler_radians": {n: [round(b.fields[k], 7) for k in ("RotX", "RotY", "RotZ")] for n,b in self.bones.items()},
                "cache_radians": {k: list(self.motion.fields[k]) for k in CACHE_FIELDS}}


def from_pose(row):
    rotations = {k: value for limb in row["poses"]["current_release"].values()
                 for k,value in limb["rotations_degrees"].items() if "_climb_" in k}
    return {key: [radians(rotations[n][i]) for n in BONES] for i,key in enumerate(CACHE_FIELDS)}


def main():
    filename = OWNER + ".class"
    with ZipFile(RELEASE) as live, ZipFile(REBUILD) as rebuilt:
        data = live.read(filename)
        assert rebuilt.read(filename) == data
    binary = CompiledClass.read(read_decoder(PARSER), data)
    code = {row["offset"]: row for row in binary.method_body(APPLY)}
    assert code[ENTRY]["op"] == "op_2b" and code[1864]["constant"].split(" / ")[1] == "solveClimb"
    assert code[2012]["constant"].endswith(" / fill / ([FF)V")
    trace = HERE / "pose.json"
    rows = {r["server_tick"]: r for r in read(trace)["original_network"]["selected_trajectory"]}
    fixture = ModelInputs(binary, from_pose(rows[1108]), from_pose(rows[1095]))
    detached = fixture.frame(None, False)
    reattached = fixture.frame("north", False)
    next_tick = fixture.frame("north", True)
    assert len([x for x in detached["cache_radians"]["ikY"] + detached["cache_radians"]["ikZ"] if abs(x)>1e-6]) > 0
    assert all(all(value == 0 for value in triple) for triple in detached["applied_wrapper_euler_radians"].values())
    changed = {n: v for n,v in reattached["applied_wrapper_euler_radians"].items() if max(abs(v[1]), abs(v[2])) > 1e-6}
    assert changed and all(v[0] == 0 for v in changed.values()) and reattached["solve_calls_total"] == 0
    assert next_tick["solve_calls_total"] == 1
    print(json.dumps({
        "scope": "Conditional issued-class cache check. Two render observations in one client tick are imposed; no original archive demonstrates that delivery timing. Real IK is substituted by the known new target pose after its invocation is observed.",
        "release": ref(RELEASE), "release_member": filename, "release_member_sha256": sha256(data).hexdigest(),
        "fixture_pose_input": ref(trace), "detach": detached, "reattach_same_tick": reattached,
        "reattach_next_tick": next_tick, "reused_nonzero_y_or_z_wrappers": sorted(changed),
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
