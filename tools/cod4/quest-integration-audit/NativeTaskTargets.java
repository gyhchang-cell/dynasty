import dev.ftb.mods.ftblibrary.snbt.SNBT;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import net.minecraft.nbt.CompoundTag;

/** Compare the equipment-to-quest table against task fields read by the shipped SNBT parser. */
class NativeTaskTargets {
    record Target(String kind, String id) {}

    static Target readTarget(CompoundTag task) {
        String kind = task.m_128461_("type");
        String value = switch (kind) {
            case "item" -> task.m_128469_("item").m_128461_("id");
            case "kill" -> task.m_128461_("entity");
            case "advancement" -> task.m_128461_("advancement");
            default -> "";
        };
        return new Target(kind, value);
    }

    static Set<Target> targets(String id, String type) {
        Set<Target> keys = new HashSet<>();
        switch (type) {
            case "armor" -> {
                for (String slot : List.of("helmet", "chestplate", "leggings", "boots")) {
                    keys.add(new Target("item", "dynasty:" + id + "_" + slot));
                    keys.add(new Target("advancement", "dynasty:cod4_obtain_" + id + "_" + slot));
                }
            }
            case "entity" -> keys.add(new Target("kill", "dynasty:" + id));
            case "interaction" -> keys.add(new Target("advancement", "dynasty:cod4_" + id));
            case "item", "weapon", "accessory" -> {
                keys.add(new Target("item", "dynasty:" + id));
                keys.add(new Target("advancement", "dynasty:cod4_obtain_" + id));
            }
            case "effect" -> { }
            default -> throw new AssertionError("Unknown table type " + type);
        }
        return keys;
    }

    public static void main(String[] args) throws Exception {
        Map<Target, Set<String>> nodes = new HashMap<>();
        int quests = 0;
        try (var files = Files.list(Path.of(args[0]))) {
            for (Path file : files.filter(p -> p.toString().endsWith(".snbt")).sorted().toList()) {
                String chapter = file.getFileName().toString().replaceFirst("\\.snbt$", "");
                var root = SNBT.readLines(Files.readAllLines(file));
                var section = root.m_128437_("quests", 10);
                quests += section.size();
                for (int i = 0; i < section.size(); i++) {
                    var quest = section.m_128728_(i);
                    var tasks = quest.m_128437_("tasks", 10);
                    String node = chapter + ":" + quest.m_128461_("id");
                    for (int j = 0; j < tasks.size(); j++) {
                        Target target = readTarget(tasks.m_128728_(j));
                        nodes.computeIfAbsent(target, ignored -> new TreeSet<>()).add(node);
                    }
                }
            }
        }
        List<String> rows = Files.readAllLines(Path.of(args[1]));
        List<String> header = Arrays.asList(rows.get(0).split("\t"));
        int links = 0;
        for (String row : rows.subList(1, rows.size())) {
            String[] fields = row.split("\t", -1);
            String id = fields[header.indexOf("CONTENT_ID")];
            String type = fields[header.indexOf("TYPE")];
            Set<String> expected = new TreeSet<>();
            for (Target key : targets(id, type)) expected.addAll(nodes.getOrDefault(key, Set.of()));
            String recorded = fields[header.indexOf("TASK_STAGE")];
            boolean unlinked = fields[header.indexOf("CURRENT_TASK")].equals("NO_CURRENT_TASK_LINK");
            if (expected.isEmpty() != unlinked || (!unlinked && !String.join(";", expected).equals(recorded)))
                throw new AssertionError("Mismatched FTB task links for " + type + "/" + id + ": " + expected);
            links += expected.size();
        }
        System.out.printf("Verified %d table rows and %d links against %d quests.%n", rows.size()-1, links, quests);
    }
}
