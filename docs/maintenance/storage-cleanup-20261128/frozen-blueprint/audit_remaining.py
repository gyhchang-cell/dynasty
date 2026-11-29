"""Audit large frozen payloads outside the first clone pass without writing to build."""
from collections import Counter, defaultdict
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

sys.dont_write_bytecode = True
from audit_frozen import BASE, OUT, ROOT, audit_groups, digest, inputs_refs, rel, stamp, write_json

PREVIOUS_PATTERNS = ("03-same-path-*.json","04-resource-json-*.json","05-medium-*.json")


def current_manifests(family):
    prior = set()
    for pattern in PREVIOUS_PATTERNS:
        for report in OUT.glob(pattern):
            data=json.loads(report.read_text())
            prior.update(t["path"] for g in data["verified_groups"] for t in g["replace_at_same_path"])
    manifests=sorted(BASE.glob("*/runtime-manifest.json"))
    refs=inputs_refs({p.parent.name for p in manifests})
    sizes={}
    groups=defaultdict(list)
    rows=[]
    for p in manifests:
        folder=p.parent
        raw=p.read_bytes()
        run=folder/"launch.json"
        config_bytes=run.read_bytes()
        config=json.loads(config_bytes)
        old=folder/"legacy-classpath.txt"
        rows.append(dict(identity=folder.name,
            manifest=dict(path=rel(p),sha256=digest(raw)),
            original_launch=dict(path=rel(run),sha256=digest(config_bytes),work_directory=config.get("directory"),
              entrypoint=config["main"],executable=config["executable"],legacy_path=rel(old),legacy_sha256=digest(old.read_bytes())),
            do_not_run=(folder/"DO_NOT_RUN.txt").is_file(),pending_or_dispatch_occurrences=refs[folder.name]))
        for tree in json.loads(raw)["trees"]:
            parent=Path(tree["runtime"])
            assert parent.parent==folder
            for item in tree["entries"]:
                name=item["path"]
                suffix=Path(name).suffix.lower()
                if family=="large":
                    if suffix in (".png",".class") or (name.startswith(("assets/dynasty/animations/","assets/dynasty/geo/")) and suffix==".json"):
                        continue
                elif family=="classes":
                    if suffix!=".class":continue
                elif suffix!=".png" and not (suffix==".json" and name.startswith(("assets/dynasty/animations/","assets/dynasty/geo/"))):
                    continue
                path=parent/name
                if rel(path) in prior:continue
                k=(name,item["sha256"])
                if k not in sizes:
                    try:sizes[k]=path.stat().st_size
                    except FileNotFoundError:continue
                minimum=16*1024 if family=="classes" else 64*1024 if family=="large" else 24*1024
                if sizes[k]>=minimum and (family!="small" or sizes[k]<64*1024):
                    groups[k].append((len(rows)-1,path))
    return rows,groups,sizes,prior


def scan_finder():
    path=BASE/".DS_Store"
    if not path.exists():return []
    raw=path.read_bytes()
    info=path.lstat()
    if raw[4:8]!=b"Bud1" or not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or path.resolve()!=path:
        return []
    idx=subprocess.run(["git","ls-files","--",rel(path)],text=True,capture_output=True,check=True)
    if idx.stdout:return []
    handles=subprocess.run(["/usr/sbin/lsof","-nP",str(path)],text=True,capture_output=True)
    if handles.returncode!=1 or handles.stdout or handles.stderr:return []
    assert digest(path.read_bytes())==digest(raw)
    return [dict(path=rel(path),logical_bytes=info.st_size,allocated_bytes=info.st_blocks*512,
                 sha256=digest(raw),source="Finder 自动生成的目录视图索引，位于 184 个运行根之外",
                 open_handle=False)]


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--family",choices=("large","classes","small"),default="large")
    p.add_argument("--count",type=int,default=32)
    p.add_argument("--start",type=int,default=0)
    args=p.parse_args()
    rows,groups,sizes,prior=current_manifests(args.family)
    print("manifests",len(rows),"uncovered exact groups",sum(len(x)>1 for x in groups.values()),"excluded prior paths",len(prior),flush=True)
    selected,verified,rejected,before,after=audit_groups(rows,groups,sizes,args.start,args.count)
    paths=[x for g in verified for x in g["replace_at_same_path"]]
    assert len({x["path"] for x in paths})==len(paths) and not prior.intersection(x["path"] for x in paths)
    ranges=sorted((x["device"],x["physical_offset"],x["physical_offset"]+x["allocated_bytes"]) for x in paths)
    assert all(a[0]!=b[0] or a[2]<=b[1] for a,b in zip(ranges,ranges[1:]))
    names={item["identity"] for g in verified for item in [g["retained"],*g["replace_at_same_path"]]}
    total=sum(x["allocated_bytes"] for x in paths)
    out=dict(checked_at=stamp(),scope="build/blueprint-client/frozen",family=args.family,start=args.start,
        manifest_group_count=sum(len(x)>1 for x in groups.values()),audited_groups=[dict(resource=n,sha256=h) for n,h in selected],
        verified_groups=verified,prior_candidate_paths_excluded=len(prior),candidate_paths=len(paths),
        logical_bytes=sum(x["logical_bytes"] for x in paths),allocated_extent_bytes=total,
        rejected=rejected,open_identities_before=before,open_identities_after=after,
        dependencies="原启动命令、清单和 legacy classpath 全保留。原命令待核实、明确待验、失败证据或占用者未列候选。",
        original_commands={x["identity"]:dict(launch=x["original_launch"],manifest=x["manifest"]) for x in rows if x["identity"] in names},
        direct_delete=scan_finder(),native_runs=0,replaced=0,deleted=0,
        limit="候选须在原路径 APFS 写时复制；分配区段是上限，组外共享与卷快照可能影响实际释放。")
    write_json(f"06-uncovered-{args.family}-{args.start:03d}.json",out)
    print("verified",len(verified),len(paths),total,"direct",len(out["direct_delete"]),rejected,flush=True)


if __name__=="__main__":
    main()
