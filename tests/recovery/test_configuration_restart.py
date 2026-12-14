"""D-DEP-004: activate saved settings without weakening native health checks."""

import os
import sys
import threading
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import Blueprint, Flask, current_app, jsonify

from billy_runtime import paths
from billy_runtime.configuration import revision
from conftest import definitions


@pytest.fixture
def managed_web(tmp_path, monkeypatch):
    env = tmp_path / '.env'
    env.write_bytes(b'FLASK_PORT=8080\nSILENCE_THRESHOLD=500\n')
    startup = revision(env.read_bytes())
    monkeypatch.setattr(paths, 'INSTALL_ROOT', tmp_path)
    monkeypatch.setenv('BILLY_WORKER_MODE', 'web')
    monkeypatch.setenv('BILLY_APPLIED_REVISION', startup)
    app = Flask('config-restart-test')
    monkeypatch.setitem(sys.modules, 'core', ModuleType('core'))
    monkeypatch.setitem(sys.modules, 'core.providers', SimpleNamespace(
        initialize_providers=lambda: None,
    ))
    monkeypatch.setitem(sys.modules, 'core.profile_manager', SimpleNamespace(
        user_manager=SimpleNamespace(load_default_user=lambda: None),
    ))
    monkeypatch.setitem(sys.modules, 'webconfig.app', SimpleNamespace(
        create_app=lambda: app,
    ))
    normal = definitions(
        'application/webconfig/startup.py', ['normal_app'], {'os': os},
    ).normal_app()
    bp = Blueprint('restart_test', __name__)
    thread = Mock()
    core = Mock()
    both = Mock()
    definitions(
        'application/webconfig/app/routes/misc.py',
        ['_web_restart_required', 'restart_billy_only'],
        {
            'bp': bp, 'os': os, 'current_app': current_app, 'jsonify': jsonify,
            'threading': SimpleNamespace(Thread=thread),
            '_restart_billy_services_in_background': both,
            '_restart_billy_only_in_background': core,
            'device_name': lambda: 'Billy',
        },
    )
    normal.register_blueprint(bp)
    return SimpleNamespace(
        app=normal, client=normal.test_client(), env=env, startup=startup,
        thread=thread, core=core, both=both,
    )


def test_unchanged_configuration_preserves_core_only_restart(managed_web):
    web = managed_web
    response = web.client.post('/restart-billy')
    assert response.status_code == 200
    assert response.json['restart_scope'] == 'core'
    web.thread.assert_called_once_with(target=web.core, daemon=True)
    web.thread.return_value.start.assert_called_once()


@pytest.mark.parametrize('reload_environment', [False, True])
def test_changed_configuration_requests_both_services(managed_web, monkeypatch,
                                                     reload_environment):
    web = managed_web
    web.env.write_bytes(b'FLASK_PORT=8080\nSILENCE_THRESHOLD=600\n')
    changed = revision(web.env.read_bytes())
    if reload_environment:
        # Model the settings-save route's existing in-process env reload.
        monkeypatch.setenv('BILLY_APPLIED_REVISION', changed)
    assert web.app.config['BILLY_STARTUP_CONFIG_REVISION'] == web.startup
    # The endpoint continues to report the actual worker env revision, not a
    # fabricated match with the supervisor's older launch snapshot.
    assert web.client.get('/__runtime_health').json['revision'] == (
        changed if reload_environment else web.startup
    )
    response = web.client.post('/restart-billy')
    assert response.status_code == 200
    assert response.json['restart_scope'] == 'both'
    web.thread.assert_called_once_with(target=web.both, daemon=True)
    web.thread.return_value.start.assert_called_once()


def test_byte_only_edit_requires_new_launch_snapshot(managed_web):
    web = managed_web
    web.env.write_bytes(web.env.read_bytes() + b'# comment\n')
    assert web.client.post('/restart-billy').json['restart_scope'] == 'both'


@pytest.mark.parametrize('failure', ['missing-config', 'missing-startup'])
def test_unverifiable_managed_revision_does_not_queue_restart(managed_web, failure):
    web = managed_web
    if failure == 'missing-config':
        web.env.unlink()
    else:
        web.app.config.pop('BILLY_STARTUP_CONFIG_REVISION')
    response = web.client.post('/restart-billy')
    assert response.status_code == 503
    assert response.json['status'] == 'error'
    web.thread.assert_not_called()


def test_standalone_restart_contract_is_unchanged(managed_web, monkeypatch):
    web = managed_web
    monkeypatch.delenv('BILLY_WORKER_MODE')
    web.env.unlink()
    assert web.client.post('/restart-billy').json['restart_scope'] == 'core'
    web.thread.assert_called_once_with(target=web.core, daemon=True)


def test_both_restart_reuses_native_order_and_lock():
    restart = Mock()
    lock = threading.Lock()
    methods = definitions(
        'application/webconfig/app/routes/misc.py',
        ['_restart_billy_services_in_background'],
        {
            '_service_restart_lock': lock,
            'time': SimpleNamespace(sleep=Mock()),
            'logger': Mock(), '_restart_units': restart,
        },
    )
    methods._restart_billy_services_in_background()
    restart.assert_called_once_with('billy.service', 'billy-webconfig.service')
    assert not lock.locked()
    with lock:
        methods._restart_billy_services_in_background()
    restart.assert_called_once()


def test_disk_revert_after_hot_reload_requires_web_restart(managed_web, monkeypatch):
    web = managed_web
    original = web.env.read_bytes()
    web.env.write_bytes(b'FLASK_PORT=8080\nSILENCE_THRESHOLD=600\n')
    changed = revision(web.env.read_bytes())
    monkeypatch.setenv('BILLY_APPLIED_REVISION', changed)
    web.env.write_bytes(original)
    assert revision(web.env.read_bytes()) == web.startup
    assert web.client.get('/__runtime_health').json['revision'] == changed
    assert web.client.post('/restart-billy').json['restart_scope'] == 'both'
    web.thread.assert_called_once_with(target=web.both, daemon=True)


def test_missing_applied_revision_requests_both_services(managed_web, monkeypatch):
    web = managed_web
    monkeypatch.delenv('BILLY_APPLIED_REVISION')
    assert web.client.post('/restart-billy').json['restart_scope'] == 'both'
    web.thread.assert_called_once_with(target=web.both, daemon=True)
