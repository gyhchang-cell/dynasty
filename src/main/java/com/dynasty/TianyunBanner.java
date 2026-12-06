package com.dynasty;

import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.DyeColor;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.entity.BannerPattern;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraftforge.registries.DeferredRegister;
import net.minecraftforge.registries.RegistryObject;

public final class TianyunBanner {
    static final DeferredRegister<BannerPattern> PATTERNS =
            DeferredRegister.create(Registries.BANNER_PATTERN, Dynasty.MODID);
    public static final TianyunBanner ESCORT = new TianyunBanner("escort");
    public static final TianyunBanner SEAL = new TianyunBanner("seal");
    public static final TianyunBanner PENNANT = new TianyunBanner("pennant");
    public static final TianyunBanner TRUST = new TianyunBanner("trust");
    public static final TianyunBanner PLEDGE = new TianyunBanner("pledge");
    static final java.util.List<TianyunBanner> STYLES = java.util.List.of(ESCORT, SEAL, PENNANT, TRUST, PLEDGE);

    private final RegistryObject<BannerPattern> pattern;
    private final String itemName;

    private TianyunBanner(String style) {
        String id = "tianyun_" + style;
        pattern = PATTERNS.register(id, () -> new BannerPattern(Dynasty.MODID + ":" + id));
        itemName = "item.dynasty." + id + "_banner";
    }

    public ItemStack stack() {
        var stack = new ItemStack(Items.WHITE_BANNER);
        var data = new net.minecraft.nbt.CompoundTag();
        data.put("Patterns", new BannerPattern.Builder()
                .addPattern(pattern.getHolder().orElseThrow(), DyeColor.WHITE).toListTag());
        BlockItem.setBlockEntityData(stack, BlockEntityType.BANNER, data);
        stack.setHoverName(Component.translatable(itemName));
        return stack;
    }
}
