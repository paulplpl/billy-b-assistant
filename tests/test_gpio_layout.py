import pytest

from billy_runtime.configuration import ConfigError, validate
from billy_runtime.gpio_layout import resolve_gpio


PREFERRED = dict(MOTOR_HEAD_PIN='18', MOTOR_MOUTH_PIN='14',
                 MOTOR_TAIL_PIN='15', BUTTON_PIN='23')


@pytest.mark.parametrize('settings, expected', [
    ({}, (22, 17, 27, 24, None, None, None)),
    ({'BILLY_PINS': 'legacy'}, (13, 12, 6, 27, 5, None, None)),
    ({'BILLY_PINS': 'legacy', 'BILLY_MODEL': 'classic'}, (13, 12, 19, 27, 5, 6, 26)),
    (PREFERRED, (18, 14, 15, 23, None, None, None)),
    ({'MOTOR_HEAD_PIN': '17', 'MOTOR_MOUTH_PIN': '22'}, (17, 22, 27, 24, None, None, None)),
    ({'BUTTON_PIN': '23'}, (22, 17, 27, 23, None, None, None)),
])
def test_gpio_profiles(settings, expected):
    p = resolve_gpio(settings)
    assert (p.head, p.mouth, p.tail, p.button, p.mate1, p.mate2, p.mate3) == expected


@pytest.mark.parametrize('settings', [
    {'MOTOR_HEAD_PIN': '17'},  # existing mouth
    {'BUTTON_PIN': '27'},  # existing tail
    {'BILLY_PINS': 'legacy', 'MOTOR_HEAD_PIN': '5'},  # mate
    {'BILLY_PINS': 'legacy', 'BILLY_MODEL': 'classic', 'BUTTON_PIN': '26'},
    {'MOTOR_HEAD_PIN': '0'},
    {'BUTTON_PIN': '28'},
    {'BUTTON_PIN': ''},
    {'MOTOR_TAIL_PIN': 'not-a-pin'},
    {**PREFERRED, 'STATUS_LED_ENABLED': 'true'},
    {**PREFERRED, 'GPIO_RESERVED_PINS': '14,15'},
])
def test_invalid_layout_rejected(settings):
    with pytest.raises(ValueError):
        resolve_gpio(settings)
    with pytest.raises(ConfigError):
        validate(''.join(f'{k}={v}\n' for k, v in settings.items()))


def test_inactive_resources_and_explicit_button():
    assert resolve_gpio({**PREFERRED, 'STATUS_LED_ENABLED': 'true',
                         'STATUS_LED_BRIGHTNESS': '0'}).button == 23
    assert resolve_gpio({'MOTORS_ENABLED': 'false', 'BUTTON_PIN': '27'}).button == 27
    assert resolve_gpio({'BILLY_DEVICE': 'extension', 'BUTTON_PIN': '27'}).button == 27


def test_preferred_values_survive_config_validation():
    values = validate(''.join(f'{k}={v}\n' for k, v in PREFERRED.items()))
    assert all(values[k] == v for k, v in PREFERRED.items())
