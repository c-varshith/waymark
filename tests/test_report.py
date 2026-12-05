import time

import pytest
from fastapi.testclient import TestClient
import api.main as api
from api.report import render_markdown
from tests.test_websocket import state, wait_snapshot


@pytest.mark.parametrize('scenario', [False, True])
def test_three_reports_match_numbers_and_rank(state, scenario):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        params = {'at': '2026-12-04T14:00:00Z'} if scenario else {}
        scores = client.get('/api/scores', params=params).json()
        care = client.get('/api/care-gaps', params=params).json()
        for index in (0, 100, 500):
            score = scores['scores'][index]
            gap = next(r for r in care['cells'] if r['cell'] == score['cell'])
            url = '/api/report/' + score['cell']
            response = client.get(url, params=params)
            assert response.status_code == 200, response.text
            body = response.json()
            md = client.get(url, params={**params, 'format': 'md'})
            assert md.status_code == 200 and md.headers['content-type'].startswith('text/markdown')
            assert body['risk']['index'] == score['risk_index']
            assert body['risk']['flagged'] == score['flagged']
            assert body['risk']['rank'] == 1 + sum(r['risk_index'] > score['risk_index'] for r in scores['scores'])
            assert body['risk']['of'] == 846
            for key in ('hospital_name', 'hospital_emergency', 'hospital_km', 'care_gap', 'priority'):
                assert body['care'][key] == gap[key]
            assert body['care']['d75_km'] == care['d75_km']
            for section in ('centroid', 'risk', 'care'):
                for value in body[section].values():
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        assert str(value) in md.text
            for group in body['drivers'].values():
                for contribution in group:
                    for key in ('value', 'contribution'):
                        assert str(contribution[key]) in md.text
            assert md.text.splitlines()[0] == '# ' + body['title']
            assert ('scenario replay' if scenario else 'replay weather') in body['title']
            if scenario:
                assert body['snapshot']['replay_date_local'] == '2026-12-04'
                assert '2026-12-04' in md.text.splitlines()[0]
                assert body['snapshot']['weather']['source'] == 'scenario_replay'
            else:
                assert body['snapshot']['weather']['source'] == 'replay_shifted'
            assert client.get(url, params={**params, 'download': 1}).headers['content-disposition'].endswith('.json"')
            assert client.get(url, params={**params, 'format': 'md', 'download': 1}).headers['content-disposition'].endswith('.md"')


def test_stale_report_nulls_and_unavailable(state):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        cell = client.get('/api/scores').json()['scores'][0]['cell']
        state.weather.fetched_at = time.time() - 1900
        path = '/api/report/' + cell
        body = client.get(path).json()
        md = client.get(path, params={'format': 'md'}).text
        assert body['risk']['flagged'] is None and body['care']['care_gap'] is None
        assert '**Flagged:** unavailable' in md
        assert '**Care gap:** unavailable' in md
        assert '**Flagged:** 0' not in md and '**Care gap:** 0' not in md


def test_report_errors_and_renderer_null(state):
    sample = {'title': 'Sample', 'risk': {'index': None, 'flagged': None, 'rank': 0}}
    md = render_markdown(sample)
    assert '**Index:** unavailable' in md and '**Flagged:** unavailable' in md
    assert '**Rank:** 0' in md
    with TestClient(api.app) as client:
        assert client.get('/api/report/not-a-cell').json()['detail'] == 'cell_not_found'
        assert client.get('/api/report/not-a-cell?format=html').status_code == 422
