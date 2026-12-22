from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

PROJECT_ROOT = Path(__file__).resolve().parents[3]
_APPDATA = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
if getattr(sys, "frozen", False):
    MODEL_ROOT = _APPDATA / "NOVA_AI_RESTORATION" / "models"
    _BUNDLED_MODEL_ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "models"
else:
    MODEL_ROOT = PROJECT_ROOT / "models"
    _BUNDLED_MODEL_ROOT = MODEL_ROOT

IMAGE_MODEL_NAME = "realesrgan_x2plus.onnx"
IMAGE_MODEL_SHA256 = "7eb5e9eb507df603c0c04b49b23c86a362e0a01575bfbbac891d970f9c331888"
IMAGE_MODEL_URL = "https://huggingface.co/skillsafe-ai/realesrgan-x2plus/resolve/main/model.onnx?download=true"

AUDIO_ONNX_ARCHIVE_URL = "https://github.com/Rikorose/DeepFilterNet/raw/d375b2d8309e0935d165700c91da9de862a99c31/models/DeepFilterNet3_onnx.tar.gz"
AUDIO_ONNX_ARCHIVE_SHA256 = "c94d91f70911001c946e0fabb4aa9adc37045f45a03b56008cb0c8244cb63616"
AUDIO_CHECKPOINT_ARCHIVE_URL = "https://github.com/Rikorose/DeepFilterNet/raw/d375b2d8309e0935d165700c91da9de862a99c31/models/DeepFilterNet3.zip"
AUDIO_CHECKPOINT_ARCHIVE_SHA256 = "49c52edc8947ae1f9bf50d81530beaf3a2c3245aeaf34b6f31ff535cd22284d2"
AUDIO_ONNX_HASHES = {
    "enc.onnx": "7c5399d3da8a50ebef1c1a0ae421b33376aa5e45d0e92df16da7e83c9c131916",
    "erb_dec.onnx": "ab669a1d10afe20911728b33053a452071042317a90581092b325da7b2f9d895",
    "df_dec.onnx": "23114ce3b0f6464b763ee62f7bb8aab6b2a129a21eabd5bcfe59413db05f278a",
}
AUDIO_CONFIG_SHA256 = "415eb925d44990d938fb739f514aa3662c1ec0ea836cff044fa1291b82cb4290"
AUDIO_CHECKPOINT_SHA256 = "23b92884f63ccf54bb026014604625ab231657b6480df65db4095c4c171e6003"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_manifest(model_dir: Path) -> Path:
    model_dir = Path(model_dir)
    entries = {
        path.relative_to(model_dir).as_posix(): _sha256(path)
        for path in sorted(model_dir.rglob("*"))
        if path.is_file() and path.name != "manifest.json"
    }
    manifest = model_dir / "manifest.json"
    temporary = manifest.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps({"algorithm": "sha256", "files": entries}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(manifest)
    return manifest


def _verify_manifest(model_dir: Path) -> bool:
    model_dir = Path(model_dir)
    try:
        data = json.loads((model_dir / "manifest.json").read_text(encoding="utf-8"))
        entries = data.get("files")
        if data.get("algorithm") != "sha256" or not isinstance(entries, dict) or not entries:
            return False
        for relative, expected in entries.items():
            rel = PurePosixPath(str(relative))
            if rel.is_absolute() or ".." in rel.parts:
                return False
            path = model_dir.joinpath(*rel.parts)
            if not path.is_file() or _sha256(path) != str(expected).lower():
                return False
        return True
    except Exception:
        return False


def _safe_target(destination: Path, member_name: str) -> Path:
    name = str(member_name).replace("\\", "/")
    rel = PurePosixPath(name)
    if rel.is_absolute() or any(part in ("..", "") for part in rel.parts):
        raise ValueError(f"アーカイブに不正なパスがあります: {member_name}")
    target = (Path(destination) / Path(*rel.parts)).resolve()
    root = Path(destination).resolve()
    if target != root and root not in target.parents:
        raise ValueError(f"アーカイブの展開先が範囲外です: {member_name}")
    return target


def _safe_extract_tar(archive: Path, destination: Path) -> None:
    archive, destination = Path(archive), Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar.getmembers():
            target = _safe_target(destination, member.name)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            if not member.isfile():
                raise ValueError(f"リンクまたは特殊ファイルは展開できません: {member.name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            source = tar.extractfile(member)
            if source is None:
                raise ValueError(f"アーカイブ項目を読み取れません: {member.name}")
            with source, target.open("wb") as output:
                shutil.copyfileobj(source, output)


def _safe_extract_zip(archive: Path, destination: Path) -> None:
    archive, destination = Path(archive), Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            target = _safe_target(destination, info.filename)
            mode = (info.external_attr >> 16) & 0xFFFF
            if mode and (mode & 0o170000) == 0o120000:
                raise ValueError(f"シンボリックリンクは展開できません: {info.filename}")
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)


def _download(url: str, destination: Path, expected_sha256: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".download")
    request = urllib.request.Request(url, headers={"User-Agent": "NOVA-AI-RESTORATION/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=90) as response, temporary.open("wb") as output:
            shutil.copyfileobj(response, output)
        actual = _sha256(temporary)
        if actual.lower() != expected_sha256.lower():
            raise ValueError(
                f"SHA-256不一致: {destination.name}: expected={expected_sha256} actual={actual}"
            )
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def _copy_bundled_models() -> None:
    if _BUNDLED_MODEL_ROOT.resolve() == MODEL_ROOT.resolve() or not _BUNDLED_MODEL_ROOT.exists():
        return
    if MODEL_ROOT.exists():
        return
    for name in (IMAGE_MODEL_NAME, "DeepFilterNet3_onnx", "DeepFilterNet3"):
        source = _BUNDLED_MODEL_ROOT / name
        if not source.exists():
            continue
        target = MODEL_ROOT / name
        if source.is_dir():
            shutil.copytree(source, target, dirs_exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)


def _check_image_model() -> bool:
    path = MODEL_ROOT / IMAGE_MODEL_NAME
    try:
        return path.is_file() and _sha256(path) == IMAGE_MODEL_SHA256
    except OSError:
        return False


def _check_audio_onnx() -> bool:
    directory = MODEL_ROOT / "DeepFilterNet3_onnx"
    try:
        return all(
            (directory / name).is_file() and _sha256(directory / name) == digest
            for name, digest in AUDIO_ONNX_HASHES.items()
        )
    except OSError:
        return False


def _check_audio_checkpoint() -> bool:
    directory = MODEL_ROOT / "DeepFilterNet3"
    config = directory / "config.ini"
    checkpoint = directory / "checkpoints" / "model_120.ckpt.best"
    try:
        return (
            config.is_file()
            and checkpoint.is_file()
            and _sha256(config) == AUDIO_CONFIG_SHA256
            and _sha256(checkpoint) == AUDIO_CHECKPOINT_SHA256
        )
    except OSError:
        return False


def audio_model_paths() -> tuple[Path, Path]:
    return MODEL_ROOT / "DeepFilterNet3_onnx", MODEL_ROOT / "DeepFilterNet3"


def ensure_models(download: bool = False) -> dict[str, bool]:
    _copy_bundled_models()
    MODEL_ROOT.mkdir(parents=True, exist_ok=True)

    if download:
        image_path = MODEL_ROOT / IMAGE_MODEL_NAME
        if not _check_image_model():
            print("[MODEL] Real-ESRGAN x2plus ONNXを取得しています…")
            _download(IMAGE_MODEL_URL, image_path, IMAGE_MODEL_SHA256)

        onnx_dir = MODEL_ROOT / "DeepFilterNet3_onnx"
        if not _check_audio_onnx():
            print("[MODEL] DeepFilterNet3 ONNXグラフを取得しています…")
            with tempfile.TemporaryDirectory(prefix="nova_df_onnx_", dir=MODEL_ROOT) as temp_dir:
                temp = Path(temp_dir)
                archive = temp / "DeepFilterNet3_onnx.tar.gz"
                _download(AUDIO_ONNX_ARCHIVE_URL, archive, AUDIO_ONNX_ARCHIVE_SHA256)
                extracted = temp / "extract"
                _safe_extract_tar(archive, extracted)
                found = {path.name: path for path in extracted.rglob("*.onnx")}
                stage = temp / "onnx_stage"
                stage.mkdir()
                for name, expected in AUDIO_ONNX_HASHES.items():
                    source = found.get(name)
                    if source is None or _sha256(source) != expected:
                        raise ValueError(f"DeepFilterNet3 ONNX検証に失敗しました: {name}")
                    shutil.copy2(source, stage / name)
                _write_manifest(stage)
                backup = MODEL_ROOT / "DeepFilterNet3_onnx.old"
                if backup.exists():
                    shutil.rmtree(backup)
                if onnx_dir.exists():
                    onnx_dir.replace(backup)
                stage.replace(onnx_dir)
                shutil.rmtree(backup, ignore_errors=True)

        checkpoint_dir = MODEL_ROOT / "DeepFilterNet3"
        if not _check_audio_checkpoint():
            print("[MODEL] DeepFilterNet3 checkpointを取得しています…")
            with tempfile.TemporaryDirectory(prefix="nova_df_ckpt_", dir=MODEL_ROOT) as temp_dir:
                temp = Path(temp_dir)
                archive = temp / "DeepFilterNet3.zip"
                _download(AUDIO_CHECKPOINT_ARCHIVE_URL, archive, AUDIO_CHECKPOINT_ARCHIVE_SHA256)
                extracted = temp / "extract"
                _safe_extract_zip(archive, extracted)
                config_source = next(extracted.rglob("config.ini"), None)
                checkpoint_source = next(extracted.rglob("model_120.ckpt.best"), None)
                if config_source is None or checkpoint_source is None:
                    raise FileNotFoundError("DeepFilterNet3 checkpointの必須ファイルが見つかりません")
                stage = temp / "checkpoint_stage" / "DeepFilterNet3"
                (stage / "checkpoints").mkdir(parents=True, exist_ok=True)
                shutil.copy2(config_source, stage / "config.ini")
                shutil.copy2(checkpoint_source, stage / "checkpoints" / "model_120.ckpt.best")
                if not _check_checkpoint_files(stage):
                    raise ValueError("DeepFilterNet3 checkpointのSHA-256が一致しません")
                _write_manifest(stage)
                if checkpoint_dir.exists():
                    shutil.rmtree(checkpoint_dir)
                stage.replace(checkpoint_dir)

    return {
        "image_ai": _check_image_model(),
        "audio_onnx": _check_audio_onnx(),
        "audio_checkpoint": _check_audio_checkpoint(),
    }


def _check_checkpoint_files(directory: Path) -> bool:
    config = Path(directory) / "config.ini"
    checkpoint = Path(directory) / "checkpoints" / "model_120.ckpt.best"
    try:
        return (
            config.is_file()
            and checkpoint.is_file()
            and _sha256(config) == AUDIO_CONFIG_SHA256
            and _sha256(checkpoint) == AUDIO_CHECKPOINT_SHA256
        )
    except OSError:
        return False


def write_model_status() -> Path:
    MODEL_ROOT.mkdir(parents=True, exist_ok=True)
    path = MODEL_ROOT / "model_status.json"
    path.write_text(
        json.dumps(ensure_models(False), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path
