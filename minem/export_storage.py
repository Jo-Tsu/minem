"""Reclaim only expanded working files duplicated byte-for-byte in a ZIP."""
from pathlib import Path
import shutil
import zipfile


def verify_export_tree(root: Path, archive: Path) -> int:
    if root.is_symlink() or archive.is_symlink() or not root.is_dir():
        raise ValueError("导出目录或 ZIP 无效")
    entries = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("导出目录包含链接")
        if path.is_file():
            entries[path.relative_to(root).as_posix()] = path
    size = 0
    with zipfile.ZipFile(archive) as bundle:
        if ("index.html" not in entries or "minem-export-manifest.json" not in entries
                or len(bundle.infolist()) != len(entries) or set(bundle.namelist()) != entries.keys()):
            raise ValueError("ZIP 文件清单与导出目录不一致")
        for name, path in entries.items():
            with bundle.open(name) as zipped, path.open("rb") as original:
                while chunk := zipped.read(1024 * 1024):
                    if original.read(len(chunk)) != chunk:
                        raise ValueError(f"ZIP 内容不一致：{name}")
                    size += len(chunk)
                if original.read(1):
                    raise ValueError(f"ZIP 文件截断：{name}")
    return size


def reclaim_export(root: Path, archive: Path) -> int:
    size = verify_export_tree(root, archive)
    shutil.rmtree(root)
    return size
