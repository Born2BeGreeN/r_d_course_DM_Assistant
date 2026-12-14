"""Local media checks and report generation for the presentation runner."""
import json
import re
import shutil
import subprocess

from ui_tests.live import ROOT, check

SIZE = {"width": 1920, "height": 1080}
STEM = "adventure_assistant_demo"


def git_state():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, timeout=15)
    return {"commit": git("rev-parse", "HEAD").decode().strip(),
            "dirty": bool(git("status", "--porcelain", "--untracked-files=normal"))}


def find_encoder():
    candidates = [shutil.which("ffmpeg")]
    try:
        import imageio_ffmpeg
        candidates.append(imageio_ffmpeg.get_ffmpeg_exe())
    except (ImportError, RuntimeError):
        pass
    for exe in filter(None, candidates):
        encoders = subprocess.run([exe, "-hide_banner", "-encoders"], capture_output=True, timeout=15)
        if b"libx264 " in encoders.stdout:
            return exe


def decode(exe, path, codec):
    result = subprocess.run(
        [exe, "-hide_banner", "-nostdin", "-xerror", "-nostats", "-progress", "pipe:1",
         "-i", str(path), "-map", "0:v:0", "-f", "null", "-"],
        capture_output=True, timeout=900,
    )
    check(result.returncode == 0 and b"progress=end" in result.stdout, "full video decode failed")
    stream = next((line for line in result.stderr.decode(errors="replace").splitlines()
                   if "Video:" in line), "")
    check("Video: " + codec in stream and "1920x1080" in stream, "unexpected video stream")
    if codec == "h264":
        check("yuv420p" in stream, "unexpected MP4 pixel format")
    totals = dict(line.split("=", 1) for line in result.stdout.decode().splitlines() if "=" in line)
    duration = int(totals["out_time_us"]) / 1_000_000
    check(duration > 0 and int(totals["frame"]) > 1, "empty video stream")
    return dict(path=str(path), codec=codec, resolution="1920×1080", seconds=duration,
                frames=int(totals["frame"]), verified="FFmpeg")


def finish_recording(path, report):
    exe = find_encoder()
    files = report["recordings"]
    files["webm"] = {"path": str(path)}
    if not exe:
        report["mp4_skipped"] = "FFmpeg із libx264 недоступний"
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                player = browser.new_page()
                player.goto(path.as_uri())
                video = player.locator("video")
                video.evaluate("v => {v.muted = true; return v.play()}")
                player.wait_for_function("document.querySelector('video').ended", timeout=900000)
                w, h, seconds, frames = video.evaluate("""v => [v.videoWidth, v.videoHeight,
                    v.currentTime, v.getVideoPlaybackQuality().totalVideoFrames]""")
                check((w, h) == (1920, 1080) and seconds > 0 and frames > 1, "WebM playback failed")
                files["webm"].update(resolution="1920×1080", seconds=seconds, frames=frames,
                                     verified="Chromium")
            finally:
                browser.close()
        return

    files["webm"] = decode(exe, path, "vp9")
    mp4 = path.with_suffix(".mp4")
    print("Encoding H.264", flush=True)
    result = subprocess.run(
        [exe, "-nostdin", "-n", "-v", "error", "-i", str(path), "-map", "0:v:0",
         "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", str(mp4)], capture_output=True, timeout=1200,
    )
    check(result.returncode == 0 and mp4.stat().st_size, "MP4 encoding failed")
    files["mp4"] = decode(exe, mp4, "h264")
    check(abs(files["mp4"]["seconds"] - files["webm"]["seconds"]) < 0.1, "video durations differ")


def write_reports(directory, report, keys):
    report["status"] = ("passed" if not report["errors"]
                        and set(report["steps"].values()) == {"passed"} else "failed")
    text = json.dumps(report, ensure_ascii=False, indent=2)
    for key in keys:
        text = text.replace(key, "[redacted]")
    (directory / "report.json").write_text(text + "\n", encoding="utf-8")
    write_markdown(directory, json.loads(text))


def write_markdown(directory, data):
    dirty = {True: "є незакомічені зміни", False: "змін немає", None: "невідомо"}[data.get("dirty")]
    lines = ["# Adventure Assistant · Запис демонстрації", "",
             f"- Початок (UTC) — {data['started']}",
             f"- Запуск — `{directory.name}`",
             f"- Git — `{data.get('commit', 'невідомо')}` ({dirty})",
             f"- Локальна модель Ollama — {data['model']}",
             "- Chromium — " + ("з вікном" if data["headed"] else "без вікна") + ", 1920×1080",
             "- Результат — " + ("успішно" if data["status"] == "passed" else "є помилки"),
             "", "## Кроки", ""]
    for status, label in (("passed", "Виконано"), ("failed", "З помилкою"), ("skipped", "Пропущено")):
        names = [k for k, state in data["steps"].items() if state == status]
        lines.append(f"- {label} ({len(names)}) — " + (", ".join(names) or "немає"))
    for stage, msg in data["errors"].items():
        lines.append(f"- {stage} — {msg}")
    lines += ["", "## Час від надсилання форми до появи кінцевого повідомлення в браузері", ""]
    for query, label in (("lookup", "Місце роботи Нелл"), ("birth", "Дата народження Нелл")):
        elapsed = data["response_ms"].get(query)
        value = f"{elapsed / 1000:.3f} с".replace(".", ",") if elapsed is not None else "не виміряно"
        lines.append(f"- {label} — {value}, {data.get(query, {}).get('status') or 'без результату'}")
    lines += ["", "## Відео", ""]
    for kind, media in data["recordings"].items():
        fmt = "MP4 · H.264 · yuv420p" if kind == "mp4" else "WebM · оригінал"
        lines += [f"### {fmt}", "", "`" + media["path"] + "`", ""]
        if media.get("verified"):
            duration = f"{media['seconds']:.2f}".replace(".", ",")
            lines += [f"{media['resolution']} · {duration} с · {media['frames']} кадрів. "
                      f"{media['verified']} декодував відео до кінця.", ""]
        else:
            lines += ["Роздільність, тривалість і відтворення не підтверджено.", ""]
    if not data["recordings"]:
        lines.append("Запис відсутній.")
    if data.get("mp4_skipped"):
        lines.append("MP4 пропущено — " + data["mp4_skipped"] + ".")
    if data.get("screenshots"):
        lines += ["## Знімки екрана", ""]
        lines.extend(f"- [{name}]({name})" for name in data["screenshots"])
    (directory / "execution_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
