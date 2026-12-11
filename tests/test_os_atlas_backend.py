import contextlib
import runpy
import sys
import types
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / 'kaggle' / 'p3_os_atlas_backend.py'


def test_backend_records_actual_generated_token_count(monkeypatch):
    class FakeImage:
        def convert(self, mode):
            return self

    class FakeImageModule:
        @staticmethod
        def open(_buffer):
            return FakeImage()

    fake_pil = types.ModuleType('PIL')
    fake_pil.Image = FakeImageModule
    fake_torch = types.ModuleType('torch')
    fake_torch.inference_mode = contextlib.nullcontext
    monkeypatch.setitem(sys.modules, 'PIL', fake_pil)
    monkeypatch.setitem(sys.modules, 'torch', fake_torch)

    class FakeSequence:
        def __init__(self, token_count):
            self.shape = (1, token_count)

        def __getitem__(self, key):
            return FakeSequence(self.shape[1] - key[1].start)

    class FakeInputs(dict):
        def __init__(self):
            super().__init__(input_ids=FakeSequence(3))

        @property
        def input_ids(self):
            return self['input_ids']

        def to(self, _device):
            return self

    class FakeProcessor:
        def apply_chat_template(self, *_args, **_kwargs):
            return 'prompt'

        def __call__(self, **_kwargs):
            return FakeInputs()

        def batch_decode(self, *_args, **_kwargs):
            return ['action']

    class FakeModel:
        device = 'cuda'

        def generate(self, **_kwargs):
            return FakeSequence(8)

    namespace = runpy.run_path(
        str(BACKEND),
        init_globals={'planner_model': None, 'planner_processor': None},
    )
    backend = namespace['OSAtlasBackend'](FakeModel(), FakeProcessor())

    assert backend.generate(b'jpeg', 'brief', 'reason', []) == 'action'
    assert backend.last_generated_tokens == 5
