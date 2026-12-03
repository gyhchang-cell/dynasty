"""Copy the ordinary play mod set without treating build outputs as dependencies."""

import argparse
from collections import defaultdict
import filecmp
import os
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZipFile

from export_policy import load_mod_descriptor, runtime_jar


MANIFEST = '.dynasty-pack-jars.txt'
DYNASTY_ID = 'dynasty'
QA_ID = 'dynastyaudit'


def forge_ids(path):
    try:
        with ZipFile(path) as jar:
            return {mod['modId'] for mod in load_mod_descriptor(jar).get('mods', [])}
    except (OSError, BadZipFile, ValueError, KeyError, TypeError) as error:
        raise ValueError(f'无法读取模组声明 {path}: {error}') from error


def mod_sources(core, staged):
    if not core.is_file() or forge_ids(core) != {DYNASTY_ID}:
        raise ValueError(f'当前构建产物须声明唯一的 Dynasty 模组 ID：{core}')
    if not staged.is_dir():
        raise ValueError(f'缺少整合包依赖目录：{staged}')
    selected = {core.name: (core, {DYNASTY_ID})}
    for path in sorted(staged.iterdir()):
        if not path.is_file() or not runtime_jar(path.name) or path.name.casefold() == core.name.casefold():
            continue
        ids = forge_ids(path)
        if ids & {DYNASTY_ID, QA_ID}:
            continue
        selected[path.name] = (path, ids)
    return selected


def safe_name(name):
    return (name and '\\' not in name and '/' not in name and ':' not in name
            and name.lower().endswith('.jar'))


def plan_sync(core, staged, target, excluded=()):
    if target.resolve() in (staged.resolve(), core.resolve().parent):
        raise ValueError(f'实例目标不能是依赖暂存或构建产物目录：{target}')
    blocked = {name.casefold() for name in excluded}
    if core.name.casefold() in blocked or not all(safe_name(name) for name in excluded):
        raise ValueError('不兼容模组名单必须只含 JAR 文件名')
    sources = {name: item for name, item in mod_sources(core, staged).items() if name.casefold() not in blocked}
    folded = {name.casefold() for name in sources}
    if len(folded) != len(sources):
        raise ValueError('整合包依赖含有只差大小写的 JAR 文件名')

    manifest = target / MANIFEST
    if manifest.is_symlink():
        raise ValueError(f'同步清单不能是符号链接：{manifest}')
    previous = set(manifest.read_text(encoding='utf-8').splitlines()) if manifest.is_file() else set()
    stale = {name for name in previous if safe_name(name) and name.casefold() not in folded}
    stale.update(excluded)
    installed = target.iterdir() if target.is_dir() else ()
    duplicate_ids = defaultdict(list)
    for name, (_, ids) in sources.items():
        for mod_id in ids:
            duplicate_ids[mod_id].append(name)
    for path in installed:
        if path.name.casefold() in blocked:
            if path.is_file() or path.is_symlink():
                stale.add(path.name)
            continue
        if not path.is_file() or not safe_name(path.name) or path.name in stale or path.name in sources:
            continue
        if path.name.casefold() in folded:
            raise ValueError(f'目标目录含有只差大小写的 JAR：{path}')
        ids = forge_ids(path)
        if QA_ID in ids:
            raise ValueError(f'普通实例中已有未受同步管理的 QA 模组：{path}')
        for mod_id in ids:
            duplicate_ids[mod_id].append(path.name)
    collisions = [f'{mod_id}: {", ".join(names)}' for mod_id, names in sorted(duplicate_ids.items()) if len(names) > 1]
    if collisions:
        raise ValueError('普通实例的 Forge 模组 ID 重复：' + '；'.join(collisions))
    return {name: path for name, (path, _) in sources.items()}, stale


def write_atomic(target, writer):
    with NamedTemporaryFile(dir=target.parent, prefix='.dynasty-sync-', delete=False) as file:
        temporary = Path(file.name)
    try:
        writer(temporary)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def write_manifest(target, names):
    content = ''.join(f'{name}\n' for name in sorted(names))
    write_atomic(target / MANIFEST, lambda path: path.write_text(content, encoding='utf-8'))


def sync_mods(core, staged, target, excluded=()):
    sources, stale = plan_sync(core, staged, target, excluded)
    target.mkdir(parents=True, exist_ok=True)
    # A retry can retire files from a partially applied plan, even if staging changed in between.
    write_manifest(target, stale | sources.keys())
    for name, source in sources.items():
        destination = target / name
        if destination.is_symlink() or not destination.is_file() or not filecmp.cmp(source, destination, shallow=False):
            write_atomic(destination, lambda path: shutil.copy2(source, path))
    # Only remove previous managed entries and the HMCL incompatibilities supplied by its caller.
    for name in sorted(stale):
        path = target / name
        if path.is_file() or path.is_symlink():
            path.unlink()
    write_manifest(target, sources)
    return sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--core-jar', required=True, type=Path)
    parser.add_argument('--staged-mods', required=True, type=Path)
    parser.add_argument('--target', required=True, type=Path)
    parser.add_argument('--exclude', action='append', default=[], help='Existing incompatible installation filenames')
    args = parser.parse_args()
    try:
        managed = sync_mods(args.core_jar, args.staged_mods, args.target, args.exclude)
    except (OSError, ValueError) as error:
        parser.exit(1, f'实例同步失败：{error}\n')
    print(f'已同步 {len(managed)} 个普通游玩 JAR → {args.target}')


if __name__ == '__main__':
    main()
