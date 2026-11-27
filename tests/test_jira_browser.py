import pytest

from generacion_test_cases_jira.jira_browser import validate_issue_url
from generacion_test_cases_jira.jira_publish import contents


@pytest.mark.parametrize('value', [
    'http://jira.sage.com/browse/S200-9453',
    'https://jira.sage.com.evil.test/browse/S200-9453',
    'https://jira.sage.com/browse/S200-9453?redirect=other',
    'https://user:secret@jira.sage.com/browse/S200-9453',
])
def test_rejects_unexpected_destination(value):
    with pytest.raises(ValueError):
        validate_issue_url(value)


def test_accepts_exact_destination():
    url = 'https://jira.sage.com/browse/S200-9453'
    assert validate_issue_url(url) == url


def test_upload_keeps_approved_text_and_inline_source_image():
    step = {'action': 'Fecha', 'data': 'Se revisa la fecha.',
            'expected_result': 'Texto literal del funcional.',
            'images': [{'file': 'dates.png', 'source_page': 3}]}
    action, data, result = contents(step, 0, 1, {})
    assert 'Fecha' in action
    assert data == step['data']
    assert step['expected_result'] in result
    assert '!ric-2027-dates.png|width=700!' in result
    assert 'página 3' in result
    assert 'PENDIENTE REVISIÓN QA' in result
    assert result.endswith('Revisión QA: Pendiente')
