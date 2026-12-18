"""Async VLM planner. A daemon thread; Agent.step() never joins it or reads live observations."""
from __future__ import annotations

import io
import json
import math
import re
import threading
import time
from dataclasses import dataclass

from . import config

MODES = ('menu', 'play', 'stuck', 'dead')


def parse_card(text: str) -> dict | None:
    """Return a validated planner card; convert Gemma's 0-999 coordinates to 0-1."""
    if not isinstance(text, str):
        return None
    try:
        start = text.index('{')
        obj, _ = json.JSONDecoder().raw_decode(text[start:])
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict) or obj.get('mode') not in MODES:
        return None

    label = obj.get('label', '')
    key = obj.get('key', '')
    card = {
        'mode': obj['mode'],
        'label': '' if label is None else str(label)[:40],
        'key': '' if key is None else str(key)[:16],
    }
    x, y = obj.get('x'), obj.get('y')
    if x is None or y is None:
        return card
    if isinstance(x, bool) or isinstance(y, bool):
        return None
    try:
        x, y = float(x), float(y)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(x) or not math.isfinite(y):
        return None
    card['x'] = min(max(x, 0.0), 999.0) / 999.0
    card['y'] = min(max(y, 0.0), 999.0) / 999.0
    return card


def parse_point_action(text: str) -> dict | None:
    """Parse OS-Atlas's normalized CLICK point or WAIT action."""
    if not isinstance(text, str):
        return None
    click = re.search(
        r'\bCLICK\s*<point>\s*\[\[\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))'
        r'\s*,\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*\]\]\s*</point>',
        text,
        flags=re.IGNORECASE,
    )
    if click:
        try:
            x, y = float(click.group(1)), float(click.group(2))
        except ValueError:
            return None
        if not math.isfinite(x) or not math.isfinite(y):
            return None
        return {
            'mode': 'menu',
            'x': min(max(x, 0.0), 1000.0) / 1000.0,
            'y': min(max(y, 0.0), 1000.0) / 1000.0,
            'label': '',
        }
    if re.search(r'(?:^|\n)\s*WAIT\s*(?:<\|im_end\|>)?\s*$', text, re.IGNORECASE):
        return {'mode': 'play'}
    return None


_CLICK_TARGET = re.compile(
    r'(?i:\bclick\s+(?:on\s+)?(?:the\s+)?)(?:["\']([^"\']+)["\']|'
    r'([A-Za-z][\w-]*(?:\s+[A-Za-z][\w-]*){0,2}))'
)
_PRESS_BUTTON_TARGET = re.compile(
    r'(?i:\bpress\s+the\s+)([A-Za-z][\w-]*(?:\s+[A-Za-z][\w-]*)?)\s+(?i:button\b)'
)
_TARGET_VOCABULARY = ('play', 'start', 'ok', 'restart', 'retry', 'continue', 'new game')
_GENERIC_TARGETS = {'button', 'control', 'it', 'anywhere'}


def planner_targets(brief: str) -> list[str]:
    """Extract likely menu targets, but do not turn key-only instructions into clicks."""
    if not isinstance(brief, str) or not brief.strip():
        return []
    from .action_space import parse_controls

    controls = parse_controls(brief)
    if controls['keys'] and not controls['mouse'] and not _PRESS_BUTTON_TARGET.search(brief):
        return []

    targets = []

    def add(value):
        target = ' '.join(value.casefold().split()).strip()
        if target and target not in _GENERIC_TARGETS and target not in targets:
            targets.append(target)

    for match in _CLICK_TARGET.finditer(brief):
        value = match.group(1) or match.group(2) or ''
        value = re.split(
            r'\b(?:to|then|and|or|button|control)\b',
            value,
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0]
        add(value)
    for match in _PRESS_BUTTON_TARGET.finditer(brief):
        add(match.group(1))
    for target in _TARGET_VOCABULARY:
        if re.search(rf'\b{re.escape(target)}\b', brief, flags=re.IGNORECASE):
            add(target)
    return targets


RULES = (
    'You see one screenshot of a browser game. Say whether it is a menu, gameplay, a stuck screen or '
    'a game-over screen. If a button or prompt must be used to continue, give its label and the centre of '
    'the button on a 0-999 grid (x from the left edge, y from the top edge), or the key to press. '
    'Reply with one JSON object: {"mode":"menu|play|stuck|dead","label":"...","x":0,"y":0,"key":""}'
)


class GemmaBackend:
    START = '{"mode":"'
    parse = staticmethod(parse_card)

    def __init__(self, model, processor, max_new_tokens=48, side=768):
        self.model = model
        self.processor = processor
        self.max_new_tokens = max_new_tokens
        self.side = int(side)

    def generate(self, jpeg, brief, reason, recent):
        import torch
        from PIL import Image

        frame = Image.open(io.BytesIO(jpeg)).convert('RGB')
        frame.thumbnail((self.side, self.side))
        recent_text = ', '.join(list(recent or [])[-5:]) or 'none'
        text = (
            f'Brief: {brief}\nReason for asking: {reason}\n'
            f'Recent actions: {recent_text}'
        )
        messages = [
            {'role': 'system', 'content': [{'type': 'text', 'text': RULES}]},
            {'role': 'user', 'content': [
                {'type': 'image'},
                {'type': 'text', 'text': text},
            ]},
        ]
        prompt = self.processor.apply_chat_template(
            messages, add_generation_prompt=True
        ) + self.START
        inputs = self.processor(
            text=prompt, images=[frame], return_tensors='pt'
        ).to(self.model.device)
        with torch.inference_mode():
            output = self.model.generate(
                **inputs,
                max_new_tokens=self.max_new_tokens,
                do_sample=False,
                prompt_lookup_num_tokens=20,
            )
        generated = output[0, inputs['input_ids'].shape[1]:]
        return self.START + self.processor.decode(
            generated, skip_special_tokens=True
        )


class OSAtlasBackend:
    parse = staticmethod(parse_point_action)

    def __init__(self, model, processor, max_new_tokens=48):
        self.model = model
        self.processor = processor
        self.max_new_tokens = max_new_tokens
        self.last_generated_tokens = None

    def generate(self, jpeg, brief, reason, recent, target=None):
        import torch
        from PIL import Image

        image = Image.open(io.BytesIO(jpeg)).convert('RGB')
        task = (
            f'{brief}\nReason: {reason}\nRecent actions: {recent or ["none"]}\n'
            'Choose the next GUI action. If clicking a visible control, return '
            'CLICK <point>[[x,y]]</point> with x and y normalized from 0 to 1000. '
            'Otherwise return WAIT. Output one action only, without explanation.'
        )
        if target:
            task = f'Click on {target}.\n{task}'
        messages = [{
            'role': 'user',
            'content': [
                {'type': 'image', 'image': image},
                {'type': 'text', 'text': task},
            ],
        }]
        text = self.processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = self.processor(
            text=[text], images=[image], padding=True, return_tensors='pt'
        ).to(self.model.device)
        with torch.inference_mode():
            generated = self.model.generate(
                **inputs, max_new_tokens=self.max_new_tokens, do_sample=False
            )
        generated = generated[:, inputs.input_ids.shape[1]:]
        self.last_generated_tokens = int(generated.shape[1])
        return self.processor.batch_decode(
            generated, skip_special_tokens=False, clean_up_tokenization_spaces=False
        )[0]


@dataclass(frozen=True)
class Request:
    jpeg: bytes
    brief: str
    reason: str
    recent: list
    game: int
    t0: float


class PlannerThread:
    BAD_TOL = 0.03

    def __init__(self, backend, tel=None, sync=False):
        self.backend, self.tel, self.sync = backend, tel, sync
        self._lock = threading.Lock()
        self._ev = threading.Event()
        self._req: Request | None = None
        self._inflight: Request | None = None
        self.card: dict | None = None
        self.card_t = 0.0
        self._consumed = True
        self.game = -1
        self.calls = 0
        self.bad: list[tuple[float, float]] = []
        self.disabled = False
        if not sync:
            threading.Thread(
                target=self._run, daemon=True, name='gga-planner'
            ).start()

    def new_game(self, game):
        with self._lock:
            self.game = game
            self.calls = 0
            self.card = None
            self.card_t = 0.0
            self._consumed = True
            self.bad = []
            self._req = None

    def request(self, jpeg, brief, reason, recent):
        """Snapshot inputs, coalesce duplicate active reasons, and queue without waiting."""
        run_inline = False
        with self._lock:
            if self.disabled:
                return False
            if self._req is not None and self._req.game == self.game \
                    and self._req.reason == reason:
                return False
            if self._inflight is not None and self._inflight.game == self.game \
                    and self._inflight.reason == reason:
                return False

            pending_current = self._req is not None and self._req.game == self.game
            inflight_current = self._inflight is not None and self._inflight.game == self.game
            reserved = self.calls + int(inflight_current) + int(pending_current)
            if pending_current:
                reserved -= 1
            if reserved >= config.PLANNER_MAX_CALLS:
                return False

            self._req = Request(
                bytes(jpeg), str(brief), str(reason), list(recent or []),
                self.game, time.time(),
            )
            run_inline = self.sync and self._inflight is None

        if run_inline:
            self._work()
        elif not self.sync:
            self._ev.set()
        return True

    def take_click(self, now=None):
        """Consume a fresh coordinate card once, unless its point is already known-bad."""
        now = time.time() if now is None else now
        with self._lock:
            card = self.card
            if card is None or self._consumed or 'x' not in card or 'y' not in card:
                return None
            if now - self.card_t > config.PLANNER_TTL_S:
                return None
            if any(
                abs(card['x'] - bad_x) < self.BAD_TOL
                and abs(card['y'] - bad_y) < self.BAD_TOL
                for bad_x, bad_y in self.bad
            ):
                return None
            self._consumed = True
            return dict(card)

    def mark_bad(self, x, y):
        with self._lock:
            self.bad.append((float(x), float(y)))

    def _run(self):
        while True:
            self._ev.wait()
            while True:
                self._ev.clear()
                self._work()
                with self._lock:
                    pending = self._req is not None
                if not pending:
                    break

    def _work(self):
        with self._lock:
            request, self._req = self._req, None
            if request is None:
                return
            self._inflight = request

        started = time.perf_counter()
        error = None
        try:
            raw = self.backend.generate(
                request.jpeg, request.brief, request.reason, request.recent
            )
            parser = getattr(self.backend, 'parse', parse_card)
            card = parser(raw)
            ok = card is not None
        except Exception as exc:
            card, ok, error = None, False, str(exc)
            if 'out of memory' in error.lower():
                with self._lock:
                    self.disabled = True
        latency_s = time.perf_counter() - started

        with self._lock:
            is_current_game = request.game == self.game
            if is_current_game:
                self.calls += 1
                if ok:
                    self.card = card
                    self.card_t = time.time()
                    self._consumed = False

        if self.tel is not None:
            event = {
                'event': 'planner',
                'game': request.game,
                'reason': request.reason,
                'ok': ok,
                'latency_s': round(latency_s, 3),
                'card': card,
            }
            if error is not None:
                event['error'] = error
            try:
                self.tel.write(**event)
            except Exception:
                pass

        with self._lock:
            if self._inflight is request:
                self._inflight = None

        if self.sync:
            with self._lock:
                pending = self._req is not None
            if pending:
                self._work()


class FakeBackend:
    def __init__(self, response='{"mode":"menu","label":"PLAY","x":500,"y":500,"key":""}',
                 delay=0.0):
        self.response = response
        self.delay = delay
        self.requests = []
        self._lock = threading.Lock()

    def generate(self, jpeg, brief, reason, recent):
        if self.delay:
            time.sleep(self.delay)
        with self._lock:
            self.requests.append((bytes(jpeg), brief, reason, list(recent)))
        return self.response
