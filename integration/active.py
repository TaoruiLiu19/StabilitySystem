"""Resolve a verified installed version once before starting a project session."""
from argparse import ArgumentParser
from pathlib import Path
import re

from integration.module import MODULE, linked, load, verify_files


def resolve(target):
    store = target.resolve()/'modules'/MODULE
    pointer = store/'active.json'
    if any(linked(p) for p in (store.parent,store,pointer,store/'versions')):
        raise ValueError('模块目录不允许链接')
    key = load(pointer)['active']
    if not re.fullmatch('[a-f0-9]{64}',key):
        raise ValueError('模块指针无效')
    root = store/'versions'/key
    verify_files(root,key)
    return root


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('target',type=Path)
    print(resolve(parser.parse_args().target))
