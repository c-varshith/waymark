"""Check product wording; only exact negated phrases are allowed."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = frozenset({'docs/PLAN.md', 'docs/STATUS.md', 'scripts/lint_wording.py', 'tests/test_lint_wording.py'})
ALLOWED = ('not a crash probability', 'not a probability', 'not crash detection', 'not dispatch', 'not triage')
PATTERN = re.compile(r'\b(?:probability|likelihood|blackspot|crash[ -]detection|triage|dispatch|notify)\b', re.IGNORECASE)
TARGETS = ('api', 'web/src', 'README.md', 'MODEL_CARD.md', 'TEST_REPORT.md', 'docs')


def scan(root=ROOT):
    root = Path(root)
    found = []
    for target in TARGETS:
        path = root / target
        if not path.exists():
            continue
        paths = sorted(p for p in path.rglob('*') if p.is_file()) if path.is_dir() else [path]
        for file in paths:
            rel = file.relative_to(root).as_posix()
            if rel in EXCLUDED:
                continue
            content = file.read_text(encoding='utf-8', errors='replace')
            for number, line in enumerate(content.splitlines(), 1):
                cleaned = line.lower()
                for phrase in ALLOWED:
                    cleaned = cleaned.replace(phrase, ' ' * len(phrase))
                for match in PATTERN.finditer(cleaned):
                    found.append((rel, number, match.group()))
    return found


if __name__ == '__main__':
    findings = scan()
    for name, line, term in findings:
        print(f'{name}:{line}: {term}')
    print(f'wording findings: {len(findings)}')
    sys.exit(bool(findings))
