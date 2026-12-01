import java.io.ByteArrayInputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.HexFormat;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.NbtIo;
import net.minecraft.network.FriendlyByteBuf;
import net.minecraft.resources.ResourceLocation;
import net.minecraftforge.registries.ForgeRegistry.Snapshot;

/** Exercise the shipped disk and login codecs entirely in memory on pinned QA inputs. */
public final class LegacySnapshotChecks {
    private static final ResourceLocation LEDGER = new ResourceLocation("dynasty:quest_ledger");
    private static final ResourceLocation HEALING = new ResourceLocation("dynasty:healing_talisman");
    private static final ResourceLocation BOOK = new ResourceLocation("ftbquests:book");
    private static final ResourceLocation PROTECTION = new ResourceLocation("dynasty:vajra_talisman");

    private static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    private static void equalSnapshot(Snapshot actual, Snapshot expected) {
        require(actual.ids.equals(expected.ids), "Numeric palette changed");
        require(actual.aliases.equals(expected.aliases), "Alias mapping changed");
        require(actual.blocked.equals(expected.blocked), "Blocked numeric IDs changed");
        require(actual.overrides.equals(expected.overrides), "Registry override ownership changed");
    }

    private static int verifyWire(Snapshot snapshot) {
        FriendlyByteBuf first = snapshot.getPacketData();
        int length = first.readableBytes();
        FriendlyByteBuf second = snapshot.getPacketData();
        equalSnapshot(Snapshot.read(first), snapshot);
        require(first.readableBytes() == 0 && second.readableBytes() == length, "Packet cursor shared");
        equalSnapshot(Snapshot.read(second), snapshot);
        require(second.readableBytes() == 0, "Trailing bytes in snapshot packet");
        // Both returned slices share one underlying reference owned by this isolated fixture.
        first.release();
        return length;
    }

    private static void inspect(Path level, String expectedHash) throws Exception {
        byte[] raw = Files.readAllBytes(level);
        require(HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(raw)).equals(expectedHash),
                "Private QA input changed");
        CompoundTag item = NbtIo.m_128939_(new ByteArrayInputStream(raw))
                .m_128469_("fml").m_128469_("Registries").m_128469_("minecraft:item");
        Snapshot original = Snapshot.read(item);
        require(original.ids.containsKey(LEDGER), "Old quest ledger absent from palette");
        equalSnapshot(Snapshot.read(original.write()), original);
        int originalBytes = verifyWire(original);
        Snapshot projected = Snapshot.read(item);
        require(!projected.aliases.containsKey(LEDGER) && !projected.aliases.containsKey(HEALING),
                "Input already carries migration aliases");
        projected.aliases.put(LEDGER, BOOK);
        projected.aliases.put(HEALING, PROTECTION);
        equalSnapshot(Snapshot.read(projected.write()), projected);
        int projectedBytes = verifyWire(projected);
        equalSnapshot(Snapshot.read(item), original);
        System.out.printf("%s palette=%d oldLedgerId=%d oldHealingId=%s oldAliases=%d "
                        + "originalWire=%d projectedWire=%d%n", level.getFileName(), original.ids.size(),
                original.ids.getInt(LEDGER), original.ids.get(HEALING), original.aliases.size(),
                originalBytes, projectedBytes);
    }

    public static void main(String[] args) throws Exception {
        for (int i = 0; i < args.length; i += 2) inspect(Path.of(args[i]), args[i + 1]);
    }
}
