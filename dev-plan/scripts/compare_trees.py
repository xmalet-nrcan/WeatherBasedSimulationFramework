#!/usr/bin/env python3
"""Compare a source tree with its ported counterpart.

Files are matched by file name (case-insensitive), so files moved to another
sub-directory in the target are still paired. Line endings are normalised and
Latin-1 files are decoded before comparison.

Usage:
    compare_trees.py SOURCE_DIR TARGET_DIR [--details]

Example:
    compare_trees.py ../WeatherBasedSimulationFramework/wbs/src ../WBSFProjects/WBSF/src
"""
import argparse
import collections
import difflib
import os

EXTENSIONS = ('.cpp', '.h', '.hpp', '.c', '.cc', '.hh', '.inl')


def collect(root):
    files = collections.defaultdict(list)
    for folder, _, names in os.walk(root):
        for name in names:
            if name.lower().endswith(EXTENSIONS):
                files[name.lower()].append(os.path.relpath(os.path.join(folder, name), root))
    return files


def read_lines(path):
    with open(path, 'rb') as f:
        raw = f.read()
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        text = raw.decode('latin-1')
    return [line.rstrip() for line in text.replace('\r', '').split('\n')]


def changed_lines(a, b):
    return sum(1 for line in difflib.unified_diff(a, b, lineterm='', n=0)
               if line[:1] in '+-' and not line.startswith(('+++', '---')))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('source')
    parser.add_argument('target')
    parser.add_argument('--details', action='store_true', help='list every missing or modified file')
    args = parser.parse_args()

    src, tgt = collect(args.source), collect(args.target)
    stats = collections.defaultdict(collections.Counter)
    lines = collections.defaultdict(collections.Counter)
    details = []

    for key, paths in sorted(src.items()):
        for rel in paths:
            module = rel.split(os.sep)[0] if os.sep in rel else '(root)'
            a = read_lines(os.path.join(args.source, rel))
            if key not in tgt:
                status, diff, other = 'missing', 0, ''
            else:
                other = tgt[key][0]
                b = read_lines(os.path.join(args.target, other))
                diff = changed_lines(a, b) if a != b else 0
                status = 'modified' if diff else 'identical'
            stats[module][status] += 1
            lines[module][status] += len(a)
            details.append((status, rel, other, diff, len(a)))

    print(f"{'module':<16}{'files':>7}{'ident':>7}{'modif':>7}{'missing':>9}{'missing LOC':>13}")
    for module in sorted(stats):
        s = stats[module]
        print(f"{module:<16}{sum(s.values()):>7}{s['identical']:>7}{s['modified']:>7}"
              f"{s['missing']:>9}{lines[module]['missing']:>13}")

    target_only = sorted(p for k, ps in tgt.items() if k not in src for p in ps)
    print(f"\ntarget-only files: {len(target_only)}")

    if args.details:
        for status, rel, other, diff, loc in details:
            if status == 'missing':
                print(f"MISSING   {rel} ({loc} lines)")
            elif status == 'modified':
                print(f"MODIFIED  {rel} -> {other} ({diff} changed lines / {loc})")
        for rel in target_only:
            print(f"TARGET    {rel}")


if __name__ == '__main__':
    main()
