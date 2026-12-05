"""Create five labelled demo actions; --reset never removes real actions."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
from api.actions import database, timestamp
from common.config import PROCESSED


def seed(reset=False):
    cells = pd.read_parquet(PROCESSED / 'cells_train.parquet')['cell'].head(5).tolist()
    if len(cells) != 5:
        raise RuntimeError('five cells are required for demo actions')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        if reset:
            db.execute('DELETE FROM actions WHERE is_demo=?', (1,))
        elif db.execute('SELECT COUNT(*) FROM actions WHERE is_demo=?', (1,)).fetchone()[0]:
            return 0
        statuses = ('open', 'in_progress', 'completed', 'verified', 'open')
        for i, (cell, status) in enumerate(zip(cells, statuses), 1):
            now = timestamp()
            completion = 'Demo completion note' if status in ('completed', 'verified') else None
            review = 'Demo review note' if status == 'verified' else None
            cur = db.execute('''INSERT INTO actions
              (cell,area_label,category,title,description,owner,priority,due_date,status,progress,
               completion_note,reviewer_note,risk_index_at_creation,snapshot_hour_utc,is_demo,created_at,updated_at)
              VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
              (cell, f'Demo area {i}', 'other', f'Demo action {i}', 'Rehearsal item', None,
               'medium', None, status, 0, completion, review, None, None, 1, now, now))
            db.execute('INSERT INTO audit(action_id,event,created_at) VALUES (?,?,?)', (cur.lastrowid, 'demo_seeded', now))
    return 5


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--reset', action='store_true')
    args = parser.parse_args()
    print(f'Demo actions created: {seed(args.reset)}')
