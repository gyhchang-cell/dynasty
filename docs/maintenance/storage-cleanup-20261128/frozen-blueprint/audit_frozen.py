"""Read-only frozen-input inventory and APFS clone candidate verification."""
import argparse
from collections import Counter, defaultdict
import ctypes as C
from datetime import datetime
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
from zoneinfo import ZoneInfo

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
BASE = ROOT / "build/blueprint-client/frozen"
AUDIT = ROOT / "docs/cod4/audit-20261022"
RANGE_LAYOUT = struct.Struct("=Iqq")
CHUNK = 4096
SYSTEM = C.CDLL(None, use_errno=True)
SYSTEM.listxattr.argtypes = (C.c_char_p, C.c_void_p, C.c_size_t, C.c_int)
SYSTEM.listxattr.restype = C.c_ssize_t
SYSTEM.getxattr.argtypes = (C.c_char_p, C.c_char_p, C.c_void_p, C.c_size_t, C.c_uint32, C.c_int)
SYSTEM.getxattr.restype = C.c_ssize_t
SYSTEM.acl_get_file.argtypes = (C.c_char_p, C.c_int)
SYSTEM.acl_get_file.restype = C.c_void_p
SYSTEM.acl_get_entry.argtypes = (C.c_void_p, C.c_int, C.POINTER(C.c_void_p))
SYSTEM.acl_get_entry.restype = C.c_int
SYSTEM.acl_free.argtypes = (C.c_void_p,)


def stamp():
    return datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds")


def rel(path):
    return path.relative_to(ROOT).as_posix()


def digest(content):
    return sha256(content).hexdigest()


def write_json(name, payload):
    (OUT / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def open_identities(ids, eligible_paths=None):
    same_user = ["/usr/sbin/lsof","-nP","-u",str(os.getuid()),"-Fpn"]
    result = subprocess.run(same_user, capture_output=True, text=True)
    if result.returncode != 0 or result.stderr:
        raise RuntimeError("lsof did not return a clean same-user snapshot: " + result.stderr[:600])
    pid = None
    owned = defaultdict(set)
    direct = set()
    for line in result.stdout.splitlines():
        if line.startswith("p"):
            pid = line[1:]
        elif line.startswith("n"):
            raw_path = line[1:]
            prefix = str(BASE) + "/"
            if raw_path.startswith(prefix):
                identity = raw_path[len(prefix):].split("/")[0]
                if identity in ids:
                    owned[identity].add(pid)
                if eligible_paths and raw_path in eligible_paths:
                    direct.add(raw_path)
    result = subprocess.run(["ps","-axo","pid=,command="],capture_output=True,text=True,check=True)
    pattern = re.compile(re.escape(str(BASE)) + r"/([a-zA-Z0-9_.-]+)(?:/|\s|$)")
    for line in result.stdout.splitlines():
        line = line.strip()
        for match in pattern.finditer(line):
            if match.group(1) in ids:
                owned[match.group(1)].add(line.partition(" ")[0])
    return {identity:sorted(pids) for identity,pids in sorted(owned.items())}, sorted(direct)


def inputs_refs(ids):
    names="|".join(map(re.escape,sorted(ids,key=len,reverse=True)))
    exact=re.compile(r"(?<![a-zA-Z0-9_.-])(" + names + r")(?![a-zA-Z0-9_.-])")
    locations=[AUDIT/"active-workstreams.json",AUDIT/"pending-tasks.json",
               AUDIT/"continuation-20261028/session.json", ROOT/"tools/cod3/README.md"]
    refs=defaultdict(list)
    for file in locations:
        for i,line in enumerate(file.read_text(errors="replace").splitlines(),1):
            for key in {m.group() for m in exact.finditer(line)}:
                refs[key].append(dict(path=rel(file),line=i))
    return refs


def inventory(family,minimum,maximum):
    records=[]
    groups=defaultdict(list)
    examined={}
    unusual=[]
    total_files=0
    total_bytes=0
    directories=sorted(p for p in BASE.iterdir() if p.is_dir() and not p.is_symlink())
    refs=inputs_refs({p.name for p in directories})
    for directory in directories:
        manifest=directory/"runtime-manifest.json"
        launch=directory/"launch.json"
        legacy=directory/"legacy-classpath.txt"
        assert all(p.is_file() for p in (manifest,launch,legacy)),directory
        raw=manifest.read_bytes()
        launch_bytes=launch.read_bytes()
        config=json.loads(launch_bytes)
        manifest_map={}
        trees=[]
        for tree in json.loads(raw)["trees"]:
            tree_path=Path(tree["runtime"])
            assert tree_path.parent==directory
            trees.append(dict(path=rel(tree_path),original_source=tree["source"],entries=len(tree["entries"])))
            for item in tree["entries"]:
                name=tree_path.name+"/"+item["path"]
                manifest_map[name]=item["sha256"]
                inner=item["path"]
                if family == "png":
                    match = inner.startswith("assets/dynasty/textures/") and inner.endswith(".png")
                else:
                    match = inner.startswith(("assets/dynasty/animations/", "assets/dynasty/geo/")) and inner.endswith(".json")
                if not match:
                    continue
                key=(inner,item["sha256"])
                leaf=directory/name
                if key not in examined:
                    try:
                        examined[key]=leaf.stat().st_size
                    except FileNotFoundError:
                        continue
                if minimum<=examined[key]<maximum:
                    groups[key].append((len(records),leaf))
        counts=Counter()
        logical=Counter()
        allocated=Counter()
        kinds=Counter()
        missing=set(manifest_map)
        for parent, children, leaves in os.walk(directory,followlinks=False):
            for child in children:
                child_path=Path(parent)/child
                if child_path.is_symlink() or child.lower() in {"world","saves","region","crash-reports","logs"}:
                    unusual.append(dict(path=rel(child_path),kind="世界或证据目录，或符号链接"))
            for filename in leaves:
                path=Path(parent)/filename
                info=path.lstat()
                name=path.relative_to(directory).as_posix()
                lower=filename.lower()
                if not stat.S_ISREG(info.st_mode) or lower.endswith((".jar",".mca",".mcc",".mcworld",".zip",".dylib")) or lower in {"level.dat","level.dat_old","session.lock"}:
                    unusual.append(dict(path=rel(path),kind="包、动态库、世界数据或非普通文件"))
                missing.discard(name)
                if filename==".DS_Store":
                    category="Finder 缓存"
                elif name in {"launch.json","runtime-manifest.json","legacy-classpath.txt","DO_NOT_RUN.txt"}:
                    category="启动描述、清单或失败收据"
                elif name in manifest_map and path.suffix==".class":
                    category="冻结编译产物"
                elif name in manifest_map:
                    category="冻结运行资源"
                else:
                    category="清单外文件"
                    unusual.append(dict(path=rel(path),kind="其他清单外文件，保留"))
                counts[category]+=1
                logical[category]+=info.st_size
                allocated[category]+=info.st_blocks*512
                kinds[path.suffix.lower() or filename]+=1
        total_files+=sum(counts.values())
        total_bytes+=sum(logical.values())
        if missing:
            unusual.extend(dict(path=rel(directory/name),kind="原清单列出但路径缺失") for name in sorted(missing))
        records.append(dict(identity=directory.name,trees=trees,
            manifest=dict(path=rel(manifest),sha256=digest(raw)),
            original_launch=dict(path=rel(launch),sha256=digest(launch_bytes),work_directory=config.get("directory"),
                                 entrypoint=config["main"],executable=config["executable"],
                                 legacy_path=rel(legacy),legacy_sha256=digest(legacy.read_bytes())),
            do_not_run=(directory/"DO_NOT_RUN.txt").is_file(),
            pending_or_dispatch_occurrences=refs[directory.name],
            categories={n:dict(files=counts[n],logical_bytes=logical[n],allocated_bytes=allocated[n]) for n in sorted(counts)},
            most_common_suffixes=kinds.most_common(10)))
    return records,groups,examined,total_files,total_bytes,unusual


def xattrs(path):
    raw=os.fsencode(path)
    count=SYSTEM.listxattr(raw,None,0,1)
    if count<0:
        raise OSError(C.get_errno(),"listxattr")
    if count==0:
        return {}
    buf=C.create_string_buffer(count)
    if SYSTEM.listxattr(raw,buf,count,1)!=count:
        raise OSError(C.get_errno(),"listxattr changed")
    info={}
    for key in buf.raw.rstrip(b"\0").split(b"\0"):
        n=SYSTEM.getxattr(raw,key,None,0,0,1)
        if n<0:
            raise OSError(C.get_errno(),"getxattr length")
        value=C.create_string_buffer(n)
        if SYSTEM.getxattr(raw,key,value,n,0,1)!=n:
            raise OSError(C.get_errno(),"getxattr changed")
        info[os.fsdecode(key)]=digest(value.raw)
    return info


def standard_acl(path):
    pointer=SYSTEM.acl_get_file(os.fsencode(path),0x100)
    if not pointer:
        return C.get_errno() in (0,2,93)  # Darwin ENOATTR=93
    try:
        entry=C.c_void_p()
        return SYSTEM.acl_get_entry(pointer,0,C.byref(entry))!=0
    finally:
        SYSTEM.acl_free(pointer)


def read_eligible(path, expected, size):
    flags=os.O_RDONLY|os.O_NOFOLLOW
    if path.resolve()!=path:
        return None,"非直连路径"
    with os.fdopen(os.open(path,flags),"rb") as file:
        st=os.fstat(file.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_flags or st.st_size!=size:
            return None,"大小、链接数、文件类型或标志不同"
        if not standard_acl(path):
            return None,"非简单访问控制表"
        attrs=xattrs(path)
        if set(attrs)-{"com.apple.provenance"}:
            return None,"额外扩展属性"
        raw=fcntl.fcntl(file,65,RANGE_LAYOUT.pack(0,size,0))
        _, contiguous, offset=RANGE_LAYOUT.unpack(raw)
        if offset<=0 or contiguous<size or st.st_blocks*512!=(size+CHUNK-1)//CHUNK*CHUNK:
            return None,"物理区段非连续或分配量不符"
        if digest(file.read())!=expected:
            return None,"实际哈希与原冻结清单不符"
        after=os.fstat(file.fileno())
        if (st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns):
            return None,"读取期间发生变化"
        return dict(path=rel(path),device=st.st_dev,inode=st.st_ino,mode=stat.S_IMODE(st.st_mode),
                    uid=st.st_uid,gid=st.st_gid,mtime_ns=st.st_mtime_ns,ctime_ns=st.st_ctime_ns,
                    xattr_sha256=attrs,logical_bytes=size,allocated_bytes=st.st_blocks*512,
                    physical_offset=offset,contiguous_bytes=contiguous),None


def overlaps(a,b):
    return a["device"]==b["device"] and max(a["physical_offset"],b["physical_offset"]) < min(
        a["physical_offset"]+a["allocated_bytes"],b["physical_offset"]+b["allocated_bytes"])


def audit_groups(records,groups,sizes,start,count):
    ids={r["identity"] for r in records}
    occupied_before,_=open_identities(ids)
    ordered=sorted((key for key,v in groups.items() if len(v)>1),
                   key=lambda key:(-(len(groups[key])-1)*sizes[key],key))
    selected=ordered[start:start+count]
    outcome=[]
    failures=Counter()
    eligible_paths=set()
    for (inner,expected) in selected:
        size=sizes[(inner,expected)]
        by_attributes=defaultdict(list)
        checked=[]
        for n,path in groups[(inner,expected)]:
            row=records[n]
            try:
                item,reason=read_eligible(path,expected,size)
            except (OSError,RuntimeError) as e:
                failures["文件读取或物理位置不可读"]+=1
                continue
            if item is None:
                failures[reason]+=1
                continue
            item.update(identity=row["identity"],sha256=expected)
            checked.append(item)
            if row["identity"] in occupied_before or row["pending_or_dispatch_occurrences"]:
                failures["进程占用或项目索引命中该运行身份"]+=1
                continue
            if row["original_launch"]["work_directory"] is None:
                failures["历史启动记录无工作目录，保留样本"]+=1
                continue
            if row["do_not_run"]:
                failures["已标明无效的原生运行，保留事后证据"]+=1
                continue
            key=(item["device"],item["mode"],item["uid"],item["gid"],tuple(sorted(item["xattr_sha256"].items())))
            by_attributes[key].append(item)
        for items in by_attributes.values():
            if len(items)<2:
                continue
            source=items[0]
            destinations=[]
            for target in items[1:]:
                # Physical blocks already shared with any sibling cannot be
                # conservatively attributed to replacement of one target.
                if any(p["path"]!=target["path"] and overlaps(p,target) for p in checked):
                    failures["与组内别处共享物理区段"]+=1
                    continue
                destinations.append(target)
            if destinations:
                eligible_paths.update(str(ROOT / x["path"]) for x in (source,*destinations))
                outcome.append(dict(resource=inner,sha256=expected,retained=source,replace_at_same_path=destinations))
    occupied_after,handles=open_identities(ids,eligible_paths)
    occupied=set(occupied_before)|set(occupied_after)
    fresh=[]
    for group in outcome:
        source=group["retained"]
        chosen=group["replace_at_same_path"]
        if source["identity"] in occupied or str(ROOT/source["path"]) in handles:
            continue
        chosen=[r for r in chosen if r["identity"] not in occupied and str(ROOT/r["path"]) not in handles]
        if not chosen:
            continue
        group["replace_at_same_path"]=chosen
        fresh.append(group)
    return selected,fresh,failures,occupied_before,occupied_after


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--start",type=int,default=0)
    parser.add_argument("--count",type=int,default=8)
    parser.add_argument("--family",choices=("png","json"),default="png")
    parser.add_argument("--medium",action="store_true",help="64 KiB through 192 KiB, exclusive of upper bound")
    args=parser.parse_args()
    minimum,maximum=(64*1024,192*1024) if args.medium else (192*1024,2**63)
    records,groups,sizes,total_files,total_bytes,unusual=inventory(args.family,minimum,maximum)
    if args.start==0 and args.family=="png" and not args.medium:
        write_json("02-inventory.json",dict(checked_at=stamp(),scope=rel(BASE),snapshot_count=len(records),
            physical_inventory_files=total_files,listed_file_logical_bytes=total_bytes,
            candidate_manifest_groups=sum(len(v)>1 for v in groups.values()),
            classifications=dict(pack_or_world_file_count=sum(r["kind"].startswith("包") for r in unusual),
                initial_definition="JAR 及启动依赖在 launch.json 由类路径引用，目录内按物理条目统计",
                snapshot_details="各运行的命令、类路径清单和世界位置保留原样。异常路径见 unusual。"),
            snapshots=records,unusual=unusual,work_copies_created=0))
    print("inventory",len(records),total_files,total_bytes,"unusual",len(unusual),flush=True)
    selected,outcome,rejects,before,after=audit_groups(records,groups,sizes,args.start,args.count)
    logical=sum(p["logical_bytes"] for g in outcome for p in g["replace_at_same_path"])
    alloc=sum(p["allocated_bytes"] for g in outcome for p in g["replace_at_same_path"])
    names={item["identity"] for g in outcome for item in [g["retained"],*g["replace_at_same_path"]]}
    number=args.start+1
    output_name=f"03-same-path-{number:03d}.json" if args.family=="png" else f"04-resource-json-{number:03d}.json"
    if args.medium:
        output_name=f"05-medium-{args.family}-{number:03d}.json"
    write_json(output_name,dict(checked_at=stamp(),status="仅原路径 APFS COW 克隆候选，不能直接删除",
        inventory="02-inventory.json",ordered_manifest_groups=[dict(resource=p,sha256=h) for p,h in selected],
        family=args.family,
        size_floor_bytes=minimum, size_ceiling_exclusive_bytes=maximum,
        selection="候选按固定路径加清单 SHA-256 的理论重复体积排序，区间定界见 size 字段。",
        proof="实际逐文件 SHA-256、原运行清单 SHA 同值、区段连续且同组已核验条目无共享。仅同设备用户组/权限/扩展属性同值及无特殊 ACL 的文件列入。",
        occupancy=dict(same_uid_lsof_and_launch_args=True,before=before,after=after,
                       conclusion="候选路径与原运行身份两次快照未见占用。动作前应复查。"),
        dependency=dict(pending_inputs="匹配主会话、active、pending 和 COD3 待验 README 中的精确运行身份者从候选排除。",
                       path_preservation="原路径、字节、权限、mtime、属性、launch、manifest 与 legacy classpath 必须保持。禁止硬链和符号链接。"),
        verified_groups=outcome,
        command_records={r["identity"]:dict(launch=r["original_launch"],manifest=r["manifest"],
                         task_hits=r["pending_or_dispatch_occurrences"]) for r in records if r["identity"] in names},
        rejected=rejects,logical_bytes=logical,allocated_extent_bytes=alloc,
        caveat="组内不同的物理区段只作优先级依据，可能被系统快照或组外 APFS 克隆引用。未执行替换，物理可释放量尚未经测量。",
        deletions=0,replacements=0,java_runs=0))
    print("clone candidates",len(outcome),sum(len(g["replace_at_same_path"]) for g in outcome),
          logical,alloc,rejects,flush=True)


if __name__=="__main__":
    main()
