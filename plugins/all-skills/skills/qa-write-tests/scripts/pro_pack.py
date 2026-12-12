#!/usr/bin/env python3
"""
Say whether the qa-signoff-pro pack is installed, from the paths its two skills were loaded from.

Usage:
    python3 pro_pack.py <qa-run-tests path> <qa-prepare-isolated-runs path>
        each path is the skill's base directory or its SKILL.md; prints `yes` when both pass, else `no`;
        its output is the `--pro` value the other scripts take
    python3 pro_pack.py --self-test

A path passes when the file is named SKILL.md, its parent folder is named exactly the skill's name, the file is
readable and its frontmatter `name:` equals the skill's name. Paths are data: no glob, no execution, and only the
first 4096 bytes of each file are read. Nothing of the file is printed.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SKILLS = ('qa-run-tests', 'qa-prepare-isolated-runs')


def passes(path, name):
    p = Path(os.path.abspath(path))
    if p.is_dir():
        p = p / 'SKILL.md'
    if p.name != 'SKILL.md' or p.parent.name != name:
        return False
    try:
        with open(p, 'rb') as f:
            head = f.read(4096).decode('utf-8', 'replace')
    except OSError:
        return False
    lines = head.splitlines()
    if not lines or lines[0].strip() != '---':
        return False
    for line in lines[1:]:
        if line.strip() == '---':
            return False
        if line.startswith('name:'):
            return line[5:].strip().strip('"\'') == name
    return False


def pro(paths):
    return 'yes' if len(paths) == len(SKILLS) and all(passes(p, n) for p, n in zip(paths, SKILLS)) else 'no'


def self_test():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)

        def skill(folder, name, body='secret-body-line\n'):
            f = d / folder
            f.mkdir()
            (f / 'SKILL.md').write_text(f'---\nname: {name}\n---\n{body}')
            return f

        a, b = skill('qa-run-tests', 'qa-run-tests'), skill('qa-prepare-isolated-runs', 'qa-prepare-isolated-runs')
        assert pro([a / 'SKILL.md', b / 'SKILL.md']) == 'yes', 'SKILL.md paths'
        assert pro([a, b]) == 'yes', 'base directories'
        assert pro([a, d / 'missing' / 'SKILL.md']) == 'no', 'missing file'
        (a / 'other.md').write_text((a / 'SKILL.md').read_text())
        assert pro([a / 'other.md', b]) == 'no', 'another filename'
        x = skill('x-qa-run-tests', 'qa-run-tests')
        assert pro([x, b]) == 'no', 'parent folder name differs'
        w = d / 'w' / 'qa-run-tests'
        w.mkdir(parents=True)
        (w / 'SKILL.md').write_text('---\nname: other-skill\n---\n')
        assert pro([w, b]) == 'no', 'frontmatter name differs'
        assert pro([a]) == 'no', 'one path only'
        assert pro([a, b, b]) == 'no', 'three paths'
        assert pro([str(d / 'qa-*'), b]) == 'no', 'a glob is not expanded'
        assert pro([b, a]) == 'no', 'paths in the wrong order'
        for paths, want in (([a, b], 'yes\n'), ([a, x], 'no\n'), ([a, d / 'missing'], 'no\n')):
            r = subprocess.run([sys.executable, '-I', __file__, *map(str, paths)], capture_output=True, text=True)
            assert (r.stdout, r.stderr) == (want, ''), 'output is the bare result, no file content'
    print('pro_pack.py self-test ok')


if __name__ == '__main__':
    a = sys.argv[1:]
    if a in (['-h'], ['--help']):
        print(__doc__)
    elif a == ['--self-test']:
        self_test()
    elif len(a) == len(SKILLS):
        print(pro(a))
    else:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
