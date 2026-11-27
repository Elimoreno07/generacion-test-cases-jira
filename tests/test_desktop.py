import hashlib
import json
from pathlib import Path

import pytest

from generacion_test_cases_jira.desktop_core import (
    fingerprint, load_project, new_project, prepare_upload, save_project,
)
from generacion_test_cases_jira.pdf_qa_engine import validate_draft
from generacion_test_cases_jira.project_pdf import export_project_pdf


def example():
    p = new_project()
    p.update(title='Caso de prueba', version='2027.25.000')
    p['steps'] = [{'action': 'Versión 2027.25.000', 'data': 'Se revisa la versión instalada.',
                   'expected_result': 'La versión es 2027.25.000.', 'images': []}]
    return p


def test_unapproved_project_cannot_be_uploaded(tmp_path):
    with pytest.raises(ValueError, match='aprueba'):
        prepare_upload(example(), tmp_path)


def test_approval_is_invalidated_by_step_change(tmp_path):
    p = example()
    p['approved_hash'] = fingerprint(p)
    p['steps'][0]['data'] += ' Otra comprobación.'
    with pytest.raises(ValueError, match='aprueba'):
        prepare_upload(p, tmp_path)


def test_changed_pdf_cannot_be_uploaded(tmp_path):
    p = example()
    path = tmp_path/'review.pdf'
    path.write_bytes(b'first')
    p.update(pdf_path=str(path), pdf_hash=hashlib.sha256(b'first').hexdigest(), approved_hash=fingerprint(p))
    path.write_bytes(b'changed')
    with pytest.raises(ValueError, match='PDF aprobado'):
        prepare_upload(p, tmp_path)


def test_project_assets_portable_and_approval_not_restored(tmp_path):
    from PIL import Image
    image = tmp_path/'source.png'
    Image.new('RGB', (10, 10), 'white').save(image)
    p = example()
    p['steps'][0]['images'] = [{'file': str(image), 'source_page': 1}]
    p['approved_hash'] = fingerprint(p)
    dest = tmp_path/'project/test.json'
    save_project(p, dest)
    raw = json.loads(dest.read_text(encoding='utf-8'))
    assert not Path(raw['steps'][0]['images'][0]['file']).is_absolute()
    restored = load_project(dest)
    assert Path(restored['steps'][0]['images'][0]['file']).is_file()
    assert restored['approved_hash'] == ''
    assert fingerprint(restored) == fingerprint(p)


def test_expected_result_source_quote_must_exist():
    draft = {'requirements': [{'id': 'r1', 'name': 'Campo', 'page': 1, 'quote': 'Campo'}],
             'warnings': [], 'steps': [{'action': 'Campo', 'data': 'Se revisa el campo.',
              'expected_result': 'Texto inventado.', 'requirement_ids': ['r1'],
              'sources': [{'page': 1, 'quote': 'Texto inventado.', 'kind': 'text'}], 'images': []}]}
    with pytest.raises(ValueError, match='cita que no aparece'):
        validate_draft(draft, ['Campo: solo lectura.'])


def test_uncovered_requirement_is_reported():
    draft = {'requirements': [{'id': 'r1', 'name': 'Campo', 'page': 1, 'quote': 'Campo'}],
             'warnings': [], 'steps': []}
    assert 'Sin paso asociado' in validate_draft(draft, ['Campo'])[0]


def test_review_pdf_keeps_all_step_text_and_footer(tmp_path):
    import pymupdf
    p = example()
    p['steps'].append({'action': 'Texto largo', 'data': 'Se revisa el dato.\n'*80,
                       'expected_result': 'Resultado funcional.\n'*100 + 'MARCA FINAL', 'images': []})
    pdf = export_project_pdf(p, tmp_path/'case.pdf')
    with pymupdf.open(pdf) as document:
        text = '\n'.join(page.get_text() for page in document)
        assert 'MARCA FINAL' in text
        assert 'PENDIENTE REVISIÓN QA' in text
        assert 'Revisión QA: Pendiente' in text
        assert len(document) > 2


def test_pdf_engine_sends_all_pages_and_keeps_model_output(tmp_path, monkeypatch):
    import io
    from reportlab.pdfgen import canvas
    from generacion_test_cases_jira.pdf_qa_engine import generate_from_pdf
    source = tmp_path/'functional.pdf'
    c = canvas.Canvas(str(source))
    c.drawString(40, 700, 'Campo obligatorio.')
    c.showPage()
    c.drawString(40, 700, 'Campo bloqueado.')
    c.save()
    result = {'requirements': [{'id': 'r1', 'name': 'Campo', 'page': 2, 'quote': 'Campo bloqueado.'}],
        'warnings': [], 'steps': [{'action': 'Campo', 'data': 'Se revisa el bloqueo del campo.',
        'expected_result': 'Campo bloqueado.', 'requirement_ids': ['r1'],
        'sources': [{'page': 2, 'quote': 'Campo bloqueado.', 'kind': 'text'}],
        'images': [{'page': 2, 'box': [0, 0, 1, 1]}]}]}
    captured = {}
    class Opener:
        def open(self, request, timeout):
            captured.update(json.loads(request.data))
            response = {'status': 'completed', 'output': [{'type': 'message', 'content': [
                {'type': 'output_text', 'text': json.dumps(result)}]}]}
            return io.BytesIO(json.dumps(response).encode())
    monkeypatch.setattr('urllib.request.build_opener', lambda *a: Opener())
    draft = generate_from_pdf(source, 'Caso', '2027.25.000',
        {'base_url': 'https://example.test/v1', 'model': 'configured-model'},
        'temporary-secret', tmp_path/'images')
    inputs = captured['input'][0]['content']
    assert len([x for x in inputs if x['type'] == 'input_image']) == 2
    assert any('Campo bloqueado.' in x.get('text', '') for x in inputs)
    assert captured['store'] is False
    assert len(draft['steps']) == 2
    assert draft['steps'][0]['action'] == 'Versión 2027.25.000'
    assert draft['steps'][1]['expected_result'] == 'Campo bloqueado.'
    assert Path(draft['steps'][1]['images'][0]['file']).is_file()
    assert all('temporary-secret' not in p.read_text(errors='ignore') for p in (tmp_path/'images').glob('*.json'))
