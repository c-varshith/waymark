"""In-memory snapshot change feed."""
from collections import deque
import math


class ChangeFeed:
    def __init__(self):
        self.events = deque(maxlen=200)
        self.previous = None
        self.next_id = 1
        self.summary = None

    def update(self, snapshot, care_cells, d75, stale):
        if stale or snapshot is None or care_cells is None or d75 is None:
            self.previous = None
            self.summary = None
            return
        distances = care_cells.set_index('cell')
        current = {}
        for row in snapshot['scores']:
            c = row['cell']
            if (row['risk_index'] is None or not math.isfinite(row['risk_index']) or
                    row['flagged'] is None or c not in distances.index):
                self.previous = None
                self.summary = None
                return
            hospital = distances.loc[c]
            if hospital.hospital_km is None or not math.isfinite(hospital.hospital_km):
                self.previous = None
                self.summary = None
                return
            current[c] = {'risk': row['risk_index'], 'flagged': row['flagged'],
                          'gap': bool(row['flagged'] and hospital.hospital_km >= d75),
                          'hospital_name': hospital.hospital_name, 'hospital_km': float(hospital.hospital_km)}
        prior = self.previous
        events = []
        def emit(kind, cell):
            before, after = prior[cell], current[cell]
            event = {'id': self.next_id, 'snapshot_id': snapshot['snapshot_id'], 'hour_utc': snapshot['hour_utc'],
                     'kind': kind, 'cell': cell, 'risk_before': before['risk'], 'risk_after': after['risk'],
                     'delta': after['risk'] - before['risk'], 'hospital_name': after['hospital_name'],
                     'hospital_km': after['hospital_km']}
            self.next_id += 1
            self.events.append(event)
            events.append(event)
        if prior is not None and prior.keys() == current.keys():
            for cell in sorted(current):
                a, b = prior[cell], current[cell]
                if not a['flagged'] and b['flagged']: emit('newly_flagged', cell)
                if a['flagged'] and not b['flagged']: emit('cleared', cell)
                if not a['gap'] and b['gap']: emit('care_gap_opened', cell)
                if a['gap'] and not b['gap']: emit('care_gap_closed', cell)
            rising = sorted((c for c in current if current[c]['risk'] - prior[c]['risk'] >= 3),
                            key=lambda c: (-(current[c]['risk'] - prior[c]['risk']), c))[:5]
            for cell in rising: emit('riser', cell)
        else:
            prior = None
        flagged = sum(v['flagged'] for v in current.values())
        gaps = sum(v['gap'] for v in current.values())
        self.summary = {'flagged_count': flagged, 'flagged_delta': None if prior is None else flagged - sum(v['flagged'] for v in prior.values()),
                        'care_gap_count': gaps, 'care_gap_delta': None if prior is None else gaps - sum(v['gap'] for v in prior.values()),
                        'newly_flagged': sum(e['kind'] == 'newly_flagged' for e in events),
                        'cleared': sum(e['kind'] == 'cleared' for e in events), 'event_ids': [e['id'] for e in events]}
        self.previous = current

    def page(self, limit=50, since_id=None):
        return [e for e in reversed(self.events) if since_id is None or e['id'] > since_id][:limit]
