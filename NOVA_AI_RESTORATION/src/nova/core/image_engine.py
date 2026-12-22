from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from .hardware import detect_hardware, recommended_tile_size
from .model_manager import IMAGE_MODEL_NAME, MODEL_ROOT, ensure_models


class ImageRestorer:
    """Traditional image cleanup and verified Real-ESRGAN x2 ONNX inference."""

    def __init__(self, use_gpu: bool = True):
        self.use_gpu = bool(use_gpu)
        self._session = None
        self._input_name = None
        self._output_name = None
        self.ai_provider = ""

    def _load_session(self):
        if self._session is not None:
            return self._session
        status = ensure_models(download=False)
        model_path = Path(MODEL_ROOT) / IMAGE_MODEL_NAME
        if not status.get("image_ai") or not model_path.is_file():
            raise FileNotFoundError(
                "Real-ESRGAN x2plus ONNXモデルが未取得または未検証です。設定タブからAIモデルを取得してください。"
            )
        try:
            import onnxruntime as ort
        except Exception as exc:
            raise RuntimeError("ONNX Runtimeがインストールされていません。") from exc
        available = list(ort.get_available_providers())
        providers = (
            ["CUDAExecutionProvider", "CPUExecutionProvider"]
            if self.use_gpu and "CUDAExecutionProvider" in available
            else ["CPUExecutionProvider"]
        )
        try:
            self._session = ort.InferenceSession(str(model_path), providers=providers)
        except Exception:
            if providers == ["CPUExecutionProvider"]:
                raise
            self._session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        inputs, outputs = self._session.get_inputs(), self._session.get_outputs()
        if not inputs or not outputs:
            raise RuntimeError("Real-ESRGAN ONNXモデルの入出力定義が不正です")
        self._input_name, self._output_name = inputs[0].name, outputs[0].name
        self.ai_provider = ",".join(self._session.get_providers())
        return self._session

    def _run_tile(self, rgb: np.ndarray) -> np.ndarray:
        session = self._load_session()
        tensor = np.ascontiguousarray(
            rgb.astype(np.float32).transpose(2, 0, 1)[None, ...] / 255.0
        )
        try:
            output = session.run([self._output_name], {self._input_name: tensor})[0]
        except Exception:
            if "CUDAExecutionProvider" not in session.get_providers():
                raise
            import onnxruntime as ort
            model_path = str(Path(MODEL_ROOT) / IMAGE_MODEL_NAME)
            self._session = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
            self._input_name = self._session.get_inputs()[0].name
            self._output_name = self._session.get_outputs()[0].name
            self.ai_provider = "CPUExecutionProvider (fallback)"
            output = self._session.run([self._output_name], {self._input_name: tensor})[0]
        out = np.asarray(output)
        if out.ndim != 4 or out.shape[0] != 1 or out.shape[1] != 3:
            raise RuntimeError(f"Real-ESRGANの出力形状が不正です: {out.shape}")
        return np.clip(out[0].transpose(1, 2, 0) * 255.0, 0, 255).round().astype(np.uint8)

    def _ai_upscale_x2(self, rgb: np.ndarray, progress=None) -> np.ndarray:
        if rgb.ndim != 3 or rgb.shape[2] != 3:
            raise ValueError("AI超解像にはRGB 3チャンネル画像が必要です")
        height, width = rgb.shape[:2]
        hardware = detect_hardware()
        tile = recommended_tile_size(
            hardware.gpu_vram_mb if self.use_gpu else 0,
            hardware.ram_total_gb,
        )
        overlap = 16
        result = np.empty((height * 2, width * 2, 3), dtype=np.uint8)
        tiles = [
            (y, min(y + tile, height), x, min(x + tile, width))
            for y in range(0, height, tile)
            for x in range(0, width, tile)
        ]
        total = max(1, len(tiles))
        for index, (y0, y1, x0, x1) in enumerate(tiles, start=1):
            ey0, ey1 = max(0, y0 - overlap), min(height, y1 + overlap)
            ex0, ex1 = max(0, x0 - overlap), min(width, x1 + overlap)
            prediction = self._run_tile(rgb[ey0:ey1, ex0:ex1])
            cy0, cx0 = (y0 - ey0) * 2, (x0 - ex0) * 2
            cy1, cx1 = cy0 + (y1 - y0) * 2, cx0 + (x1 - x0) * 2
            result[y0 * 2:y1 * 2, x0 * 2:x1 * 2] = prediction[cy0:cy1, cx0:cx1]
            if progress:
                progress(index / total)
        return result

    @staticmethod
    def _classical(image: np.ndarray, denoise: int, sharpen: float,
                   brightness: float, contrast: float) -> np.ndarray:
        result = image.copy()
        level = int(np.clip(denoise, 0, 20))
        if level > 0:
            if result.ndim == 2:
                result = cv2.fastNlMeansDenoising(
                    result, None, h=float(level * 1.4),
                    templateWindowSize=7, searchWindowSize=21,
                )
            else:
                result = cv2.fastNlMeansDenoisingColored(
                    result, None, h=float(level),
                    hColor=float(max(1, level * 0.8)),
                    templateWindowSize=7, searchWindowSize=21,
                )
        adjusted = (
            (result.astype(np.float32) - 127.5)
            * float(np.clip(contrast, 0.1, 3.0))
            + 127.5 + float(brightness)
        )
        result = np.clip(adjusted, 0, 255).astype(np.uint8)
        amount = float(np.clip(sharpen, 0.0, 2.0))
        if amount > 0:
            blurred = cv2.GaussianBlur(result, (0, 0), sigmaX=1.0)
            result = cv2.addWeighted(result, 1.0 + amount, blurred, -amount, 0)
        return result

    def restore_array(self, image: np.ndarray, *, denoise: int = 6,
                      sharpen: float = 0.2, brightness: float = 0.0,
                      contrast: float = 1.03, ai_upscale: bool = False,
                      progress=None) -> np.ndarray:
        if not isinstance(image, np.ndarray) or image.size == 0:
            raise ValueError("画像データが空です")
        source = np.asarray(image)
        grayscale = source.ndim == 2
        alpha = None
        if source.ndim == 3 and source.shape[2] == 4:
            alpha = source[:, :, 3].copy()
            source = source[:, :, :3]
        if source.ndim not in (2, 3) or (source.ndim == 3 and source.shape[2] != 3):
            raise ValueError("対応していない画像チャンネル数です")
        if source.dtype != np.uint8:
            source = np.clip(source, 0, 255).astype(np.uint8)
        cleaned = self._classical(source, denoise, sharpen, brightness, contrast)
        if ai_upscale:
            if grayscale:
                rgb = cv2.cvtColor(cleaned, cv2.COLOR_GRAY2RGB)
                upscaled = self._ai_upscale_x2(rgb, progress=progress)
                result = cv2.cvtColor(upscaled, cv2.COLOR_RGB2GRAY)
            else:
                rgb = cv2.cvtColor(cleaned, cv2.COLOR_BGR2RGB)
                upscaled = self._ai_upscale_x2(rgb, progress=progress)
                result = cv2.cvtColor(upscaled, cv2.COLOR_RGB2BGR)
                if alpha is not None:
                    alpha = cv2.resize(
                        alpha, (result.shape[1], result.shape[0]),
                        interpolation=cv2.INTER_LINEAR,
                    )
        else:
            result = cleaned
            if progress:
                progress(1.0)
        if alpha is not None:
            result = np.dstack([result, alpha])
        return np.ascontiguousarray(result.astype(np.uint8, copy=False))

    def restore_file(self, source: str | Path, destination: str | Path, **options) -> Path:
        src, dst = Path(source), Path(destination)
        if not src.is_file():
            raise FileNotFoundError(src)
        image = cv2.imread(str(src), cv2.IMREAD_UNCHANGED)
        if image is None:
            raise ValueError(f"画像を読み込めません: {src}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        result = self.restore_array(image, **options)
        if not cv2.imwrite(str(dst), result):
            raise OSError(f"復元画像を保存できません: {dst}")
        return dst
