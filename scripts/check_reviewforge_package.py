"""Credential-free installed-package checks, launched outside the source tree."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

SMOKE = r"""
import contextlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import reviewforge
from reviewforge.cli import main
from reviewforge.provider import FakeProvider

root = Path.cwd()
assert 'site-packages' in reviewforge.__file__, reviewforge.__file__
env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, XDG_CONFIG_HOME=str(root))
os.environ['XDG_CONFIG_HOME'] = str(root)
def git(*args):
    return subprocess.check_output(['git', '-C', str(root), *args], env=env).decode().strip()
git('init', '-b', 'main')
git('config', 'user.name', 'Installed-package check')
git('config', 'user.email', 'check@example.invalid')
git('config', 'commit.gpgsign', 'false')
(root / 'a.py').write_text('old\n')
git('add', '.')
git('commit', '-m', 'base')
base = git('rev-parse', 'HEAD')
(root / 'a.py').write_text('new\n')
git('add', '.')
git('commit', '-m', 'head')
args = ['review', '--repo', str(root), '--base', base, '--format', 'json']
with contextlib.redirect_stdout(io.StringIO()) as stream:
    assert main(args + ['--dry-run']) == 0
assert json.loads(stream.getvalue())['status'] == 'dry_run'
with contextlib.redirect_stdout(io.StringIO()) as stream:
    assert main(args, FakeProvider(['{"findings":[]}'])) == 0
assert json.loads(stream.getvalue())['status'] == 'complete'
with contextlib.redirect_stdout(io.StringIO()) as stream:
    assert main(['schema']) == 0
assert json.loads(stream.getvalue())['properties']['schema_version']['const'] == '1.1'
print(json.dumps({'installed_package': reviewforge.__file__, 'status': 'passed'}))
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--python", type=Path, required=True, help="Python in a wheel-installed environment"
    )
    args = parser.parse_args(argv)
    python = args.python.resolve()
    with tempfile.TemporaryDirectory(prefix="reviewforge-package-") as directory:
        result = subprocess.run(
            [str(python), "-I", "-c", SMOKE],
            cwd=directory,
            capture_output=True,
            text=True,
            timeout=90,
        )
    if result.returncode:
        print(result.stderr)
        return result.returncode
    print(json.dumps(json.loads(result.stdout), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
