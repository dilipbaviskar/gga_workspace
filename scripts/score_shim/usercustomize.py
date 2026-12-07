"""usercustomize shim for local testbed runs (prepended to PYTHONPATH by
eval_local.py). Registers score readers for games that declare an optional
"score_js" expression in games.json, so gga.game.get_score() works locally
without modifying testbed/gga/.

Mechanism: a Reader whose single Hook appends a <script> to the game's entry
HTML defining globalThis.__ggaGroundTruthRead. The harness's OBSERVER_JS init
script captures that function and polls it every frame, tracking the run best.
Also stubs gga.readers.pause (withheld from this package copy) so browser.start()
does not fail for games that now have a reader.

No-op unless games.json in the cwd contains score_js fields.
"""
import hashlib
import json
import sys
import types
from pathlib import Path

try:
    root = Path.cwd()
    games = json.loads((root / 'games.json').read_text()).get('games', {})
    scored = {gid: g for gid, g in games.items() if g.get('score_js')}
    if scored:
        # stub the withheld per-game pause module BEFORE anything imports it
        pause = types.ModuleType('gga.readers.pause')
        pause.without_pause = lambda reader: reader
        pause.pause_input_script = lambda game_id: ''
        sys.modules['gga.readers.pause'] = pause

        from gga.state import Hook, Reader
        from gga.readers import READERS

        assets = root / 'assets'
        for gid, g in scored.items():
            entry = g.get('entry')
            target = assets / entry
            if not entry or not target.is_file():
                continue
            body = (
                "globalThis.__ggaGroundTruthRead=function(){try{"
                f"var v=({g['score_js']});"
                "if(typeof v!=='number'||!isFinite(v))"
                "return{state:'unavailable',value:null,reason:'score_js not numeric'};"
                "return{state:'playing',value:v};"
                "}catch(e){return{state:'unavailable',value:null,reason:'score_js: '+e};}};"
            )
            hook = Hook(path=entry,
                        sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                        append='<script>\n' + body + '\n</script>')
            READERS[gid] = Reader(game=gid, hooks=(hook,), aggregation='max',
                                  note='score_js local proxy')
except Exception:
    pass  # never break interpreter startup for an optional scoring aid
