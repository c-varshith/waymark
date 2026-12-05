"""Model facts from saved artifacts and the existing model card."""
import json

from api.actions import NOTICE
from api.limits import LIMITS
from api.prompts import LABELS
from api.scenario import REPLAY_DATE_LOCAL
from common.config import ROOT
from common.features import FEATURES, ROAD, TIME, WEATHER

KNOWN_GAPS = ["Hospitals come from OpenStreetMap hospital tags. Texas Children's Hospital was missing from that extract (its buildings are tagged only as buildings) and was added manually as one entry. Emergency capability is volunteer-tagged or manually set, and unverified."]


def card(state):
    manifest = json.loads((ROOT / 'data_manifest.json').read_text())
    facts = json.loads((ROOT / 'docs/hospital_facts.json').read_text())
    lines = (ROOT / 'MODEL_CARD.md').read_text().splitlines()
    # Values are copied from the table in MODEL_CARD.md, not recalculated.
    table = {}
    for line in lines:
        parts = [v.strip() for v in line.strip().strip('|').split('|')]
        if parts[0] in ('Full model', 'No weather', 'Road length', 'Historical count') and len(parts) == 9:
            table[parts[0]] = {'pr_auc': float(parts[2]), 'roc_auc': float(parts[4]),
                               'top_5_capture': float(parts[6]), 'top_10_capture': float(parts[8])}
    if len(table) != 4:
        raise RuntimeError('model card test results missing')
    sources = [{'id': key, 'source_url': item['source_url'], 'license': item['license']}
               for key, item in manifest['datasets'].items()]
    return {'model_type': 'LightGBM', 'model_version': state.manifest['sha256']['model.txt'][:8],
            'features': [{'name': f, 'label': LABELS[f],
                          'group': 'road' if f in ROAD else 'time' if f in TIME else 'weather'} for f in FEATURES],
            'cell_count': len(state.worker.cells) if state.worker else len(__import__('pandas').read_parquet(ROOT / 'data/processed/cells_train.parquet')),
            'threshold': state.threshold,
            'index_definition': 'The index is the percentage of reference cell-hours with a score at or below this score.',
            'test_results': {'source': 'MODEL_CARD.md:27-55', 'scorers': table,
                             'model_card_excerpt': '\n'.join(lines[26:55])},
            'data_sources': sources, 'care': facts, 'known_gaps': KNOWN_GAPS,
            'limits': LIMITS, 'demo_role_notice': NOTICE, 'replay_date_local': REPLAY_DATE_LOCAL,
            'scenario_range': {'start_utc': '2026-12-04T06:00:00+00:00', 'end_utc': '2026-12-05T05:00:00+00:00'}}
