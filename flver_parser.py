"""FLVER parser - calls flver_parse_sub.py (soulstruct) via subprocess"""
import subprocess, json, os, sys

_FLVER_PARSE_SCRIPT = os.path.join(os.path.dirname(__file__), 'flver_parse_sub.py')


def _find_python():
    """Reuse hkx_parser's Python finder; same requirements (numpy/scipy)."""
    from hkx_parser import _find_python as _hkx_find
    return _hkx_find()


def extract_flver_bones(filepath):
    """Extract bones from a FLVER or DCX file → JSON dict."""
    if not os.path.exists(_FLVER_PARSE_SCRIPT):
        raise ImportError(f"Missing: {_FLVER_PARSE_SCRIPT}")

    python_exe = _find_python()
    cmd = [python_exe, _FLVER_PARSE_SCRIPT, filepath]

    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        raise TimeoutError("FLVER parsing timed out")

    if result.returncode != 0:
        err = result.stderr.strip()
        # Try to extract JSON error from stderr
        try:
            j = err.find('{')
            if j >= 0:
                err_obj = json.loads(err[j:])
                raise ValueError(err_obj.get('error', err))
        except (json.JSONDecodeError, AttributeError):
            pass
        raise ValueError(f"FLVER parser failed (exit={result.returncode}):\n{err[:500]}")

    stdout = result.stdout.strip()
    j = stdout.find('{')
    if j < 0:
        raise ValueError(f"No JSON in output: {stdout[:200]}")
    return json.loads(stdout[j:])


def list_anibnd_entries(filepath):
    """List entries in an ANIBND file."""
    if not os.path.exists(_FLVER_PARSE_SCRIPT):
        raise ImportError(f"Missing: {_FLVER_PARSE_SCRIPT}")

    python_exe = _find_python()
    cmd = [python_exe, _FLVER_PARSE_SCRIPT, filepath, '--anibnd']

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise ValueError(f"ANIBND listing failed: {result.stderr.strip()[:500]}")

    stdout = result.stdout.strip()
    j = stdout.find('{')
    if j < 0:
        raise ValueError(f"No JSON in output: {stdout[:200]}")
    return json.loads(stdout[j:])


def extract_anibnd_skeleton(filepath, out_path):
    """Extract skeleton.hkx from ANIBND → save to out_path."""
    if not os.path.exists(_FLVER_PARSE_SCRIPT):
        raise ImportError(f"Missing: {_FLVER_PARSE_SCRIPT}")

    python_exe = _find_python()
    cmd = [python_exe, _FLVER_PARSE_SCRIPT, filepath, '--anibnd', '--extract-skel']
    if out_path:
        cmd += ['--out', out_path]

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise ValueError(f"Skeleton extraction failed: {result.stderr.strip()[:500]}")

    stdout = result.stdout.strip()
    j = stdout.find('{')
    if j < 0:
        raise ValueError(f"No JSON in output: {stdout[:200]}")
    return json.loads(stdout[j:])


def extract_anibnd_anim(filepath, entry_name, out_path):
    """Extract animation HKX from ANIBND → save to out_path."""
    if not os.path.exists(_FLVER_PARSE_SCRIPT):
        raise ImportError(f"Missing: {_FLVER_PARSE_SCRIPT}")

    python_exe = _find_python()
    cmd = [python_exe, _FLVER_PARSE_SCRIPT, filepath, '--anibnd', '--extract-anim', entry_name]
    if out_path:
        cmd += ['--out', out_path]

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise ValueError(f"Animation extraction failed: {result.stderr.strip()[:500]}")

    stdout = result.stdout.strip()
    j = stdout.find('{')
    if j < 0:
        raise ValueError(f"No JSON in output: {stdout[:200]}")
    return json.loads(stdout[j:])
