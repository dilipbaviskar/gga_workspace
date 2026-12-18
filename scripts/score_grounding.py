"""Score VLM menu-grounding results against normalized frame labels.

Usage:
    python scripts/score_grounding.py grounding_results.json labels.json
    python scripts/score_grounding.py grounding_results.json labels.json --model-name small-vlm
"""
import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _path in (ROOT / 'dataset', ROOT / 'src'):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from gga_agent.guard import sweep_cells
from gga_agent.planner import parse_card, parse_point_action

TOLERANCE = 0.02


def _read_json(path: Path):
    with path.open(encoding='utf-8') as stream:
        return json.load(stream)


def _result_rows(payload) -> list[dict]:
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = payload.get('results', payload.get('frames'))
        if isinstance(rows, dict):
            rows = [
                {'file': filename, **entry}
                for filename, entry in rows.items()
                if isinstance(entry, dict)
            ]
    else:
        rows = None
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError('grounding results must be a list or an object with a results list')
    return rows


def _inside(point, box, tolerance: float = TOLERANCE) -> bool:
    if not isinstance(point, dict) or not isinstance(box, (list, tuple)) or len(box) != 4:
        return False
    x, y = point.get('x'), point.get('y')
    if not _is_number(x) or not _is_number(y):
        return False
    x0, y0, x1, y1 = map(float, box)
    return x0 - tolerance <= float(x) <= x1 + tolerance and \
        y0 - tolerance <= float(y) <= y1 + tolerance


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(value)


def _sweep_rank(box) -> int | None:
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        return None
    x0, y0, x1, y1 = map(float, box)
    for rank, (x, y) in enumerate(sweep_cells(), start=1):
        if x0 <= x <= x1 and y0 <= y <= y1:
            return rank
    return None


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * percentile / 100
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def _rate(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _format_rate(rate: float | None) -> str:
    return 'n/a' if rate is None else f'{rate:.1%}'


def _is_click(card) -> bool:
    return isinstance(card, dict) and _is_number(card.get('x')) \
        and _is_number(card.get('y'))


def _trusted_box(label: dict) -> bool:
    return bool(label.get('effective_box') or label.get('box')) and (
        label.get('confidence') == 'high'
        or label.get('source') == 'human'
        or bool(label.get('human'))
    )


def _parsed_card(row: dict, default_backend: str):
    card = row.get('parsed_card')
    if isinstance(card, dict):
        return card
    raw = row.get('raw_output')
    if not isinstance(raw, str):
        return None
    backend = row.get('backend', default_backend)
    parser = parse_point_action if backend == 'osatlas' else parse_card
    return parser(raw)


def score(results, labels: dict) -> dict:
    """Score one or more backend calls per frame; missing predictions are failures."""
    if not isinstance(labels, dict):
        raise ValueError('labels.json must contain an object keyed by frame filename')

    payload_backend = results.get('backend', 'gemma') if isinstance(results, dict) else 'gemma'
    rows_by_file = defaultdict(list)
    for row in _result_rows(results):
        filename = row.get('file')
        if not isinstance(filename, str):
            raise ValueError('every result row must include a string "file"')
        rows_by_file[filename].append(row)

    labeled = {
        filename: label for filename, label in labels.items()
        if isinstance(label, dict) and label.get('needs') in {'click', 'click_anywhere', 'key', 'none'}
    }
    click_files = [name for name, label in labeled.items()
                   if label['needs'] in {'click', 'click_anywhere'}]
    click_hits = 0
    click_scored_files = []
    trusted_click_files = []
    trusted_click_hits = 0
    click_ranks = []
    sweep_24 = 0
    sweep_96 = 0
    trusted_sweep_24 = 0
    parse_ok_count = 0
    key_correct = 0
    false_click_frames = 0
    negative_frames = 0
    wait_count = 0
    parsed_call_count = 0
    latencies = []
    per_game = defaultdict(lambda: {
        'click_total': 0, 'click_hits': 0, 'key_total': 0, 'key_correct': 0,
    })
    per_genre = defaultdict(lambda: {
        'click_total': 0, 'click_hits': 0, 'key_total': 0, 'key_correct': 0,
    })

    for filename, label in labeled.items():
        rows = rows_by_file.get(filename, [])
        cards = []
        for row in rows:
            card = _parsed_card(row, payload_backend)
            parse_ok = isinstance(card, dict) and row.get('parse_ok', True) is not False
            if parse_ok:
                cards.append(card)
                parsed_call_count += 1
                wait_count += card.get('mode') == 'play'
            latency = row.get('latency_s')
            if _is_number(latency) and float(latency) >= 0:
                latencies.append(float(latency))
        parse_ok_count += bool(cards)
        game = next((row.get('game') for row in rows if row.get('game')), None) \
            or label.get('game') or Path(filename).stem
        genre = next((row.get('genre') for row in rows if row.get('genre')), None) \
            or label.get('genre') or 'unknown'
        game_metrics = per_game[(genre, game)]
        genre_metrics = per_genre[genre]

        if label['needs'] in {'click', 'click_anywhere'}:
            target_box = label.get('effective_box') or label.get('box')
            has_box = isinstance(target_box, (list, tuple)) and len(target_box) == 4
            point_hit = any(_is_click(card) and _inside(card, target_box) for card in cards)
            hit = bool(cards) if label['needs'] == 'click_anywhere' and not has_box \
                else point_hit
            if has_box or label['needs'] == 'click_anywhere':
                click_scored_files.append(filename)
                click_hits += hit
                rank = _sweep_rank(target_box)
                if rank is not None:
                    click_ranks.append(rank)
                    sweep_24 += rank <= 24
                    sweep_96 += rank <= 96
                if _trusted_box(label) and has_box:
                    trusted_click_files.append(filename)
                    trusted_click_hits += hit
                    trusted_sweep_24 += rank is not None and rank <= 24
            if has_box or label['needs'] == 'click_anywhere':
                game_metrics['click_total'] += 1
                game_metrics['click_hits'] += hit
                genre_metrics['click_total'] += 1
                genre_metrics['click_hits'] += hit
        elif label['needs'] == 'key':
            expected = label.get('key')
            actual_keys = [card.get('key') for card in cards]
            correct = isinstance(expected, str) and any(
                isinstance(actual, str) and expected.casefold() == actual.casefold()
                for actual in actual_keys
            )
            key_correct += correct
            game_metrics['key_total'] += 1
            game_metrics['key_correct'] += correct
            genre_metrics['key_total'] += 1
            genre_metrics['key_correct'] += correct
        if label['needs'] in {'key', 'none'}:
            negative_frames += 1
            false_click_frames += any(_is_click(card) for card in cards)

    click_total = len(click_files)
    key_total = sum(label['needs'] == 'key' for label in labeled.values())
    all_labeled = len(labeled)
    model_hit_rate = _rate(click_hits, len(click_scored_files))
    sweep_24_rate = _rate(sweep_24, len(click_scored_files))
    sweep_96_rate = _rate(sweep_96, len(click_scored_files))
    trusted_hit_rate = _rate(trusted_click_hits, len(trusted_click_files))
    trusted_sweep_rate = _rate(trusted_sweep_24, len(trusted_click_files))
    verdict = 'NO VERDICT'
    if len(trusted_click_files) >= 8:
        verdict = (
            'PASS' if trusted_hit_rate >= 0.70
            and trusted_hit_rate >= trusted_sweep_rate else 'FAIL'
        )

    return {
        'labeled_total': all_labeled,
        'click_total': click_total,
        'click_scored_total': len(click_scored_files),
        'click_hits': click_hits,
        'hit_rate': model_hit_rate,
        'trusted_click_total': len(trusted_click_files),
        'trusted_click_hits': trusted_click_hits,
        'trusted_hit_rate': trusted_hit_rate,
        'parse_ok_count': parse_ok_count,
        'parse_ok_rate': _rate(parse_ok_count, all_labeled),
        'parsed_call_count': parsed_call_count,
        'latency_median_s': statistics.median(latencies) if latencies else None,
        'latency_p95_s': _percentile(latencies, 95),
        'sweep_ranks': click_ranks,
        'sweep_rank_median': statistics.median(click_ranks) if click_ranks else None,
        'sweep_within_24_share': sweep_24_rate,
        'sweep_within_96_share': sweep_96_rate,
        'false_click_frames': false_click_frames,
        'negative_frame_total': negative_frames,
        'false_click_rate': _rate(false_click_frames, negative_frames),
        'wait_count': wait_count,
        'wait_rate': _rate(wait_count, parsed_call_count),
        'key_total': key_total,
        'key_correct': key_correct,
        'key_accuracy': _rate(key_correct, key_total),
        'g1_eligible_click_total': len(trusted_click_files),
        'g1_hit_rate': trusted_hit_rate,
        'g1_sweep_within_24_share': trusted_sweep_rate,
        'g1_verdict': verdict,
        'per_game': dict(per_game),
        'per_genre': dict(per_genre),
    }


def _print_table(title: str, values: dict, key_name: str) -> None:
    print(f'\n{title}')
    print(f'{"Genre":<16} {key_name:<24} {"Click hit":>12} {"Key hint":>12}')
    for key, metrics in sorted(values.items()):
        if key_name == 'Game':
            genre, name = key
        else:
            genre, name = key, 'all'
        click_rate = _rate(metrics['click_hits'], metrics['click_total'])
        key_rate = _rate(metrics['key_correct'], metrics['key_total'])
        click_text = f'{_format_rate(click_rate)} ({metrics["click_hits"]}/{metrics["click_total"]})' \
            if metrics['click_total'] else 'n/a'
        key_text = f'{_format_rate(key_rate)} ({metrics["key_correct"]}/{metrics["key_total"]})' \
            if metrics['key_total'] else 'n/a'
        print(f'{genre:<16} {name:<24} {click_text:>12} {key_text:>12}')


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('grounding_results', type=Path)
    parser.add_argument('labels', type=Path)
    parser.add_argument('--model-name', default=None,
                        help='display label only; does not change scoring')
    args = parser.parse_args(argv)

    payload = _read_json(args.grounding_results)
    labels = _read_json(args.labels)
    metrics = score(payload, labels)
    label = args.model_name or (
        payload.get('model_name', 'model') if isinstance(payload, dict) else 'model'
    )
    print(f'Model: {label}')
    print(f'Labelled frames: {metrics["labeled_total"]}')
    print(f'Click hit rate: {metrics["click_hits"]}/{metrics["click_scored_total"]} '
          f'({_format_rate(metrics["hit_rate"])})')
    print(f'High-confidence/human click boxes: {metrics["trusted_click_total"]}/8 minimum')
    print(f'Parse-ok rate: {metrics["parse_ok_count"]}/{metrics["labeled_total"]} '
          f'({_format_rate(metrics["parse_ok_rate"])})')
    print(f'Latency median/p95: {metrics["latency_median_s"]} / {metrics["latency_p95_s"]} s')
    print(f'Sweep rank median: {metrics["sweep_rank_median"]} '
          f'(found ranks only; per-click ranks: {metrics["sweep_ranks"]})')
    print(f'Sweep within 24/96 clicks: {_format_rate(metrics["sweep_within_24_share"])} / '
          f'{_format_rate(metrics["sweep_within_96_share"])}')
    print(f'Key-hint accuracy: {metrics["key_correct"]}/{metrics["key_total"]} '
          f'({_format_rate(metrics["key_accuracy"])})')
    print(f'False-click rate on key/none frames: {metrics["false_click_frames"]}/'
          f'{metrics["negative_frame_total"]} ({_format_rate(metrics["false_click_rate"])})')
    print(f'WAIT rate: {metrics["wait_count"]}/{metrics["parsed_call_count"]} '
          f'({_format_rate(metrics["wait_rate"])})')
    print(f'G1 eligible click boxes: {metrics["g1_eligible_click_total"]}/8 minimum')
    print(f'G1 hit rate / sweep-within-24 share: '
          f'{_format_rate(metrics["g1_hit_rate"])} / '
          f'{_format_rate(metrics["g1_sweep_within_24_share"])}')
    _print_table('Per-genre summary', metrics['per_genre'], 'Genre')
    _print_table('Per-game summary', metrics['per_game'], 'Game')
    print(f'\nG1: {metrics["g1_verdict"]} '
          '(requires hit rate >= 70% and >= sweep-within-24 share)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
