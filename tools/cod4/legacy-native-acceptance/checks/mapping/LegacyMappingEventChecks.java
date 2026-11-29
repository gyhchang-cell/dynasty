package net.minecraftforge.registries;

import com.dynasty.LegacyItemMappings;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.Items;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;

/** The handler, event, mappings and resource keys are production bytecode.
 * Only item identities and the backing registry contents are supplied by the fixture. */
public final class LegacyMappingEventChecks {
    private static final class Pool implements IForgeRegistry<Item> {
        final Map<ResourceLocation, Item> entries = new HashMap<>();
        final Map<Item, ResourceLocation> names = new IdentityHashMap<>();
        public boolean containsKey(ResourceLocation id) { return entries.containsKey(id); }
        public Item getValue(ResourceLocation id) { return entries.get(id); }
        public ResourceLocation getKey(Item item) { return names.get(item); }

        Item add(String key) {
            Item item = new Item();
            ResourceLocation id = new ResourceLocation(key);
            entries.put(id, item);
            names.put(item, id);
            return item;
        }
    }

    private static int checks;
    private static MissingMappingsEvent.Mapping<Item> entry(Pool pool, String key, int number) {
        return new MissingMappingsEvent.Mapping<>(pool, pool, new ResourceLocation(key), number);
    }

    private static void expect(MissingMappingsEvent.Mapping<Item> mapping, Item target) {
        var action = target == null ? MissingMappingsEvent.Action.DEFAULT : MissingMappingsEvent.Action.REMAP;
        if (mapping.action != action || mapping.target != target) {
            throw new AssertionError(mapping.getKey() + " has action " + mapping.action);
        }
        checks++;
    }

    private static void checkBook(String label, boolean ftb, boolean guide, boolean charm,
                                  boolean wrongReverse, boolean air, boolean nullBook) {
        Pool pool = new Pool();
        ForgeRegistries.ITEMS = pool;
        Item book = ftb ? pool.add("ftbquests:book") : null;
        Item manual = guide ? pool.add("dynasty:dynasty_guide") : null;
        Item vajra = charm ? pool.add("dynasty:vajra_talisman") : null;
        var bookKey = new ResourceLocation("ftbquests:book");
        if (wrongReverse) pool.names.put(book, new ResourceLocation("other:book"));
        if (air) {
            pool.entries.put(bookKey, Items.f_41852_);
            pool.names.put(Items.f_41852_, bookKey);
        }
        if (nullBook) pool.entries.put(bookKey, null);
        var ledger = entry(pool, "dynasty:quest_ledger", 42);
        var healing = entry(pool, "dynasty:healing_talisman", 43);
        var foreign = entry(pool, "foreign:quest_ledger", 44);
        var other = entry(pool, "dynasty:another_item", 45);
        List<MissingMappingsEvent.Mapping<?>> batch = List.of(ledger, healing, foreign, other);
        LegacyItemMappings.missingItems(new MissingMappingsEvent(Registries.f_256913_, pool, batch));
        expect(ledger, ftb && !wrongReverse && !air && !nullBook ? book : manual);
        expect(healing, vajra);
        expect(foreign, null);
        expect(other, null);
        if (ledger.getId() != 42 || healing.getId() != 43) throw new AssertionError(label);
        System.out.println("PASS " + label);
    }

    public static void main(String[] args) {
        checkBook("registered FTB book wins", true, true, true, false, false, false);
        checkBook("built-in guide fallback", false, true, true, false, false, false);
        checkBook("both targets absent", false, false, false, false, false, false);
        checkBook("mismatched reverse key", true, true, true, true, false, false);
        checkBook("AIR under the expected key", true, true, true, false, true, false);
        checkBook("present key with null value", true, false, true, false, false, true);
        Pool pool = new Pool();
        ForgeRegistries.ITEMS = pool;
        pool.add("ftbquests:book");
        var ledger = entry(pool, "dynasty:quest_ledger", 7);
        // Forge dispatches missing mappings separately per registry.
        LegacyItemMappings.missingItems(new MissingMappingsEvent(Registries.f_256747_, pool, List.of(ledger)));
        expect(ledger, null);
        System.out.println("PASS foreign registry");

        var charmKey = new ResourceLocation("dynasty:vajra_talisman");
        var wrong = pool.add("other:charm");
        pool.entries.put(charmKey, wrong);
        var healing = entry(pool, "dynasty:healing_talisman", 9);
        LegacyItemMappings.missingItems(new MissingMappingsEvent(Registries.f_256913_, pool, List.of(healing)));
        expect(healing, null);
        var repaired = pool.add("dynasty:vajra_talisman");
        LegacyItemMappings.missingItems(new MissingMappingsEvent(Registries.f_256913_, pool, List.of(healing)));
        expect(healing, repaired);
        System.out.println("PASS healing charm reverse lookup and retry; total mapping decisions " + checks);
    }
}
