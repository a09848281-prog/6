# NOVA AI RESTORATION — Windowsビルド

このリポジトリは、NOVA AI RESTORATION 1.0.0 のソースZIPから、GitHub Actions の Windows x64 ランナーで EXE とセットアップインストーラーを作成します。

## ソースZIPの登録

1. [ソースZIPをダウンロード](https://github.com/a09848281-prog/6)する前に、ChatGPTの会話にある添付ファイル `NOVA_AI_RESTORATION_1.0.0_SOURCE.zip` を保存します。
2. このリポジトリの `source/` フォルダーに、次の名前でアップロードします。

   `source/NOVA_AI_RESTORATION_1.0.0_SOURCE.zip`

3. `main` ブランチへコミットすると、Windowsビルドが自動で始まります。

## ビルド内容

- Windows x64 / Python 3.11
- ソースZIPの SHA-256 検証
- Python依存関係のセットアップ
- AIモデルの取得・ハッシュ検証
- テストと事前チェック
- PyInstallerによるアプリEXE作成
- Inno Setupによるインストーラー作成
- Actions Artifacts と GitHub Release への成果物アップロード

## 成果物

ビルド成功後、Actionsの実行画面に次のArtifactsが表示されます。

- `NOVA_AI_RESTORATION_Windows_x64`
- `NOVA_AI_RESTORATION_Installer_and_Portable`

ReleaseにもセットアップEXEとポータブルZIPが添付されます。ビルド成功を確認するまでは、EXE生成済みとは扱いません。

## 注意

初回ビルドはモデル配布元へのアクセスと依存パッケージの取得を必要とします。モデル配布元の可用性、ライセンス、依存関係の互換性により失敗する場合があります。モデル重みは元のソースZIPに同梱されておらず、ビルド時にダウンロードして検証します。
