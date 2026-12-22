# NOVA AI RESTORATION — Windowsビルド

このリポジトリは、NOVA AI RESTORATION 1.0.0 のソースアーカイブを保管し、GitHub Actions の Windows x64 ランナーで Windows 用 EXE とセットアップインストーラーをビルドします。

## ビルド方法
- `main` ブランチへソースまたはビルド設定を push すると自動実行します。
- Actions タブの **NOVA Windows EXE Build** から手動実行もできます。
- ビルド成功時は GitHub Releases に `nova-build-<run-number>` を作成し、セットアップ EXE とポータブル版 ZIP を添付します。
- 同じファイルは Actions の Artifacts にも保存します。

## 注意
初回ビルドでは Hugging Face / GitHub からAIモデルを取得し、ソース内の SHA-256 で検証します。モデル配布元の可用性、ライセンス、依存パッケージの配布条件によりビルドが失敗する可能性があります。Windows EXE は Actions の成功を確認するまで生成済みとは扱いません。

## 収録ソース
`source/NOVA_AI_RESTORATION_1.0.0_SOURCE.zip.b64` は元のソースZIPを Base64 テキストで格納したものです。Workflow が SHA-256 を確認して展開します。
