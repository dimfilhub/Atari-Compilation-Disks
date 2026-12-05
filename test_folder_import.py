"""Self-check for folder_import (run: python test_folder_import.py)."""
import json
import struct
import tempfile
import zipfile
from pathlib import Path

from disk_library import DiskLibrary
from folder_import import content_hash, import_rows, msa_to_raw, scan_folder, statuses

raw = bytes(range(256)) * 2 * 9 + b"\x00" * 9 * 512  # two tracks of 9 sectors
packed = bytes([0xE5, 0, 0x12, 0x00])  # 4608 zeros
msa = struct.pack(">5H", 0x0E0F, 9, 0, 0, 1) + struct.pack(">H", 4608) + raw[:4608] + struct.pack(">H", 4) + packed
assert msa_to_raw(msa) == raw
assert content_hash(msa, ".MSA") == content_hash(raw, ".st")

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    source, floppies = tmp / "found", tmp / "floppies"
    source.mkdir()
    catalogue = tmp / "catalogue.json"
    catalogue.write_text(json.dumps({
        name: {"Games": "g", "File": f"{file}.MSA", "Team": "T", "Folder": "T"}
        for name, file in (("A", "A"), ("B", "B"), ("C", "C"), ("C v2", "C"))
    }))
    (source / "renamed.st").write_bytes(raw)  # A, by content
    with zipfile.ZipFile(source / "b.zip", "w") as archive:  # B, by name
        archive.writestr("whatever.st", b"other")
    (source / "mystery.st").write_bytes(b"mystery")
    (source / "broken.msa").write_bytes(b"x")
    (source / "same.st").write_bytes(raw)  # a second copy of A
    library = DiskLibrary(floppies, catalogue)
    hashes = {content_hash(raw, ".st"): ["A"]}
    rows = scan_folder(library, source, hashes)
    assert not floppies.exists(), "checking must not copy anything"
    found = {row["path"].name: status for row, status in zip(rows, statuses(library, rows))}
    assert found == {"b.zip": "new", "broken.msa": "unreadable", "mystery.st": "unknown",
                     "renamed.st": "new", "same.st": "duplicate"}, found
    mystery = next(row for row in rows if row["path"].name == "mystery.st")
    mystery["disk"], mystery["how"] = "A", "you"  # must not push aside the content match
    found = {row["path"].name: status for row, status in zip(rows, statuses(library, rows))}
    assert (found["renamed.st"], found["mystery.st"]) == ("new", "duplicate"), found
    mystery["disk"], mystery["how"] = "C", "you"
    rows.append({**mystery, "disk": "C v2"})  # same file as C: one copy, one count
    new = statuses(library, rows).count("new")
    assert new == import_rows(library, rows) == 3
    assert (floppies / "T" / "A.st").read_bytes() == raw and (floppies / "T" / "B.zip").is_file()
    assert (floppies / "T" / "C.st").read_bytes() == b"mystery"
    assert import_rows(library, rows) == 0
    again = DiskLibrary(floppies, catalogue)
    rescan = statuses(again, scan_folder(again, source, hashes))
    assert "new" not in rescan and rescan.count("owned") == 3, rescan  # nothing is overwritten
    try:
        scan_folder(library, tmp, hashes)
        raise AssertionError("overlapping folders accepted")
    except ValueError:
        pass
print("OK")
