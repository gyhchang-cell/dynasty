"""Keep workshop tools and retired HUD integrations out of release packs."""
from pathlib import Path
import tomllib
from zipfile import BadZipFile, ZipFile

WORKSHOP_PREFIXES = ('worldedit-', 'prefab-', 'dynasty-playtest-helper', 'dynasty-audit-', 'dynasty-quest-qa')
# Old branch checkouts can restore this retired jar. Keep the local file, but
# never ship it alongside Dynasty's replacement HUD or the locked mod inventory.
RETIRED_PREFIXES = ('overflowingbars-',)

def release_mod(filename):
    return not Path(filename).name.lower().startswith(WORKSHOP_PREFIXES + RETIRED_PREFIXES)

def release_config(relative):
    name = str(relative).replace('\\', '/').lower()
    return not (name.startswith(('worldedit/', 'prefab/')) or name.startswith(('worldedit.', 'prefab-', 'prefab.')))


def runtime_jar(filename):
    """A regular play/release candidate, excluding Gradle source and Javadoc classifiers."""
    name = Path(filename).name.lower()
    return name.endswith('.jar') and not name.endswith(('-sources.jar', '-javadoc.jar')) and release_mod(name)


def load_mod_descriptor(jar):
    """Read Forge mod declarations separately from dependency mod IDs."""
    member = 'META-INF/mods.toml'
    entries = jar.namelist().count(member)
    if entries == 0:
        return {}
    if entries != 1:
        raise ValueError('JAR 含有重复的 META-INF/mods.toml')
    return tomllib.loads(jar.read(member).decode('utf-8'))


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


def select_core_jar(root, version, core_jar=None):
    """Use the current build's archive, or build/libs for a standalone export."""
    name = f'dynasty-{version}.jar'
    path = Path(core_jar) if core_jar is not None else Path(root) / 'build/libs' / name
    if path.name != name:
        raise ValueError(f'本体文件名应为 {name}：{path}')
    if not path.is_file():
        raise ValueError(f'缺少最新构建产物：{path}')
    return path
