"""Save all delivery artifacts, validate manifests and replay in the selected tree."""
from pathlib import Path
import sys


def main(root, folder):
    root, folder = root.resolve(), folder.resolve()
    sys.path.insert(0, str(root))
    from tools.verify_delivery import verify_example
    folder.mkdir(parents=True, exist_ok=True)
    for path in sorted((root/'examples').glob('*.stab_model')):
        dest = folder/path.stem
        dest.mkdir(exist_ok=True)
        verify_example(path, dest)
        print(path.stem, flush=True)


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
