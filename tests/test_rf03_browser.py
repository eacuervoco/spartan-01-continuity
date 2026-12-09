"""E2E real optativo: necesita Playwright y navegador ya disponibles; no instala nada.

CONTINUITY_RUN_BROWSER_TEST=1. Servidor efímero local, memory y LLM simulado.
No conecta a PostgreSQL ni Ollama. Separado de la evidencia DOM simulada.
"""
import importlib.util
import os
import socket
from threading import Thread
from time import monotonic, sleep

import pytest
import uvicorn

from app.core.interview_service import EntrevistaService
from app.main import create_app
from test_interview_service import FakeLLM, salida

pytestmark = pytest.mark.skipif(os.getenv('CONTINUITY_RUN_BROWSER_TEST') != '1',
                               reason='E2E optativo: navegador y herramienta no instalados en este entorno')


@pytest.fixture
def browser_page(monkeypatch):
    if importlib.util.find_spec('playwright') is None:
        pytest.skip('Playwright no disponible; se requiere instalación autorizada por separado')
    from playwright.sync_api import sync_playwright
    monkeypatch.setenv('CONTINUITY_STORAGE', 'memory')
    monkeypatch.setenv('CONTINUITY_ENV', 'development')  # Solo este servidor HTTP efímero.
    app = create_app()
    app.state.entrevista_service = EntrevistaService(app.state.solicitud_service,
        app.state.entrevistas, FakeLLM(salida(contexto_candidato={
            'problema': {'valor': 'Casos perdidos', 'tipo': 'INFERIDO'}})))
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level='warning'))
    thread = Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
    thread.start()
    try:
        deadline = monotonic() + 10
        while not server.started and thread.is_alive() and monotonic() < deadline:
            sleep(.02)
        assert server.started
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={'width': 1280, 'height': 900})
                yield page, f'http://127.0.0.1:{port}'
            finally:
                browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()


def test_navegador_flujo_completo_y_recarga(browser_page):
    from playwright.sync_api import expect
    page, base = browser_page
    page.goto(base + '/register')
    # Cuenta sintética mediante el mismo backend HTTP; el acceso se realiza en UI.
    r = page.request.post(base + '/auth/register', data={'nombre': 'Cliente navegador',
        'email': 'navegador-rf03@example.com', 'password': 'ClaveRF03!2026_Segura',
        'confirmacion_password': 'ClaveRF03!2026_Segura'})
    assert r.status == 201
    page.goto(base + '/login')
    page.locator('input[name="email"]').fill('navegador-rf03@example.com')
    page.locator('input[name="password"]').fill('ClaveRF03!2026_Segura')
    page.locator('button[type="submit"]').click()
    page.locator('#show-company').click()
    page.locator('#company-name').fill('Empresa navegador')
    page.locator('#company-city').fill('Bogotá')
    page.locator('#submit-company').click()
    expect(page.locator('#company-details')).to_be_visible()
    page.get_by_role('link', name='Mis solicitudes', exact=True).click()
    expect(page.locator('h1')).to_have_count(1)
    page.locator('#request-title').fill('Necesidad navegador')
    page.locator('#create-request').click()
    expect(page.locator('#detail-title')).to_have_text('Necesidad navegador')
    values = {'actividad_proceso': 'Soporte técnico', 'problema': 'Se pierden solicitudes',
              'objetivo': 'Dar seguimiento', 'impacto': 'Entregas atrasadas',
              'restricciones': 'Mantener la atención', 'recursos': 'Dos computadores',
              'presupuesto': 'Por definir'}
    # Apertura/cierre nativo mediante teclado, sin desmontar campos.
    optional = page.locator('#optional-context summary')
    optional.focus()
    page.keyboard.press('Enter')
    expect(page.locator('#context-recursos')).to_be_visible()
    for key, value in values.items():
        page.locator('#context-' + key).fill(value)
    optional.focus()
    page.keyboard.press('Enter')
    expect(page.locator('#context-recursos')).to_be_hidden()
    page.locator('#analyze-context').click()
    expect(page.locator('#messages li')).to_have_count(2)
    expect(page.locator('#candidate-section')).to_be_visible()
    # Aceptación explícita del reemplazo; sigue pendiente de guardar y confirmar.
    expect(page.get_by_role('button', name='Aceptar propuesta')).to_be_enabled()
    for key, value in values.items():
        expect(page.locator('#context-' + key)).to_have_value(value)
    optional.click()
    for width in (320, 390, 768, 1280):
        page.set_viewport_size({'width': width, 'height': 900})
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.once('dialog', lambda dialog: dialog.accept())
    page.get_by_role('button', name='Aceptar propuesta').click()
    expect(page.locator('#context-problema')).to_have_value('Casos perdidos')
    page.locator('#context-problema').fill('Casos perdidos, corregido por cliente')
    page.locator('#save-context').click()
    expect(page.locator('#context-version')).to_contain_text('Versión 2')
    expect(page.locator('#context-version')).to_contain_text('Pendiente de confirmación')
    expect(page.locator('#submit-request')).to_be_disabled()
    # El botón de guardar está fuera del formulario y conserva su asociación nativa.
    page.reload()
    expect(page.locator('#context-problema')).to_have_value('Casos perdidos, corregido por cliente')
    page.locator('#confirm-check').check()
    page.locator('#confirm-context').click()
    expect(page.locator('#submit-request')).to_be_enabled()
    page.locator('#submit-request').click()
    expect(page.locator('#request-state')).to_contain_text('RECIBIDA')
    page.reload()
    expect(page.locator('#read-only-note')).to_be_visible()
    expect(page.locator('#chat-form')).to_be_hidden()
    expect(page.locator('#context-form')).to_be_hidden()
    expect(page.locator('#messages li')).to_have_count(2)
    page.set_viewport_size({'width': 390, 'height': 844})
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.keyboard.press('Tab')
    assert page.evaluate('document.activeElement !== document.body')
