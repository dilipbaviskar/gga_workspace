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


def score(results, labels: dict) -> dict:
    """Return aggregate and per-game metrics; missing model rows count as failures."""
    if not isinstance(labels, dict):
        raise ValueError('labels.json must contain an object keyed by frame filename')

    rows_by_file = {}
    for row in _result_rows(results):
        filename = row.get('file')
        if not isinstance(filename, str):
            raise ValueError('every result row must include a string "file"')
        if filename in rows_by_file:
            raise ValueError(f'duplicate grounding result for {filename}')
        rows_by_file[filename] = row

    labeled = {
        filename: label for filename, label in labels.items()
        if isinstance(label, dict) and label.get('needs') in {'click', 'click_anywhere', 'key', 'none'}
    }
    click_files = [name for name, label in labeled.items()
                   if label['needs'] in {'click', 'click_anywhere'}]
    key_files = [name for name, label in labeled.items() if label['needs'] == 'key']

    click_hits = 0
    click_ranks = []
    sweep_24 = 0
    sweep_96 = 0
    parse_ok_count = 0
    key_correct = 0
    latencies = []
    per_game = defaultdict(lambda: {
        'click_total': 0, 'click_hits': 0, 'key_total': 0, 'key_correct': 0,
    })
    per_genre = defaultdict(lambda: {
        'click_total': 0, 'click_hits': 0, 'key_total': 0, 'key_correct': 0,
    })

    for filename, label in labeled.items():
        row = rows_by_file.get(filename, {})
        card = row.get('parsed_card')
        parse_ok = bool(row.get('parse_ok')) and isinstance(card, dict)
        parse_ok_count += parse_ok
        latency = row.get('latency_s')
        if _is_number(latency) and float(latency) >= 0:
            latencies.append(float(latency))

        game = row.get('game') or label.get('game') or Path(filename).stem
        genre = row.get('genre') or label.get('genre') or 'unknown'
        game_metrics = per_game[(genre, game)]
        genre_metrics = per_genre[genre]

        if label['needs'] in {'click', 'click_anywhere'}:
            target_box = label.get('effective_box') or label.get('box')
            hit = parse_ok and _inside(card, target_box)
            click_hits += hit
            rank = _sweep_rank(target_box)
            if rank is not None:
                click_ranks.append(rank)
                sweep_24 += rank <= 24
                sweep_96 += rank <= 96
            game_metrics['click_total'] += 1
            game_metrics['click_hits'] += hit
            genre_metrics['click_total'] += 1
            genre_metrics['click_hits'] += hit
        elif label['needs'] == 'key':
            expected = label.get('key')
            actual = card.get('key') if parse_ok else None
            correct = isinstance(expected, str) and isinstance(actual, str) \
                and expected.casefold() == actual.casefold()
            key_correct += correct
            game_metrics['key_total'] += 1
            game_metrics['key_correct'] += correct
            genre_metrics['key_total'] += 1
            genre_metrics['key_correct'] += correct

    click_total = len(click_files)
    key_total = len(key_files)
    all_labeled = len(labeled)
    model_hit_rate = _rate(click_hits, click_total)
    sweep_24_rate = _rate(sweep_24, click_total)
    sweep_96_rate = _rate(sweep_96, click_total)
    verdict = 'UNKNOWN'
    if click_total:
        verdict = 'PASS' if model_hit_rate >= 0.70 and model_hit_rate >= sweep_24_rate else 'FAIL'

    return {
        'labeled_total': all_labeled,
        'click_total': click_total,
        'click_hits': click_hits,
        'hit_rate': model_hit_rate,
        'parse_ok_count': parse_ok_count,
        'parse_ok_rate': _rate(parse_ok_count, all_labeled),
        'latency_median_s': statistics.median(latencies) if latencies else None,
        'latency_p95_s': _percentile(latencies, 95),
        'sweep_ranks': click_ranks,
        'sweep_rank_median': statistics.median(click_ranks) if click_ranks else None,
        'sweep_within_24_share': sweep_24_rate,
        'sweep_within_96_share': sweep_96_rate,
        'key_total': key_total,
        'key_correct': key_correct,
        'key_accuracy': _rate(key_correct, key_total),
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
    print(f'Click hit rate: {metrics["click_hits"]}/{metrics["click_total"]} '
          f'({_format_rate(metrics["hit_rate"])})')
    print(f'Parse-ok rate: {metrics["parse_ok_count"]}/{metrics["labeled_total"]} '
          f'({_format_rate(metrics["parse_ok_rate"])})')
    print(f'Latency median/p95: {metrics["latency_median_s"]} / {metrics["latency_p95_s"]} s')
    print(f'Sweep rank median: {metrics["sweep_rank_median"]} '
          f'(found ranks only; per-click ranks: {metrics["sweep_ranks"]})')
    print(f'Sweep within 24/96 clicks: {_format_rate(metrics["sweep_within_24_share"])} / '
          f'{_format_rate(metrics["sweep_within_96_share"])}')
    print(f'Key-hint accuracy: {metrics["key_correct"]}/{metrics["key_total"]} '
          f'({_format_rate(metrics["key_accuracy"])})')
    _print_table('Per-genre summary', metrics['per_genre'], 'Genre')
    _print_table('Per-game summary', metrics['per_game'], 'Game')
    print(f'\nG1: {metrics["g1_verdict"]} '
          '(requires hit rate >= 70% and >= sweep-within-24 share)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
