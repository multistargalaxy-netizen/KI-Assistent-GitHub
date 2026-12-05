import csv
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

import psutil


def query(command: list[str]) -> str:
    return subprocess.check_output(
        command, text=True, errors="replace", stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW, timeout=5,
    ).strip()


def nvidia(executable: str) -> list[dict]:
    raw = query([executable, "--query-gpu=name,utilization.gpu,memory.used,memory.total",
                 "--format=csv,noheader,nounits"])
    return [
        {"name": name.strip(), "percent": float(util), "used_mib": float(used), "total_mib": float(total)}
        for name, util, used, total in csv.reader(raw.splitlines(), skipinitialspace=True)
    ]


def windows_gpu() -> list[dict]:
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    raw = query([str(powershell), "-NoProfile", "-NonInteractive", "-Command", """
        $ErrorActionPreference = 'Stop'
        $memory = @(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory |
            Where-Object Name -ne '_Total' | Select-Object Name,DedicatedUsage)
        $engines = @(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine |
            Select-Object Name,UtilizationPercentage)
        @{memory=$memory; engines=$engines} | ConvertTo-Json -Compress
    """])
    counters = json.loads(raw)
    adapters = {
        row["Name"]: {"name": f"Windows GPU {index}", "percent": None, "used_mib": int(row["DedicatedUsage"]) / 2**20, "total_mib": None}
        for index, row in enumerate(counters["memory"], start=1)
    }
    engines = {}
    for row in counters["engines"]:
        _, separator, engine_name = row["Name"].partition("_luid_")
        if not separator:
            continue
        engine_name = "luid_" + engine_name
        engine = engine_name.split("_eng_", 1)[0]
        if engine in adapters:
            engines[engine_name] = engines.get(engine_name, 0) + int(row["UtilizationPercentage"])
            adapter = adapters[engine]
            adapter["percent"] = min(100, max(adapter["percent"] or 0, engines[engine_name]))
    return list(adapters.values())


_gpu_lock = threading.Lock()
_gpu: list[dict] = []
_gpu_at = 0.0


def refresh_gpu() -> None:
    global _gpu, _gpu_at
    with _gpu_lock:
        if time.monotonic() - _gpu_at < 5:
            return
        _gpu = []
        executable = shutil.which("nvidia-smi", path=os.defpath + os.pathsep + os.environ.get("PATH", ""))
        if executable and Path(executable).is_absolute():
            try:
                _gpu = nvidia(executable)
            except (ValueError, OSError, subprocess.SubprocessError):
                pass
        if not _gpu:
            try:
                _gpu = windows_gpu()
            except (ValueError, OSError, subprocess.SubprocessError, KeyError):
                pass
        _gpu_at = time.monotonic()


def telemetry() -> dict:
    ram = psutil.virtual_memory()
    return {
        "cpu": psutil.cpu_percent(),
        "ram": {"percent": ram.percent, "used_gib": round((ram.total - ram.available) / 2**30, 2),
                "total_gib": round(ram.total / 2**30, 2)},
        "gpus": _gpu,
    }
