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

    def new_game(self, options, info):
        self.names = list(options)
        self.question = {'type': 'choice', 'criteria': dict.fromkeys(self.names), 'instructions': INSTRUCTIONS}

    def choose(self, obs, options, ctx):
        t0 = time.perf_counter()
        frame = Image.open(io.BytesIO(obs.image)).convert('RGB')
        t_decode = time.perf_counter() - t0
        t0 = time.perf_counter()
        frame.thumbnail((config.IMAGE_MAX_SIDE, config.IMAGE_MAX_SIDE))
        t_resize = time.perf_counter() - t0
        state = (f"Brief: {obs.info.get('description', '')}\nControls: {obs.info.get('controls', '')}\n"
                 f"Previous action: {ctx['previous_action']}")
        row = {'state': state, 'question': self.question, 'images': [frame]}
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
            line = (f"[latprof] decode={t_decode*1e3:.0f}ms resize={t_resize*1e3:.0f}ms "
                    f"prepare={t_prepare*1e3:.0f}ms forward={t_forward*1e3:.0f}ms "
                    f"seq={seq} img={frame.size}")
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
