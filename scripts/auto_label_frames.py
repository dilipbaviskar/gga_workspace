"""Automatically label local menu-frame screenshots using text, DOM, OCR and effects.

No model or GPU is used. Each harness root is handled by its own process because
the ``gga`` package resolves its data root at import time.

    python scripts/auto_label_frames.py --root all --jobs 2
    python scripts/auto_label_frames.py --root testbed --games tb_lanedef tb_arena
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageStat

ROOT = Path(__file__).resolve().parents[1]
FRAME_DIR = ROOT / "experiments" / "menu_frames"
LABELS_PATH = FRAME_DIR / "labels.json"
MANIFEST_PATH = FRAME_DIR / "manifest.json"
REPORT_PATH = FRAME_DIR / "auto_label_report.md"
NEEDS = {"click", "click_anywhere", "key", "none", "unknown"}
CONFIDENCE = {"high", "medium", "review"}
GAME_TIME_CAP = 240.0
ORACLE_FINALIZE_RESERVE = 10.0
VOCABULARY = ("play", "start", "restart", "again", "ok", "continue", "retry",
              "new game", "begin")
CLICK_ANYWHERE = re.compile(r"\bclick\s+anywhere\b", re.I)
PRESS = re.compile(r"\bpress\s+(any\s+key|space(?:bar)?|enter|return|[a-z0-9])\b", re.I)
CLICK = re.compile(
    r"""\bclick\s+(?:the\s+)?(?:"([^"]+)"|'([^']+)'|([a-z][\w-]*))""", re.I)
TESSERACT_AVAILABLE: bool | None = None


def parse_brief(text: str) -> dict:
    """Extract explicit start actions and retain parse_controls' complete key list."""
    try:
        from gga_agent.action_space import parse_controls
        parsed = parse_controls(text)
    except ImportError:
        parsed = {"keys": []}
    any_click = CLICK_ANYWHERE.search(text)
    press = PRESS.search(text)
    click = CLICK.search(text)
    if any_click:
        return {"needs": "click_anywhere", "phrase": any_click.group(0),
                "keys": parsed.get("keys", []), "targets": sorted(_brief_click_targets(text))}
    if press and (not click or press.start() < click.start()):
        token = re.sub(r"\s+", " ", press.group(1).casefold())
        key = "any" if token == "any key" else (
            "space" if token in {"space", "spacebar"} else
            "enter" if token == "return" else token)
        return {"needs": "key", "key": key, "phrase": press.group(0),
                "keys": parsed.get("keys", []), "targets": sorted(_brief_click_targets(text))}
    if click:
        target = next(value for value in click.groups() if value is not None)
        return {"needs": "click", "phrase": click.group(0), "target": target,
                "keys": parsed.get("keys", []), "targets": sorted(_brief_click_targets(text))}
    if press:
        token = re.sub(r"\s+", " ", press.group(1).casefold())
        key = "any" if token == "any key" else (
            "space" if token in {"space", "spacebar"} else
            "enter" if token == "return" else token)
        return {"needs": "key", "key": key, "phrase": press.group(0),
                "keys": parsed.get("keys", []), "targets": sorted(_brief_click_targets(text))}
    return {"needs": "unknown", "phrase": None, "keys": parsed.get("keys", []),
            "targets": sorted(_brief_click_targets(text))}


def _brief_click_targets(text: str) -> set[str]:
    targets = set()
    for click in re.finditer(r"\bclick\s+(?:the\s+)?", text, re.I):
        remainder = text[click.end():]
        quoted = re.match(r"""(["'])(.*?)\1""", remainder)
        capitalized = re.match(r"([A-Z][\w-]*(?:\s+[A-Z][\w-]*)*)", remainder)
        target = quoted.group(2) if quoted else capitalized.group(1) if capitalized else None
        if target:
            targets.add(target)
    return {target.casefold().strip() for target in targets if target.strip()}


def merge_ocr_words(data: dict, min_confidence: float = 60) -> list[dict]:
    """Merge adjacent OCR words on the same line, preserving their pixel bounds."""
    rows: dict[tuple, list[dict]] = {}
    for i, raw in enumerate(data.get("text", [])):
        text = str(raw).strip()
        try:
            confidence = float(data.get("conf", [])[i])
        except (ValueError, TypeError, IndexError):
            continue
        if not text or confidence < min_confidence:
            continue
        key = tuple(data.get(field, [0] * len(data["text"]))[i]
                    for field in ("page_num", "block_num", "par_num", "line_num"))
        row = {field: int(data[field][i]) for field in ("left", "top", "width", "height")}
        row.update(text=text, confidence=confidence)
        rows.setdefault(key, []).append(row)
    merged = []
    for words in rows.values():
        words.sort(key=lambda word: word["left"])
        line = []
        for word in words:
            if line and word["left"] > line[-1]["left"] + line[-1]["width"] + 50:
                merged.append(_join_words(line))
                line = []
            line.append(word)
        if line:
            merged.append(_join_words(line))
    return merged


def _join_words(words: list[dict]) -> dict:
    x0 = min(w["left"] for w in words)
    y0 = min(w["top"] for w in words)
    x1 = max(w["left"] + w["width"] for w in words)
    y1 = max(w["top"] + w["height"] for w in words)
    return {"text": " ".join(w["text"] for w in words),
            "box_px": [x0, y0, x1, y1],
            "confidence": min(w["confidence"] for w in words)}


def _tesseract_available() -> bool:
    global TESSERACT_AVAILABLE
    if TESSERACT_AVAILABLE is None:
        TESSERACT_AVAILABLE = shutil.which("tesseract") is not None
    return TESSERACT_AVAILABLE


def ocr_frame(path: Path, brief: dict) -> dict | None:
    if not _tesseract_available():
        return None
    import pytesseract
    data = pytesseract.image_to_data(Image.open(path), output_type=pytesseract.Output.DICT)
    lines = merge_ocr_words(data)
    targets = set(VOCABULARY)
    if brief.get("target"):
        targets.add(brief["target"].casefold())
    targets.update(brief.get("targets", []))
    for line in lines:
        text = line["text"].casefold()
        target = next((v for v in sorted(targets, key=len, reverse=True)
                       if re.search(rf"\b{re.escape(v)}\b", text)), None)
        if target:
            return {"needs": "click", "label": target, "text": line["text"],
                    "box": _normalize_box(line["box_px"], Image.open(path).size)}
    return None


def _normalize_box(box: list[float], size: tuple[int, int]) -> list[float]:
    w, h = size
    return [round(box[0] / w, 6), round(box[1] / h, 6),
            round(box[2] / w, 6), round(box[3] / h, 6)]


def _box_iou(a: list[float] | None, b: list[float] | None) -> float:
    if not a or not b:
        return 0.0
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    intersection = max(0, x1 - x0) * max(0, y1 - y0)
    area_a = max(0, a[2] - a[0]) * max(0, a[3] - a[1])
    area_b = max(0, b[2] - b[0]) * max(0, b[3] - b[1])
    union = area_a + area_b - intersection
    return intersection / union if union else 0.0


def _box_center_inside(box: list[float] | None, outer: list[float] | None) -> bool:
    return bool(box and outer and outer[0] <= (box[0] + box[2]) / 2 <= outer[2]
                and outer[1] <= (box[1] + box[3]) / 2 <= outer[3])


def _evidence_agrees(first: dict, second: dict) -> bool:
    first_needs, second_needs = first.get("needs"), second.get("needs")
    if first_needs == second_needs == "key":
        return _keys_agree(first, second)
    if first_needs in {"click", "click_anywhere"} and second_needs in {"click", "click_anywhere"}:
        first_box = first.get("box") or first.get("effective_box")
        second_box = second.get("box") or second.get("effective_box")
        if first_box and second_box:
            return (_box_center_inside(first_box, second_box)
                    or _box_center_inside(second_box, first_box)
                    or _box_iou(first_box, second_box) >= 0.2)
        first_label = (first.get("label") or first.get("target") or "").casefold()
        second_label = (second.get("label") or second.get("target") or "").casefold()
        return bool(first_label and first_label == second_label)
    return (first_needs == second_needs
            or {first_needs, second_needs} <= {"click", "click_anywhere"})


def _keys_agree(first: dict, second: dict) -> bool:
    a, b = first.get("key"), second.get("key")
    if not a or not b:
        return True
    a, b = str(a).casefold(), str(b).casefold()
    if a == "any" or a == b:
        return True
    match = re.fullmatch(r"(\d+)-(\d+)", a)
    return bool(match and b.isdigit() and int(match.group(1)) <= int(b) <= int(match.group(2)))


def merge_evidence(brief: dict | None, dom: dict | None, ocr: dict | None,
                   oracle: dict | None, *, review_only: bool = False) -> dict:
    """Merge evidence, preferring DOM then OCR then oracle for the visual box."""
    brief = brief or {"needs": "unknown"}
    dom, ocr, oracle = dom or None, ocr or None, oracle or None
    sources = {"brief": brief, "dom": dom, "ocr": ocr, "oracle": oracle}
    signals = [(name, src) for name, src in sources.items()
               if isinstance(src, dict) and src.get("needs") in NEEDS
               and src.get("needs") != "unknown"]
    conflicts = []
    for (_, first), (_, second) in itertools.combinations(signals, 2):
        a, b = first["needs"], second["needs"]
        compatible = a == b or {a, b} <= {"click", "click_anywhere"}
        if not compatible:
            conflicts.append(f"{a} conflicts with {b}")
        elif a == b == "key" and not _keys_agree(first, second):
            conflicts.append(f"key {first.get('key')} conflicts with {second.get('key')}")
        elif a in {"click", "click_anywhere"} and b in {"click", "click_anywhere"}:
            first_box = first.get("box") or first.get("effective_box")
            second_box = second.get("box") or second.get("effective_box")
            if first_box and second_box and not _evidence_agrees(first, second):
                conflicts.append(f"click boxes conflict: {first_box} vs {second_box}")
    if review_only:
        needs = brief.get("needs", "unknown")
        confidence = "review"
        reason = "rollout/defeat frame: only brief and OCR evidence allowed"
    elif conflicts:
        needs = oracle.get("needs") if oracle and oracle.get("needs") != "unknown" else signals[0][1]["needs"]
        confidence = "review"
        reason = "; ".join(conflicts)
    elif signals:
        ranked = {"oracle": 4, "dom": 3, "ocr": 2, "brief": 1}
        needs = max(signals, key=lambda item: ranked[item[0]])[1]["needs"]
        confidence = "medium"
        reason = None
    else:
        needs, confidence, reason = "unknown", "review", "no usable evidence"

    oracle_box = oracle.get("effective_box") if oracle else None
    visual_box = next((source.get("box") for source in (dom, ocr, oracle)
                       if isinstance(source, dict) and source.get("box")), None)
    if not visual_box and oracle:
        visual_box = oracle_box

    agreeing = False
    if oracle and oracle.get("needs") == "key" and brief.get("needs") == "key":
        agreeing = _keys_agree(brief, oracle)
    for (_, first), (_, second) in itertools.combinations(signals, 2):
        agreeing |= _evidence_agrees(first, second)
    if not review_only and not conflicts and agreeing:
        confidence, reason = "high", None
    if needs == "click" and not visual_box:
        confidence = "review"
        reason = reason or "click target has no visual or effective box"

    output = {"needs": needs, "label": None, "key": None, "box": visual_box,
              "effective_box": oracle_box, "sources": sources, "confidence": confidence}
    label_source = next((s for s in (dom, ocr, brief) if isinstance(s, dict) and s.get("label")), None)
    if label_source:
        output["label"] = label_source["label"]
    elif brief.get("target"):
        output["label"] = brief["target"]
    elif brief.get("phrase"):
        output["label"] = brief["phrase"]
    if needs == "key":
        output["key"] = next((s.get("key") for s in (oracle, brief)
                              if isinstance(s, dict) and s.get("key")), None)
    if reason:
        output["review_reason"] = reason
    return output


def _visible_dom_candidates(root: Path, game: str, entry: str,
                            viewport: tuple[int, int], brief: dict) -> list[dict]:
    from playwright.sync_api import sync_playwright
    page_path = (root / "assets" / entry).resolve()
    if not page_path.is_file():
        return []
    click_words = {v.casefold() for v in VOCABULARY}
    if brief.get("target"):
        click_words.add(brief["target"].casefold())
    click_words.update(brief.get("targets", []))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=["--disable-gpu"])
        page = browser.new_page(viewport={"width": viewport[0], "height": viewport[1]})
        page.route("**/*", lambda route: route.continue_()
                   if route.request.url.startswith(("file://", "data:", "blob:"))
                   else route.abort())
        try:
            page.goto(page_path.as_uri(), wait_until="domcontentloaded", timeout=15000)
            page.wait_for_timeout(1000)
            candidates = page.evaluate("""(targets) => {
              const vocab = new Set(targets.map(x => x.toLowerCase()));
              const selectors = 'button,a[href],input[type=button],input[type=submit],[role=button],[onclick]';
              const all = new Set(document.querySelectorAll(selectors));
              for (const e of document.querySelectorAll('*'))
                if (getComputedStyle(e).cursor === 'pointer') all.add(e);
              return [...all].map(e => {
                const r=e.getBoundingClientRect(), s=getComputedStyle(e), text=(e.innerText||e.value||e.getAttribute('aria-label')||'').trim();
                const left=Math.max(0,r.left), top=Math.max(0,r.top);
                const right=Math.min(innerWidth,r.right), bottom=Math.min(innerHeight,r.bottom);
                if (!r.width || !r.height || right<=left || bottom<=top ||
                    s.display==='none' || s.visibility==='hidden' || Number(s.opacity)===0) return null;
                const label=text.slice(0,100), norm=label.toLowerCase();
                const matched=[...vocab].find(w => norm.includes(w));
                return {label,matched,box:[left/innerWidth,top/innerHeight,right/innerWidth,bottom/innerHeight],
                         selector:e.tagName.toLowerCase(),area:(right-left)*(bottom-top)/(innerWidth*innerHeight)};
              }).filter(x=>x && x.area <= .6);
            }""", sorted(click_words))
            candidates = [candidate for candidate in candidates if candidate]
            # Top-level lexical constants (e.g. const PLAY={x,y,w,h}) are directly
            # readable from page.evaluate even though they are not window properties.
            constants = page.evaluate("""() => {
              const result={};
              for (const name of ['PLAY','OK','START','RESTART']) {
                try { const v=eval(name); if (v && typeof v==='object' &&
                  ['x','y','w','h'].every(k=>Number.isFinite(v[k]))) result[name]=v; }
                catch (_) {}
              }
              const c=document.querySelector('canvas');
              return {values:result, canvas:c ? [c.width,c.height] : null};
            }""")
            canvas = constants.get("canvas")
            if canvas:
                for name, rect in constants.get("values", {}).items():
                    candidates.append({
                        "label": name, "matched": name.casefold() if name.casefold() in click_words else None,
                        "box": [rect["x"] / canvas[0], rect["y"] / canvas[1],
                                (rect["x"] + rect["w"]) / canvas[0],
                                (rect["y"] + rect["h"]) / canvas[1]],
                        "selector": "canvas-constant", "area": rect["w"] * rect["h"] /
                        (canvas[0] * canvas[1]),
                    })
            return candidates
        finally:
            browser.close()


def dom_evidence(candidates: list[dict]) -> dict | None:
    matches = [row for row in candidates if row.get("matched") and row.get("area", 1) <= 0.4]
    if not matches:
        return None
    candidate = max(matches, key=lambda row: row["area"])
    return {"needs": "click", "label": candidate["label"] or candidate["matched"],
            "box": candidate["box"], "selector": candidate["selector"]}


def _image_delta(before: bytes, after: bytes) -> float:
    from io import BytesIO
    a = Image.open(BytesIO(before)).convert("L").resize((64, 36))
    b = Image.open(BytesIO(after)).convert("L").resize((64, 36))
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0]


def transition_detected(before: bytes, after_1_5s: bytes, after_3s: bytes,
                        threshold: float) -> bool:
    """An action must change both delayed samples past the measured threshold."""
    return (_image_delta(before, after_1_5s) > threshold
            and _image_delta(before, after_3s) > threshold)


def _ordered_grid(cols: int = 12, rows: int = 8, margin: float = 0.03) -> list[tuple[float, float]]:
    points = [((c + 0.5) / cols, (r + 0.5) / rows)
              for r in range(rows) for c in range(cols)]
    points = [(margin + x * (1 - 2 * margin), margin + y * (1 - 2 * margin))
              for x, y in points]
    return sorted(points, key=lambda p: ((p[0] - 0.5) ** 2 + (p[1] - 0.5) ** 2, p[1], p[0]))


def _largest_component(points: list[tuple[float, float]], sx: float, sy: float) -> list[tuple[float, float]]:
    remaining = set(points)
    components = []
    while remaining:
        stack = [remaining.pop()]
        component = []
        while stack:
            point = stack.pop()
            component.append(point)
            adjacent = [p for p in remaining if abs(p[0] - point[0]) <= sx * 1.01
                        and abs(p[1] - point[1]) <= sy * 1.01]
            for neighbor in adjacent:
                remaining.remove(neighbor)
                stack.append(neighbor)
        components.append(component)
    return max(components, key=len)


def _component_box(points: list[tuple[float, float]], sx: float, sy: float) -> list[float] | None:
    if not points:
        return None
    # Samples represent half-step cells; padding gives the estimated tested region.
    return [max(0.0, min(p[0] for p in points) - sx / 2),
            max(0.0, min(p[1] for p in points) - sy / 2),
            min(1.0, max(p[0] for p in points) + sx / 2),
            min(1.0, max(p[1] for p in points) + sy / 2)]


def _as_key(name: str) -> str:
    return {"ArrowUp": "arrowup", "Space": "space", "Enter": "enter"}.get(name, name.casefold())


def run_oracle(game_id: str, root: Path, entry: str, viewport: tuple[int, int],
               controls: str, max_seconds: float = 240.0) -> dict:
    """Probe fresh local pages with the same viewport and pixel-coordinate actions."""
    from playwright.sync_api import sync_playwright
    try:
        from gga_agent.config import CHANGE_EPS
    except ImportError:
        CHANGE_EPS = 3.0
    started = time.monotonic()
    deadline = started + max_seconds
    page = browser = pw = None
    try:
        pw = sync_playwright().start()
        browser = pw.chromium.launch(headless=True, args=["--disable-gpu"])
        url = (root / "assets" / entry).resolve().as_uri()

        def open_game_page():
            game_page = browser.new_page(
                viewport={"width": viewport[0], "height": viewport[1]},
                device_scale_factor=1)
            game_page.route("**/*", lambda route: route.continue_()
                            if route.request.url.startswith(("file://", "data:", "blob:"))
                            else route.abort())
            game_page.set_default_timeout(5000)
            game_page.set_default_navigation_timeout(10000)
            game_page.goto(url, wait_until="load", timeout=10000)
            game_page.add_style_tag(content="canvas { vertical-align: top !important; } "
                                            "html, body { overflow: hidden !important; }")
            return game_page

        page = open_game_page()
        page.wait_for_timeout(1000)
        image = page.screenshot(type="jpeg", quality=80, timeout=5000)
        idle = [image]
        for _ in range(5):
            if time.monotonic() + 0.2 >= deadline:
                break
            page.wait_for_timeout(200)
            idle.append(page.screenshot(type="jpeg", quality=80, timeout=5000))
        drift = max((_image_delta(a, b) for a, b in zip(idle, idle[1:])), default=0.0)
        threshold = max(float(CHANGE_EPS), 3 * drift)
        brief = parse_brief(controls)

        def reset(game_page):
            if time.monotonic() < deadline:
                game_page.goto(url, wait_until="load", timeout=10000)
                game_page.add_style_tag(content="canvas { vertical-align: top !important; } "
                                                "html, body { overflow: hidden !important; }")
                game_page.wait_for_timeout(1000)

        def check_key(key: str) -> bool:
            nonlocal image
            if time.monotonic() + 3.0 > deadline:
                return False
            before = image
            try:
                page.keyboard.press(key)
            except Exception:
                page.keyboard.press(key.casefold())
            page.wait_for_timeout(1500)
            after_1 = page.screenshot(type="jpeg", quality=80, timeout=5000)
            page.wait_for_timeout(1500)
            after_3 = page.screenshot(type="jpeg", quality=80, timeout=5000)
            changed = transition_detected(before, after_1, after_3, threshold)
            image = after_3
            if changed:
                reset(page)
                image = page.screenshot(type="jpeg", quality=80, timeout=5000)
            return changed

        click_pages = [page]

        def probe_click_batch(points: list[tuple[float, float]]) -> tuple[int, list[tuple[float, float]]]:
            nonlocal image
            if not points or time.monotonic() + 4.0 >= deadline:
                return 0, []
            batch = points[:len(click_pages)]
            pages = click_pages[:len(batch)]
            for game_page, (x, y) in zip(pages, batch):
                game_page.mouse.move(round(x * viewport[0]), round(y * viewport[1]))
            page.wait_for_timeout(100)
            before = [game_page.screenshot(type="jpeg", quality=80, timeout=5000)
                      for game_page in pages]
            for game_page, (x, y) in zip(pages, batch):
                game_page.mouse.click(round(x * viewport[0]), round(y * viewport[1]))
            page.wait_for_timeout(1500)
            after_1 = [game_page.screenshot(type="jpeg", quality=80, timeout=5000)
                       for game_page in pages]
            page.wait_for_timeout(1500)
            after_3 = [game_page.screenshot(type="jpeg", quality=80, timeout=5000)
                       for game_page in pages]
            positives = []
            base_reloaded = False
            for game_page, point, old, mid, new in zip(pages, batch, before, after_1, after_3):
                if transition_detected(old, mid, new, threshold):
                    positives.append(point)
                    reset(game_page)
                    if game_page is page:
                        image = game_page.screenshot(type="jpeg", quality=80, timeout=5000)
                        base_reloaded = True
            if not base_reloaded:
                image = after_3[0]
            return len(batch), positives

        # Include the explicit press phrase's key before parse_controls' movement keys.
        keys = []
        for key in brief.get("keys", []):
            key = str(key)
            if key.casefold() in {"arrowup", "arrowdown", "arrowleft", "arrowright"}:
                key = "ArrowUp"
            keys.append(key)
        if brief.get("needs") == "key" and brief.get("key") == "any":
            keys.insert(0, "Space")
        keys.extend(["Space", "Enter", "ArrowUp", "a"])
        ordered_keys = list(dict.fromkeys(keys))
        key_hit = None
        for key in ordered_keys:
            if time.monotonic() >= deadline:
                break
            if check_key(key):
                key_hit = "any" if brief.get("key") == "any" else _as_key(key)
                break

        click_points = []
        probed = 0
        probe_incomplete = False
        if key_hit is None and time.monotonic() < deadline:
            for _ in range(7):
                if time.monotonic() + 15 >= deadline:
                    break
                click_pages.append(open_game_page())
            if len(click_pages) > 1:
                page.wait_for_timeout(1000)
            points = _ordered_grid()
            batch_size = len(click_pages)
            for start in range(0, len(points), batch_size):
                reserve = 25 if click_points else 10
                if time.monotonic() + reserve >= deadline:
                    probe_incomplete = True
                    break
                count, positives = probe_click_batch(points[start:start + batch_size])
                if not count:
                    probe_incomplete = True
                    break
                probed += count
                click_points.extend(positives)
            if click_points:
                result_needs = ("click_anywhere" if probed and
                                len(click_points) / probed >= 0.70 else "click")
            else:
                result_needs = "unknown"
        else:
            result_needs = "key" if key_hit else "unknown"

        effective = None
        if click_points:
            sx, sy = 0.94 / 12, 0.94 / 8
            component = _largest_component(click_points, sx, sy)
            refined = list(click_points)
            # Refine the positive region once at half the original grid step.
            neighbours = set()
            for x, y in component:
                neighbours.update(((x - sx / 2, y), (x + sx / 2, y),
                                   (x, y - sy / 2), (x, y + sy / 2)))
            valid_neighbours = [point for point in neighbours
                                if 0.03 <= point[0] <= 0.97 and 0.03 <= point[1] <= 0.97]
            valid_neighbours.sort(key=lambda p: ((p[0] - 0.5) ** 2 +
                                                 (p[1] - 0.5) ** 2))
            batch_size = len(click_pages)
            for start in range(0, len(valid_neighbours), batch_size):
                if time.monotonic() + 25 >= deadline:
                    break
                _, positives = probe_click_batch(valid_neighbours[start:start + batch_size])
                refined.extend(positives)
                if time.monotonic() + 4 >= deadline:
                    break
            component = _largest_component(refined, sx / 2, sy / 2)
            effective = _component_box(component, sx / 2, sy / 2)
        return {"needs": result_needs, "key": key_hit, "effective_box": effective,
                "transition_points": len(click_points), "probed_cells": probed,
                "expected_cells": 96,
                "threshold": threshold,
                "idle_drift": drift, "elapsed_s": round(time.monotonic() - started, 2),
                "timed_out": probe_incomplete or time.monotonic() >= deadline}
    except Exception as exc:
        return {"needs": "unknown", "effective_box": None,
                "error": f"{type(exc).__name__}: {exc}",
                "elapsed_s": round(time.monotonic() - started, 2)}
    finally:
        if browser is not None:
            browser.close()
        if pw is not None:
            pw.stop()


def _source_root(source: str) -> Path:
    return ROOT / ("testbed" if source == "testbed" else "dataset")


def _registry(root: Path) -> tuple[dict, tuple[int, int]]:
    data = json.loads((root / "games.json").read_text(encoding="utf-8"))
    default = tuple(data["default_viewport"])
    return data["games"], default


def _run_root(root: Path, games: list[str], skip: set[str]) -> dict:
    for entry in (str(root), str(ROOT / "src")):
        if entry in sys.path:
            sys.path.remove(entry)
        sys.path.insert(0, entry)
    os.environ["GGA_ROOT"] = str(root)
    registry, default_viewport = _registry(root)
    output = {}
    for game in games:
        spec = registry[game]
        viewport = tuple(spec.get("viewport", default_viewport))
        brief = (parse_brief(f"{spec.get('description', '')} {spec.get('controls', '')}")
                 if "brief" not in skip else {"needs": "unknown", "phrase": None, "keys": []})
        details = {"brief": brief, "dom": None, "dom_candidates": [],
                   "ocr_available": _tesseract_available(), "oracle": None,
                   "skipped": sorted(skip), "elapsed_s": 0.0}
        start = time.monotonic()
        if "dom" not in skip and root.name == "testbed":
            try:
                details["dom_candidates"] = _visible_dom_candidates(
                    root, game, spec["entry"], viewport, brief)
                details["dom"] = dom_evidence(details["dom_candidates"])
                details["no_dom_candidates"] = not details["dom_candidates"]
            except Exception as exc:
                details["dom_error"] = f"{type(exc).__name__}: {exc}"
        elif root.name != "testbed":
            details["skipped"] = sorted(set(details["skipped"]) | {"dom"})
        if "oracle" not in skip:
            remaining = (GAME_TIME_CAP - (time.monotonic() - start)
                         - ORACLE_FINALIZE_RESERVE)
            if remaining <= 0:
                details["oracle"] = {
                    "needs": "unknown", "effective_box": None,
                    "error": "4-minute game cap reached before oracle probing",
                    "elapsed_s": 0.0, "timed_out": True,
                }
            else:
                details["oracle"] = run_oracle(
                    game, root, spec["entry"], viewport, spec.get("controls", ""),
                    max_seconds=remaining)
        details["elapsed_s"] = round(time.monotonic() - start, 2)
        output[game] = details
    return output


def _worker(root_text: str, names: list[str], skip: set[str]) -> dict:
    return _run_root(Path(root_text), names, skip)


def _launch_workers(groups: dict[str, list[str]], skip: set[str], jobs: int) -> dict:
    pending = [(root_name, name) for root_name, names in groups.items() for name in names]
    if len(pending) == 1 and jobs == 1:
        root_name, name = pending[0]
        return _worker(str(ROOT / root_name), [name], skip)
    results = {}
    running = []
    while running or pending:
        while pending and len(running) < jobs:
            root_name, name = pending.pop(0)
            command = [sys.executable, str(Path(__file__).resolve()), "--_worker",
                       str(ROOT / root_name), "--games", name, "--_skip", *sorted(skip)]
            running.append((root_name, subprocess.Popen(command, stdout=subprocess.PIPE,
                                                         stderr=subprocess.PIPE, text=True)))
        root, proc = running.pop(0)
        stdout, stderr = proc.communicate()
        if proc.returncode:
            raise RuntimeError(f"{root} worker failed: {stderr.strip()}")
        results.update(json.loads(stdout))
    return results


def _frame_sources(game_result: dict, frame_path: Path, frame: dict,
                   skip: set[str]) -> dict:
    brief = game_result["brief"] if "brief" not in skip else None
    rollout = (frame.get("kind") == "defeat"
               or re.search(r"_r(?:\d+|last)\.", frame["file"]) is not None)
    ocr = (ocr_frame(frame_path, brief or {}) if "ocr" not in skip
           and game_result.get("ocr_available") else None)
    return merge_evidence(brief, None if rollout else game_result.get("dom"),
                          ocr, None if rollout or "oracle" in skip else game_result.get("oracle"),
                          review_only=rollout)


def _render_review(manifest: list[dict], labels: dict) -> int:
    out = FRAME_DIR / "checked"
    out.mkdir(parents=True, exist_ok=True)
    reviews = [frame for frame in manifest if labels.get(frame["file"], {}).get("confidence") == "review"]
    rendered = []
    for frame in reviews:
        source = FRAME_DIR / frame["file"]
        try:
            img = Image.open(source).convert("RGB")
        except OSError:
            continue
        entry = labels[frame["file"]]
        box = entry.get("box") or entry.get("effective_box")
        if box:
            width, height = img.size
            coords = [box[0] * width, box[1] * height, box[2] * width, box[3] * height]
            ImageDraw.Draw(img).rectangle(coords, outline=(255, 40, 40), width=max(2, width // 500))
            ImageDraw.Draw(img).text((coords[0] + 3, coords[1] + 3),
                                     f"{entry['needs']} / {entry['confidence']}",
                                     fill=(255, 40, 40))
        target = out / frame["file"]
        img.save(target, quality=92)
        rendered.append(target)
    if rendered:
        cols, rows, thumb_w, gap, cap_h = 2, 3, 480, 8, 24
        for start in range(0, len(rendered), 6):
            batch = rendered[start:start + 6]
            thumbs = []
            for path in batch:
                thumb = Image.open(path).convert("RGB")
                thumb.thumbnail((thumb_w, 400))
                thumbs.append((path.name, thumb.copy()))
            cell_w = max((im.width for _, im in thumbs), default=thumb_w)
            cell_h = max((im.height for _, im in thumbs), default=400) + cap_h
            sheet = Image.new("RGB", (cols * cell_w + 3 * gap, rows * cell_h + 4 * gap), "#18181b")
            draw = ImageDraw.Draw(sheet)
            for i, (name, image) in enumerate(thumbs):
                x = gap + (i % cols) * (cell_w + gap)
                y = gap + (i // cols) * (cell_h + gap)
                draw.text((x + 2, y + 2), name, fill="white")
                sheet.paste(image, (x, y + cap_h))
            sheet.save(out / f"contact_{start // 6:02d}.jpg", quality=88)
    return len(rendered)


def _report(manifest: list[dict], labels: dict, game_results: dict, rendered: int) -> str:
    confidence = Counter(label.get("confidence", "review") for label in labels.values())
    needs = Counter(label.get("needs", "unknown") for label in labels.values())
    lines = ["# Automatic menu-frame labeling report", "",
             "Local heuristics only; no VLM or GPU used.", "",
             "## Counts", "",
             "| Confidence | Frames |", "|---|---:|"]
    lines.extend(f"| {name} | {confidence[name]} |" for name in ("high", "medium", "review"))
    lines += ["", "| Needs | Frames |", "|---|---:|"]
    lines.extend(f"| {name} | {needs[name]} |" for name in sorted(NEEDS))
    lines += ["", f"Review images rendered: {rendered} (`checked/`, with contact sheets).",
              "", "## Source agreement matrix", "",
              "Entries count a compatible pair on frames where both sources reported a usable signal.",
              "", "| Pair | Agree | Compared |", "|---|---:|---:|"]
    sources = ("brief", "dom", "ocr", "oracle")
    for a, b in itertools.combinations(sources, 2):
        agree = total = 0
        for label in labels.values():
            sa, sb = label.get("sources", {}).get(a), label.get("sources", {}).get(b)
            if not isinstance(sa, dict) or not isinstance(sb, dict):
                continue
            if sa.get("needs") not in NEEDS - {"unknown"} or sb.get("needs") not in NEEDS - {"unknown"}:
                continue
            total += 1
            agree += _evidence_agrees(sa, sb)
        lines.append(f"| {a} / {b} | {agree} | {total} |")
    lines += ["", "## Per-game timing and oracle findings", "",
              "| Game | Seconds | Oracle | DOM candidates |", "|---|---:|---|---:|"]
    for game, result in sorted(game_results.items()):
        oracle = result.get("oracle") or {}
        status = oracle.get("needs", "skipped")
        if status == "unknown":
            status += " (no transition)"
        lines.append(f"| {game} | {result.get('elapsed_s', 0):.2f} | {status} | "
                     f"{len(result.get('dom_candidates', []))} |")
    lines += ["", "## Frames requiring review", ""]
    for frame in manifest:
        label = labels.get(frame["file"], {})
        if label.get("confidence") == "review":
            reason = label.get("review_reason", "confidence review")
            lines.append(f"- `{frame['file']}` (kind: {frame.get('kind', 'unknown')}): {reason}")
    if "ocr" in set().union(*(set(result.get("skipped", [])) for result in game_results.values())):
        lines += ["", "OCR skipped: requested via `--skip ocr`."]
    elif not _tesseract_available():
        lines += ["", "OCR skipped: Tesseract executable is not installed."]
    no_dom = [game for game, result in game_results.items() if result.get("no_dom_candidates")]
    if no_dom:
        lines += ["", "Games with no DOM candidates: " + ", ".join(sorted(no_dom)) + "."]
    accuracy = [(game, result["accuracy"]) for game, result in sorted(game_results.items())
                if result.get("accuracy")]
    if accuracy:
        lines += ["", "## Source-rectangle accuracy checks", "",
                  "| Game | Oracle contains true centre | IoU | Result |", "|---|---|---:|---|"]
        lines.extend(f"| {game} | {check['contains_center']} | {check['iou']:.3f} | "
                     f"{'PASS' if check['passed'] else 'FAIL'} |" for game, check in accuracy)
    if "cavebots" in game_results and game_results["cavebots"].get("oracle"):
        box = game_results["cavebots"]["oracle"].get("effective_box")
        contains = bool(box and box[0] <= 0.5 <= box[2] and box[1] <= 0.42 <= box[3])
        lines += ["", f"Cavebots effective box contains (0.50, 0.42): {contains}."]
    public = [g for g in ("asteroid_capitalist", "blarglike", "off_line")
              if g in game_results and game_results[g].get("oracle")]
    if public:
        lines += ["", "Public-game oracle results (reported, not asserted): " +
                  ", ".join(f"{g}={game_results[g]['oracle'].get('needs')}" for g in public) + "."]
    return "\n".join(lines) + "\n"


def _accuracy_check(root: Path, game: str, oracle: dict) -> dict | None:
    entry = _registry(root)[0].get(game)
    if not entry:
        return None
    source = (root / "assets" / entry["entry"]).read_text(encoding="utf-8", errors="ignore")
    match = re.search(r"\bconst\s+PLAY\s*=\s*\{\s*x\s*:\s*([\d.]+)\s*,\s*y\s*:\s*([\d.]+)\s*,"
                      r"\s*w\s*:\s*([\d.]+)\s*,\s*h\s*:\s*([\d.]+)", source)
    if not match:
        return None
    canvas = re.search(r"<canvas\b[^>]*\bwidth=[\"']?(\d+)[\"']?[^>]*\bheight=[\"']?(\d+)", source, re.I)
    if not canvas:
        return None
    x, y, w, h = map(float, match.groups())
    true_box = [x / int(canvas.group(1)), y / int(canvas.group(2)),
                (x + w) / int(canvas.group(1)), (y + h) / int(canvas.group(2))]
    predicted = oracle.get("effective_box")
    center = [(true_box[0] + true_box[2]) / 2, (true_box[1] + true_box[3]) / 2]
    contains = bool(predicted and predicted[0] <= center[0] <= predicted[2]
                    and predicted[1] <= center[1] <= predicted[3])
    iou = _box_iou(true_box, predicted)
    return {"true_box": true_box, "contains_center": contains, "iou": iou,
            "passed": contains and iou >= 0.5}


def _execute(a) -> int:
    manifest_data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest = manifest_data if isinstance(manifest_data, list) else manifest_data.get("frames", [])
    existing = json.loads(LABELS_PATH.read_text(encoding="utf-8"))
    groups: dict[str, list[str]] = {}
    roots: dict[str, Path] = {}
    requested = set(a.games or ())
    for frame in manifest:
        game = frame.get("game")
        probe_game = "cavebots" if game == "cavebots_floor" else game
        if requested and game not in requested and probe_game not in requested:
            continue
        root = _source_root(frame.get("source", "testbed"))
        registry, _ = _registry(root)
        if probe_game in registry:
            roots.setdefault(probe_game, root)
            groups.setdefault(root.name, [])
            if probe_game not in groups[root.name]:
                groups[root.name].append(probe_game)
    if requested:
        missing = {name for name in requested if name not in roots
                   and not (name == "cavebots_floor" and "cavebots" in roots)}
        if missing:
            raise ValueError(f"unknown games in requested frame set: {', '.join(sorted(missing))}")
    details = _launch_workers(groups, set(a.skip), max(1, a.jobs))
    labels = dict(existing)
    frame_processing_s: Counter = Counter()
    for frame in manifest:
        game = frame.get("game")
        probe_game = "cavebots" if game == "cavebots_floor" else game
        if frame["file"] not in labels:
            labels[frame["file"]] = {"needs": "unknown"}
        current = labels[frame["file"]]
        if isinstance(current, dict) and current.get("source") == "human":
            continue
        if probe_game not in details:
            continue
        frame_started = time.monotonic()
        sources = _frame_sources(details[probe_game], FRAME_DIR / frame["file"], frame, set(a.skip))
        frame_processing_s[probe_game] += time.monotonic() - frame_started
        if a.games and game not in requested and probe_game not in requested:
            continue
        previous = current if isinstance(current, dict) else {}
        labels[frame["file"]] = {
            **{key: value for key, value in previous.items()
               if key not in sources and key not in {"source", "review_reason"}},
            **sources,
        }
    for game, elapsed in frame_processing_s.items():
        details[game]["elapsed_s"] = round(details[game].get("elapsed_s", 0) + elapsed, 2)
    accuracy_failed = False
    for game in ("tb_lanedef", "tb_arena", "tb_roguelike"):
        root = roots.get(game)
        if not root or game not in details:
            continue
        oracle = details[game].get("oracle") or {}
        check = _accuracy_check(root, game, oracle)
        if check:
            details[game]["accuracy"] = check
        elif game in {"tb_lanedef", "tb_arena"}:
            print(f"ACCURACY FAIL {game}: source PLAY rectangle could not be checked")
            accuracy_failed = True
        if game == "tb_roguelike" and oracle.get("needs") != "key":
            print(f"ACCURACY FAIL {game}: expected needs=key, got {oracle.get('needs')}")
            accuracy_failed = True
        if game in {"tb_lanedef", "tb_arena"} and check and not check["passed"]:
            print(f"ACCURACY FAIL {game}: source PLAY check={check}, oracle={oracle}")
            accuracy_failed = True
        if check:
            print(f"ACCURACY {game}: center={check['contains_center']} IoU={check['iou']:.3f}")
    if "cavebots" in details and details["cavebots"].get("oracle"):
        box = details["cavebots"]["oracle"].get("effective_box")
        print(f"CAVEBOTS POINT (0.50,0.42) inside effective_box: "
              f"{bool(box and box[0] <= .50 <= box[2] and box[1] <= .42 <= box[3])}")
    LABELS_PATH.write_text(json.dumps(labels, indent=1) + "\n", encoding="utf-8")
    rendered = _render_review(manifest, labels)
    REPORT_PATH.write_text(_report(manifest, labels, details, rendered), encoding="utf-8")
    print(f"Wrote {LABELS_PATH}, {REPORT_PATH}; rendered {rendered} review frame(s).")
    print(f"Confidence counts: {dict(Counter(v.get('confidence', 'review') for v in labels.values()))}")
    print(f"Needs counts: {dict(Counter(v.get('needs', 'unknown') for v in labels.values()))}")
    return 1 if accuracy_failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", choices=("all", "dataset", "testbed"), default="all")
    parser.add_argument("--games", nargs="+", help="limit labels and probes to named games")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--skip", nargs="+", choices=("brief", "dom", "ocr", "oracle"), default=[])
    parser.add_argument("--_worker", metavar="ROOT")
    parser.add_argument("--_skip", nargs="*", default=[])
    args = parser.parse_args(argv)
    if args._worker:
        try:
            print(json.dumps(_worker(args._worker, args.games or [], set(args._skip))))
            return 0
        except Exception as exc:
            print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
    if args.root != "all":
        args.games = args.games or [
            frame["game"] for frame in json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            if frame.get("source") in ({args.root, "public"} if args.root == "dataset" else {args.root})
            and frame.get("game") in
            _registry(ROOT / args.root)[0]]
    return _execute(args)


if __name__ == "__main__":
    raise SystemExit(main())
