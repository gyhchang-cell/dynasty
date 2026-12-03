"""Keep workshop tools and retired HUD integrations out of release packs."""
from pathlib import Path

WORKSHOP_PREFIXES = ('worldedit-', 'prefab-', 'dynasty-playtest-helper', 'dynasty-audit-', 'dynasty-quest-qa')
# Old branch checkouts can restore this retired jar. Keep the local file, but
# never ship it alongside Dynasty's replacement HUD or the locked mod inventory.
RETIRED_PREFIXES = ('overflowingbars-',)

def release_mod(filename):
    return not Path(filename).name.lower().startswith(WORKSHOP_PREFIXES + RETIRED_PREFIXES)

def release_config(relative):
    name = str(relative).replace('\\', '/').lower()
    return not (name.startswith(('worldedit/', 'prefab/')) or name.startswith(('worldedit.', 'prefab-', 'prefab.')))


def select_core_jar(root, version, core_jar=None):
    """Use the current build's archive, or build/libs for a standalone export."""
    name = f'dynasty-{version}.jar'
    path = Path(core_jar) if core_jar is not None else Path(root) / 'build/libs' / name
    if path.name != name:
        raise ValueError(f'本体文件名应为 {name}：{path}')
    if not path.is_file():
        raise ValueError(f'缺少最新构建产物：{path}')
    return path
