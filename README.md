# Score2MIDI

![UI Screenshot](cap.jpg)

個人利用向けの「楽譜PDF/画像 -> MIDI」Webアプリです。

## 特徴

- PDF / 画像に対応（jpg/png/tif など）
- PDFはページ単位で分割して変換可能（任意）
- 進捗バーと実行ログを表示
- 分割時はページごとにMIDIを生成

## 前提

- macOS
- Miniconda（未導入の場合はインストール）
- Audiveris インストール済み
  - 既定パス: `/Applications/Audiveris.app/Contents/MacOS/Audiveris`

## 環境構築（Miniconda）

```bash
# 例: Miniconda が未導入の場合は事前にインストール
# https://docs.conda.io/en/latest/miniconda.html

conda create -n score2midi python=3.12 -y
conda activate score2midi
pip install -r requirements.txt
```

## 起動

```bash
conda activate score2midi
cd score2midi
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

ブラウザで `http://127.0.0.1:8000` を開いてください。

## 使い方

1. PDF または 画像をドラッグ&ドロップでアップロード
2. PDFの場合は必要に応じて「PDFを1ページずつ分割して変換する」をON
3. 「MIDIを生成」をクリック
4. 完了後、MIDIをダウンロード

## UI機能

- PDF/画像ドラッグ&ドロップアップロード
- `PDFを1ページずつ分割して変換` チェックボックス（PDFのみ）
- 変換中の進捗バー表示
- 実行ログ表示（Audiveris の出力を含む）
- 分割時はページごとのMIDIダウンロードリンクを表示

## API

- `POST /api/convert`
  - multipart form-data: `file`, `split_pdf` (`true`/`false`)
  - すぐに `job_id` を返し、変換はバックグラウンドで実行
- `GET /api/jobs/{job_id}`
  - 進捗、ステージ、ログ、完了時のダウンロードURLを取得
- `GET /api/download/{job_id}/{kind}`
  - 分割なし/通常時のダウンロード
  - `kind`: `midi | musicxml | original`
- `GET /api/download/{job_id}/page/{page}/{kind}`
  - 分割時のページ単位ダウンロード
  - `kind`: `midi | musicxml | original`

## ディレクトリ構成

```
score2midi/
  app/
    api/
    services/
    static/
    templates/
  data/
    uploads/
    outputs/
    tmp/
  requirements.txt
  README.md
```

## メモ

- Audiverisが見つからない場合は、インストール先を確認してください。
- PDFを分割する場合、ページ数に比例して処理時間が増えます。

