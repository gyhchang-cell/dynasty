"""Trace the shipped carrier through the Forge portal admission callbacks."""

import json

from deadline_loot_inputs import checked, expect, inputs
from run_army_carrier_native_signals import JOIN, NATIVE, SECTION, DestinationAdmission
from run_army_lifecycle_order import FORGE_INPUTS
from run_army_recall_storage_edges import (
    ARMY, END, ENTITY, EVENT_BUS, MENU, NETHER_LOCK, RITUAL, ROSTER, SOLDIER, SYMBOLS, TRAVEL, TRINKETS,
    load_purchase, tag_payload,
)
from run_fixture import AUDIT, pin


HANDOFF = "resume-20261203/cod6-army-carrier-handoff-order.json"
HANDOFF_SHA = "c57fc5cb6a1d2863c237dfd874530ea1849db128867161e0046e3d012cc73604"


class PortalTrace(DestinationAdmission):
    def __init__(self, classes, archived, policy):
        super().__init__(classes, archived, policy)
        self.trace = []
        self.origin = None

    def observe(self, event, actor):
        row, = self.roster["Soldiers"]
        carrier_id = row["Entity"]
        self.trace.append({
            "event": event,
            "source_discarded": self.origin.fields["discarded"],
            "source_in_level": self.visible_carriers.get((self.world, carrier_id)) is self.origin,
            "exact_destination_member": actor is not None and self.target_members.get(carrier_id) is actor,
            "recorded_dimension": row["Dimension"],
        })

    def invoke(self, method, receiver, args):
        token = method.owner, method.name
        if token == (EVENT_BUS, "post") and args[0].type_name == JOIN:
            self.observe("destination_join_event", args[0].fields["actor"])
        result = super().invoke(method, receiver, args)
        if token == (SECTION, "m_188346_"):
            self.observe("destination_section_add", args[0])
        if token == (ENTITY, "onAddedToWorld"):
            self.observe("destination_on_added", receiver)
        if token == (ENTITY, "m_142467_") and receiver is self.origin:
            expect(args == ["CHANGED_DIMENSION"], "An unexpected removal retired the source")
            self.observe("source_changed_dimension", self.target_members.get(receiver.fields["uuid"]))
        return result


def case(classes, saved, policy):
    world = PortalTrace(classes, saved, policy)
    world.origin = world.buy_record_to_active_carrier()
    before = tag_payload(world)
    world.observe("before_portal", None)
    returned = world.vm.invoke(TRAVEL, world.origin, [world.end])
    world.observe("portal_returned", returned)
    expected = [("before_portal", False, True, False), ("destination_join_event", False, True, False)]
    admit = policy == "accepted"
    if admit:
        expected.extend([("destination_section_add", False, True, True),
                         ("destination_on_added", False, True, True)])
    expected.extend([("source_changed_dimension", True, False, admit), ("portal_returned", True, False, admit)])
    actual = [(r["event"], r["source_discarded"], r["source_in_level"], r["exact_destination_member"])
              for r in world.trace]
    expect(actual == expected, f"Forge callback or source-removal order drift: {actual}")
    expect(returned is not None and returned.fields["f_19853_"] is world.end and tag_payload(world) == before,
           "Native travel did not preserve the old row or no longer returned a destination actor")
    return world.trace


def main():
    archive, saved = load_purchase()
    history = pin(checked(AUDIT / HANDOFF, HANDOFF_SHA))
    classes, binding = inputs({ARMY, MENU, ROSTER, TRINKETS, SOLDIER, NETHER_LOCK, RITUAL},
                              FORGE_INPUTS | SYMBOLS | NATIVE)
    output = {"scope": f"COD6 synchronous Forge callback order while transferring a carrier to {END}",
              "handoff_result": history, "archive_start": archive, "binding": binding,
              "accepted": case(classes, saved, "accepted"), "join_veto": case(classes, saved, "join_veto"),
              "native_game_status": "NOT_RUN", "formal_reference_credit": 0, "production_writes": 0,
              "limits": ["The real cached class methods select the callback order. Event dispatch, the exact membership "
                         "objects, and source-removal side effects are observed through inert seams.",
                         "Simultaneous in-memory source and destination visibility does not establish two ticking actors "
                         "or any order of persistent writes."]}
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
