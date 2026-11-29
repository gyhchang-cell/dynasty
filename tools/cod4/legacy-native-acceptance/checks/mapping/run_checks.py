"""Exercise the pinned SRG migration handler and Forge event without starting Forge."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
CACHE = ROOT / 'tools/cod4/sweep-receipt-research/.work/receipt-fix/native-compile/dependency-cache'
FORGE_CACHE = ROOT / 'tools/cod4/mob-load-acceptance/.work/gradle-home/caches/forge_gradle'
FORGE = FORGE_CACHE / 'maven_downloader/net/minecraftforge/forge/1.20.1-47.4.10/forge-1.20.1-47.4.10-universal.jar'
SRG = FORGE_CACHE / 'mcp_repo/net/minecraft/joined/1.20.1-20230612.114412/joined-1.20.1-20230612.114412-srg.jar'
LOOKUP = ROOT / 'build/cod4-legacy-overlay-linkage-20261120/migration-class-lookup.zip'
METHOD = 'com/dynasty/LegacyItemMappings.class'
EXPECTED = '12b3c9499d8eb5ad1b687832d70f6f70cbaf26633fefb0a79598a785ade7ef68'
JDK = Path('/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home/bin')
STUBS = {
    'net.minecraft.core.registries.BuiltInRegistries': """
import net.minecraft.resources.ResourceLocation;
public class BuiltInRegistries {
    public static final ResourceLocation f_256779_ = new ResourceLocation("minecraft:root");
}""",
    'com.dynasty.Dynasty': 'public class Dynasty { public static final org.slf4j.Logger LOGGER = org.slf4j.helpers.NOPLogger.NOP_LOGGER; }',
    'net.minecraft.world.item.Item': 'public class Item {}',
    'net.minecraft.world.item.Items': 'public class Items { public static final Item f_41852_ = new Item(); }',
    'net.minecraftforge.registries.IForgeRegistry': '''
import net.minecraft.resources.ResourceLocation;
public interface IForgeRegistry<T> {
    boolean containsKey(ResourceLocation key);
    T getValue(ResourceLocation key);
    ResourceLocation getKey(T value);
}''',
    'net.minecraftforge.registries.ForgeRegistries': '''
public class ForgeRegistries {
    public static IForgeRegistry<net.minecraft.world.item.Item> ITEMS;
}''',
}


def main():
    work = ROOT / 'build/legacy-mapping-event-checks'
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        out = Path(tmp)
        with ZipFile(LOOKUP) as candidate, ZipFile(FORGE) as forge:
            data = candidate.read(METHOD)
            if hashlib.sha256(data).hexdigest() != EXPECTED:
                raise ValueError('Migration handler changed')
            target = out / METHOD
            target.parent.mkdir(parents=True)
            target.write_bytes(data)
            for name in ('MissingMappingsEvent', 'MissingMappingsEvent$Mapping', 'MissingMappingsEvent$Action'):
                member = 'net/minecraftforge/registries/' + name + '.class'
                dest = out / member
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(forge.read(member))
        sources = [HERE / 'LegacyMappingEventChecks.java']
        for name, body in STUBS.items():
            package, _, cls = name.rpartition('.')
            path = out / (cls + '.java')
            path.write_text('package ' + package + ';\n' + body + '\n')
            sources.append(path)
        libraries = [out, SRG]
        for prefix in ('0097', '0105', '0053', '0049', '0270', '0590', '0891', '0124', '0032', '0608', '0666', '0083', '0327'):
            library, = CACHE.glob(prefix + '-*.jar')
            libraries.append(library)
        cp = os.pathsep.join(map(str, libraries))
        subprocess.run([JDK/'javac', '--release', '17', '-proc:none', '-encoding', 'UTF-8', '-cp', cp,
                        '-d', out, *sources], check=True, cwd=out)
        subprocess.run([JDK/'java', '-XX:-UsePerfData', '-Djava.awt.headless=true',
                        '-Djava.io.tmpdir=' + tmp, '-cp', cp,
                        'net.minecraftforge.registries.LegacyMappingEventChecks'], check=True, cwd=out)


if __name__ == '__main__':
    main()
