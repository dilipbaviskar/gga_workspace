"""Drex Max (Nace.AI decision model) as the fast policy: one forward pass -> a probability per option."""
from __future__ import annotations
import io
import os
import sys
import time

from PIL import Image

from .. import config

INSTRUCTIONS = (
    'You are playing the video game in the image. Choose the input that best makes progress in the game. '
    'hold X holds key X until your next choice, and choosing it again presses it again. '
    'click X% Y% clicks X% across and Y% down the screen. right click X% Y% right-clicks there. '
    'aim and hold left button X% Y% moves the mouse there and holds the left mouse button until your next choice. '
    'hover X% Y% then press K moves the mouse there and presses key K. '
    'tap X presses and releases key X quickly. burst A and B holds those keys for about '
    '0.4 seconds then releases them (you keep playing while it runs). '
    'When several frames are shown they are recent past frames, oldest first, then the current one. '
    'wait lets go of every key and button.')

# GGA_LABEL_STYLE=compact: same rules, names without % signs and shorter mouse forms
COMPACT_INSTRUCTIONS = (
    'You are playing the video game in the image. Choose the input that best makes progress in the game. '
    'hold X holds key X until your next choice, and choosing it again presses it again. '
    'click X Y clicks X percent across and Y percent down the screen. right click X Y right-clicks there. '
    'aim X Y moves the mouse there and holds the left mouse button until your next choice. '
    'hover X Y K moves the mouse there and presses key K. '
    'tap X presses and releases key X quickly. burst A and B holds those keys for about '
    '0.4 seconds then releases them (you keep playing while it runs). '
    'When several frames are shown they are recent past frames, oldest first, then the current one. '
    'wait lets go of every key and button.')


class DrexPolicy:
    name = 'drex'

    def __init__(self, model):
        self.model = model

    @classmethod
    def from_main(cls):
        main = sys.modules.get('__main__')
        model = getattr(main, 'model', None)
        return cls(model) if model is not None and hasattr(model, 'predict') else None

    # ------------------------------------------------------------------ startup warm-up
    _WARMUP_KEYS = ['Space', 'Enter', 'Escape', 'ArrowUp', 'ArrowDown', 'ArrowLeft',
                    'ArrowRight', 'w', 'a', 's', 'd', 'Shift', 'r', 'q']

    @classmethod
    def _warmup_names(cls, n: int) -> list:
        """n synthetic option names in the real label formats, so the warm-up forward
        pass sees a plausible prompt (same name styles build_options emits)."""
        names = ['wait']
        names += [f'hold {k}' for k in cls._WARMUP_KEYS]
        names += [f'tap {k}' for k in cls._WARMUP_KEYS]
        names += [f'burst {a} and {b}' for a in ('ArrowUp', 'ArrowDown', 'w', 's')
                  for b in ('ArrowLeft', 'ArrowRight', 'a', 'd', 'Space')]
        for k in ('ArrowUp', 'w'):
            names += [f'hold {k} and Space']
        names += ['right click 50% 50%', 'aim and hold left button 50% 50%',
                  'hover 50% 50% then press q']
        i = 0
        while len(names) < n:
            fx = (i % 10 + 0.5) / 10
            fy = (i // 10 % 10 + 0.5) / 10
            names.append(f'click {fx:.0%} {fy:.0%}')
            i += 1
        return names[:n]

    def warmup(self):
        """Two dummy decisions (blank frame, ~40 and ~120 options) so CUDA kernels,
        the allocator and shape-dependent paths are initialised before the first real
        game. Returns the two forward-pass wall times in seconds."""
        side = config.IMAGE_MAX_SIDE
        blank = Image.new('RGB', (side, side), (24, 24, 24))
        images = [blank] * (config.FRAMES + 1)      # same nimg the real path feeds
        times = []
        for n in (40, 120):
            names = self._warmup_names(n)
            row = {'state': 'Brief: warm-up.\nControls: warm-up.\nPrevious action: none',
                   'question': {'type': 'choice', 'criteria': dict.fromkeys(names),
                                'instructions': INSTRUCTIONS},
                   'images': images}
            t0 = time.perf_counter()
            self.model.predict([row])
            times.append(time.perf_counter() - t0)
        return times

    def new_game(self, options, info):
        self.names = list(options)
        instructions = COMPACT_INSTRUCTIONS if config.LABEL_STYLE == 'compact' else INSTRUCTIONS
        self.question = {'type': 'choice', 'criteria': dict.fromkeys(self.names), 'instructions': instructions}
        self.last_seq = None

    def choose(self, obs, options, ctx):
        dec = res = 0.0

        def _frame(jpeg):
            nonlocal dec, res
            t = time.perf_counter()
            im = Image.open(io.BytesIO(jpeg)).convert('RGB')
            dec += time.perf_counter() - t
            t = time.perf_counter()
            im.thumbnail((config.IMAGE_MAX_SIDE, config.IMAGE_MAX_SIDE))
            res += time.perf_counter() - t
            return im

        # obs.frames' last entry IS obs.image, so the past frames are history + frames[:-1];
        # feed the FRAMES most recent of them, oldest -> newest, then the current frame last.
        past = [j for _, j in list(obs.history or []) + list(obs.frames or [])]
        if past:
            past = past[:-1]
        images = ([_frame(j) for j in past[-config.FRAMES:]] + [_frame(obs.image)]) if config.FRAMES \
            else [_frame(obs.image)]
        state = (f"Brief: {obs.info.get('description', '')}\nControls: {obs.info.get('controls', '')}\n"
                 f"Previous action: {ctx['previous_action']}")
        if len(images) > 1:
            state += f"\nFrames shown: {len(images)} recent frames, oldest first, current last."
        row = {'state': state, 'question': self.question, 'images': images}
        if config.LATENCY_PROF:
            import torch
            t0 = time.perf_counter()
            batch = self.model.prepare([row])
            t_prepare = time.perf_counter() - t0
            t0 = time.perf_counter()
            with torch.inference_mode():
                logits = self.model(batch)
            t_forward = time.perf_counter() - t0
            seq = batch.inputs['input_ids'].shape[1]
            self.last_seq = seq
            line = (f"[latprof] decode={dec*1e3:.0f}ms resize={res*1e3:.0f}ms "
                    f"prepare={t_prepare*1e3:.0f}ms forward={t_forward*1e3:.0f}ms "
                    f"seq={seq} opts={len(self.names)} img={images[-1].size} nimg={len(images)}")
            print(line, flush=True)
            # Kaggle notebook kernels do not expose cell stdout via `kernels output`;
            # mirror to a file inside LOG_DIR so the split survives the download.
            os.makedirs(config.LOG_DIR, exist_ok=True)
            with open(os.path.join(config.LOG_DIR, 'latprof.log'), 'a') as fh:
                fh.write(line + '\n')
            probs = list((logits / self.model.temperature).softmax(-1)[0].cpu().tolist())
        else:
            probs = list(self.model.predict([row])[0])
        for i, name in enumerate(self.names):          # never repeat an option the harness refused
            if name in ctx['bad']:
                probs[i] = -1.0
        best = max(range(len(self.names)), key=probs.__getitem__)
        return self.names[best], float(probs[best])
