#!/usr/bin/env python3
"""Offline, fail-closed export of the playable Dynasty pack, including FTB.

Run ./gradlew build first, then python3 tools/art/export_ftb_complete.py.
These are local installation archives, not Modrinth publication archives.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import zipfile

from export_policy import mod_sources, release_config, runtime_jar, select_core_jar
from verify_modpack import check

REQUIRED = (
    'ftb-library-forge-2001.2.13.jar',
    'ftb-teams-forge-2001.3.2.jar',
    'ftb-quests-forge-2001.4.22.jar',
    'ftb-ultimine-forge-2001.1.8.jar',
    'item-filters-forge-2001.1.0-build.59.jar',
    'architectury-9.2.14-forge.jar',
    'cloth-config-11.1.136-forge.jar',
)
PREFIXES = ('ftb-library-', 'ftb-teams-', 'ftb-quests-', 'ftb-ultimine-',
            'item-filters-', 'architectury-', 'cloth-config-')


def digest(path, algorithm='sha256'):
    with path.open('rb') as stream:
        return stream_digest(stream, algorithm)


def stream_digest(stream, algorithm='sha256'):
    result = hashlib.new(algorithm)
    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
        result.update(chunk)
    return result.hexdigest()


def verify_snapshot(path, prefix, expected):
    with zipfile.ZipFile(path) as archive:
        verify_members(archive, prefix, expected)


def verify_members(archive, prefix, expected, metadata=()):
    members = archive.infolist()
    if len(members) != len(expected) + len(metadata) or set(archive.namelist()) != set(expected).union(metadata):
        raise ValueError('打包文件清单不一致: ' + Path(archive.filename).name)
    for entry in members:
        with archive.open(entry) as source:
            actual = stream_digest(source)  # Reading to EOF also checks ZIP CRC for metadata.
        if entry.filename in expected:
            size, checksum = expected[entry.filename]
            if entry.file_size != size or actual != checksum:
                name = entry.filename.removeprefix(prefix)
                raise ValueError(f'{name} 与清单不符。清单为 {size} 字节 {checksum}，包内为 {entry.file_size} 字节 {actual}')


def verify_saved_payload(path):
    """Check an existing local pack against the file list recorded when it was built."""
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        header = next((n for n in ('modrinth.index.json', 'manifest.json') if n in names), None)
        prefix = 'overrides/' if header else ''
        record_name = prefix + 'dynasty-ftb-complete.json'
        receipt = json.loads(archive.read(record_name))
        expected = {prefix + n: (data['size'], data['sha256']) for n, data in receipt['files'].items()}
        ancillary = [record_name, prefix + '安装说明-README.txt']
        if header:
            ancillary.append(header)
        verify_members(archive, prefix, expected, ancillary)
    return len(receipt['files'])


def report_client_size(path):
    """Count client install paths once. Nested mod jars remain packed on disk."""
    if path.suffix != '.mrpack':
        return
    with zipfile.ZipFile(path) as archive:
        index = json.loads(archive.read('modrinth.index.json'))
        installed = {entry['path']: entry['fileSize'] for entry in index['files']
                     if entry.get('env', {}).get('client', 'required') == 'required'}
        downloads = sum(installed.values())
        for prefix in ('overrides/', 'client-overrides/'):
            for member in archive.infolist():
                if member.filename.startswith(prefix) and not member.is_dir():
                    installed[member.filename[len(prefix):]] = member.file_size
    archive_size = path.stat().st_size
    print(f'玩家体积（十进制 MB）：归档 {archive_size / 1e6:.2f}，'
          f'导入所需外部文件 {downloads / 1e6:.2f}，'
          f'无缓存下载合计 {(archive_size + downloads) / 1e6:.2f}，'
          f'安装文件 {sum(installed.values()) / 1e6:.2f}（另计游戏与 Forge 运行库）。')


@contextmanager
def publish_lock(path):
    # The file stays in the project's build directory so all exporters lock the same inode.
    with path.open('a+b') as handle:
        if os.name == 'nt':
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield


def publish_exports(prepared, dist, lock):
    # Preserve existing files on the same volume until the whole set is installed.
    with publish_lock(lock):
        backup = Path(tempfile.mkdtemp(prefix='.previous-export-', dir=dist))
        installed = []
        try:
            for path in prepared:
                target = dist / path.name
                if target.exists():
                    previous = backup / path.name
                    try:
                        os.link(target, previous)
                    except OSError:
                        shutil.copy2(target, previous)
            for path in prepared:
                path.chmod(0o600)
                os.replace(path, dist / path.name)
                installed.append(path.name)
        except BaseException:
            try:
                for name in reversed(installed):
                    previous = backup / name
                    if previous.exists():
                        os.replace(previous, dist / name)
                    else:
                        (dist / name).unlink()
            except OSError as error:
                raise OSError(f'恢复旧发行文件失败，原件保留在 {backup}') from error
            shutil.rmtree(backup)
            raise
        shutil.rmtree(backup)


def export(root, mrpack_only=False, core_jar=None, compact_textures=False):
    root = Path(root).resolve()
    properties = (root / 'gradle.properties').read_text(encoding='utf-8')
    match = re.search(r'^mod_version\s*=\s*([\w.+-]+)\s*$', properties, re.M)
    if not match:
        raise ValueError('gradle.properties 缺少合法 mod_version')
    version = match.group(1)
    own = select_core_jar(root, version, core_jar)
    if compact_textures:
        from compact_core_textures import compact_core
        executable = shutil.which('oxipng')
        if executable is None:
            raise ValueError('无损压缩需要 oxipng，请加入 PATH')
        work = root / 'build'
        work.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='compact-core-', dir=work) as directory:
            candidate = Path(directory) / own.name
            compact_core(own, candidate, executable)
            return write_export(root, version, candidate, mrpack_only)
    return write_export(root, version, own, mrpack_only)


def write_export(root, version, own, mrpack_only):
    mods = root / 'modpack/mods'
    records = {}
    for filename in ('ftb_mods.json', 'qol_mods.json'):
        for record in json.loads((root / 'tools/art' / filename).read_text(encoding='utf-8')):
            if record['filename'] in REQUIRED:
                if record['filename'] in records and records[record['filename']] != record:
                    raise ValueError('依赖登记冲突: ' + record['filename'])
                records[record['filename']] = record
    for name in REQUIRED:
        path = mods / name
        if not path.is_file() or name not in records:
            raise ValueError('缺少任务系统依赖或版本登记: ' + name)
        record = records[name]
        if not record.get('sha1') or digest(path, 'sha1') != record['sha1']:
            raise ValueError('依赖 SHA-1 不匹配: ' + name)
        if record.get('sha512') and digest(path, 'sha512') != record['sha512']:
            raise ValueError('依赖 SHA-512 不匹配: ' + name)
        if 'size' in record and path.stat().st_size != record['size']:
            raise ValueError('依赖大小不匹配: ' + name)
    for path in mods.glob('*.jar'):
        if runtime_jar(path.name) and path.name.startswith(PREFIXES) and path.name not in REQUIRED:
            raise ValueError('检测到重复/非锁定版本，请先移出 modpack/mods: ' + path.name)

    selected = mod_sources(own, mods)
    missing = set(REQUIRED).difference(selected)
    if missing:
        raise ValueError('任务系统依赖不属于普通游玩模组：' + ', '.join(sorted(missing)))
    sources = {'mods/' + name: path for name, (path, _) in selected.items()
               if name == own.name or not name.startswith('dynasty-')}
    config = root / 'modpack/config'
    quests = config / 'ftbquests/quests'
    for name in ('data.snbt', 'chapter_groups.snbt'):
        if not (quests / name).is_file() or not (quests / name).stat().st_size:
            raise ValueError('缺少任务书配置: ' + name)
    chapters = sorted((quests / 'chapters').glob('*.snbt'))
    if not chapters or any(not p.stat().st_size for p in chapters):
        raise ValueError('任务章节缺失或为空，停止导出')
    for folder in ('config', 'resourcepacks'):
        base = root / 'modpack' / folder
        for path in sorted(base.rglob('*')):
            if path.is_file():
                rel = path.relative_to(base).as_posix()
                if folder != 'config' or release_config(rel):
                    sources[folder + '/' + rel] = path

    # Check precisely the jars being exported, including the fresh core jar.
    # Links avoid copying large jars and do not modify the project or game saves.
    work = root / 'build'
    work.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='dynasty-ftb-check-', dir=work) as temporary:
        staging = Path(temporary)
        for arcname, path in sources.items():
            if arcname.startswith('mods/'):
                with zipfile.ZipFile(path) as jar:
                    bad = jar.testzip()
                    if bad:
                        raise ValueError('损坏的 jar: ' + str(path) + ': ' + bad)
                (staging / path.name).symlink_to(path)
        if not check(str(staging)):
            raise ValueError('整合包缺少前置或存在不兼容模组，停止导出')

    receipt = {
        'version': version, 'minecraft': '1.20.1', 'forge': '47.4.10',
        'required_ftb_and_dependencies': list(REQUIRED),
        'quest_chapters': len(chapters),
        'validation': 'Offline file hashes, jar CRC and dependency declarations only; no game launch.',
        'files': {name: {'sha256': digest(path), 'size': path.stat().st_size}
                  for name, path in sources.items()},
    }
    readme = (
        'Dynasty 王朝 ' + version + ' — FTB 完整本地安装包\n'
        'Minecraft 1.20.1 / Forge 47.4.10\n\n'
        '1. 关闭游戏，建立独立的 Forge 1.20.1 测试实例。\n'
        '2. 将本包 mods、config、resourcepacks 文件夹一起复制到该实例根目录。\n'
        '3. 启动游戏，从背包的王朝任务按钮打开任务书。\n'
        '4. FTB Ultimine 的连锁采掘按键可在游戏按键设置里查询。\n\n'
        '本包包含截图中的五个模组及 Architectury / Cloth Config 前置。\n'
        '任务章节沿用工程文件；不会改写任务 ID，也不包含或覆盖 saves。\n'
        '更新旧实例前备份实例，移出旧版同名模组，避免重复安装。\n'
        '本包包含客户端模组，不是专用服务器安装包。\n'
        '这是本地完整安装包，不要作为 Modrinth 发布文件上传；\n'
        '公开发布仍使用原平台对应的导出流程。\n'
        '导出校验不等于客户端/多人实机验收，请先用独立测试世界验证。\n'
    )
    dist = root / 'dist'
    dist.mkdir(exist_ok=True)
    shader_lock = root / 'tools/art/client_shader_files.json'
    client_files = json.loads(shader_lock.read_text(encoding='utf-8')) if shader_lock.is_file() else []
    index = {
        'formatVersion': 1, 'game': 'minecraft', 'versionId': version,
        'name': 'Dynasty 王朝 · FTB 完整游玩包',
        'summary': '本地完整客户端包：包含 FTB 任务、连锁采掘、前置和任务章节。',
        'files': client_files,
        'dependencies': {'minecraft': '1.20.1', 'forge': '47.4.10'},
    }
    manifest = {
        'minecraft': {'version': '1.20.1', 'modLoaders': [
            {'id': 'forge-47.4.10', 'primary': True}]},
        'manifestType': 'minecraftModpack', 'manifestVersion': 1,
        'name': 'Dynasty 王朝 · FTB 完整游玩包', 'version': version,
        'author': 'Newton', 'files': [], 'overrides': 'overrides',
    }
    prefix = 'overrides/' if mrpack_only else ''
    stem = 'dynasty-' + version
    name = stem + ('.mrpack' if mrpack_only else '-manual.zip')
    notes = {
        prefix + '安装说明-README.txt': readme.encode(),
        prefix + 'dynasty-ftb-complete.json': json.dumps(receipt, ensure_ascii=False, indent=2).encode(),
    }
    index_bytes = json.dumps(index, ensure_ascii=False, indent=2).encode()
    if mrpack_only:
        notes['modrinth.index.json'] = index_bytes
    expected = {prefix + n: (m['size'], m['sha256']) for n, m in receipt['files'].items()}
    expected.update({n: (len(data), hashlib.sha256(data).hexdigest()) for n, data in notes.items()})

    with tempfile.TemporaryDirectory(prefix='.ftb-export-', dir=dist) as folder:
        base = Path(folder) / name
        with zipfile.ZipFile(base, 'w', zipfile.ZIP_DEFLATED) as archive:
            for n, path in sources.items():
                archive.write(path, prefix + n)
            for n, data in notes.items():
                archive.writestr(n, data)
        verify_snapshot(base, prefix, expected)
        prepared = [base]
        if not mrpack_only:
            formats = [
                ('-complete.zip', 'manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2).encode()),
                ('-complete.mrpack', 'modrinth.index.json', index_bytes),
            ]
            with zipfile.ZipFile(base) as snapshot:
                for suffix, header, data in formats:
                    path = base.with_name(stem + suffix)
                    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
                        archive.writestr(header, data)
                        for entry in snapshot.infolist():
                            member = zipfile.ZipInfo('overrides/' + entry.filename, entry.date_time)
                            member.compress_type = zipfile.ZIP_DEFLATED
                            member.file_size = entry.file_size
                            member.external_attr = entry.external_attr
                            with snapshot.open(entry) as src, archive.open(member, 'w') as dst:
                                shutil.copyfileobj(src, dst, length=1024 * 1024)
                    wrapped = {'overrides/' + n: m for n, m in expected.items()}
                    wrapped[header] = (len(data), hashlib.sha256(data).hexdigest())
                    verify_snapshot(path, 'overrides/', wrapped)
                    prepared.append(path)
        publish_exports(prepared, dist, work / '.dynasty-ftb-export.lock')
    for path in prepared:
        print('FTB 完整包已生成:', dist / path.name)
        report_client_size(dist / path.name)
    print('任务章节:', len(chapters), '；模组:', sum(n.startswith('mods/') for n in sources))
    return dist / name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--core-jar', type=Path, help='使用指定的本体构建产物')
    parser.add_argument('--compact-textures', action='store_true', help='用 oxipng 和 Pillow 无损压缩成品贴图并逐像素核对')
    parser.add_argument('--mrpack-only', action='store_true', help='只导出完整 mrpack，不生成手动包或完整 ZIP')
    parser.add_argument('--verify-only', type=Path, metavar='ARCHIVE', help='只读核对本地完整包内清单与实际文件')
    args = parser.parse_args()
    try:
        if args.verify_only:
            count = verify_saved_payload(args.verify_only)
            print(f'已核对本地包的 {count} 项文件大小和 SHA-256')
            report_client_size(args.verify_only)
        else:
            export(args.root, mrpack_only=args.mrpack_only, core_jar=args.core_jar, compact_textures=args.compact_textures)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        parser.exit(1, 'FTB 完整包校验或导出失败: ' + str(error) + '\n')


if __name__ == '__main__':
    main()
