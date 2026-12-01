"""Locate and check exact ecology resource blobs in the retained Dynasty workspace."""

from collections import Counter, defaultdict
from hashlib import sha1
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
from zipfile import BadZipFile, ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked


REFERENCES = AUDIT / 'general-fixed-spawn-policies-20261129.json'
GIT_ENV = dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1', GIT_TERMINAL_PROMPT='0')
ZIP_SUFFIXES = ('.jar', '.zip', '.mrpack')
TAR_SUFFIXES = ('.tar', '.tar.gz', '.tgz')
MOD_NAME = re.compile(r'goety|alex[\s_-]*s[\s_-]*mobs|advent[\s_-]*of[\s_-]*ascension|(?:^|[-_/])aoa3?(?:[._/-]|$)', re.I)
MAX_NESTED_SIZE = 64 * 1024 * 1024


def git_hash(kind, raw):
    return sha1(f'{kind} {len(raw)}\0'.encode() + raw).hexdigest()


def tree_identity(mirror):
    path = ROOT / mirror['recursive_tree']['path']
    index = json.loads(path.read_bytes())
    checked(binding(path) == mirror['recursive_tree'] and not index['truncated'], path)
    by_path = {row['path']: row for row in index['tree']}
    checked(len(by_path) == len(index['tree']), 'Duplicate Git tree path')
    children = defaultdict(list)
    for relative, node in by_path.items():
        parent, _, name = relative.rpartition('/')
        children[parent].append((name.encode(), node['type'], node['mode'].lstrip('0'), node['sha']))
        if parent:
            checked(by_path[parent]['type'] == 'tree', parent)
    result = {}
    directories = sorted({''} | {key for key, value in by_path.items() if value['type'] == 'tree'})
    for directory in directories:
        entries = sorted(children[directory], key=lambda row: row[0] + (b'/' if row[1] == 'tree' else b''))
        encoded = b''.join(mode.encode() + b' ' + name + b'\0' + bytes.fromhex(digest)
                           for name, _, mode, digest in entries)
        result[directory] = git_hash('tree', encoded)
        if directory:
            checked(result[directory] == by_path[directory]['sha'], directory)
    for relative, row in mirror['data'].items():
        node = by_path[relative]
        checked(node['type'] == 'blob' and node['sha'] == row['git_blob']
                and node['size'] == row['bytes'], relative)
    return {'catalog': binding(path), 'recomputed_root_tree_sha1': result[''],
            'verified_subtrees': len(directories) - 1}


def goety_original_manifest(mirror, tree):
    base = ROOT / 'tools/cod4/legacy-migration-acceptance/provenance/Polarice3__Goety-2'
    commit, raw_tree = (base / name for name in ('commit-02adbe749176.json', 'tree-a1952d463f3b.json'))
    c, t = (json.loads(path.read_bytes()) for path in (commit, raw_tree))
    checked(c['sha'] == mirror['revision'] and not t['truncated']
            and c['tree']['sha'] == t['sha'] == tree['recomputed_root_tree_sha1'], 'Goety canonical tree')
    leaves = {n['path']: n for n in t['tree']}
    checked(all((leaves[p]['sha'], leaves[p]['size']) == (d['git_blob'], d['bytes'])
                for p, d in mirror['data'].items()), 'Goety canonical leaf mismatch')
    return {'commit': binding(commit), 'tree': binding(raw_tree)}


def local_git_objects(resources):
    keys = sorted(resources)
    req = '\n'.join(keys).encode() + b'\n'
    statuses = subprocess.check_output(['git', 'cat-file', '--batch-check'], input=req, cwd=ROOT, env=GIT_ENV)
    result = {}
    for line in statuses.decode().splitlines():
        digest, kind, *tail = line.split()
        if kind == 'missing':
            result[digest] = kind
            continue
        checked(kind == 'blob' and [str(resources[digest]['bytes'])] == tail, line)
        raw = subprocess.check_output(['git', 'cat-file', 'blob', digest], cwd=ROOT, env=GIT_ENV)
        checked(git_hash('blob', raw) == digest, digest)
        result[digest] = 'exact_blob_available'
    checked(set(result) == set(keys), 'Missing object check results')
    return result


def find_project_files():
    cmd = ['rg', '--files', '-0', '--hidden', '--no-ignore']
    for suffix in ('*.json', '*.jar', '*.zip', '*.mrpack', '*.tar', '*.tar.gz', '*.tgz', '*.7z'):
        cmd.extend(('-g', suffix))
    for prune in ('.git', 'node_modules', 'world', 'worlds', 'saves', 'run', 'run-data'):
        cmd.extend(('-g', f'!**/{prune}/**'))
    cmd.extend(('-g', '!tools/mc-macro/**', '-g', '!整合包实例/**'))
    return sorted(Path(os.fsdecode(name)) for name in
                  subprocess.check_output(cmd, cwd=ROOT).split(b'\0') if name)


def indexed_members(z, archive_name, suffixes, sizes, tally, nested_candidates):
    for info in z.infolist():
        name = info.filename
        if name.endswith(ZIP_SUFFIXES) and MOD_NAME.search(Path(name).name):
            if info.file_size > MAX_NESTED_SIZE:
                nested_candidates.append({'path': f'{archive_name}!{name}', 'bytes': info.file_size, 'inspected': False})
            elif '!' not in archive_name:
                nested_path = f'{archive_name}!{name}'
                try:
                    with ZipFile(BytesIO(z.read(info))) as inner:
                        yield from indexed_members(inner, nested_path, suffixes, sizes, tally, nested_candidates)
                    nested_candidates.append({'path': nested_path, 'bytes': info.file_size, 'inspected': True})
                except (BadZipFile, OSError):
                    nested_candidates.append({'path': nested_path, 'bytes': info.file_size, 'inspected': False})
        if not info.is_dir() and ('/' + name).endswith(suffixes):
            tally['candidate_zip_members'] += 1
            yield (f'{archive_name}!{name}', info.file_size,
                   git_hash('blob', z.read(info)) if info.file_size in sizes else None)
        elif name == 'modrinth.index.json' and info.file_size < MAX_NESTED_SIZE:
            body = json.loads(z.read(info))
            files = [row['path'] for row in body.get('files', ()) if MOD_NAME.search(Path(row['path']).name)]
            for file in files:
                nested_candidates.append({'path': f'{archive_name}!{file}', 'listed_download': True})


def scan_workspace(resources):
    paths = find_project_files()
    suffixes = tuple(sorted('/' + row['path'].removeprefix('src/main/resources/')
                            for row in resources.values()))
    # ZIPs can expose source layout or mod data layout with either a leading directory or archive root.
    def wanted(path):
        return ('/' + path).endswith(suffixes)

    tally = Counter()
    matches = defaultdict(list)
    named_nonmatches, unreadable, nested = [], [], []
    seen_archive_inodes = set()
    sizes = {r['bytes'] for r in resources.values()}
    for relative in paths:
        path = ROOT / relative
        if path.is_symlink():
            tally['symlink_paths_skipped'] += 1
            continue
        name = relative.as_posix()
        try:
            info = path.stat()
            if name.endswith('.json'):
                tally['loose_json_paths'] += 1
                if info.st_size in sizes or wanted(name):
                    digest = git_hash('blob', path.read_bytes()) if info.st_size in sizes else None
                    tally['loose_json_payloads_hashed'] += digest is not None
                    if digest in resources:
                        matches[digest].append(name)
                    elif wanted(name):
                        named_nonmatches.append({'path': name, 'bytes': info.st_size, 'git_blob': digest})
                continue
            inode = (info.st_dev, info.st_ino)
            if inode in seen_archive_inodes:
                tally['archive_hardlinks_skipped'] += 1
                continue
            seen_archive_inodes.add(inode)
            if name.endswith(ZIP_SUFFIXES):
                tally['zip_central_directories_attempted'] += 1
                with ZipFile(path) as z:
                    for where, size, digest in indexed_members(z, name, suffixes, sizes, tally, nested):
                        if digest in resources:
                            matches[digest].append(where)
                        else:
                            named_nonmatches.append({'path': where, 'bytes': size, 'git_blob': digest})
            elif name.endswith(TAR_SUFFIXES):
                if not MOD_NAME.search(name) and ('caches' in relative.parts or info.st_size > MAX_NESTED_SIZE):
                    tally['non_target_large_or_cache_tar_skipped'] += 1
                    continue
                tally['tar_catalogs_attempted'] += 1
                with tarfile.open(path, 'r:*') as archive:
                    for item in archive:
                        if not item.isfile() or not wanted(item.name):
                            continue
                        tally['candidate_tar_members'] += 1
                        where = f'{name}!{item.name}'
                        digest = git_hash('blob', archive.extractfile(item).read()) if item.size in sizes else None
                        if digest in resources:
                            matches[digest].append(where)
                        else:
                            named_nonmatches.append({'path': where, 'bytes': item.size, 'git_blob': digest})
            else:
                unreadable.append({'path': name, 'kind': 'unsupported_container'})
        except (OSError, BadZipFile, tarfile.TarError, ValueError) as error:
            unreadable.append({'path': name, 'kind': type(error).__name__})
    return {'counts': dict(sorted(tally.items())), 'exact_payloads': dict(sorted(matches.items())),
            'same_name_different_or_unhashed': named_nonmatches, 'nested_or_index_references': nested,
            'unreadable_or_unsupported': unreadable}


def main():
    candidates = {}
    resources = {}
    previous = json.loads(REFERENCES.read_bytes())
    for name, row in previous['findings'].items():
        if 'mirror' not in row:
            continue
        mirror = row['mirror']
        tree = tree_identity(mirror)
        if mirror['repo'] == 'Polarice3/Goety-2':
            tree['separate_canonical_commit_and_tree'] = goety_original_manifest(mirror, tree)
        candidates[name] = {'repo': mirror['repo'], 'revision': mirror['revision'], 'tree_identity': tree,
                            'requested_leaves': mirror['data']}
        resources.update({value['git_blob']: {'path': path, **value} for path, value in mirror['data'].items()})

    git_status = local_git_objects(resources)
    workspace = scan_workspace(resources)
    for digest, item in resources.items():
        item['git_object_status'] = git_status[digest]
        item['local_payload_locations'] = workspace['exact_payloads'].get(digest, [])
    acquired = sum(row['git_object_status'] == 'exact_blob_available' or bool(row['local_payload_locations'])
                   for row in resources.values())
    print(json.dumps({
        'stage': 'PROJECT_LOCAL_ONLY_RESOURCE_DISCOVERY', 'date_asia_shanghai': '2026-11-29',
        'previous_source_receipt': binding(REFERENCES),
        'search_scope': [
            'Current project only, hidden research caches included. Skip symlinks and mounted user-instance, world and unrelated macro paths.',
            'All listed loose JSON paths are checked by name or exact target length. ZIP/JAR/MRPACK directories are inspected.',
            'Archive members are read for matching data paths and exact target lengths. Inspect one nested level of target-labelled ZIPs up to 64 MiB.',
            'Inspect target-labelled TARs and other small non-cache TARs. Unknown nested, differently suffixed, external, skipped or unreadable storage is outside this evidence.',
        ],
        'candidates': candidates, 'resources_by_git_blob': dict(sorted(resources.items())),
        'workspace': workspace, 'exact_recovered': acquired, 'requested': len(resources),
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_starts': 0,
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
