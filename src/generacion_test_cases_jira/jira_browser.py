"""Local browser connection to Jira; login is always performed by the user."""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path
from urllib.parse import urlsplit


def validate_issue_url(value: str) -> str:
    parsed = urlsplit(value)
    if (parsed.scheme != 'https' or parsed.hostname != 'jira.sage.com'
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or not re.fullmatch(r'/browse/S200-\d+', parsed.path)):
        raise ValueError('Se requiere https://jira.sage.com/browse/S200-NUMERO')
    return value


def inspect_page(page) -> dict:
    """Read visible app text only. Never export storage, cookies or input values."""
    frames = []
    for frame in page.frames:
        if urlsplit(frame.url).hostname != 'jira.sage.com':
            continue
        try:
            body = frame.locator('body').inner_text(timeout=3000)
            controls = frame.locator('button, [role=button], textarea, [contenteditable=true], input[type=file]').evaluate_all('''els => els.filter(e => e.getClientRects().length).map(e => ({
                tag: e.tagName, id: e.id, role: e.getAttribute('role'),
                name: e.getAttribute('aria-label'), text: (e.innerText || '').slice(0,120),
                type: e.getAttribute('type'), editable: e.getAttribute('contenteditable')
            }))''')
            frames.append({'text': body[:50000], 'controls': controls})
        except Exception:
            continue
    return {'title': page.title(), 'frames': frames}


def main() -> int:
    parser = argparse.ArgumentParser(description='Conexión local a Jira. No modifica tickets.')
    parser.add_argument('--url', required=True, type=validate_issue_url)
    parser.add_argument('--wait-seconds', type=int, default=180)
    parser.add_argument('--open-step-editor', action='store_true')
    args = parser.parse_args()
    from playwright.sync_api import sync_playwright

    base = Path(__file__).resolve().parents[2]
    local = base / '.local/jira-browser'
    local.mkdir(parents=True, exist_ok=True)
    issue = urlsplit(args.url).path.rsplit('/', 1)[-1]
    print('Inicia sesión manualmente en Edge si Jira lo solicita.', flush=True)
    with sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(
            str(local / 'profile'), channel='msedge', headless=False,
            viewport={'width': 1500, 'height': 1000},
        )
        try:
            page = context.pages[0] if context.pages else context.new_page()
            try:
                page.goto(args.url, wait_until='domcontentloaded', timeout=60000)
            except Exception as exc:
                print(f'No se ha completado la navegación: {type(exc).__name__}', flush=True)
            deadline = time.monotonic() + max(1, args.wait_seconds)
            while time.monotonic() < deadline:
                for candidate in context.pages:
                    if urlsplit(candidate.url).hostname != 'jira.sage.com':
                        continue
                    # Auth screens are left entirely to the user.
                    if candidate.locator('input[type=password]').count():
                        continue
                    try:
                        body = candidate.locator('body').inner_text(timeout=2000)
                        if issue not in body or not candidate.locator('#issue-content, #issuekey-val, [data-testid="issue.views.issue-base.foundation.breadcrumbs.current-issue.item"]').count():
                            continue
                        candidate.wait_for_timeout(12000)
                        if args.open_step_editor:
                            candidate.locator('#raven-add-step-overall-empty-test-button').click()
                            candidate.get_by_test_id('raven-create-step-no-steps').click()
                            candidate.wait_for_timeout(2500)
                        result = inspect_page(candidate)
                        if args.open_step_editor:
                            result['editor_html'] = candidate.locator('#raven-teststeps-editor').evaluate('(e) => e.outerHTML')
                        result['app_containers'] = candidate.locator('[id*="raven"], [id*="step"], iframe').evaluate_all('els => els.map(e => ({tag:e.tagName,id:e.id,src:e.getAttribute("src"),text:(e.innerText || "").slice(0,120)}))')
                        path = local / f'{issue}-inspection.json'
                        path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
                        candidate.screenshot(path=str(local / f'{issue}.png'), full_page=True)
                        print(f'Ticket leído: {issue}. Diagnóstico local: {path}', flush=True)
                        print('No se ha modificado el ticket.', flush=True)
                        return 0
                    except Exception:
                        continue
                page.wait_for_timeout(1500)
            print('No se ha podido leer el ticket autenticado. No se ha modificado Jira.', flush=True)
            return 3
        finally:
            context.close()


if __name__ == '__main__':
    raise SystemExit(main())
