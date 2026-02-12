from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.services.pipeline import (
    ALLOWED_EXTENSIONS,
    PipelineError,
    create_job,
    load_job_result,
    process_job,
)

router = APIRouter()


@router.post("/convert")
async def convert_score(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    split_pdf: bool = Form(False),
):
    filename = file.filename or "score.pdf"
    ext = Path(filename).suffix.lower()

    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {ext}. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    try:
        job = create_job(filename=filename, content=content, split_pdf=split_pdf)
        background_tasks.add_task(process_job, job["job_id"])
        return {
            "job_id": job["job_id"],
            "status": job["status"],
            "progress": job["progress"],
            "stage": job["stage"],
            "split_pdf": split_pdf,
            "message": "Job accepted",
        }
    except PipelineError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    job = load_job_result(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/download/{job_id}/{kind}")
def download_output(job_id: str, kind: str):
    job = load_job_result(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    if kind not in {"midi", "musicxml", "original"}:
        raise HTTPException(status_code=400, detail="kind must be midi/musicxml/original")

    key = {
        "midi": "midi_path",
        "musicxml": "musicxml_path",
        "original": "input_path",
    }[kind]

    raw_path = job.get(key)
    if not raw_path:
        raise HTTPException(status_code=404, detail=f"File not ready: {kind}")

    file_path = Path(raw_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {kind}")

    media_type = "audio/midi" if kind == "midi" else None
    return FileResponse(path=file_path, filename=file_path.name, media_type=media_type)


@router.get("/download/{job_id}/page/{page}/{kind}")
def download_page_output(job_id: str, page: int, kind: str):
    job = load_job_result(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    if kind not in {"midi", "musicxml", "original"}:
        raise HTTPException(status_code=400, detail="kind must be midi/musicxml/original")

    page_results = job.get("page_results") or []
    target = next((p for p in page_results if int(p.get("page", -1)) == page), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Page result not found")

    key = {
        "midi": "midi_path",
        "musicxml": "musicxml_path",
        "original": "source_pdf_path",
    }[kind]

    raw_path = target.get(key)
    if not raw_path:
        raise HTTPException(status_code=404, detail=f"File not ready: {kind}")

    file_path = Path(raw_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {kind}")

    media_type = "audio/midi" if kind == "midi" else None
    return FileResponse(path=file_path, filename=file_path.name, media_type=media_type)
