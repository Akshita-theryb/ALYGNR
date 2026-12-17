from app.core.config import BASE_DIR, Settings, settings
from tests.constants import TEST_ENV


def env_sample_keys() -> set[str]:
    lines = (BASE_DIR / ".env.sample").read_text(encoding="utf-8").splitlines()
    return {line.split("=", 1)[0].strip() for line in lines if "=" in line}


def test_every_setting_has_a_test_value():
    assert set(Settings.model_fields) == set(TEST_ENV)


def test_every_setting_in_the_sample_exists():
    assert env_sample_keys() <= set(Settings.model_fields)


def test_tests_use_the_test_values_not_the_developers_env():
    """Only names are compared in the message, so a real secret is never printed."""
    different = [
        name
        for name, value in TEST_ENV.items()
        if str(getattr(settings, name)).lower() != value.lower()
    ]
    assert different == []
