"""Record an isolated browser session and decode the resulting WebM in Chromium."""
import argparse
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import mkdtemp

from playwright.async_api import async_playwright, expect

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SIZE = {"width": 1366, "height": 768}


@asynccontextmanager
async def local_app(key):
    python = ROOT / "hw4/.venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    proc = await asyncio.create_subprocess_exec(
        python, "-B", "-m", "ui_tests.server", cwd=ROOT,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
    )
    try:
        proc.stdin.write(key.encode("ascii") + b"\n")
        await proc.stdin.drain()
        port = int(await asyncio.wait_for(proc.stdout.readline(), 30))
        yield f"http://127.0.0.1:{port}"
    finally:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), 10)
        except TimeoutError:
            proc.kill()
            await proc.wait()
        if proc.returncode:
            raise RuntimeError("Fixture stopped unexpectedly")


async def record(browser, origin, key, directory, report):
    context = await browser.new_context(
        viewport=SIZE, service_workers="block", record_video_dir=directory, record_video_size=SIZE,
    )
    try:
        page = await context.new_page()
        video = page.video
        report["stage"] = "open_ui"
        response = await page.goto(origin + "/ui/", timeout=15000)
        if not response or response.status != 200 or page.url != origin + "/ui/":
            raise RuntimeError("UI unavailable")
        await expect(page.locator("#health")).to_have_text("Сервіс доступний")
        await expect(page.locator("h1")).to_have_text("Adventure Assistant")
        await asyncio.sleep(1)  # Hold the welcome frame for the recording.

        report["stage"] = "campaign_login"
        # Submit and clear inside a single paint interval. Never type the key on camera.
        await page.locator('#key[type="password"]').evaluate(
            """(input, key) => {
                input.value = key;
                try { input.form.requestSubmit(); } finally { input.value = ""; }
            }""", key, timeout=5000,
        )
        await expect(page.locator("#connection")).to_have_text("Підключено")
        await expect(page.locator("#campaign")).to_have_value("A")
        await expect(page.locator("#list-status")).to_contain_text("ще немає збережених нотаток")
        await expect(page.locator("#key")).to_have_value("")
        await page.screenshot(path=directory / "desk.png", mask=[page.locator('input[type="password"]')])
        await asyncio.sleep(1.5)
        report["stage"] = "disconnect"
        await page.locator("#disconnect").click()
        await expect(page.locator("#key")).to_be_visible()
        await expect(page.locator("#key")).to_have_value("")
        await asyncio.sleep(0.6)
    finally:
        await context.close()  # Finalizes the video, also on a failed assertion.
    path = (await video.path()).rename(directory / "smoke.webm")
    report["bytes"] = path.stat().st_size
    if not report["bytes"]:
        raise RuntimeError("Empty video")
    return path


async def playback(browser, path):
    player = await browser.new_page()
    try:
        await player.goto(path.as_uri(), timeout=10000)
        async with asyncio.timeout(30):
            await player.locator("video").evaluate(
                "video => { video.muted = true; return video.play(); }", timeout=5000,
            )
            await player.wait_for_function("document.querySelector('video').ended")
        info = await player.locator("video").evaluate("""v => ({
            seconds: v.currentTime, frames: v.getVideoPlaybackQuality().totalVideoFrames,
            width: v.videoWidth, height: v.videoHeight
        })""")
        if info["seconds"] < 1 or info["frames"] < 2 or not info["width"] or not info["height"]:
            raise RuntimeError("Incomplete playback")
        return info
    finally:
        await player.close()


async def run(directory, report):
    key = secrets.token_hex(32)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=not report["headed"])
        try:
            report["chromium"] = browser.version
            report["stage"] = "start_hw4"
            async with local_app(key) as origin:
                path = await record(browser, origin, key, directory, report)
            report["stage"] = "playback"
            report["playback"] = await playback(browser, path)
        finally:
            await browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--headed", action="store_true")
    mode.add_argument("--headless", action="store_false", dest="headed")
    args = parser.parse_args()
    # Driver diagnostics can include method arguments. Keep output to a fixed schema.
    for name in ("DEBUG", "PWDEBUG", "NODE_DEBUG"):
        os.environ.pop(name, None)
    root = HERE / "artifacts"
    root.mkdir(exist_ok=True)
    directory = Path(mkdtemp(prefix=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-"), dir=root))
    report = {"status": "failed", "headed": args.headed, "stage": "launch_chromium"}
    try:
        asyncio.run(run(directory, report))
        report.update(status="passed", stage="complete")
    except Exception as exc:
        report["error"] = type(exc).__name__
    finally:
        text = json.dumps(report, indent=2)
        (directory / "report.json").write_text(text + "\n", encoding="utf-8")
        print(directory, text, sep="\n")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
