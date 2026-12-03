"""Replay ghost-bird phase publication separately from its released body-loop clock."""

import json
from zipfile import ZipFile

from archive import HERE, RELEASE, ref, read
from controllers import CTRL, GECKO_JAR, LOOP, PARSER, read_decoder
from replay_release_clock import ANIM, CLOCK_END, QUEUE, PROCESS, Inputs
from release_program import CompiledClass, Method, Object
from run_jinwu_stun_expiry import DATA, JINWU, STATE, TIMED, ClockWorld


OWNER = "com/dynasty/blueprint/elite/GhostCarriageBird"
CLOCK = OWNER + "$1"
COMBAT = Method(OWNER, "combat", "()V")
SYNC = Method(OWNER, "sync", "()V")
RENDER = Method(OWNER, "visualAnimation", "()Ljava/lang/String;")
ADJUST = Method(CLOCK, "adjustTick", "(D)D")


class BirdPhaseFixture(ClockWorld):
    def actor(self, attack):
        actor = super().actor(attack)
        actor.fields["captive"] = None
        return actor

    @staticmethod
    def evaluate(method):
        if method.owner == OWNER:
            return method.name in {"sync", "phase", "skillId", "skillStart", "enemy"}
        return ClockWorld.evaluate(method)

    def static(self, owner, name, descriptor):
        return super().static(JINWU if owner == OWNER else owner, name, descriptor)

    def invoke(self, method, receiver, args):
        if method.owner == OWNER:
            method = Method(JINWU, method.name, method.descriptor)
        if method.owner == DATA:
            item = receiver.fields["f_135345_"][args[0]].fields
            if method.name == "m_135370_":
                return item["f_135391_"]
            if method.name == "m_135381_":
                item["f_135391_"] = args[1]
                return None
        return super().invoke(method, receiver, args)

    def phase_and_pose(self):
        pose = self.vm.execute(RENDER, {0: self.server}, 62)
        return {"tick": self.now, "logical_phase": self.vm.run(STATE, self.attack, [self.now]).fields["key"],
                "synced_phase_value": self.synced(self.server), "selected_alive_idle_or_stun_clip": pose}


class BirdLoopFixture(Inputs):
    def invoke(self, method, receiver, args):
        if method.owner == CLOCK and method.name == "getAnimationState":
            return receiver.fields["animationState"]
        if method.owner == CTRL and method.name == "adjustTick":
            return self.vm.run(ADJUST, receiver, args)
        if method.owner == OWNER and method.name == "skillStart":
            return -1
        return super().invoke(method, receiver, args)

    def loop_samples(self, first, period):
        anim = Object(ANIM, {"length": period})
        loop = Object(LOOP, {"implementation": "lambda$static$3"})
        stage = Object(QUEUE, {"animation": anim, "loopType": loop})
        bird = Object(OWNER)
        ctrl = Object(CLOCK, {"this$0": bird, "animatable": bird, "currentAnimation": stage,
                              "animationState": self.states["RUNNING"], "animationSpeedModifier": None,
                              "shouldResetTick": False, "tickOffset": float(first), "loop_resets": 0})
        rows = []
        for offset in (0, period-1, period, period+.5, period+1, period+2):
            time = first + offset
            sample = self.vm.run(ADJUST, ctrl, [time])
            loc = {0: ctrl, 1: sample, 3: time, 5: False}
            self.vm.execute(PROCESS, loc, 0, stop_before=CLOCK_END)
            rows.append({"elapsed_since_stunned_clip_started_fixture_ticks": offset, "keyframe_tick": loc[1],
                         "loop_resets_total": ctrl.fields["loop_resets"]})
        assert [row["keyframe_tick"] for row in rows][-4:] == [0, .5, 1, 2]
        return rows


def main():
    decoder = read_decoder(PARSER)
    with ZipFile(RELEASE) as mod, ZipFile(GECKO_JAR) as gecko:
        classes = {k: CompiledClass.read(decoder, mod.read(k + ".class")) for k in (OWNER, CLOCK, TIMED)}
        classes.update({k: CompiledClass.read(decoder, gecko.read(k + ".class")) for k in (CTRL, LOOP)})
    assert any(i["offset"] == 62 and i["op"] == "op_2a" for i in classes[OWNER].method_body(RENDER))
    archived = HERE / "ghost.json"
    archive = read(archived)
    rows = {}
    for key in ("local-20261011-bird-combat-solo41", "local-20261011-bird-combat-solo41-resume"):
        episode, = archive["same_entity_runtime"][key]["stun_windows"]
        deadline = episode["deadline"]
        fixture = BirdPhaseFixture(classes, None)
        fixture.attack.fields["stunnedUntil"] = deadline
        fixture.now = deadline-1
        fixture.vm.run(SYNC, fixture.server, [])
        sample_ticks = [deadline-1, deadline, deadline+1, deadline+episode["maximum_observed_overrun_ticks"]]
        actual = []
        for t in sample_ticks:
            fixture.now = t
            fixture.vm.run(COMBAT, fixture.server, [])
            actual.append(fixture.phase_and_pose())
        assert all(row["synced_phase_value"] == "STUN" for row in actual)
        assert all(row["selected_alive_idle_or_stun_clip"] == "stunned" for row in actual)
        assert actual[-1]["logical_phase"] == "IDLE"
        fixture.vm.run(SYNC, fixture.server, [])
        explicit = fixture.phase_and_pose()
        assert explicit["synced_phase_value"] == "IDLE" and explicit["selected_alive_idle_or_stun_clip"] == "fly"
        rows[key] = {"original_deadline": deadline, "fixture_no_target_no_skill": actual, "after_explicit_sync_control": explicit}
    clips = BirdLoopFixture(classes).loop_samples(400, archive["authored_body_tracks"]["stunned"]["period_ticks"])
    print(json.dumps({"scope": "Installed class interpreter with synthetic idle/no-target actor and data accessor. Gecko calculations begin at established RUNNING and stop before the bone application. Does not exercise packets, rendering or autonomous navigation.",
                      "input_archive": ref(archived), "release": ref(RELEASE), "gecko": ref(GECKO_JAR),
                      "phase_handoff": rows, "independent_local_loop": clips}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
