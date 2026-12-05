"""Render the same report object used by the JSON endpoint."""
from __future__ import annotations


def _value(value):
    if value is None:
        return 'unavailable'
    if isinstance(value, bool):
        return 'yes' if value else 'no'
    return str(value)


def render_markdown(report):
    lines = [f"# {report['title']}", '']

    def render(key, value, depth):
        label = key.replace('_', ' ').capitalize()
        if isinstance(value, dict):
            lines.append(f"{'#' * min(depth, 6)} {label}")
            lines.append('')
            for child, item in value.items():
                render(child, item, depth + 1)
        elif isinstance(value, list):
            lines.append(f"{'#' * min(depth, 6)} {label}")
            lines.append('')
            for item in value:
                if isinstance(item, dict):
                    lines.append('- ' + '; '.join(f"{k.replace('_', ' ')}: {_value(v)}" for k, v in item.items()))
                else:
                    lines.append(f'- {_value(item)}')
            lines.append('')
        else:
            lines.append(f'- **{label}:** {_value(value)}')

    for key, value in report.items():
        if key != 'title':
            render(key, value, 2)
    return '\n'.join(lines).rstrip() + '\n'
