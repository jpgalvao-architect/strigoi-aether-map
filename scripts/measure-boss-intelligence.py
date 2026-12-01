# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic benchmark. Processes the same replay and never starts the capture helper."""
import argparse
import json
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns
import tracemalloc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.modules.boss_intelligence.catalog import read_catalog
from app.modules.boss_intelligence.engine import BossEngine
from app.modules.boss_intelligence.replay import load_recording


def percentile(values, rank):
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(rank * len(ordered)))], 3)


def run(catalog, events, repeats, card=None, settings=None, app=None):
    ingest, observe, paint = [], [], []
    began = process_time_ns()
    for _ in range(repeats):
        engine = BossEngine(catalog)
        for event in events:
            start = perf_counter_ns()
            engine.ingest(event)
            accepted = perf_counter_ns()
            view = engine.view(event.at)
            rendered = perf_counter_ns()
            ingest.append((accepted - start) / 1000)
            observe.append((rendered - accepted) / 1000)
            if card is not None:
                card.render(view, event.at, settings, origin='Replay sintético')
                app.processEvents()
                card.grab()
                paint.append((perf_counter_ns() - start) / 1_000_000)
    cpu_ms = (process_time_ns() - began) / 1_000_000
    metrics = {
        'events': len(ingest),
        'cpu_ms_per_1000_events': round(cpu_ms * 1000 / len(ingest), 3),
        'ingest_p50_us': percentile(ingest, .5),
        'ingest_p95_us': percentile(ingest, .95),
        'prediction_and_view_p95_us': percentile(observe, .95),
    }
    if paint:
        metrics['event_to_render_p95_ms'] = percentile(paint, .95)
    return metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repeats', type=int, default=1000)
    parser.add_argument('--qt', action='store_true')
    opts = parser.parse_args()
    if not 1 <= opts.repeats <= 10_000:
        parser.error('--repeats must be between 1 and 10000')
    data = ROOT / 'app/data'
    catalog = read_catalog(data / 'boss_demo_catalog.json')
    events = load_recording(data / 'boss_demo_replay.json').events
    results = run(catalog, events, opts.repeats)
    tracemalloc.start()
    engine = BossEngine(catalog)
    for event in events:
        engine.ingest(event)
        engine.view(event.at)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    results['engine_python_alloc_peak_kib'] = round(peak / 1024, 3)
    if opts.qt:
        from PySide6.QtWidgets import QApplication
        from app.core.models import BossIntelligenceSettings
        from app.ui.boss_overlay import BossCard
        app = QApplication([])
        card = BossCard()
        card.resize(330, 180)
        card.show()
        results['qt_offscreen'] = run(catalog, events, min(opts.repeats, 30), card,
                                      BossIntelligenceSettings(), app)
        card.close()
    print(json.dumps({'source': 'synthetic', **results}, indent=2))


if __name__ == '__main__':
    main()
