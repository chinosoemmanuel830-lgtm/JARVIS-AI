"""Basic computer information and live performance numbers."""
import os
import platform
import shutil


def stats():
    out = {"psutil": True}
    try:
        import psutil
    except ImportError:
        psutil = None
        out["psutil"] = False
    if psutil:
        out["cpu_percent"] = psutil.cpu_percent(interval=None)
        vm = psutil.virtual_memory()
        out.update(ram_percent=vm.percent, ram_used_gb=round(vm.used / 1e9, 1),
                   ram_total_gb=round(vm.total / 1e9, 1))
        try:
            b = psutil.sensors_battery()
        except Exception:
            b = None
        out["battery_percent"] = round(b.percent) if b else None
        out["plugged"] = bool(b.power_plugged) if b else None
    anchor = os.path.splitdrive(os.path.expanduser("~"))[0] + os.sep
    try:
        du = shutil.disk_usage(anchor)
        out.update(disk_percent=round(du.used / du.total * 100), disk_free_gb=round(du.free / 1e9, 1),
                   disk_name=anchor)
    except OSError:
        pass
    return out


def describe():
    s = stats()
    lines = [f"System: {platform.platform()}",
             f"Processor: {platform.processor() or 'unknown'} ({os.cpu_count()} logical cores)",
             f"Python: {platform.python_version()}"]
    if s["psutil"]:
        lines.append(f"CPU use: {s['cpu_percent']}%")
        lines.append(f"Memory: {s['ram_percent']}% used ({s['ram_used_gb']} of {s['ram_total_gb']} GB)")
        if s.get("battery_percent") is not None:
            lines.append(f"Battery: {s['battery_percent']}% ({'charging' if s['plugged'] else 'on battery'})")
    else:
        lines.append("(Install psutil for CPU, memory and battery readings: pip install psutil)")
    if "disk_free_gb" in s:
        lines.append(f"Disk {s['disk_name']}: {s['disk_free_gb']} GB free ({s['disk_percent']}% used)")
    text = "\n".join(lines)
    if s["psutil"]:
        speech = (f"CPU is at {round(s['cpu_percent'])} percent and memory is at "
                  f"{round(s['ram_percent'])} percent.")
        if "disk_free_gb" in s:
            speech += f" You have {s['disk_free_gb']} gigabytes free on disk."
    else:
        speech = "I need the psutil package to read live performance."
    return text, speech
