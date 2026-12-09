import json
import logging

import pytest
from pydantic import ValidationError

from app.core.config import load_settings
from app.core.logging import JsonFormatter


def test_configuration_defaults(monkeypatch):
    monkeypatch.delenv('RESEARCHMIND_ENV', raising=False)
    monkeypatch.delenv('RESEARCHMIND_LOG_LEVEL', raising=False)
    assert load_settings().environment == 'local'
    assert load_settings().log_level == 'INFO'


@pytest.mark.parametrize('key,value', [('RESEARCHMIND_ENV', 'invalid'),
                                      ('RESEARCHMIND_LOG_LEVEL', 'invalid')])
def test_invalid_configuration(monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(ValidationError):
        load_settings()


def test_json_log_allowlist():
    record = logging.LogRecord('test', logging.INFO, '', 0, 'request_completed', (), None)
    record.request_id = 'example'
    record.status_code = 200
    record.duration_ms = 1.5
    record.private_content = 'never include this'
    data = json.loads(JsonFormatter().format(record))
    assert data['request_id'] == 'example'
    assert data['status_code'] == 200
    assert 'private_content' not in data
    assert 'never include this' not in json.dumps(data)
