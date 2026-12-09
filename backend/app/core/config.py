"""Validated foundation configuration; no implicit secret or dotenv loading."""
import os
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra='forbid')
    environment: Literal['local', 'test', 'production'] = 'local'
    log_level: Literal['DEBUG', 'INFO', 'WARNING', 'ERROR'] = 'INFO'


def load_settings() -> Settings:
    return Settings.model_validate({
        'environment': os.getenv('RESEARCHMIND_ENV', 'local'),
        'log_level': os.getenv('RESEARCHMIND_LOG_LEVEL', 'INFO'),
    })
