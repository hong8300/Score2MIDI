"""Audiveris を使って画像/PDF を MusicXML に変換する。"""

import glob
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

LogFn = Callable[[str], None]


def _find_audiveris_cmd() -> str | None:
    app_path = "/Applications/Audiveris.app/Contents/MacOS/Audiveris"
    if os.path.exists(app_path):
        return app_path

    jar_candidates = [
        "/Applications/Audiveris.app/Contents/Java/audiveris.jar",
        "/Applications/Audiveris.app/Contents/Resources/audiveris.jar",
    ]
    for jar in jar_candidates:
        if os.path.exists(jar):
            return jar

    result = subprocess.run(["which", "audiveris"], capture_output=True, text=True)
    if result.returncode == 0:
        return result.stdout.strip()

    return None


def _preprocess_image(input_path: str, temp_dir: str, log_fn: LogFn | None = None) -> str:
    """解像度不足対策で 2 倍リサイズ。画像でない場合はそのまま返す。"""
    import cv2

    img = cv2.imread(input_path)
    if img is None:
        if log_fn:
            log_fn("画像前処理をスキップしました（PDF または読み込み不可）")
        return input_path

    height, width = img.shape[:2]
    resized = cv2.resize(img, (width * 2, height * 2), interpolation=cv2.INTER_CUBIC)

    os.makedirs(temp_dir, exist_ok=True)
    temp_path = os.path.join(
        temp_dir,
        os.path.splitext(os.path.basename(input_path))[0] + "_up.tif",
    )
    cv2.imwrite(temp_path, resized)
    if log_fn:
        log_fn(f"画像前処理完了: 2x リサイズ -> {os.path.basename(temp_path)}")
    return temp_path


def convert_with_audiveris(
    input_path: str,
    output_dir: str,
    log_fn: LogFn | None = None,
) -> str | None:
    if not os.path.exists(input_path):
        if log_fn:
            log_fn("入力ファイルが見つかりません")
        return None

    os.makedirs(output_dir, exist_ok=True)

    audiveris_cmd = _find_audiveris_cmd()
    if audiveris_cmd is None:
        if log_fn:
            log_fn("Audiveris が見つかりません")
        return None

    if log_fn:
        log_fn(f"Audiveris 実行ファイル: {audiveris_cmd}")

    temp_input = _preprocess_image(input_path, output_dir, log_fn)

    try:
        abs_input = os.path.abspath(temp_input)
        abs_output = os.path.abspath(output_dir)

        if audiveris_cmd.endswith(".jar"):
            cmd = [
                "java",
                "-jar",
                audiveris_cmd,
                "-batch",
                "-transcribe",
                "-export",
                "-output",
                abs_output,
                abs_input,
            ]
        else:
            cmd = [
                audiveris_cmd,
                "-batch",
                "-transcribe",
                "-export",
                "-output",
                abs_output,
                abs_input,
            ]

        if log_fn:
            log_fn("Audiveris 変換を開始しました")

        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

        if process.stdout is not None:
            for line in process.stdout:
                text = line.strip()
                if text and log_fn:
                    log_fn(f"audiveris> {text[:300]}")

        return_code = process.wait(timeout=300)
        if return_code != 0:
            if log_fn:
                log_fn(f"Audiveris が異常終了しました: returncode={return_code}")
            return None

        input_base = os.path.splitext(os.path.basename(input_path))[0]
        possible_outputs = glob.glob(
            os.path.join(abs_output, f"**/{input_base}*.mxl"),
            recursive=True,
        )
        possible_outputs += glob.glob(
            os.path.join(abs_output, f"**/{input_base}*.xml"),
            recursive=True,
        )
        possible_outputs += glob.glob(
            os.path.join(abs_output, f"**/{input_base}*.musicxml"),
            recursive=True,
        )

        if not possible_outputs:
            possible_outputs = glob.glob(os.path.join(abs_output, "**/*.mxl"), recursive=True)
            possible_outputs += glob.glob(os.path.join(abs_output, "**/*.xml"), recursive=True)

        if not possible_outputs:
            if log_fn:
                log_fn("MusicXML が見つかりませんでした")
            return None

        output_file = max(possible_outputs, key=os.path.getmtime)
        dest_path = os.path.join(abs_output, os.path.basename(output_file))

        if os.path.abspath(output_file) != os.path.abspath(dest_path):
            shutil.copy2(output_file, dest_path)

        if log_fn:
            log_fn(f"MusicXML 出力: {os.path.basename(dest_path)}")

        return str(Path(dest_path).resolve())

    except subprocess.TimeoutExpired:
        if log_fn:
            log_fn("Audiveris がタイムアウトしました（300秒）")
        return None
    except Exception as exc:
        if log_fn:
            log_fn(f"Audiveris 実行中エラー: {exc}")
        return None
