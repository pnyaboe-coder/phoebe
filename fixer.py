"""Laptop doctor: checks what is wrong and fixes it. Risky steps are confirmed by the brain first."""
import os
import socket
import subprocess
import sys
import tempfile
import time

IS_WIN = sys.platform == "win32"
NOWIN = 0x08000000 if IS_WIN else 0


def _run(cmd, timeout=60):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, shell=True,
                           creationflags=NOWIN, errors="ignore")
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return 1, str(e)


def run_admin(exe, params):
    """Run something as administrator (Windows shows its own 'Yes/No' prompt, so you stay in control)."""
    if not IS_WIN:
        return False
    import ctypes
    return ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1) > 32


def internet_ok():
    try:
        socket.create_connection(("8.8.8.8", 53), timeout=3).close()
    except Exception:
        return False, "not connected"
    try:
        socket.gethostbyname("www.google.com")
    except Exception:
        return False, "connected but cannot look up websites"
    return True, "working"


def temp_size_mb(limit_seconds=4):
    total, t0 = 0, time.time()
    for root, _, files in os.walk(tempfile.gettempdir()):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
        if time.time() - t0 > limit_seconds:
            break
    return total / 1048576


def clean_temp():
    """Delete temporary files older than one day (Windows recreates what it needs). Returns MB freed."""
    freed, cutoff = 0, time.time() - 86400
    for root, _, files in os.walk(tempfile.gettempdir()):
        for f in files:
            p = os.path.join(root, f)
            try:
                if os.path.getmtime(p) < cutoff:
                    s = os.path.getsize(p)
                    os.remove(p)
                    freed += s
            except OSError:
                pass
    return freed / 1048576


def health(step):
    """Quick check-up. Returns (spoken report, list of issue keys)."""
    import psutil
    issues, parts = [], []
    step("Checking the processor and memory...")
    cpu = psutil.cpu_percent(interval=1)
    vm = psutil.virtual_memory()
    step("Checking free disk space...")
    du = psutil.disk_usage((os.environ.get("SystemDrive", "C:") + "\\") if IS_WIN else "/")
    step("Checking the internet...")
    net, net_msg = internet_ok()
    step("Looking at which apps use the most memory...")
    procs = []
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            procs.append((p.info["memory_info"].rss, p.info["name"]))
        except Exception:
            pass
    top = [n for _, n in sorted(procs, reverse=True)[:3]]

    parts.append(f"Processor is at {cpu:.0f} percent, memory is {vm.percent:.0f} percent full, and the disk has {du.free / 1e9:.0f} gigabytes free.")
    if cpu > 85:
        issues.append("cpu")
        parts.append("The processor is very busy.")
    if vm.percent > 85:
        issues.append("memory")
        parts.append("Memory is almost full.")
    if du.percent > 90 or du.free < 5e9:
        issues.append("disk")
        parts.append("The disk is almost full.")
    if not net:
        issues.append("net")
        parts.append(f"The internet is {net_msg}.")
    if top:
        parts.append("The apps using the most memory are " + ", ".join(top) + ".")
    tmp = temp_size_mb()
    if tmp > 300:
        issues.append("temp")
        parts.append(f"There are about {tmp:.0f} megabytes of temporary files I can clean.")
    if not issues:
        parts.append("I did not find any serious problem.")
    return " ".join(parts), issues


def fix_wifi(step):
    """Safe network repair. Returns (report, still_broken)."""
    ok, msg = internet_ok()
    if ok:
        return "Your internet connection is working right now. If a website is slow, it may be the website or your signal strength.", False
    steps_done = []
    if IS_WIN:
        step("Clearing the DNS cache...")
        _run("ipconfig /flushdns")
        steps_done.append("cleared the DNS cache")
        step("Asking the router for a fresh address...")
        _run("ipconfig /release", 20)
        _run("ipconfig /renew", 40)
        steps_done.append("renewed your network address")
        time.sleep(3)
    ok, msg = internet_ok()
    if ok:
        return "Good news, your internet is working again. I " + " and ".join(steps_done) + ".", False
    return (("I " + " and ".join(steps_done) + ", but") if steps_done else "I checked and") + (" the internet is still " + msg +
            ". Please check that Wi-Fi is switched on and that the router has lights on."), True


def reset_network_admin():
    return run_admin("cmd.exe", "/k netsh winsock reset & netsh int ip reset & echo. & echo Done. Please restart your laptop. & pause")


def system_file_check_admin():
    return run_admin("cmd.exe", "/k sfc /scannow")


def hung_apps():
    if not IS_WIN:
        return []
    _, out = _run('tasklist /FI "STATUS eq NOT RESPONDING" /FO CSV /NH')
    names = []
    for line in out.splitlines():
        if line.startswith('"'):
            n = line.split('","')[0].strip('"')
            if n and n.lower() != "info: no tasks are running which match the specified criteria.":
                names.append(n)
    return sorted(set(names))


def close_app(image_name):
    return _run(f'taskkill /IM "{image_name}" /F')[0] == 0


def is_running(fragment):
    import psutil
    frag = fragment.lower().replace(" ", "")
    return sorted({p.info["name"] for p in psutil.process_iter(["name"]) if p.info["name"] and frag in p.info["name"].lower().replace(" ", "")})


def restart_explorer():
    _run("taskkill /f /im explorer.exe")
    time.sleep(1)
    subprocess.Popen("explorer.exe", creationflags=NOWIN)
