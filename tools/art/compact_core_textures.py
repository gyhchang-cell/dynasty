"""Losslessly optimize plain 8-bit RGB(A) textures in an unsigned release JAR."""
import copy
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
import subprocess
import zipfile


def plain_texture(data):
    if not data.startswith(b'\x89PNG\r\n\x1a\n') or data[24:26] not in (b'\x08\x02', b'\x08\x06'):
        return False
    offset = 8
    while offset + 12 <= len(data):
        length = int.from_bytes(data[offset:offset + 4], 'big')
        kind = data[offset + 4:offset + 8]
        offset += length + 12
        if kind == b'IEND':
            return length == 0 and offset == len(data)
        if kind not in (b'IHDR', b'IDAT'):
            return False
    return False


def optimize_texture(data, executable):
    if not plain_texture(data):
        return data
    from PIL import Image
    result = subprocess.run([executable, '-o', '2', '--nx', '--threads', '1', '--stdout', '-'],
                            input=data, stdout=subprocess.PIPE, check=True).stdout
    if not result or not plain_texture(result):
        raise ValueError('PNG optimizer returned an invalid or unexpected format')
    if len(result) >= len(data):
        return data
    with Image.open(BytesIO(data)) as before, Image.open(BytesIO(result)) as after:
        if (before.mode != after.mode or before.size != after.size
                or before.tobytes() != after.tobytes()):
            raise ValueError('PNG pixel verification failed')
    return result


def compact_core(source, destination, executable):
    # Keep the source untouched. The caller supplies a new, private staging directory.
    with zipfile.ZipFile(source) as old:
        names = old.namelist()
        if len(set(names)) != len(names):
            raise ValueError('核心 JAR 有重复成员')
        if any(n.upper().startswith('META-INF/') and
               (n.upper().endswith(('.SF', '.RSA', '.DSA', '.EC')) or Path(n).name.upper().startswith('SIG-'))
               for n in names):
            raise ValueError('核心 JAR 含签名，不能重新编码贴图')
        changed = 0
        with zipfile.ZipFile(destination, 'x') as new, ThreadPoolExecutor(max_workers=4) as pool:
            new.comment = old.comment
            members = old.infolist()
            for start in range(0, len(members), 12):
                batch = []
                for member in members[start:start + 12]:
                    original = old.read(member)
                    future = None
                    if (member.filename.startswith('assets/dynasty/textures/')
                            and member.filename.endswith('.png') and len(original) >= 16384):
                        future = pool.submit(optimize_texture, original, executable)
                    batch.append((member, original, future))
                for member, original, future in batch:
                    data = future.result() if future is not None else original
                    changed += data != original
                    new.writestr(copy.copy(member), data)
    print(f'已无损重编码并逐像素验证 {changed} 张贴图')
