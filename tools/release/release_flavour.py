"""Select one exact payload before copying, signing or checking provenance."""
import argparse
import copy
import json
from pathlib import Path, PurePosixPath

FLAVOURS = ('release', 'lab')
ROW_FLAVOURS = (*FLAVOURS, 'shared')
FLAVOUR_HINT = 'valid flavours are ' + ', '.join(FLAVOURS)


def _validated_flavour(flavour) -> str:
    """Return flavour, or raise a message naming the bad value and the options."""
    if not isinstance(flavour, str):
        raise ValueError(
            f'flavour must be a string, got {flavour!r} of type {type(flavour).__name__}; {FLAVOUR_HINT}'
        )
    if flavour not in FLAVOURS:
        raise ValueError(f'unknown flavour {flavour!r}; {FLAVOUR_HINT}')
    return flavour


def select_sources(sources: dict, flavour: str = 'release') -> dict:
    flavour = _validated_flavour(flavour)
    if not isinstance(sources, dict):
        raise ValueError(f'sources must be a JSON object, got {type(sources).__name__}')
    declared = sources.get('flavour')
    if declared is not None and declared != flavour:
        raise ValueError(
            f"source pins declare {declared!r} but {flavour!r} was requested; {FLAVOUR_HINT}"
        )
    if 'files' not in sources:
        raise ValueError("sources need a 'files' list of source rows")
    rows = sources['files']
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError('files must be a list of source row objects')
    tagged = sources.get('schema', 0) >= 4 or any('flavour' in row for row in rows)
    if not tagged:
        if flavour != 'release':
            raise ValueError(
                f"legacy source pins (schema {sources.get('schema', 0)}) carry only the release payload; {FLAVOUR_HINT}"
            )
        selected = rows
    else:
        selected = []
        keys = set()
        for index, row in enumerate(rows):
            tag, path = row.get('flavour'), row.get('path')
            if tag not in ROW_FLAVOURS or not isinstance(path, str):
                raise ValueError(
                    f'files[{index}] needs a path and one of {", ".join(ROW_FLAVOURS)} '
                    f'flavours, got {tag!r}'
                )
            if (tag, path.casefold()) in keys:
                raise ValueError(f'duplicate {tag} source slot {path!r}')
            keys.add((tag, path.casefold()))
            if tag == 'shared' and PurePosixPath(path).suffix.lower() in ('.sys', '.dll', '.exe', '.config'):
                raise ValueError(
                    f'files[{index}] {path!r} is a PE image or loader config and needs a release or lab pin'
                )
            if tag in (flavour, 'shared'):
                selected.append(row)
        # A missing lab row must not silently remove a component. The same slot
        # exists in both flavours, even when a third-party file has equal bytes.
        kept = {row['path'].casefold() for row in selected}
        missing = sorted((row['path'] for row in rows if row['path'].casefold() not in kept), key=str.casefold)
        if missing:
            raise ValueError(f'incomplete {flavour} source set: missing {", ".join(missing)}')
    paths = [row['path'].casefold() for row in selected]
    if len(paths) != len(set(paths)):
        raise ValueError('duplicate selected source slot')
    result = copy.deepcopy(sources)
    result['files'] = copy.deepcopy(selected)
    result['flavour'] = flavour
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources', required=True, type=Path)
    parser.add_argument(
        '--flavour',
        choices=FLAVOURS,
        default='release',
        metavar='release|lab',
        help=f'{FLAVOUR_HINT} (default: release)',
    )
    parser.add_argument('--out', required=True, type=Path)
    return parser


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    result = select_sources(json.loads(args.sources.read_text(encoding='utf-8-sig')), args.flavour)
    args.out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
