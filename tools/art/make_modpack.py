#!/usr/bin/env python3
"""生成整合包：mods / config / modrinth.index.json / curseforge-manifest / 下载脚本（无需联网）。"""
import argparse, json, os, shutil, hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile
from export_policy import release_mod, select_core_jar

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACK = os.path.join(ROOT, "modpack")
MODS = os.path.join(PACK, "mods")
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--core-jar', help='当前 Gradle jar 任务的构建产物')
args = parser.parse_args()
with open(os.path.join(ROOT, "gradle.properties"), encoding="utf-8") as properties:
    mod_version = next(line.split("=", 1)[1].strip() for line in properties
                       if line.strip().startswith("mod_version="))
own_source = select_core_jar(ROOT, mod_version, args.core_jar)
own_jar = own_source.name
os.makedirs(MODS, exist_ok=True)
os.makedirs(os.path.join(PACK, "config"), exist_ok=True)

D = "https://cdn.modrinth.com/data/"
downloads = {
    "curios-forge-5.14.1+1.20.1.jar": D + "vvuO3ImH/versions/IPQlZkz1/curios-forge-5.14.1%2B1.20.1.jar",
    "jei-1.20.1-forge-15.59.0.210.jar": D + "u6dRKJwZ/versions/4vbuxppk/jei-1.20.1-forge-15.59.0.210.jar",
    "armorpointspp-forge-1.20-3.1.1.jar": D + "xvAim1vw/versions/Uf0tqswT/armorpointspp-forge-1.20-3.1.1.jar",
    "PuzzlesLib-v8.1.33-1.20.1-Forge.jar": D + "QAGBst4M/versions/mIyVGf3d/PuzzlesLib-v8.1.33-1.20.1-Forge.jar",
}

# 优化 / 便利模组（由 tools/art/fetch_qol_mods.py 下载并登记）
QOL_JSON = os.path.join(ROOT, "tools/art/qol_mods.json")
QOL = json.load(open(QOL_JSON, encoding="utf-8")) if os.path.exists(QOL_JSON) else []
# FTB 系列（由 tools/art/fetch_ftb_mods.py 下载并登记）
FTB_JSON = os.path.join(ROOT, "tools/art/ftb_mods.json")
FTB = json.load(open(FTB_JSON, encoding="utf-8")) if os.path.exists(FTB_JSON) else []
environments = {}
for record in QOL + FTB:
    name = record['filename']
    if not release_mod(name):
        continue
    env = {key: record.get(key, 'required') for key in ('client', 'server')}
    if name in environments and environments[name] != env:
        raise ValueError(f'模组的客户端或服务器要求冲突：{name}')
    environments[name] = env
    if name in downloads and downloads[name] != record['url']:
        raise ValueError(f'同名模组有不同下载地址：{name}')
    downloads[name] = record['url']


def hashes(path):
    sha1, sha512 = hashlib.sha1(), hashlib.sha512()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            sha1.update(chunk)
            sha512.update(chunk)
    return sha1.hexdigest(), sha512.hexdigest()


def stage_jar(source, destination):
    source, destination = Path(source), Path(destination)
    expected = hashes(source)
    if destination.is_file():
        if source.samefile(destination):
            return expected
        if source.stat().st_size == destination.stat().st_size and hashes(destination) == expected:
            return expected
    with NamedTemporaryFile(dir=destination.parent, prefix='.dynasty-stage-', delete=False) as handle:
        temporary = Path(handle.name)
    try:
        shutil.copy2(source, temporary)
        if hashes(temporary) != expected:
            raise ValueError(f'暂存期间输入发生变化：{source}')
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return expected


files = []
for filename, url in downloads.items():
    s1, s512 = stage_jar(Path(ROOT, 'libs', filename), Path(MODS, filename))
    files.append({
        "path": "mods/" + filename,
        "hashes": {"sha1": s1, "sha512": s512},
        "env": environments.get(filename, {"client": "required",
                              "server": "unsupported" if filename.startswith("armorpointspp-") else "required"}),
        "downloads": [url],
        "fileSize": os.path.getsize(os.path.join(MODS, filename)),
    })
    print("pack mod:", filename, files[-1]["fileSize"], "bytes")

stage_jar(own_source, os.path.join(MODS, own_jar))
print("pack mod:", own_jar, "(dynasty core)")

index = {
    "formatVersion": 1,
    "game": "minecraft",
    "versionId": mod_version,
    "name": "Dynasty 王朝",
    "summary": "Dynasty 本体 + Curios 饰品槽 + 美化血条(Armor Points++ + Puzzles Lib) + JEI 配方查询",
    "files": files,
    "dependencies": {"minecraft": "1.20.1", "forge": "47.4.10"},
}
json.dump(index, open(os.path.join(PACK, "modrinth.index.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)

cf = {
    "minecraft": {"version": "1.20.1", "modLoaders": [{"id": "forge-47.4.10", "primary": True}]},
    "manifestType": "minecraftModpack", "manifestVersion": 1,
    "name": "Dynasty 王朝", "version": mod_version, "author": "Newton",
    "files": [{"filename": os.path.basename(f["path"]), "url": f["downloads"][0],
               "sha1": f["hashes"]["sha1"]} for f in files],
}
json.dump(cf, open(os.path.join(PACK, "curseforge-manifest.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)

lines = ["#!/usr/bin/env bash",
         "# 下载 Dynasty 整合包所需的第三方模组（本体 jar 请自行复制进来）",
         "set -e", 'cd "$(dirname "$0")"', "mkdir -p mods", "cd mods", ""]
for f in files:
    lines.append('echo ">> %s"' % os.path.basename(f["path"]))
    lines.append('curl -L --retry 2 -o "%s" "%s"' % (os.path.basename(f["path"]), f["downloads"][0]))
script = os.path.join(PACK, "download_mods.sh")
open(script, "w", encoding="utf-8").write("\n".join(lines) + "\n")
os.chmod(script, 0o755)

print("modpack ready:", PACK)
print("mods:", sorted(os.listdir(MODS)))

