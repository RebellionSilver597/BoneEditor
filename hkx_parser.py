"""HKX parser - calls soulstruct_havok (vendored) via subprocess"""
import subprocess, json, os, shutil

_HKX_PARSE_SCRIPT = os.path.join(os.path.dirname(__file__), 'hkx_parse_sub.py')

def _find_python():
    """Find Python 3.11+ (numpy+scipy needed by soulstruct_havok)"""
    import platform
    candidates = []
    
    if platform.system() == 'Windows':
        # Windows: try py launcher and python
        candidates = ['py -3.11', 'py -3.12', 'python']
    else:
        # macOS/Linux
        candidates = [
            shutil.which('python3.11'),
            shutil.which('python3.12'),
            '/usr/local/bin/python3.11',
            shutil.which('python3'),
            '/usr/local/bin/python3',
        ]
    
    tried = []
    for exe in candidates:
        if not exe or exe in tried:
            continue
        tried.append(exe)
        try:
            r = subprocess.run(
                exe.split() + ['-c', 'import numpy; print(numpy.__version__)'],
                capture_output=True, text=True, timeout=10
            )
            if r.returncode == 0:
                return exe
        except Exception as exc:
            print(f"[hkx_parser] skipping {exe}: {exc}")
            continue
    raise RuntimeError(f"No Python 3.11+ found (tried: {tried})")


def parse_hkx_skeleton(filepath, extract_anim=False):
    if not os.path.exists(_HKX_PARSE_SCRIPT):
        raise ImportError(f"Missing: {_HKX_PARSE_SCRIPT}")
    try:
        python_exe = _find_python()
    except RuntimeError as e:
        raise ImportError(
            f"No Python with numpy found.\n"
            f"Error details: {e}\n"
            f"Your system has /usr/local/bin/python3.11 which should work.\n"
            f"Try: pip3.11 install numpy scipy --break-system-packages"
        )
    cmd = [python_exe, _HKX_PARSE_SCRIPT, filepath]
    if extract_anim:
        cmd.append('--anim')
    try:
        result = subprocess.run(
            cmd,
            capture_output=True, text=True, timeout=60)  # longer timeout for animation
    except subprocess.TimeoutExpired:
        raise TimeoutError("HKX parsing timed out")
    if result.returncode != 0:
        raise ValueError(
            f"HKX parser failed (exit={result.returncode}):\n{result.stderr.strip()[:500]}")
    stdout = result.stdout.strip()
    j = stdout.find('{')
    if j < 0:
        raise ValueError(f"No JSON in output: {stdout[:200]}")
    return json.loads(stdout[j:])
