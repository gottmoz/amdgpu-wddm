"""Streaming, read-only firmware inventory and comparison helpers."""

from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
from collections import Counter
from pathlib import Path
import struct

CHUNK = 8 * 1024 * 1024
PARSER_VERSION = 5
SCHEMA = "bc250.firmware-audit/v1"
MAGICS = ((b"\x7fELF", "ELF"), (b"MZ", "PE/DOS"), (b"SLB2", "SLB2"), (b"\x54\x14\xf5\xee", "PUP"), (b"PK\x03\x04", "ZIP"))
ELF_E_TYPES = {1: "REL", 2: "EXEC", 3: "DYN"}
UNKNOWN_E_TYPE = "unknown"

RANGE_INVALID = "RANGE_OUT_OF_BOUNDS"
RANGE_BEYOND_EOF = "RANGE_BEYOND_EOF"
RANGE_TRUNCATED_AT_EOF = "RANGE_TRUNCATED_AT_EOF"
UNEXPECTED_EOF = "UNEXPECTED_EOF"

PT_LOAD = 1
PT_LOAD_FILESZ_GT_MEMSZ = "PT_LOAD_FILESZ_GT_MEMSZ"
SEGMENT_FILE_RANGE_INVALID = "SEGMENT_FILE_RANGE_INVALID"


def _range_error(path, offset, size):
    """Return the explicit error code for a range that cannot be read whole.

    A zero-length range is valid when the offset is inside the file or exactly
    at EOF. An offset past EOF is reported as RANGE_BEYOND_EOF even when the
    size is zero or omitted.
    """
    total = Path(path).stat().st_size
    if offset < 0 or (size is not None and size < 0):
        return RANGE_INVALID
    if offset > total:
        return RANGE_BEYOND_EOF
    if size is not None and size > total - offset:
        return RANGE_TRUNCATED_AT_EOF
    return None


def _resolved_size(path, offset, size):
    """Return the concrete byte count for a validated range."""
    if size is None:
        return Path(path).stat().st_size - offset
    return size


def _byte_counts(path, offset, size):
    """Count byte values across a whole range, or raise with an explicit code."""
    counts = Counter()
    remaining = size
    with Path(path).open("rb") as stream:
        stream.seek(offset)
        while remaining:
            chunk = stream.read(min(CHUNK, remaining))
            if not chunk:
                raise ValueError(UNEXPECTED_EOF)
            counts.update(chunk)
            remaining -= len(chunk)
    return counts


def _entropy_from_counts(counts, total):
    """Return Shannon entropy in bits per byte, or 0.0 for an empty range."""
    if total <= 0:
        return 0.0
    return round(-sum((n / total) * math.log2(n / total) for n in counts.values() if n), 5)


def hash_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def entropy_range(path, offset=0, size=None):
    """Return entropy for a whole range, or raise before reading any bytes."""
    p = Path(path)
    error = _range_error(p, offset, size)
    if error:
        raise ValueError(error)
    counts = _byte_counts(p, offset, _resolved_size(p, offset, size))
    return _entropy_from_counts(counts, sum(counts.values()))


def elf_type_name(e_type):
    """Return the display name for an ELF e_type, or the unknown marker."""
    return ELF_E_TYPES.get(e_type, UNKNOWN_E_TYPE)


def segment_file_hash(path, segment):
    """Hash only the file-backed bytes of a segment.

    The zero-initialized tail implied by memsz > filesz is never hashed. Only
    the declared filesz window is read, so a memsz that extends past EOF cannot
    leak into the digest.
    """
    p = Path(path)
    error = _range_error(p, segment["offset"], segment["filesz"])
    if error:
        raise ValueError(error)
    return hash_range(p, segment["offset"], segment["filesz"])


def load_size_report(segments):
    """Summarize PT_LOAD size relations and the zero-initialized byte totals."""
    loads = [seg for seg in segments if seg["type"] == PT_LOAD]
    errors = []
    for seg in loads:
        if seg["filesz"] > seg["memsz"]:
            errors.append(PT_LOAD_FILESZ_GT_MEMSZ)
    return {
        "load_segment_count": len(loads),
        "filesz_bytes": sum(seg["filesz"] for seg in loads),
        "memsz_bytes": sum(seg["memsz"] for seg in loads),
        "zero_initialized_bytes": sum(max(0, seg["memsz"] - seg["filesz"]) for seg in loads),
        "memsz_gt_filesz_segments": [seg["index"] for seg in loads if seg["memsz"] > seg["filesz"]],
        "errors": errors,
    }


def virtual_to_file_offset(segments, address, executable_only=False):
    """Map an address only when it lies in bounded file-backed PT_LOAD data."""
    for segment in segments:
        if (segment["type"] == PT_LOAD and segment["load_valid"]
                and (not executable_only or segment["executable"])
                and segment["vaddr"] <= address < segment["vaddr"] + segment["filesz"]):
            return segment["offset"] + address - segment["vaddr"]
    return None


def detect(path):
    p = Path(path)
    result = {"path": str(p), "name": p.name, "size": p.stat().st_size, "sha256": hash_file(p), "format": "unknown"}
    with p.open("rb") as f:
        head = f.read(4096)
    for magic, name in MAGICS:
        if head.startswith(magic):
            result["format"] = name
            break
    if result["format"] == "ELF" and len(head) < 7:
        result["elf"] = {
            "header_valid": False,
            "bounds_valid": False,
            "error_codes": ["ELF_HEADER_TRUNCATED"],
            "warnings": ["ELF_HEADER_TRUNCATED"],
        }
        return result
    if result["format"] == "ELF" and head[4:6] != b"\x02\x01":
        class_name = {1: 32, 2: 64}.get(head[4], "unknown")
        endian_name = {1: "little", 2: "big"}.get(head[5], "unknown")
        result["elf"] = {
            "header_valid": False,
            "bounds_valid": False,
            "class": class_name,
            "endian": endian_name,
            "architecture": "unknown",
            "error_codes": ["ELF_VARIANT_UNSUPPORTED"],
            "warnings": ["ELF_VARIANT_UNSUPPORTED"],
        }
        return result
    if result["format"] == "ELF" and head[6] != 1:
        result["elf"] = {
            "header_valid": False,
            "bounds_valid": False,
            "class": 64,
            "endian": "little",
            "architecture": "unknown",
            "error_codes": ["ELF_IDENT_VERSION_INVALID"],
            "warnings": ["ELF_IDENT_VERSION_INVALID"],
        }
        return result
    if result["format"] == "ELF" and len(head) < 64:
        result["elf"] = {
            "header_valid": False,
            "bounds_valid": False,
            "class": 64,
            "endian": "little",
            "architecture": "unknown",
            "error_codes": ["ELF_HEADER_TRUNCATED"],
            "warnings": ["ELF_HEADER_TRUNCATED"],
        }
        return result
    if result["format"] == "ELF":
        e_type, machine = struct.unpack_from("<HH", head, 16)
        e_version = struct.unpack_from("<I", head, 20)[0]
        entry, phoff, shoff = struct.unpack_from("<QQQ", head, 24)
        ehsize, phentsize, phnum, shentsize, shnum, shstrndx = struct.unpack_from("<HHHHHH", head, 52)
        segments, sections, warnings = [], [], []
        valid = True
        errors = []
        if ehsize != 64:
            valid = False
            errors.append("ELF_EHSIZE_INVALID")
        if e_version != 1:
            valid = False
            errors.append("ELF_HEADER_VERSION_INVALID")
        if phnum and phentsize != 56:
            valid = False
            errors.append("ELF_PHENTSIZE_INVALID")
        if shnum and shentsize != 64:
            valid = False
            errors.append("ELF_SHENTSIZE_INVALID")
        if shnum and shstrndx and shstrndx >= shnum:
            valid = False
            errors.append("ELF_SHSTRNDX_INVALID")
        if phnum == 0xFFFF or shnum == 0xFFFF or shstrndx == 0xFFFF or (shnum == 0 and shoff != 0):
            valid = False
            errors.append("ELF_EXTENDED_NUMBERING_UNSUPPORTED")
        if phnum and (phoff > p.stat().st_size or phnum * phentsize > p.stat().st_size - phoff):
            valid = False
            errors.append("ELF_PHDR_TABLE_TRUNCATED")
        if shnum and (shoff > p.stat().st_size or shnum * shentsize > p.stat().st_size - shoff):
            valid = False
            errors.append("ELF_SHDR_TABLE_TRUNCATED")
        if e_type not in ELF_E_TYPES:
            warnings.append(f"ELF_E_TYPE_UNKNOWN:{e_type}")
        if valid:
            with p.open("rb") as f:
                for i in range(phnum):
                    f.seek(phoff + i * phentsize)
                    raw = f.read(phentsize)
                    if len(raw) != phentsize:
                        valid = False
                        errors.append("ELF_PHDR_TABLE_TRUNCATED")
                        break
                    typ, flags, off, va, _, filesz, memsz, _ = struct.unpack("<IIQQQQQQ", raw)
                    bounded = off <= p.stat().st_size and filesz <= p.stat().st_size - off
                    if typ == PT_LOAD and filesz > memsz:
                        valid = False
                        errors.append(PT_LOAD_FILESZ_GT_MEMSZ)
                    if not bounded:
                        valid = False
                        errors.append(SEGMENT_FILE_RANGE_INVALID)
                    load_valid = typ == PT_LOAD and bounded and filesz <= memsz
                    zero_initialized = max(0, memsz - filesz) if typ == PT_LOAD else 0
                    segments.append({
                        "index": i,
                        "type": typ,
                        "flags": flags,
                        "offset": off,
                        "vaddr": va,
                        "filesz": filesz,
                        "memsz": memsz,
                        "executable": bool(flags & 1),
                        "bounded": bounded,
                        "load_valid": load_valid,
                        "memsz_gt_filesz": memsz > filesz,
                        "zero_initialized_bytes": zero_initialized,
                    })
                for i in range(shnum):
                    f.seek(shoff + i * shentsize)
                    raw = f.read(shentsize)
                    if len(raw) != shentsize:
                        valid = False
                        errors.append("ELF_SHDR_TABLE_TRUNCATED")
                        break
                    name, typ, flags, addr, off, size = struct.unpack_from("<IIQQQQ", raw)
                    if typ != 8:
                        section_bounded = off <= p.stat().st_size and size <= p.stat().st_size - off
                        if not section_bounded:
                            valid = False
                            errors.append("ELF_SECTION_FILE_RANGE_INVALID")
                    sections.append({
                        "name_offset": name,
                        "type": typ,
                        "flags": flags,
                        "address": addr,
                        "offset": off,
                        "size": size,
                        "executable": bool(flags & 4),
                    })
        execs = [x for x in segments if x["load_valid"] and x["executable"] and x["filesz"]]
        entry_map = next((x for x in execs if x["vaddr"] <= entry < x["vaddr"] + x["filesz"]), None)
        entry_file_offset = virtual_to_file_offset(segments, entry, executable_only=True) if entry_map else None
        overlaps = []
        loads = [x for x in segments if x["load_valid"]]
        for i, a in enumerate(loads):
            for b in loads[i + 1:]:
                if max(a["vaddr"], b["vaddr"]) < min(a["vaddr"] + a["memsz"], b["vaddr"] + b["memsz"]):
                    overlaps.append([a["index"], b["index"]])
        for seg in segments:
            if seg["bounded"]:
                seg["sha256"] = segment_file_hash(p, seg)
                seg["hashed_bytes"] = seg["filesz"]
                seg["entropy_bits_per_byte"] = entropy_range(p, seg["offset"], seg["filesz"])
        sizes = load_size_report(segments)
        if not valid:
            warnings.extend(errors)
        if not execs:
            warnings.append("no file-backed executable PT_LOAD segment")
        if not entry_map:
            warnings.append("entry point is outside file-backed executable PT_LOAD")
        result["elf"] = {
            "header_valid": ehsize == 64 and e_version == 1,
            "class": 64,
            "endian": "little",
            "abi": head[7],
            "osabi": {0: "SYSV"}.get(head[7], "other"),
            "type": e_type,
            "version": e_version,
            "type_name": elf_type_name(e_type),
            "type_known": e_type in ELF_E_TYPES,
            "machine": machine,
            "architecture": {62: "x86-64", 183: "AArch64", 243: "RISC-V"}.get(machine, "unknown"),
            "entry": entry,
            "entry_valid": entry_map is not None,
            "entry_file_offset": entry_file_offset,
            "program_headers": segments,
            "program_header_count": phnum,
            "sections": sections,
            "section_header_count": shnum,
            "bounds_valid": bool(valid),
            "overlapping_segments": overlaps,
            "dynamic_segments": [x for x in segments if x["type"] == 2],
            "executable_segment_count": len(execs),
            "declared_executable_bytes": sum(x["filesz"] for x in segments if x["type"] == PT_LOAD and x["executable"]),
            "validated_executable_bytes": sum(x["filesz"] for x in execs),
            "executable_bytes": sum(x["filesz"] for x in execs),
            "load_size_report": sizes,
            "file_backed_bytes": sizes["filesz_bytes"],
            "zero_initialized_bytes": sizes["zero_initialized_bytes"],
            "error_codes": errors,
            "warnings": warnings,
        }
    return result


def hash_range(path, offset, size):
    """Return the SHA-256 of a whole range, or raise before hashing any bytes."""
    p = Path(path)
    error = _range_error(p, offset, size)
    if error:
        raise ValueError(error)
    h = hashlib.sha256()
    with p.open("rb") as f:
        f.seek(offset)
        left = size
        while left:
            chunk = f.read(min(CHUNK, left))
            if not chunk:
                raise ValueError(UNEXPECTED_EOF)
            h.update(chunk)
            left -= len(chunk)
        if left != 0:
            raise ValueError(UNEXPECTED_EOF)
    return h.hexdigest()


def cached_detect(path, cache):
    p = Path(path).resolve()
    st = p.stat()
    key = str(p)
    data = json.loads(cache.read_text()) if cache.exists() else {"schema": SCHEMA, "parser_version": PARSER_VERSION, "entries": {}}
    if data.get("schema") != SCHEMA or data.get("parser_version") != PARSER_VERSION:
        data = {"schema": SCHEMA, "parser_version": PARSER_VERSION, "entries": {}}
    entries = data["entries"]
    old = entries.get(key)
    if old and old.get("mtime_ns") == st.st_mtime_ns and old.get("size") == st.st_size:
        return old["result"]
    result = detect(p)
    entries[key] = {"mtime_ns": st.st_mtime_ns, "size": st.st_size, "result": result}
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(cache.suffix + ".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, cache)
    return result


def compare(a, b):
    size_a, size_b = Path(a).stat().st_size, Path(b).stat().st_size
    if size_a != size_b:
        return {"same_size": False, "size_a": size_a, "size_b": size_b, "equal_bytes": None, "confidence": "not-compared"}
    equal = True
    with Path(a).open("rb") as fa, Path(b).open("rb") as fb:
        while True:
            x, y = fa.read(CHUNK), fb.read(CHUNK)
            if x != y:
                equal = False
                break
            if not x:
                break
    return {"same_size": True, "size_a": size_a, "size_b": size_b, "equal_bytes": equal, "confidence": "exact"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--compare", nargs=2)
    ap.add_argument("--entropy", action="store_true")
    ap.add_argument("--cache", type=Path)
    args = ap.parse_args()
    rows = [cached_detect(p, args.cache) if args.cache else detect(p) for p in args.paths]
    if args.entropy:
        for row, p in zip(rows, args.paths):
            row["entropy_bits_per_byte"] = entropy_range(p)
    output = {"schema": SCHEMA, "parser_version": PARSER_VERSION, "files": rows}
    if args.compare:
        output["comparison"] = compare(*args.compare)
    encoded = json.dumps(output, indent=2)
    if args.json:
        args.json.write_text(encoded + "\n", encoding="utf-8")
    else:
        print(encoded)


if __name__ == "__main__":
    main()
