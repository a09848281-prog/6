from __future__ import annotations

import os
import platform
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import psutil


@dataclass(frozen=True)
class HardwareInfo:
    os_name: str
    cpu: str
    logical_cpus: int
    ram_available_gb: float
    ram_total_gb: float
    disk_free_gb: float
    gpu_name: str
    gpu_vram_mb: int | None
    cuda_visible: bool
    onnx_providers: tuple[str, ...]
    ffmpeg_path: str | None


def _nvidia_info() -> tuple[str, int | None, float | None, int | None]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return "未検出", None, None, None
    try:
        proc = subprocess.run(
            [exe, "--query-gpu=name,memory.total,utilization.gpu,memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=4, check=True,
        )
        fields = [part.strip() for part in (proc.stdout or "").splitlines()[0].split(",")]
        return (
            fields[0] if fields else "NVIDIA GPU",
            int(float(fields[1])) if len(fields) > 1 else None,
            float(fields[2]) if len(fields) > 2 else None,
            int(float(fields[3])) if len(fields) > 3 else None,
        )
    except Exception:
        return "NVIDIA GPU (詳細取得不可)", None, None, None


def _ffmpeg_path() -> str | None:
    path = shutil.which("ffmpeg")
    if path:
        return path
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except Exception:
        return None


def _onnx_providers() -> tuple[str, ...]:
    try:
        import onnxruntime as ort
        return tuple(str(x) for x in ort.get_available_providers())
    except Exception:
        return ()


def detect_hardware() -> HardwareInfo:
    memory = psutil.virtual_memory()
    try:
        disk = psutil.disk_usage(str(Path.home())).free / (1024 ** 3)
    except Exception:
        disk = 0.0
    name, vram, _, _ = _nvidia_info()
    providers = _onnx_providers()
    return HardwareInfo(
        os_name=f"{platform.system()} {platform.release()}",
        cpu=platform.processor() or platform.machine() or "不明",
        logical_cpus=max(1, os.cpu_count() or 1),
        ram_available_gb=float(memory.available / (1024 ** 3)),
        ram_total_gb=max(0.1, float(memory.total / (1024 ** 3))),
        disk_free_gb=max(0.0, float(disk)),
        gpu_name=name,
        gpu_vram_mb=vram,
        cuda_visible="CUDAExecutionProvider" in providers,
        onnx_providers=providers,
        ffmpeg_path=_ffmpeg_path(),
    )


def recommended_tile_size(vram_mb: int | None, ram_total_gb: float | None = None) -> int:
    """Conservative Real-ESRGAN tile policy for low-VRAM PCs."""
    vram = int(vram_mb or 0)
    ram = float(ram_total_gb or 0)
    if vram and vram <= 3072:
        return 128
    if vram and vram <= 6144:
        return 192
    if ram and ram <= 8:
        return 128 if not vram else 192
    if ram and ram <= 16:
        return 192
    return 256


def runtime_metrics() -> dict[str, float | int | None]:
    memory = psutil.virtual_memory()
    _, _, gpu_percent, gpu_used = _nvidia_info()
    return {
        "cpu_percent": float(psutil.cpu_percent(interval=None)),
        "ram_used_gb": float((memory.total - memory.available) / (1024 ** 3)),
        "ram_total_gb": float(memory.total / (1024 ** 3)),
        "gpu_percent": gpu_percent,
        "gpu_memory_used_mb": gpu_used,
    }
