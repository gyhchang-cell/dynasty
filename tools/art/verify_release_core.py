"""Validate the official core or the core embedded in a release archive, offline."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from export_policy import load_mod_descriptor
from release_class_metadata import class_metadata


ROOT = Path(__file__).resolve().parents[2]
MOD = 'Lnet/minecraftforge/fml/common/Mod;'
SUBSCRIBER = MOD.removesuffix(';') + '$EventBusSubscriber;'
SUBSCRIBE = 'Lnet/minecraftforge/eventbus/api/SubscribeEvent;'
BUS = SUBSCRIBER.removesuffix(';') + '$Bus;'
DIST = 'Lnet/minecraftforge/api/distmarker/Dist;'
HANDLERS = {
    'com/dynasty/LegacyPlayerProgression': (
        'clonePlayer', '(Lnet/minecraftforge/event/entity/player/PlayerEvent$Clone;)V',
        ('net/minecraft/nbt/CompoundTag', 'm_128379_', '(Ljava/lang/String;Z)V')),
    'com/dynasty/LegacyItemMappings': (
        'missingItems', '(Lnet/minecraftforge/registries/MissingMappingsEvent;)V',
        ('net/minecraft/resources/ResourceLocation', 'm_135815_', '()Ljava/lang/String;')),
}


def release_properties(root):
    keys = {'mod_id', 'mod_version', 'minecraft_version', 'forge_version', 'loader_version_range',
            'minecraft_version_range', 'forge_version_range'}
    values = {}
    for line in (root / 'gradle.properties').read_text(encoding='utf-8').splitlines():
        key, _, value = line.strip().partition('=')
        if key in keys:
            if key in values or not value.strip():
                raise ValueError(f'重复或空白的发行属性：{key}')
            values[key] = value.strip()
    if values.keys() != keys:
        raise ValueError('Gradle 缺少发行属性：' + ', '.join(sorted(keys - values.keys())))
    return values


def manifest_attributes(raw):
    fields = {}
    previous = None
    for line in raw.decode('utf-8').splitlines():
        if not line:
            break
        if line.startswith(' ') and previous is not None:
            fields[previous] += line[1:]
        else:
            name, delimiter, value = line.partition(': ')
            key = name.casefold()
            if not name or not delimiter or key in fields:
                raise ValueError('无效或重复的 JAR manifest 属性')
            fields[key] = value
            previous = key
    return fields


def check_core(jar, properties):
    names = jar.namelist()
    if len(set(names)) != len(names):
        raise ValueError('本体 JAR 含有重复成员')
    issues = []
    mod_id, version = properties['mod_id'], properties['mod_version']
    descriptor = load_mod_descriptor(jar)
    declared = [(mod['modId'], mod.get('version')) for mod in descriptor.get('mods', [])]
    if declared != [(mod_id, version)] or descriptor.get('modLoader') != 'javafml':
        issues.append(f'mods.toml 应声明 javafml 和唯一模组 {mod_id}@{version}，实际模组：{declared}')
    if descriptor.get('loaderVersion') != properties['loader_version_range']:
        issues.append('mods.toml 的加载器版本范围与 gradle.properties 不一致')
    required = descriptor.get('dependencies', {}).get(mod_id, [])
    for dep, field in (('minecraft', 'minecraft_version_range'), ('forge', 'forge_version_range')):
        declared_ranges = [row.get('versionRange') for row in required
                           if row.get('modId') == dep and row.get('mandatory') is True]
        if declared_ranges != [properties[field]]:
            issues.append(f'mods.toml 缺少一致的 {dep} 强制版本范围')
    header = manifest_attributes(jar.read('META-INF/MANIFEST.MF')) if 'META-INF/MANIFEST.MF' in names else {}
    for field, value in (('specification-title', mod_id), ('implementation-version', version)):
        if header.get(field) != value:
            issues.append(f'JAR manifest 的 {field} 应为 {value}')

    required_classes = ('com/dynasty/Dynasty', *HANDLERS)
    missing = [owner + '.class' for owner in required_classes if owner + '.class' not in names]
    if missing:
        issues.append('本体缺少发行类：' + ', '.join(missing))
    for owner in required_classes:
        entry = owner + '.class'
        if entry not in names:
            continue
        try:
            metadata = class_metadata(jar.read(entry))
        except ValueError as error:
            issues.append(f'{entry} 无法读出类声明：{error}')
            continue
        if metadata['name'] != owner or metadata['access'] & 1 == 0 or metadata['major'] > 61:
            issues.append(f'{entry} 的实际类名、公开标志或 Java 17 兼容性不符')
            continue
        if owner == 'com/dynasty/Dynasty':
            if metadata['annotations'].get(MOD, {}).get('value') != mod_id:
                issues.append(f'{owner} 未用 @Mod 注册 {mod_id}')
            continue

        listener = metadata['annotations'].get(SUBSCRIBER, {})
        # Forge 1.20.1's EventBusSubscriber defaults to the Forge bus and both distributions.
        both = {(DIST, 'CLIENT'), (DIST, 'DEDICATED_SERVER')}
        if (listener.get('modid') != mod_id or listener.get('bus', (BUS, 'FORGE')) != (BUS, 'FORGE')
                or listener.get('value') is not None and set(listener['value']) != both):
            issues.append(f'{owner} 缺少 {mod_id} 的双端 Forge 事件订阅')
        name, signature, srg_ref = HANDLERS[owner]
        handler = metadata['methods'].get((name, signature))
        if (not handler or handler['access'] & 0x9 != 0x9 or not handler['has_code']
                or SUBSCRIBE not in handler['annotations']):
            issues.append(f'{owner}.{name}{signature} 缺少可执行的 public static @SubscribeEvent 方法')
        if srg_ref not in metadata['method_refs']:
            issues.append(f'{owner} 缺少 Forge SRG 调用 {srg_ref[1]}，请检查重映射产物')
        if owner == 'com/dynasty/LegacyPlayerProgression' and 'dynasty_manual_given' not in metadata['strings']:
            issues.append(f'{owner} 缺少已发说明书的存档凭证 dynasty_manual_given')
    return issues


def archive_metadata(jar, properties, suffix, member):
    issues = []
    if suffix == '.mrpack':
        index = json.loads(jar.read('modrinth.index.json'))
        deps = index.get('dependencies', {})
        values = (index.get('versionId'), deps.get('minecraft'), deps.get('forge'))
        install_path = member.removeprefix('overrides/').casefold()
        alternate_paths = {f'{side}-overrides/{install_path}' for side in ('client', 'server')}
        if (alternate_paths.intersection(name.casefold() for name in jar.namelist())
                or any(row['path'].casefold() == install_path for row in index.get('files', []))):
            issues.append('MRPACK 的平台覆盖或下载清单会再次写入同一本体安装路径')
    elif 'manifest.json' in jar.namelist():
        manifest = json.loads(jar.read('manifest.json'))
        target = manifest.get('minecraft', {})
        primary = [item.get('id') for item in target.get('modLoaders', []) if item.get('primary') is True]
        loader = None
        if len(primary) == 1 and isinstance(primary[0], str) and primary[0].startswith('forge-'):
            loader = primary[0].removeprefix('forge-')
        values = (manifest.get('version'), target.get('version'), loader)
        if manifest.get('overrides') != 'overrides' or not member.startswith('overrides/mods/'):
            issues.append('CurseForge ZIP 的 overrides 设置未指向实际内嵌本体')
    elif member.startswith('mods/'):
        return []  # The manual archive is a mods/config bundle rather than a launcher manifest.
    else:
        return ['含 overrides/mods 的 CurseForge ZIP 缺少 manifest.json']
    expected = (properties['mod_version'], properties['minecraft_version'], properties['forge_version'])
    if values != expected:
        issues.append(f'整合包声明的版本、Minecraft 或 Forge 不符：{values}，应为 {expected}')
    return issues


def check_artifact(path, properties, expected_core_sha=None):
    core_name = f"{properties['mod_id']}-{properties['mod_version']}.jar"
    suffix = path.suffix.lower()
    if suffix not in ('.jar', '.mrpack', '.zip'):
        raise ValueError(f'未知发行文件格式：{path.name}')
    with path.open('rb') as stream, ZipFile(stream) as artifact:
        if suffix == '.jar':
            issues = check_core(artifact, properties)
            if path.name != core_name:
                issues.append(f'本体文件名应为 {core_name}')
            stream.seek(0)
            digest = file_digest(stream, 'sha256').hexdigest()
        else:
            names = artifact.namelist()
            if len(names) != len(set(names)):
                raise ValueError('整合包中含有重复成员')
            candidates = [name for name in ('mods/' + core_name, 'overrides/mods/' + core_name) if name in names]
            if len(candidates) != 1:
                raise ValueError(f'整合包须恰好内嵌一个 {core_name}，实际找到：{candidates}')
            if suffix == '.mrpack' and not candidates[0].startswith('overrides/mods/'):
                raise ValueError('MRPACK 本体须位于 overrides/mods/')
            with artifact.open(candidates[0]) as core:
                # Read through EOF before seeking so the outer entry's CRC is checked too.
                digest = file_digest(core, 'sha256').hexdigest()
                core.seek(0)
                with ZipFile(core) as jar:
                    issues = check_core(jar, properties)
            issues += archive_metadata(artifact, properties, suffix, candidates[0])
    if expected_core_sha is not None and digest != expected_core_sha:
        issues.append(f'内嵌本体与本次构建的 SHA-256 不一致：{digest}，应为 {expected_core_sha}')
    return issues, digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--expected-core', type=Path, help='Explicit official build selected by Gradle')
    parser.add_argument('artifacts', type=Path, nargs='+', help='Core JAR, or a ZIP/MRPACK with an embedded Dynasty core')
    args = parser.parse_args()
    try:
        properties = release_properties(args.root)
        expected = None
        if args.expected_core is not None:
            errors, expected = check_artifact(args.expected_core, properties)
            if errors:
                raise ValueError(str(args.expected_core) + '\n  ' + '\n  '.join(errors))
    except (OSError, BadZipFile, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.exit(1, f'发行本体验证失败：{error}\n')
    ok = True
    for artifact in args.artifacts:
        try:
            issues, digest = check_artifact(artifact, properties, expected)
        except (OSError, BadZipFile, ValueError, KeyError, TypeError, AttributeError) as error:
            issues, digest = [str(error)], None
        if issues:
            ok = False
            print(f'发行验证失败：{artifact}')
            for issue in issues:
                print('  ' + issue)
        else:
            print(f'发行本体验证通过：{artifact} (SHA-256 {digest})')
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
