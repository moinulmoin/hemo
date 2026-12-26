"""Physical iPhone input probe via a local Appium XCUITest server."""

import argparse
import hashlib
import json
import plistlib
import random
import re
import secrets
import time
import zipfile
from pathlib import Path

from appium import webdriver
from appium.options.ios import XCUITestOptions
from appium.webdriver.common.appiumby import AppiumBy
from builds import build
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.support.ui import WebDriverWait


def package(ipa):
    with zipfile.ZipFile(ipa) as archive:
        (info,) = [
            n
            for n in archive.namelist()
            if re.fullmatch(r"Payload/[^/]+\.app/Info.plist", n)
        ]
        bundle = plistlib.loads(archive.read(info))["CFBundleIdentifier"]
        size = sum(
            f.file_size
            for f in archive.infolist()
            if f.filename.startswith(info.removesuffix("Info.plist"))
        )
    return bundle, size


def probe(driver, app):
    bundle = app["bundle"]
    token = "notes" + secrets.token_hex(4)
    start = time.perf_counter()
    try:
        driver.execute_script("mobile: launchApp", {"bundleId": bundle})
        wait = WebDriverWait(driver, 15, poll_frequency=0.1)
        element = wait.until(
            lambda d: d.find_element(AppiumBy.IOS_PREDICATE, app["editor"])
        )
        element.click()
        element.send_keys(token)
        elapsed = (time.perf_counter() - start) * 1000
        wait.until(lambda _: token in (element.get_attribute("value") or "").lower())
        return elapsed
    finally:
        driver.terminate_app(bundle)


def run(driver, args):
    apps = json.loads(args.config.read_text())
    rng = random.Random(args.seed)
    common = {
        "machine": args.machine,
        "platform": "ios",
        "seed": args.seed,
        "publishable": False,
    }

    def emit(metric, value=None, code=None, **extra):
        row = dict(common, metric=metric, value=value, **extra)
        if code:
            row["error"] = {"code": code, "message": "No verified XCUITest measurement"}
        print(json.dumps(row), flush=True)

    for name, app in apps.items():
        common.update(app=name)
        common.pop("sha256", None)
        if "build" in app:
            build(app, emit)
        else:
            for metric in ("clean_ms", "change_ms"):
                emit(metric, code="Prebuilt")
        ipa = (args.config.parent / app["ipa"]).resolve(strict=True)
        bundle, size = package(ipa)
        app["bundle"] = bundle
        if driver.is_app_installed(bundle):
            raise ValueError(f"Need a disposable phone without {bundle}")
        with ipa.open("rb") as file:
            app["sha256"] = hashlib.file_digest(file, "sha256").hexdigest()
        common.update(sha256=app["sha256"])
        driver.install_app(str(ipa))
        emit("download_bytes", ipa.stat().st_size, method="ipa")
        emit("payload_bytes", size, method="unpacked_app")
        for metric in (
            "installed_bytes",
            "gpu_bytes",
            "idle_private_bytes",
            "idle_cpu_pct",
            "scroll_frame_ms",
        ):
            emit(metric, code="Unsupported")
    for trial in range(1, 21):
        jobs = [(app, mode) for app in sorted(apps) for mode in ("cold_ms", "warm_ms")]
        rng.shuffle(jobs)
        for order, (name, metric) in enumerate(jobs):
            app = apps[name]
            common.update(app=name, trial=trial, order=order, sha256=app["sha256"])
            if metric == "cold_ms":
                emit(metric, code="CacheUnavailable")
                continue
            try:
                probe(driver, app)
                emit(metric, probe(driver, app), method="xcuitest_input_verified")
            except WebDriverException as exc:
                emit(metric, code=type(exc).__name__)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("config", type=Path)
    p.add_argument("--machine", required=True)
    p.add_argument("--udid", required=True)
    p.add_argument("--physical-disposable", required=True, action="store_true")
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    options = XCUITestOptions().load_capabilities(
        {
            "appium:udid": args.udid,
            "appium:noReset": True,
            "appium:newCommandTimeout": 3600,
        }
    )
    driver = webdriver.Remote("http://127.0.0.1:4723", options=options)
    try:
        run(driver, args)
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
