"""Save all delivery artifacts, validate manifests and replay in the selected tree."""
from pathlib import Path
import sys

if __package__:
    from .compare_baseline import expected_hashes
else:
    from compare_baseline import expected_hashes


def main(root, folder):
    root, folder = root.resolve(), folder.resolve()
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ValueError('请使用空的交付输出目录，以免混入旧文件')
    examples = sorted((root/'examples').glob('*.stab_model'))
    if {p.stem for p in examples} != set(expected_hashes()):
        raise ValueError('待导出算例与附录清单不符')
    sys.path.insert(0, str(root))
    from tools.verify_delivery import ROOT, verify_example
    from app.training import read_lessons
    if ROOT != root:
        raise ValueError('交付验证器来源目录不符，请在独立进程中执行')
    lessons = read_lessons(root/'examples')
    folder.mkdir(parents=True, exist_ok=True)
    for path in examples:
        dest = folder/path.stem
        dest.mkdir()
        verify_example(path, dest, lessons.get(path.stem))
        print(path.stem, flush=True)


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
