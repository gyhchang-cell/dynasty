"""Publish independent archive copies without loading an entire archive into memory."""
import ctypes
import errno
import os
from pathlib import Path
import shutil
import sys
import tempfile


def copy_archive(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source.name == destination.name and source.parent.samefile(destination.parent):
        return
    with tempfile.TemporaryDirectory(prefix='.dynasty-copy-', dir=destination.parent) as directory:
        temporary = Path(directory) / source.name
        cloned = False
        if sys.platform == 'darwin':
            libc = ctypes.CDLL(None, use_errno=True)
            cloned = libc.clonefile(os.fsencode(source), os.fsencode(temporary), 0) == 0
            if not cloned:
                error = ctypes.get_errno()
                if error not in (errno.EXDEV, errno.ENOTSUP, errno.ENOSYS):
                    raise OSError(error, os.strerror(error), str(destination))
        if not cloned:
            shutil.copyfile(source, temporary)
        os.replace(temporary, destination)


if __name__ == '__main__':
    target = Path(sys.argv[1])
    for argument in sys.argv[2:]:
        source = Path(argument)
        copy_archive(source, target / source.name)
