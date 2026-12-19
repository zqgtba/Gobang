"""Run browser regressions against the actual distribution, including the Windows executable."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "winforms-double-three.txt"


@contextmanager
def packaged_server(package):
    with TemporaryDirectory(prefix="gobang-package-test-") as temporary:
        folder = Path(temporary)
        entry = [sys.executable, str(package)] if package.suffix == ".pyz" else [str(package)]
        child_env = {**os.environ, "PYTHONUTF8": "1"}
        if os.name == "nt" and package.suffix == ".exe":
            system = Path(os.environ["SystemRoot"])
            child_env["PATH"] = os.pathsep.join((str(system / "System32"), str(system)))
            child_env.pop("PYTHONHOME", None)
            child_env.pop("PYTHONPATH", None)
        log_path = folder / "server.log"
        with log_path.open("wb") as log:
            process = subprocess.Popen(
                [*entry, "--no-browser", "--port", "0", "--data", str(folder / "games.sqlite3")],
                cwd=folder, stdout=log, stderr=subprocess.STDOUT,
                env=child_env,
            )
            try:
                for _ in range(160):
                    output = log_path.read_text(encoding="utf-8", errors="replace")
                    address = re.search(r"http://127\.0\.0\.1:[0-9]+", output)
                    if address:
                        url = address.group()
                        with urlopen(url + "/health", timeout=5) as response:
                            assert json.load(response)["status"] == "ok"
                        yield url
                        break
                    if process.poll() is not None:
                        raise RuntimeError(output)
                    time.sleep(0.25)
                else:
                    raise RuntimeError("候选包没有启动。\n" + output)
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def opening(page, title, *, mode="local", human="1", engine="local"):
    page.get_by_role("button", name="开局", exact=True).click()
    page.get_by_label("棋谱名称").fill(title)
    page.get_by_role("radio", name="人机对战" if mode == "cpu" else "本地双人").check()
    if mode == "cpu":
        page.get_by_role("radio", name="黑方先手" if human == "1" else "白方后手").check()
        page.get_by_label("电脑对手").select_option(engine)
    page.get_by_role("button", name="开始对局").click()
    expect(page.get_by_role("heading", name=title)).to_be_visible()


def point(page, position):
    page.get_by_role("button", name=position + "，空位", exact=True).click()


def library(page):
    page.get_by_role("button", name="棋谱库", exact=True).click()
    expect(page.get_by_role("button", name="导入棋谱")).to_be_enabled()


def run(browser, url):
    context = browser.new_context(accept_downloads=True)
    a, b = context.new_page(), context.new_page()
    browser_errors = []
    a.on("pageerror", lambda error: browser_errors.append(str(error)))
    a.goto(url)
    b.goto(url)

    opening(a, "第一盘")
    a.get_by_role("button", name="H8，空位").focus()
    a.keyboard.press("ArrowRight")
    expect(a.get_by_role("button", name="J8，空位")).to_be_focused()
    a.keyboard.press("Enter")
    expect(a.locator("#move-count")).to_have_text("1 手")
    opening(b, "第二盘")
    point(b, "A1")
    expect(b.locator("#move-count")).to_have_text("1 手")
    a.reload()
    expect(a.get_by_role("button", name="J8，黑棋，第 1 手")).to_be_visible()

    library(b)
    b.get_by_role("button", name="第一盘", exact=True).click()
    expect(b.get_by_role("heading", name="第一盘")).to_be_visible()
    point(a, "J9")
    expect(a.locator("#move-count")).to_have_text("2 手")
    point(b, "H8")
    expect(b.locator("#notice")).to_contain_text("另一窗口")
    expect(b.locator("#move-count")).to_have_text("1 手")
    b.get_by_role("button", name="另存当前局面").click()
    expect(b.get_by_role("heading", name="第一盘 副本")).to_be_visible()
    expect(b.locator("#move-count")).to_have_text("1 手")

    blocker = lambda route: route.abort()
    a.route("**/api/library", blocker)
    a.reload()
    expect(a.locator("#save-status")).to_have_text("本窗口缓存 · 等待连接")
    expect(a.locator(".stone")).to_have_count(2)
    expect(a.get_by_role("button", name="H8，空位")).to_have_attribute("aria-disabled", "true")
    a.unroute("**/api/library", blocker)
    a.get_by_role("button", name="重试连接").click()
    expect(a.locator("#save-status")).to_contain_text("已保存到本机")

    library(a)
    a.locator("#record-file").set_input_files([])
    a.get_by_role("button", name="对弈", exact=True).click()
    expect(a.get_by_role("heading", name="第一盘", exact=True)).to_be_visible()
    library(a)
    a.locator("#record-file").set_input_files({"name": "bad.json", "mimeType": "application/json", "buffer": b"{"})
    expect(a.locator("#notice")).to_contain_text("有效的 JSON")
    a.get_by_role("button", name="对弈", exact=True).click()
    expect(a.get_by_role("heading", name="第一盘", exact=True)).to_be_visible()
    library(a)
    a.locator("#record-file").set_input_files(str(FIXTURE))
    expect(a.locator("#game-settings")).to_contain_text("白方胜 · 旧档原始结果")
    expect(a.locator("#game-settings")).to_contain_text("原规则未知")
    expect(a.locator("#move-count")).to_have_text("9 手")
    a.get_by_role("button", name="复盘到开局").click()
    expect(a.locator(".stone")).to_have_count(0)
    a.get_by_role("button", name="播放棋谱").click()
    expect(a.locator("#replay-position")).to_have_text("9 / 9", timeout=8000)
    with a.expect_download() as pending:
        a.get_by_role("button", name="导出当前棋谱").click()
    legacy = json.loads(Path(pending.value.path()).read_text(encoding="utf-8"))
    assert legacy["source"]["resultCode"] == 2

    opening(a, "完成并导出")
    for index, position in enumerate(("A1", "A6", "B1", "C6", "C1", "E6", "D1", "G6", "E1"), 1):
        point(a, position)
        expect(a.locator("#move-count")).to_have_text(f"{index} 手")
    expect(a.locator("#game-status")).to_contain_text("黑方胜")
    expect(a.locator(".stone.winner")).to_have_count(5)
    a.get_by_role("button", name="上一手").click()
    expect(a.locator(".stone")).to_have_count(8)
    a.get_by_role("button", name="返回实战").click()
    expect(a.locator(".stone")).to_have_count(9)
    with a.expect_download() as pending:
        a.get_by_role("button", name="导出当前棋谱").click()
    exported = json.loads(Path(pending.value.path()).read_text(encoding="utf-8"))
    assert exported["winner"] == 1 and exported["reason"] == "five" and len(exported["moves"]) == 9
    context.close()

    phone = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    page = phone.new_page()
    page.goto(url)
    library(page)
    page.get_by_role("button", name="完成并导出", exact=True).click()
    expect(page.locator("#move-count")).to_have_text("9 手")
    opening(page, "手机人机", mode="cpu", human="2")
    expect(page.locator("#move-count")).to_have_text("1 手")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    page.get_by_label("放大棋盘").check()
    assert page.locator(".cell").first.bounding_box()["width"] >= 30
    page.get_by_role("button", name="J8，空位").tap()
    expect(page.locator("#move-count")).to_have_text("3 手")
    phone.close()
    assert not browser_errors, browser_errors
    print("PASS packaged browser workflow, migration, conflicts, recovery, keyboard and touch")


def run_computer_turns(browser, url):
    local = browser.new_page()
    local.add_init_script("""
        window.moveFrames = [];
        window.landings = [];
        window.woodHits = 0;
        document.addEventListener("DOMContentLoaded", () => {
            const count = document.getElementById("move-count");
            const status = document.getElementById("game-status");
            new MutationObserver(() => {
                const next = [count.textContent, status.textContent, performance.now()];
                const previous = window.moveFrames.at(-1);
                if (!previous || previous[0] !== next[0] || previous[1] !== next[1]) window.moveFrames.push(next);
            }).observe(document.getElementById("game-view"), {subtree: true, childList: true});
        });
        document.addEventListener("animationstart", (event) => {
            if (event.animationName === "stone-land") window.landings.push(event.target.className);
        });
        const Audio = window.AudioContext || window.webkitAudioContext;
        if (Audio) {
            const original = Audio.prototype.createBufferSource;
            Audio.prototype.createBufferSource = function () {
                const source = original.call(this);
                const start = source.start.bind(source);
                source.start = (...args) => { window.woodHits += 1; return start(...args); };
                return source;
            };
        }
    """)
    local.goto(url)
    opening(local, "分段回合", mode="cpu")
    point(local, "H8")
    expect(local.locator("#move-count")).to_have_text("2 手")
    frames = local.evaluate("window.moveFrames")
    human_time = next(frame[2] for frame in frames if frame[:2] == ["1 手", "电脑思考中"])
    computer_time = next(frame[2] for frame in frames if frame[0] == "2 手")
    assert computer_time - human_time >= 500, frames
    local.wait_for_function("window.landings.length >= 2")
    landings = {role for event in local.evaluate("window.landings") for role in event.split()}
    assert {"player", "computer"} <= landings
    if local.evaluate("Boolean(window.AudioContext)"):
        local.wait_for_function("window.woodHits >= 2")
    local.get_by_role("button", name="音效", exact=True).click()
    expect(local.get_by_role("button", name="音效", exact=True)).to_have_attribute("aria-pressed", "false")
    local.reload()
    expect(local.get_by_role("button", name="音效", exact=True)).to_have_attribute("aria-pressed", "false")
    local.close()

    cloud = browser.new_page(viewport={"width": 390, "height": 844}, has_touch=True,
                             is_mobile=True, reduced_motion="reduce")
    model, fixture_key = "qwen-custom:preview", "test-key-for-browser"
    observed = []

    def bailian_route(route):
        request = route.request
        if request.method != "POST":
            return route.continue_()
        data = request.post_data_json
        if data["action"] == "bailian_check":
            observed.append(data["bailian"])
            return route.fulfill(json={"model": model})
        if data["action"] == "reply":
            observed.append(data.pop("bailian", None))
            return route.continue_(post_data=data)
        return route.continue_()

    cloud.route("**/api/library", bailian_route)
    cloud.goto(url)
    cloud.get_by_role("button", name="百炼设置").click()
    dialog = cloud.get_by_role("dialog", name="阿里云百炼")
    dialog.get_by_label("API Key").fill(fixture_key)
    dialog.get_by_label("模型名称").fill(model)
    dialog.get_by_label("地域").select_option("ap-southeast-1")
    dialog.get_by_label("工作空间 ID").fill("ws-browser")
    dialog.get_by_role("button", name="测试连接").click()
    expect(dialog.get_by_role("status")).to_contain_text("已返回有效落点")
    dialog.get_by_label("模型名称").fill("another-model")
    expect(dialog.get_by_role("status")).to_be_empty()
    dialog.get_by_label("模型名称").fill(model)
    dialog.get_by_role("button", name="保存设置").click()
    expect(dialog).to_be_hidden()
    opening(cloud, "百炼测试局", mode="cpu", engine="bailian")
    point(cloud, "H8")
    expect(cloud.locator("#move-count")).to_have_text("2 手")
    expect(cloud.locator("#computer-result")).to_contain_text("本地引擎接续")
    expect(cloud.locator(".landing")).to_have_count(0)
    assert observed == [{"key": fixture_key, "model": model, "region": "ap-southeast-1",
                         "workspace": "ws-browser"}] * 2
    storages = cloud.evaluate("JSON.stringify([localStorage,sessionStorage])")
    assert fixture_key not in storages
    assert model in storages
    cloud.reload()
    cloud.get_by_role("button", name="百炼设置").click()
    expect(dialog.get_by_label("API Key")).to_have_value("")
    expect(dialog.get_by_label("模型名称")).to_have_value(model)
    cloud.close()
    print("PASS delayed computer turns, landing animation, sound toggle, reduced motion and Bailian settings")


def run_studio_22(browser, url):
    page = browser.new_page(accept_downloads=True, viewport={"width": 1280, "height": 720},
                            reduced_motion="reduce", has_touch=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    page.locator("#help-button").click()
    page.locator("#help-dialog button").click()
    expect(page.locator("#help-dialog")).to_be_hidden()
    page.locator("#theme").click()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.request.post(url + "/api/library", data={"action": "create", "title": "双人对弈备份"})
    opening(page, "防误触练习")
    page.locator("#confirm-move").check()
    center = page.locator('[data-index="112"]')
    center.tap()
    expect(page.locator("#game-status")).to_contain_text("再点 H8")
    expect(page.locator(".stone")).to_have_count(0)
    page.keyboard.press("Escape")
    expect(page.locator(".pending")).to_have_count(0)
    center.tap()
    center.tap()
    expect(page.locator(".stone")).to_have_count(1)
    page.locator("#show-numbers").check()
    page.reload()
    expect(page.locator("#show-numbers")).to_be_checked()
    expect(page.locator("#confirm-move")).to_be_checked()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    expect(page.locator(".stone")).to_have_text("1")
    for width in (320, 390, 768, 1280):
        page.set_viewport_size({"width": width, "height": 800})
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        stone = page.locator(".stone").bounding_box()
        cell = center.bounding_box()
        assert abs(stone["width"] - stone["height"]) < 1
        assert stone["width"] > cell["width"] * .75

    page.locator("#show-opening").click()
    expect(page.locator("#recent-title")).to_have_text("防误触练习")
    page.locator("#resume").click()
    expect(page.locator("#move-count")).to_have_text("1 手")
    page.locator("#show-library").click()
    expect(page.locator("#open-file")).to_be_enabled()
    page.locator("#query").fill("防误触练习")
    expect(page.locator(".open-record")).to_have_count(1)
    page.locator(".rename").click()
    page.locator("#rename-form input").fill("收藏棋谱")
    page.locator("#rename-form .primary").click()
    expect(page.locator(".open-record")).to_have_count(0)
    page.locator("#query").fill("收藏棋谱")
    page.locator(".favorite").click()
    expect(page.locator(".favorite")).to_have_attribute("aria-pressed", "true")
    page.locator("#favorites").click()
    page.locator("#query").clear()
    expect(page.locator(".open-record")).to_have_count(1)
    page.locator("#filter").select_option("done")
    expect(page.locator(".open-record")).to_have_count(0)
    with page.expect_download() as pending:
        page.locator("#export-all").click()
    with ZipFile(pending.value.path()) as archive:
        records = [json.loads(archive.read(name)) for name in archive.namelist()]
        saved = next(record for record in records if record["title"] == "收藏棋谱")
        assert saved["favorite"] and saved["moves"] == [[7, 7]]
        assert len(records) > 1
    page.locator("#show-game").click()
    expect(page.locator("#game-heading")).to_have_text("收藏棋谱")
    page.locator("#confirm-move").uncheck()
    page.locator('[data-index="113"]').tap()
    expect(page.locator("#move-count")).to_have_text("2 手")

    moves = [[0, 0], [5, 0], [0, 1], [5, 2], [0, 2], [5, 4], [0, 3], [5, 6], [0, 4]]
    record = {"version": 2, "title": "终局复盘", "options": {"mode": "cpu"}, "moves": moves}
    page.locator("#show-library").click()
    expect(page.locator("#open-file")).to_be_enabled()
    page.locator("#record-file").set_input_files({"name": "game.json", "mimeType": "application/json",
                                                   "buffer": json.dumps(record).encode()})
    expect(page.locator("#game-status")).to_contain_text("黑方胜")
    progress = page.locator("#timeline")
    progress.press("ArrowLeft")
    expect(page.locator("#replay-position")).to_have_text("8 / 9")
    page.locator("#hint").click()
    expect(page.locator("#coach")).to_contain_text("E1")
    expect(page.locator(".stone")).to_have_count(8)
    page.locator("#speed").select_option("2")
    page.locator("#autoplay").click()
    expect(page.locator("#replay-position")).to_have_text("9 / 9")
    expect(page.locator(".hint")).to_have_count(0)
    page.keyboard.press("Escape")
    expect(page.locator("#swap")).to_be_visible()
    page.locator("#swap").click()
    expect(page.locator("#move-count")).to_have_text("1 手")
    expect(page.locator("#game-settings")).to_contain_text("执白方")
    page.close()
    assert not errors, errors
    print("PASS themes, stone geometry, confirmation, shortcuts, resume, metadata, ZIP, analysis and rematch")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    browser_configuration = parser.add_mutually_exclusive_group()
    browser_configuration.add_argument("--channel")
    browser_configuration.add_argument("--chromium")
    args = parser.parse_args()
    with packaged_server(args.package.resolve()) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel=args.channel, executable_path=args.chromium)
        try:
            run(browser, url)
            run_computer_turns(browser, url)
            run_studio_22(browser, url)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
