package com.dynasty.client;

import java.util.Arrays;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.*;
import net.minecraftforge.registries.ForgeRegistries;

/** Calls actual production classes against small, explicitly isolated API stand-ins. */
public final class BehaviorChecks {
    static int checks;
    static void check(boolean value, String message) {
        checks++;
        if (!value) throw new AssertionError(message);
    }
    static ItemStack stack(Item item, String namespace, String path) {
        if (namespace != null) ForgeRegistries.ITEMS.keys.put(item, new ResourceLocation(namespace, path));
        return new ItemStack(item);
    }
    static void tooltips() {
        // Positive controls ensure the ordinary language and currency path actually executes.
        var coin = stack(new Item(), "dynasty", "qa_coin");
        Minecraft.language = "zh_cn";
        check(DynastyItemInfo.lines(coin).get(0).contains("货币"), "Chinese positive control");
        Minecraft.language = "en_us";
        check(DynastyItemInfo.lines(coin).get(0).startsWith("Currency:"), "English positive control");
        check(DynastyItemInfo.lines(coin, false).isEmpty(), "includeGeneric=false control");
        check(!DynastyItemInfo.shortText(coin).isEmpty(), "short description positive control");
        // Synthetic eggs, not a claim that the live Forge registry was loaded.
        for (String language : new String[]{"zh_cn", "zh_tw", "en_us"}) {
            Minecraft.language = language;
            for (String namespace : new String[]{"dynasty", "minecraft", "other", null}) {
                var egg = stack(new SpawnEggItem(), namespace, "qa_spawn_egg");
                int beforeLanguage = Minecraft.languageReads;
                int beforeUsage = DynastyItemUsage.calls;
                check(DynastyItemInfo.lines(egg).isEmpty(), "egg default lines");
                check(DynastyItemInfo.lines(egg, false).isEmpty(), "egg nongeneric lines");
                check(DynastyItemInfo.shortText(egg).isEmpty(), "egg short description");
                check(Minecraft.languageReads == beforeLanguage, "egg stops before language lookup");
                check(DynastyItemUsage.calls == beforeUsage, "egg stops before usage fallback");
            }
        }
        check(DynastyItemInfo.lines(stack(new BlockItem(), "dynasty", "qa_block")).isEmpty(), "block generic lines suppressed");
        check(DynastyItemInfo.lines(stack(new PotionItem(), "dynasty", "qa_potion")).isEmpty(), "potion generic lines suppressed");
    }
    static void geometry() {
        for (int[] size : new int[][]{{20,20},{100,22},{200,20},{101,23},{2,2},{1,1}}) {
            int w=size[0], h=size[1];
            for (int r : new int[]{-5,0,1,3,6,999}) {
                var g = new GuiGraphics();
                RoundedUi.fill(g, 11, 13, w, h, r, 0xC0589876);
                check(g.inside(11,13,w,h), "rounded fill bounds");
                check(g.symmetric(11,13,w,h), "rounded fill reflection symmetry");
                check(g.maxAlpha() <= 0xC0, "fill does not increase requested alpha");
                check(g.alpha(11+w/2,13+h/2)>0, "fill has an interior");
                var clamped = new GuiGraphics();
                RoundedUi.fill(clamped,11,13,w,h,Math.max(0,Math.min(r,Math.min(w,h)/2)),0xC0589876);
                check(Arrays.equals(g.pixels,clamped.pixels), "radius clamp invariant");
            }
        }
        for (int[] size : new int[][]{{0,20},{20,0},{-1,20},{20,-1}}) {
            var g=new GuiGraphics();
            RoundedUi.fill(g,11,13,size[0],size[1],6,0xFFFFFFFF);
            check(g.maxAlpha()==0,"empty/negative fill is empty");
        }
        var rounded = new GuiGraphics();
        RoundedUi.fill(rounded,11,13,100,22,6,0xFFFFFFFF);
        check(rounded.alpha(11,13)==0,"rounded corner clears extreme corner");
        check(rounded.hasFractionalAlpha(),"rounded corner has fractional edge coverage");
        for (boolean active : new boolean[]{false,true})
            for (boolean focus : new boolean[]{false,true})
                for (boolean primary : new boolean[]{false,true}) {
                    var g=new GuiGraphics();
                    RoundedUi.button(g,11,13,100,22,active,focus,primary);
                    check(g.inside(11,13,100,24),"button paint including 2px shadow bounds");
                    check(g.alpha(61,24)>0,"button interior visible");
                }
        var ordinary=new GuiGraphics(); var focused=new GuiGraphics(); var disabled=new GuiGraphics();
        RoundedUi.button(ordinary,11,13,100,22,true,false,false);
        RoundedUi.button(focused,11,13,100,22,true,true,false);
        RoundedUi.button(disabled,11,13,100,22,false,false,false);
        check(!Arrays.equals(ordinary.pixels,focused.pixels),"focus has visible paint difference");
        check(!Arrays.equals(ordinary.pixels,disabled.pixels),"disabled has visible paint difference");
    }
    public static void main(String[] args) {
        tooltips(); geometry();
        System.out.println("behavior_checks="+checks+"; actual ItemInfo/RoundedUi; stand-in APIs only");
    }
}
