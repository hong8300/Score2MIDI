const fileInput = document.getElementById("score-file");
const splitPdfCheckbox = document.getElementById("split-pdf");
const dropzone = document.getElementById("dropzone");
const selectedFile = document.getElementById("selected-file");
const statusBox = document.getElementById("status");
const submitBtn = document.getElementById("submit-btn");
const clearBtn = document.getElementById("clear-btn");

const progressCard = document.getElementById("progress-card");
const progressStage = document.getElementById("progress-stage");
const progressPercent = document.getElementById("progress-percent");
const progressFill = document.getElementById("progress-fill");

const logCard = document.getElementById("log-card");
const logOutput = document.getElementById("log-output");
const logEmpty = document.getElementById("log-empty");
const resultBox = document.getElementById("result");

let pollTimer = null;

function setStatus(message, type = "") {
  statusBox.className = `mt-4 min-h-6 text-sm ${type ? `status ${type}` : "text-slate-200"}`;
  statusBox.textContent = message;
}

function setBusy(busy) {
  submitBtn.disabled = busy;
  fileInput.disabled = busy;
  splitPdfCheckbox.disabled = busy;
}

function showProgress(show) {
  progressCard.hidden = !show;
  logCard.hidden = !show;
  logEmpty.hidden = show;
}

function updateProgress(progress, stage) {
  const p = Math.max(0, Math.min(100, Number(progress) || 0));
  progressFill.style.width = `${p}%`;
  progressPercent.textContent = `${p}%`;
  progressStage.textContent = stage || "running";
}

function updateLogs(lines) {
  const text = Array.isArray(lines) ? lines.join("\n") : "";
  logOutput.textContent = text;
  logOutput.scrollTop = logOutput.scrollHeight;
}

function renderResult(job) {
  const info = job.midi_info || {};
  const pageResults = Array.isArray(job.page_results) ? job.page_results : [];

  let pageLinksHtml = "";
  if (pageResults.length > 0) {
    pageLinksHtml = `
      <div class="mt-3 text-sm text-slate-200"><strong>ページ別 MIDI</strong></div>
      <div class="links">
        ${pageResults
          .map((p) => `<a href="${p.download_urls.midi}">Page ${p.page} MIDI</a>`)
          .join("")}
      </div>
    `;
  }

  resultBox.innerHTML = `
    <div class="result-card">
      <div><strong>Job ID:</strong> ${job.job_id}</div>
      <div><strong>Engine:</strong> ${job.engine}</div>
      <div><strong>処理時間:</strong> ${job.elapsed_sec} 秒</div>
      <div><strong>ページ数:</strong> ${job.page_count || 1}</div>
      <div class="links">
        <a href="${job.download_urls.midi}">MIDI ダウンロード</a>
        <a href="${job.download_urls.musicxml}">MusicXML ダウンロード</a>
        <a href="${job.download_urls.original}">入力ファイル確認</a>
      </div>
      ${pageLinksHtml}
      <div class="meta">
        parts: ${info.parts_count ?? "-"} / notes: ${info.total_notes ?? "-"} / rests: ${info.total_rests ?? "-"}
      </div>
    </div>
  `;
}

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

async function pollJob(jobId) {
  try {
    const response = await fetch(`/api/jobs/${jobId}`);
    if (!response.ok) throw new Error("ジョブ状態の取得に失敗しました");

    const job = await response.json();
    updateProgress(job.progress, job.stage);
    updateLogs(job.logs || []);

    if (job.status === "success") {
      stopPolling();
      setBusy(false);
      setStatus("変換完了", "ok");
      renderResult(job);
      return;
    }

    if (job.status === "failed") {
      stopPolling();
      setBusy(false);
      setStatus(job.error || "変換に失敗しました", "error");
    }
  } catch (error) {
    stopPolling();
    setBusy(false);
    setStatus(error.message, "error");
  }
}

async function startConvert() {
  const file = fileInput.files?.[0];
  if (!file) {
    setStatus("ファイルを選択してください", "error");
    return;
  }

  const isPdf = file.name.toLowerCase().endsWith(".pdf");
  if (!isPdf && splitPdfCheckbox.checked) {
    setStatus("PDF以外はページ分割できません。チェックを外してください。", "error");
    return;
  }

  const formData = new FormData();
  formData.append("file", file);
  formData.append("split_pdf", String(splitPdfCheckbox.checked));

  setBusy(true);
  stopPolling();
  resultBox.innerHTML = "";
  showProgress(true);
  updateProgress(0, "queued");
  updateLogs([]);
  setStatus("アップロード中...", "");

  try {
    const response = await fetch("/api/convert", { method: "POST", body: formData });
    const body = await response.json();
    if (!response.ok) throw new Error(body.detail || "ジョブ開始に失敗しました");

    setStatus("変換処理を開始しました", "");
    pollJob(body.job_id);
    pollTimer = setInterval(() => pollJob(body.job_id), 1200);
  } catch (error) {
    setBusy(false);
    setStatus(error.message, "error");
  }
}

function clearAll() {
  stopPolling();
  fileInput.value = "";
  splitPdfCheckbox.checked = false;
  selectedFile.textContent = "未選択";
  setStatus("", "");
  showProgress(false);
  progressFill.style.width = "0%";
  progressPercent.textContent = "0%";
  progressStage.textContent = "待機中";
  logOutput.textContent = "";
  resultBox.innerHTML = "";
  setBusy(false);
}

fileInput.addEventListener("change", () => {
  const file = fileInput.files?.[0];
  selectedFile.textContent = file ? `${file.name} (${Math.round(file.size / 1024)} KB)` : "未選択";
});

["dragenter", "dragover"].forEach((eventName) => {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    event.stopPropagation();
    dropzone.classList.add("dragover");
  });
});

["dragleave", "drop"].forEach((eventName) => {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    event.stopPropagation();
    dropzone.classList.remove("dragover");
  });
});

dropzone.addEventListener("drop", (event) => {
  const dt = event.dataTransfer;
  if (!dt || !dt.files || dt.files.length === 0) return;

  const file = dt.files[0];
  const transfer = new DataTransfer();
  transfer.items.add(file);
  fileInput.files = transfer.files;
  selectedFile.textContent = `${file.name} (${Math.round(file.size / 1024)} KB)`;
});

submitBtn.addEventListener("click", startConvert);
clearBtn.addEventListener("click", clearAll);
