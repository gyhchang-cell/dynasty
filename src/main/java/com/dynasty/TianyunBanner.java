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

final class TianyunBanner {
    static final DeferredRegister<BannerPattern> PATTERNS =
            DeferredRegister.create(Registries.BANNER_PATTERN, Dynasty.MODID);
    private static final RegistryObject<BannerPattern> ESCORT = PATTERNS.register(
            "tianyun_escort", () -> new BannerPattern("dynasty:tianyun_escort"));

    private TianyunBanner() {}

    static ItemStack stack() {
        var stack = new ItemStack(Items.WHITE_BANNER);
        var data = new net.minecraft.nbt.CompoundTag();
        data.put("Patterns", new BannerPattern.Builder()
                .addPattern(ESCORT.getHolder().orElseThrow(), DyeColor.WHITE).toListTag());
        BlockItem.setBlockEntityData(stack, BlockEntityType.BANNER, data);
        stack.setHoverName(Component.translatable("item.dynasty.tianyun_escort_banner"));
        return stack;
    }
}
