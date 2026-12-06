"""Drex Max (Nace.AI decision model) as the fast policy: one forward pass -> a probability per option."""
from __future__ import annotations
import io
import sys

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
        frame = Image.open(io.BytesIO(obs.image)).convert('RGB')
        frame.thumbnail((config.IMAGE_MAX_SIDE, config.IMAGE_MAX_SIDE))
        state = (f"Brief: {obs.info.get('description', '')}\nControls: {obs.info.get('controls', '')}\n"
                 f"Previous action: {ctx['previous_action']}")
        probs = list(self.model.predict([{'state': state, 'question': self.question, 'images': [frame]}])[0])
        for i, name in enumerate(self.names):          # never repeat an option the harness refused
            if name in ctx['bad']:
                probs[i] = -1.0
        best = max(range(len(self.names)), key=probs.__getitem__)
        return self.names[best], float(probs[best])
