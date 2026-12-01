"""Compare PE32+ images, accounting only for specific linker identity fields."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys


def inspect(image):
    def read(fmt, offset):
        size = struct.calcsize("<" + fmt)
        if offset < 0 or offset + size > len(image):
            raise ValueError("truncated PE field")
        return struct.unpack_from("<" + fmt, image, offset)

    if image[:2] != b"MZ":
        raise ValueError("missing DOS signature")
    pe, = read("I", 60)
    if pe < 64 or image[pe:pe + 4] != b"PE\0\0":
        raise ValueError("missing PE signature")
    machine, count = read("HH", pe + 4)
    optional, = read("H", pe + 20)
    op = pe + 24
    table = op + optional
    if not 1 <= count <= 96 or table + count * 40 > len(image) or optional < 168:
        raise ValueError("invalid optional header or section table")
    if read("H", op)[0] != 0x20B or read("I", op + 108)[0] < 7:
        raise ValueError("expected PE32+ image with a debug-directory slot")
    sections = []
    section_hashes = {}
    mapped = []
    for index in range(count):
        at = table + 40 * index
        name = image[at:at + 8].rstrip(b"\0").decode("ascii")
        virtual_size, rva, size, offset = read("IIII", at + 8)
        if size and (offset < table + count * 40 or offset + size > len(image)):
            raise ValueError("invalid section extent")
        if name in section_hashes:
            raise ValueError("duplicate section name")
        section_hashes[name] = hashlib.sha256(image[offset:offset + size]).hexdigest()
        if size:
            flags, = read("I", at + 36)
            sections.append((rva, rva + size, offset, flags))
            mapped.append((offset, offset + size))
        if virtual_size and rva + virtual_size > read("I", op + 56)[0]:
            raise ValueError("section outside image")
    for spans in ([(start, end) for start, end, _, _ in sections], mapped):
        ordered = sorted(spans)
        if any(left[1] > right[0] for left, right in zip(ordered, ordered[1:])):
            raise ValueError("overlapping sections")

    def backed_at(rva, size):
        owners = [file + rva - start for start, end, file, flags in sections
                  if start <= rva and rva + size <= end and not flags & 0xA0000000]
        if len(owners) != 1:
            raise ValueError("debug data is not contained in one read-only, file-backed section")
        return owners[0]

    fields = {}
    rva, size = read("II", op + 112 + 6 * 8)
    if rva or size:
        if not rva or not size or size % 28 or size > 28 * 256:
            raise ValueError("invalid debug directory")
        begin = backed_at(rva, size)
        end = begin + size
        fields["coff_timestamp"] = (pe + 8, 4)
        for index, at in enumerate(range(begin, end, 28)):
            kind, length, data_rva, offset = read("IIII", at + 12)
            if kind not in (2, 16):
                continue
            if kind == 16 and (length or data_rva or offset):
                continue
            if kind == 2:
                if (length < 25 or offset != backed_at(data_rva, length)
                        or not (offset + length <= begin or offset >= end)):
                    raise ValueError("invalid CodeView record extent")
                if image[offset:offset + 4] != b"RSDS" or image[offset + length - 1] != 0:
                    continue
                fields[f"debug_{index}_codeview_guid"] = (offset + 4, 16)
            fields[f"debug_{index}_timestamp"] = (at + 4, 4)
    return machine, section_hashes, fields


def compare(first, second):
    machine_a, sections_a, fields_a = inspect(first)
    machine_b, sections_b, fields_b = inspect(second)
    recognized = set()
    changed_fields = []
    if machine_a == machine_b and len(first) == len(second) and fields_a == fields_b:
        for name, (start, width) in fields_a.items():
            stop = start + width
            recognized.update(range(start, stop))
            if first[start:stop] != second[start:stop]:
                changed_fields.append(name)
    differences = 0
    outside = 0
    if first != second:
        for index, (left, right) in enumerate(zip(first, second)):
            if left != right:
                differences += 1
                outside += index not in recognized
        length_delta = abs(len(first) - len(second))
        differences += length_delta
        outside += length_delta
    return {
        "classification": "material" if outside else "linker-identity-only" if differences else "identical",
        "different_bytes": differences,
        "outside_linker_identity_bytes": outside,
        "changed_identity_fields": changed_fields,
        "changed_sections": sorted(name for name in sections_a.keys() | sections_b.keys()
                                   if sections_a.get(name) != sections_b.get(name)),
        "sha256": [hashlib.sha256(image).hexdigest() for image in (first, second)],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args()
    try:
        for path in (args.first, args.second):
            if path.stat().st_size > 256 * 1024 * 1024:
                raise ValueError("image exceeds 256 MiB")
        result = compare(args.first.read_bytes(), args.second.read_bytes())
    except (OSError, ValueError, UnicodeError) as error:
        print(f"compare-pe: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return int(result["classification"] == "material")


if __name__ == "__main__":
    sys.exit(main())
