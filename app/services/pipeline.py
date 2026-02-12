import json
import re
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from app.services.midi_converter import convert_to_midi, get_midi_info
from app.services.omr_audiveris import convert_with_audiveris

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
OUTPUTS_DIR = DATA_DIR / "outputs"

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff"}
MAX_LOG_LINES = 500

WRITE_LOCK = threading.Lock()


class PipelineError(Exception):
    pass


def _safe_filename(filename: str) -> str:
    name = filename.strip() or "score"
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return safe[:200]


def _build_job_id() -> str:
    return f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"


def _validate_job_id(job_id: str) -> bool:
    return bool(re.fullmatch(r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}", job_id))


def _job_dir(job_id: str) -> Path:
    return OUTPUTS_DIR / job_id


def _status_path(job_id: str) -> Path:
    return _job_dir(job_id) / "result.json"


def _write_status(job_id: str, payload: dict) -> None:
    path = _status_path(job_id)
    with WRITE_LOCK:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _read_status(job_id: str) -> dict | None:
    path = _status_path(job_id)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _append_log(job_id: str, message: str) -> None:
    job = _read_status(job_id)
    if not job:
        return
    now = datetime.now().strftime("%H:%M:%S")
    line = f"[{now}] {message}"
    logs = list(job.get("logs", []))
    logs.append(line)
    if len(logs) > MAX_LOG_LINES:
        logs = logs[-MAX_LOG_LINES:]
    job["logs"] = logs
    _write_status(job_id, job)


def _update_job(job_id: str, **updates) -> None:
    job = _read_status(job_id)
    if not job:
        return
    job.update(updates)
    _write_status(job_id, job)


def _split_pdf_into_pages(input_pdf_path: str, output_dir: Path) -> list[str]:
    from pypdf import PdfReader, PdfWriter

    output_dir.mkdir(parents=True, exist_ok=True)

    reader = PdfReader(input_pdf_path)
    page_paths: list[str] = []
    for i, page in enumerate(reader.pages, start=1):
        writer = PdfWriter()
        writer.add_page(page)
        page_path = output_dir / f"page_{i:03d}.pdf"
        with page_path.open("wb") as fp:
            writer.write(fp)
        page_paths.append(str(page_path.resolve()))
    return page_paths


def create_job(filename: str, content: bytes, split_pdf: bool) -> dict:
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

    safe_name = _safe_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise PipelineError(f"Unsupported extension: {ext}.")

    job_id = _build_job_id()
    job_dir = _job_dir(job_id)
    audiveris_dir = job_dir / "audiveris"
    job_dir.mkdir(parents=True, exist_ok=True)
    audiveris_dir.mkdir(parents=True, exist_ok=True)

    input_path = UPLOADS_DIR / f"{job_id}{ext}"
    input_path.write_bytes(content)

    payload = {
        "job_id": job_id,
        "status": "queued",
        "engine": "audiveris",
        "progress": 5,
        "stage": "queued",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "elapsed_sec": 0,
        "input_filename": filename,
        "input_path": str(input_path.resolve()),
        "input_ext": ext,
        "split_pdf": split_pdf,
        "musicxml_path": "",
        "midi_path": "",
        "midi_info": {},
        "page_count": 0,
        "page_results": [],
        "download_urls": {},
        "error": None,
        "logs": [f"[{datetime.now().strftime('%H:%M:%S')}] ジョブを作成しました"],
    }
    _write_status(job_id, payload)
    return payload


def _process_single(input_path: str, audiveris_dir: Path, output_midi_path: Path, log) -> tuple[str, str, dict]:
    musicxml_path = convert_with_audiveris(input_path, str(audiveris_dir), log_fn=log)
    if musicxml_path is None:
        raise PipelineError("Audiveris conversion failed")

    converted_midi = convert_to_midi(musicxml_path, str(output_midi_path))
    if converted_midi is None:
        raise PipelineError("MusicXML to MIDI conversion failed")

    midi_info = get_midi_info(converted_midi) or {}
    return str(Path(musicxml_path).resolve()), str(Path(converted_midi).resolve()), midi_info


def process_job(job_id: str) -> None:
    job = _read_status(job_id)
    if not job:
        return

    started = time.time()
    input_path = job["input_path"]
    safe_name = _safe_filename(job["input_filename"])
    base_name = Path(safe_name).stem
    split_pdf = bool(job.get("split_pdf", False))
    input_ext = job.get("input_ext", "")

    job_dir = _job_dir(job_id)
    audiveris_root = job_dir / "audiveris"

    def log(message: str) -> None:
        _append_log(job_id, message)

    try:
        _update_job(job_id, status="running", progress=10, stage="preprocess")
        log("変換を開始しました")

        if split_pdf and input_ext != ".pdf":
            log("PDF分割はPDFのみ対応のため、分割は無効化しました")
            split_pdf = False

        if split_pdf:
            pages_dir = job_dir / "pages"
            log("PDF をページ単位に分割します")
            page_paths = _split_pdf_into_pages(input_path, pages_dir)
            if not page_paths:
                raise PipelineError("PDF page split failed")

            page_count = len(page_paths)
            _update_job(job_id, page_count=page_count, stage="split", progress=18)
            log(f"PDF 分割完了: {page_count} ページ")

            page_results = []
            for idx, page_pdf in enumerate(page_paths, start=1):
                ratio = idx / page_count
                progress = 20 + int(75 * ratio)
                _update_job(job_id, stage=f"page-{idx}", progress=progress)
                log(f"ページ {idx}/{page_count} を処理中")

                page_audiveris_dir = audiveris_root / f"page_{idx:03d}"
                page_midi = job_dir / f"{base_name}_p{idx:03d}.mid"

                musicxml_path, midi_path, midi_info = _process_single(page_pdf, page_audiveris_dir, page_midi, log)
                page_results.append(
                    {
                        "page": idx,
                        "source_pdf_path": page_pdf,
                        "musicxml_path": musicxml_path,
                        "midi_path": midi_path,
                        "midi_info": midi_info,
                        "download_urls": {
                            "midi": f"/api/download/{job_id}/page/{idx}/midi",
                            "musicxml": f"/api/download/{job_id}/page/{idx}/musicxml",
                            "original": f"/api/download/{job_id}/page/{idx}/original",
                        },
                    }
                )

            elapsed = round(time.time() - started, 2)
            _update_job(
                job_id,
                status="success",
                stage="done",
                progress=100,
                elapsed_sec=elapsed,
                page_results=page_results,
                musicxml_path=page_results[0]["musicxml_path"],
                midi_path=page_results[0]["midi_path"],
                midi_info=page_results[0]["midi_info"],
                download_urls=page_results[0]["download_urls"],
            )
            log(f"全ページ変換完了 ({elapsed} 秒)")
            return

        _update_job(job_id, progress=20, stage="omr")
        log("Audiveris で OMR を実行します")

        musicxml_path, midi_path, midi_info = _process_single(
            input_path,
            audiveris_root,
            job_dir / f"{base_name}.mid",
            log,
        )

        elapsed = round(time.time() - started, 2)
        _update_job(
            job_id,
            status="success",
            stage="done",
            progress=100,
            elapsed_sec=elapsed,
            page_count=1,
            musicxml_path=musicxml_path,
            midi_path=midi_path,
            midi_info=midi_info,
            download_urls={
                "midi": f"/api/download/{job_id}/midi",
                "musicxml": f"/api/download/{job_id}/musicxml",
                "original": f"/api/download/{job_id}/original",
            },
        )
        log(f"変換完了 ({elapsed} 秒)")

    except Exception as exc:
        elapsed = round(time.time() - started, 2)
        _update_job(
            job_id,
            status="failed",
            stage="failed",
            elapsed_sec=elapsed,
            error=str(exc),
        )
        log(f"エラー: {exc}")


def load_job_result(job_id: str) -> dict | None:
    if not _validate_job_id(job_id):
        return None
    return _read_status(job_id)


def run_score_to_midi_pipeline(filename: str, content: bytes) -> dict:
    job = create_job(filename=filename, content=content, split_pdf=False)
    process_job(job["job_id"])
    result = load_job_result(job["job_id"])
    if not result:
        raise PipelineError("Unexpected job state")
    if result.get("status") == "failed":
        raise PipelineError(result.get("error") or "Conversion failed")
    return result
