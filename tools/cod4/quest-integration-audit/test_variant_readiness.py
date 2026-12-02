import unittest

from variant_readiness import classify_objective


class VariantObjectiveTest(unittest.TestCase):
    base = "dynasty:marching_wine"

    def test_presentation_and_nested_stack_ids_are_not_objectives(self):
        for task in (
            '{ type: "checkmark", icon: { item: "dynasty:marching_wine" } }',
            '{ type: "kill", entity: "dynasty:a", advancement: "dynasty:cod4_obtain_marching_wine" }',
            '{ type: "item", item: { id: "minecraft:barrel", tag: { item: "dynasty:marching_wine" } } }',
        ):
            with self.subTest(task=task):
                self.assertIsNone(classify_objective(task, self.base))

    def test_actual_item_and_advancement_targets(self):
        for task in (
            '{ type: "ftbquests:item", item: "dynasty:marching_wine" }',
            '{ type: "item", item: { Count: 1b, id: "dynasty:marching_wine" } }',
            '{ type: "advancement", advancement: "dynasty:cod4_obtain_marching_wine" }',
        ):
            with self.subTest(task=task):
                self.assertEqual("BASE_ID_ONLY_NOT_VARIANT_RECEIPT", classify_objective(task, self.base))

    def test_tagged_targets_need_separate_match_mode_review(self):
        for tag in ('{cod4WarmWine:1b}', '{display:{Name:"plain"}}', '{}'):
            task = '{ type: "item", item: { tag: ' + tag + ', id: "dynasty:marching_wine" } }'
            with self.subTest(tag=tag):
                self.assertEqual("TAGGED_STACK_REQUIRES_NBT_AND_MATCH_MODE_REVIEW", classify_objective(task, self.base))
