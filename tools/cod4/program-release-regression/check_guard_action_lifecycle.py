"""Execute the previously untested guard cooldown, retaliation and unload edges."""

from hashlib import sha256
import json
from zipfile import ZipFile

from check_guard_active_alliance import (
    ACTIONS, ADDITION, BASE_METHOD, CORE, ENTITY, Fixture, LIVING, MC, MOB, PARSER, PINS,
    SOURCE, Method, Object, components, load_class, must, read_decoder, vec,
)


class Lifecycle(Fixture):
    def __init__(self, classes, action):
        super().__init__(classes, action, source_overlay=True)
        self.now = 10
        self.loaded = True
        self.effects = []
        self.lookups = []
        self.parent_hits = []
        self.world.fields["f_46443_"] = False
        self.mob.fields.update(combatActions=self.action, cropFleeOrigin=None, removed=False)

    @staticmethod
    def new(name):
        must(name == MC + "world/effect/MobEffectInstance", f"Unexpected Java allocation: {name}")
        return Object(name)

    def invoke(self, method, receiver, values):
        name = method.name
        if name == "m_46467_":
            return self.now
        if name == "m_8791_":
            self.lookups.extend(values)
            return super().invoke(method, receiver, values) if self.loaded else None
        if name in {"m_6084_", "m_213877_"}:
            removed = receiver.fields.get("removed", False)
            return not removed if name == "m_6084_" else removed
        if name == "m_146870_":
            receiver.fields["removed"] = True
            return None
        if name == "<init>" and receiver.type_name == MC + "world/effect/MobEffectInstance":
            receiver.fields["effect"] = tuple(values)
            return None
        if name == "m_7292_":
            effect, = values
            self.effects.append(effect.fields["effect"])
            receiver.fields["slow"] = True
            return True
        if name == "m_7327_" and method.owner == MC + "world/entity/PathfinderMob":
            self.parent_hits.append(values[0].fields["uuid"])
            return True
        return super().invoke(method, receiver, values)

    def bind(self):
        method = Method(ACTIONS, "bind", f"(L{LIVING};I)Z")
        return bool(self.vm.run(method, self.action, [self.enemy, 18]))

    def melee_prefix(self):
        # Stop right after the real guard check and the parent attack call.
        method = Method(MOB, "m_7327_", f"(L{ENTITY};)Z")
        return self.vm.execute(method, {0: self.mob, 1: self.enemy}, 0, stop_before=64)


def run():
    source = SOURCE.read_text()
    must(BASE_METHOD.replace("\n        }", ADDITION + "\n        }", 1) in source,
         "Alliance branch changed; rebind the source overlay")
    decoder = read_decoder(PARSER)
    with ZipFile(CORE) as archive:
        classes = {name: load_class(archive, decoder, name, pin) for name, pin in PINS.items()}
    cases = {}

    hold = Lifecycle(classes, "hold")
    must(hold.bind() and hold.effects == [("slow", 18, 4)], "Legal initial bind failed")
    hold.enemy.fields["team"] = "palace"
    hold.advance()
    fields = hold.action.fields
    must(fields["holdTicks"] == 0 and fields["heldId"] == "zombie" and fields["holdAnchor"] is not None
         and fields["holdReady"] == 90 and hold.enemy.fields["slow"], "Unexpected residual hold state")
    must(hold.melee_prefix() == 0 and not hold.parent_hits, "Ally entered the parent melee call")
    cases["ally_cancel_residue"] = {"hold_ticks": 0, "retained_uuid": "zombie",
                                    "deadline": 90, "existing_slow": True, "parent_hits": []}
    hold.enemy.fields["team"] = None
    hold.now = 89
    must(hold.melee_prefix() is None and hold.parent_hits == ["zombie"], "Legal melee was refused")
    must(not hold.bind() and len(hold.effects) == 1 and fields["holdTicks"] == 0, "Bind escaped cooldown")
    cases["legal_retaliation_before_rebind_deadline"] = {"parent_hits": 1, "new_bind": False}
    hold.now = 90
    new_anchor = vec(1, 0, 1)
    hold.enemy.fields["position"] = new_anchor
    must(hold.bind() and len(hold.effects) == 2 and fields["holdTicks"] == 18
         and fields["holdAnchor"] is new_anchor and fields["holdReady"] == 170, "Exact-boundary rebind failed")
    cases["rebind_at_exact_deadline"] = {"hold_ticks": 18, "new_deadline": 170, "new_anchor": [1, 0, 1]}

    for action in ("charge", "hold"):
        unloaded = Lifecycle(classes, action)
        prior_velocity = vec(.28, .3, 0)
        unloaded.mob.fields["velocity"] = prior_velocity
        unloaded.loaded = False
        unloaded.enemy.fields["removed"] = True
        result = unloaded.advance()
        before_reentry = len(unloaded.lookups)
        unloaded.loaded = True
        unloaded.enemy.fields["removed"] = False
        resumed = unloaded.advance()
        must(not result["ai_target_retained"] and not result["charge_age"] and not result["hold_ticks"]
             and not resumed["velocity_writes"] and not resumed["animations"]
             and len(unloaded.lookups) == before_reentry == 1, f"Stale UUID resumed {action}")
        must(unloaded.mob.fields["velocity"] is prior_velocity, "Cancellation changed existing motion")
        if action == "charge":
            stale = unloaded.action.fields
            must(stale["targetId"] is None and components(stale["launch"]) == (0, 0, 0),
                 "Charge target or launch vector survived")
        cases[f"unloaded_target_{action}"] = {"lookups": before_reentry, "writes_after_return": 0,
                                             "preexisting_velocity_untouched_at_skill_boundary": True}

    owner_gone = Lifecycle(classes, "hold")
    owner_gone.players.clear()
    ai = Method(MOB, "m_8107_", "()V")
    owner_gone.vm.execute(ai, {0: owner_gone.mob}, 0, stop_before=41)
    must(owner_gone.mob.fields["removed"] and owner_gone.mob.fields["target"] is None
         and not owner_gone.lookups and not owner_gone.motion, "Missing owner reached skill execution")
    cases["owner_absent_when_guard_ticks"] = {"guard_discarded": True, "target_lookups": 0}

    reload_case = Lifecycle(classes, "charge")
    must(reload_case.bind(), "Reload precondition missing bind")
    data_reader = Method(MOB, "m_7378_", f"(L{MC}nbt/CompoundTag;)V")
    reload_case.vm.execute(data_reader, {0: reload_case.mob}, 229, stop_before=236)
    reset = reload_case.action.fields
    must(reset["targetId"] is None and reset["heldId"] is None and reset["holdAnchor"] is None
         and not reset["holdTicks"] and not reset["age"], "Read did not reset active action")
    # Fresh entities do not restore holdReady. reset() alone leaves the live object's deadline.
    must(reset["holdReady"] == 90 and classes[ACTIONS].allocate(ACTIONS).fields["holdReady"] == 0,
         "Cooldown boundary between reset and fresh object changed")
    cases["load_reset_and_fresh_object"] = {"active_targets_cleared": True, "same_object_deadline": 90,
                                                "fresh_object_deadline": 0}
    print(json.dumps({"guard_source_sha256": sha256(SOURCE.read_bytes()).hexdigest(),
                      "class_sha256": PINS, "cases": cases}, indent=2))


if __name__ == "__main__":
    run()
