"""Import disk images from any folder: recognise each by content, then by file name, and copy it into place.

Run `python folder_import.py <floppies folder>` to regenerate disk_hashes.json from a correctly named collection.
"""

import csv
import hashlib
import json
import shutil
import struct
import sys
import zipfile
import zlib
from pathlib import Path

HASHES_NAME = "disk_hashes.json"
IMAGE_EXTENSIONS = {".msa", ".st"}
MAX_IMAGE = 4 * 1024 * 1024  # larger than any floppy image; guards against zip bombs
READ_ERRORS = (OSError, ValueError, EOFError, RuntimeError, NotImplementedError, struct.error,
               zipfile.BadZipFile, zlib.error)


def msa_to_raw(data):
    """Return the raw sectors of an MSA image; raises ValueError if it is not a complete one."""
    magic, sectors, sides, first, last = struct.unpack_from(">5H", data)
    if magic != 0x0E0F or not 1 <= sectors <= 36 or sides > 1 or not first <= last <= 90:
        raise ValueError("Not an MSA image")
    size, position, tracks = sectors * 512, 10, []
    for _ in range((last - first + 1) * (sides + 1)):
        (length,) = struct.unpack_from(">H", data, position)
        block = data[position + 2:position + 2 + length]
        position += 2 + length
        if len(block) != length:
            raise ValueError("Truncated MSA image")
        if length != size:  # run-length packed: 0xE5, byte, big-endian count
            track, i = bytearray(), 0
            while i < length and len(track) <= size:
                if block[i] == 0xE5:
                    value, count = struct.unpack_from(">BH", block, i + 1)
                    track += bytes([value]) * count
                    i += 4
                else:
                    track.append(block[i])
                    i += 1
            block = bytes(track)
        if len(block) != size:
            raise ValueError("Damaged MSA track")
        tracks.append(block)
    return b"".join(tracks)


def content_hash(data, suffix):
    """Hash the disk's sectors, so MSA and ST copies of one disk match; raises ValueError for a non-MSA .msa."""
    if suffix.casefold() == ".msa":
        try:
            data = msa_to_raw(data)
        except (ValueError, struct.error):
            # Some scene images are packed slightly wrong: hash those as they are.
            if len(data) <= 10 or data[:2] != b"\x0e\x0f":
                raise ValueError("Not an MSA image") from None
    return hashlib.sha1(data).hexdigest()


def read_images(path):
    """Return `[(member name or None, image name, bytes)]` for a disk file or ZIP."""
    if path.suffix.casefold() != ".zip":
        if path.stat().st_size > MAX_IMAGE:
            raise ValueError("Too large for a floppy image")
        return [(None, path.name, path.read_bytes())]
    with zipfile.ZipFile(path) as archive:
        return [
            (member.filename, Path(member.filename).name, archive.read(member))
            for member in archive.infolist()
            if not member.is_dir() and Path(member.filename).suffix.casefold() in IMAGE_EXTENSIONS
            and member.file_size <= MAX_IMAGE
        ]


def load_hashes(path):
    """Return `{hash: [disk names]}`, or {} when the table is missing or unreadable."""
    try:
        with Path(path).open(encoding="utf-8") as source:
            return json.load(source)
    except (OSError, ValueError):
        return {}


def name_index(catalogue):
    """Return `{casefolded stem: set of disk names}` from the File and Zip keys."""
    index = {}
    for disk_name, details in catalogue.items():
        for key in ("File", "Zip"):
            if details.get(key):
                index.setdefault(Path(details[key]).stem.casefold(), set()).add(disk_name)
    return index


def copy_disk(library, disk_name, source, member=None):
    """Copy one image to the disk's place in the collection, never overwriting. Returns True if copied.

    `member` names an image to extract from the ZIP `source`; otherwise `source` is copied whole.
    """
    if library.is_available(disk_name):
        return False
    details = library.catalogue[disk_name]
    suffix = Path(member or source.name).suffix.lower()
    target = library.floppies_directory / details["Folder"] / (Path(details["File"]).stem + suffix)
    if target.exists():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    if member:
        with zipfile.ZipFile(source) as archive:
            partial.write_bytes(archive.read(member))
    else:
        shutil.copyfile(source, partial)
    partial.replace(target)
    return True


def scan_folder(library, source_directory, hashes, progress=None):
    """Recognise every disk under `source_directory` without copying anything.

    Returns one row per file and matching disk: `{path, member, digest, disk, how, imported}`, where `how`
    is "content", "name", "none" (not recognised) or "error" (unreadable). `member` names the image to
    extract from a ZIP holding several. Raises ValueError if the folder overlaps the floppies folder.
    """
    source_directory = Path(source_directory).resolve()
    floppies = library.floppies_directory.resolve()
    if source_directory.is_relative_to(floppies) or floppies.is_relative_to(source_directory):
        raise ValueError("Choose a folder that is separate from your floppies folder.")
    files = sorted(
        path for path in source_directory.rglob("*")
        if path.suffix.casefold() in IMAGE_EXTENSIONS | {".zip"} and not path.name.startswith("._")
        and path.is_file()
    )
    names = name_index(library.catalogue)
    rows = []

    def add(path, member=None, digest="", disk=None, how="none"):
        rows.append({"path": path, "member": member, "digest": digest, "disk": disk, "how": how, "imported": False})

    for number, path in enumerate(files, 1):
        try:
            images = read_images(path)
            if not images:
                add(path, how="error")
            for member, image_name, data in images:
                digest = content_hash(data, Path(image_name).suffix)
                # A ZIP with a single image is kept zipped.
                extract = member if len(images) > 1 else None
                matches, how = [name for name in hashes.get(digest, []) if name in library.catalogue], "content"
                if not matches:
                    stems = {Path(image_name).stem.casefold()}
                    if len(images) == 1:
                        stems.add(path.stem.casefold())
                    candidates = set().union(*(names.get(stem, set()) for stem in stems))
                    matches, how = list(candidates) if len(candidates) == 1 else [], "name"
                for disk_name in matches:
                    add(path, extract, digest, disk_name, how)
                if not matches:
                    add(path, extract, digest)
        except READ_ERRORS:
            add(path, how="error")
        if progress:
            progress(number, len(files))
    return rows


def statuses(library, rows):
    """Return the status of each row; only the "new" ones are copied by `import_rows`.

    When rows want the same disk file, a content match wins over an assigned one, then a name match.
    """
    def target(disk_name):  # two catalogue disks can share one file
        details = library.catalogue[disk_name]
        return details["Folder"], Path(details["File"]).stem.casefold()

    claimed = {target(row["disk"]) for row in rows if row["imported"]}
    result = [None] * len(rows)
    rank = {"content": 0, "you": 1}
    for index in sorted(range(len(rows)), key=lambda i: rank.get(rows[i]["how"], 2)):
        row = rows[index]
        if row["imported"]:
            status = "imported"
        elif row["how"] == "error":
            status = "unreadable"
        elif row["disk"] is None:
            status = "unknown"
        elif library.is_available(row["disk"]):
            status = "owned"
        elif target(row["disk"]) in claimed:
            status = "duplicate"
        else:
            status = "new"
            claimed.add(target(row["disk"]))
        result[index] = status
    return result


def import_rows(library, rows, progress=None):
    """Copy the new disks into the collection; originals are not touched. Returns the number copied.

    A row that cannot be copied is marked unreadable and the rest carry on.
    """
    new = [row for row, status in zip(rows, statuses(library, rows)) if status == "new"]
    copied = 0
    for number, row in enumerate(new, 1):
        try:
            row["imported"] = copy_disk(library, row["disk"], row["path"], row["member"])
            copied += row["imported"]
        except (*READ_ERRORS, KeyError):  # KeyError: the ZIP changed since it was checked
            row["how"] = "error"
        if progress:
            progress(number, len(new))
    return copied


def save_unknown(target, rows):
    """Write the unrecognised and unreadable rows to a CSV, so their checksums can be added to the table."""
    with Path(target).open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(("File", "Image in ZIP", "SHA1"))
        writer.writerows((row["path"].name, row["member"] or "", row["digest"]) for row in rows)


def make_hashes(floppies_directory):
    """Write disk_hashes.json from the CompDisks.json disks found in `floppies_directory`."""
    from disk_library import DiskLibrary
    here = Path(__file__).resolve().parent
    library = DiskLibrary(floppies_directory, here / "CompDisks.json")
    hashes, failed = {}, []
    for disk_name in sorted(library.available_disks()):
        path = library.disk_path(disk_name)
        try:
            images = read_images(path)
            matching = [i for i in images if Path(i[1]).stem.casefold() == path.stem.casefold()]
            [(_member, image_name, data)] = matching or images
            hashes.setdefault(content_hash(data, Path(image_name).suffix), []).append(disk_name)
        except READ_ERRORS:
            failed.append(disk_name)
    (here / HASHES_NAME).write_text(json.dumps(hashes, indent=0, sort_keys=True, ensure_ascii=False) + "\n",
                                    encoding="utf-8")
    shared = [names for names in hashes.values() if len(names) > 1]
    print(f"{len(hashes)} checksums; {len(shared)} shared by several disks: {shared}")
    print(f"{len(failed)} disks could not be read: {failed}")


if __name__ == "__main__":
    make_hashes(sys.argv[1])
