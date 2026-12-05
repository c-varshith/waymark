from scripts.lint_wording import ALLOWED, EXCLUDED, scan


def test_exclusion_list_is_exact():
    assert EXCLUDED == {'docs/PLAN.md', 'docs/STATUS.md', 'scripts/lint_wording.py', 'tests/test_lint_wording.py'}
    assert all(phrase.startswith('not ') for phrase in ALLOWED)


def test_bare_terms_fail_and_exact_negations_pass(tmp_path):
    (tmp_path / 'api').mkdir()
    (tmp_path / 'api/example.py').write_text('probability\ndispatch\nnot a probability\nnot dispatch\n')
    assert [row[2] for row in scan(tmp_path)] == ['probability', 'dispatch']


def test_named_exclusions_do_not_hide_new_documents(tmp_path):
    (tmp_path / 'docs').mkdir()
    (tmp_path / 'docs/PLAN.md').write_text('probability dispatch')
    (tmp_path / 'docs/STATUS.md').write_text('probability dispatch')
    assert scan(tmp_path) == []
    (tmp_path / 'docs/new.md').write_text('probability')
    assert scan(tmp_path) == [('docs/new.md', 1, 'probability')]


def test_empty_frontend_is_not_an_error(tmp_path):
    (tmp_path / 'web/src').mkdir(parents=True)
    assert scan(tmp_path) == []
