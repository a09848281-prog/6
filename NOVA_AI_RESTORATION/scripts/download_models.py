from __future__ import annotations

import json
import sys
from pathlib import Path

# Windows CI runners may default to cp1252. Keep Japanese progress and errors safe.
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nova.core.model_manager import ensure_models, MODEL_ROOT, write_model_status  # noqa: E402


def main() -> int:
    print("NOVA AI RESTORATION: AIモデル取得")
    print(f"保存先: {MODEL_ROOT}")
    print("モデルをダウンロードし、SHA-256を検証します。")
    status = ensure_models(download=True)
    write_model_status()
    print(json.dumps(status, ensure_ascii=False, indent=2))
    if not all(status.values()):
        print("ERROR: 必須モデルを検証できませんでした。ネットワーク/URL/ハッシュを確認してください。")
        return 2
    print("OK: 画像・音声モデルの取得と検証が完了しました。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
