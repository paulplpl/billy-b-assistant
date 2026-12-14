"""Pure BCM pin resolution for the built-in motor, button and status LED.

No hardware imports or GPIO claims. External pinmux/resource ownership must be
verified on the device; GPIO_RESERVED_PINS records explicitly reserved BCM pins.
"""
from dataclasses import dataclass
import re


OVERRIDE_KEYS = ('MOTOR_HEAD_PIN', 'MOTOR_MOUTH_PIN', 'MOTOR_TAIL_PIN', 'BUTTON_PIN')
GPIO_KEYS = set(OVERRIDE_KEYS) | {'GPIO_RESERVED_PINS', 'BILLY_DEVICE'}


@dataclass(frozen=True)
class GPIOLayout:
    head: int
    mouth: int
    tail: int
    button: int
    mate1: int | None = None
    mate2: int | None = None
    mate3: int | None = None


def _header_pin(value, name):
    # BCM0/1 are normally reserved for HAT identification; 28+ are not on J8.
    if not re.fullmatch(r'[0-9]+', str(value).strip()):
        raise ValueError(f'{name} must be a BCM integer in 2..27')
    pin = int(value)
    if not 2 <= pin <= 27:
        raise ValueError(f'{name} must be a BCM integer in 2..27')
    return pin


def resolve_gpio(values, *, default_device='fish'):
    """Resolve profiles and explicit overrides; reject active resource collisions."""
    profile = str(values.get('BILLY_PINS', 'new')).strip().lower()
    model = str(values.get('BILLY_MODEL', 'modern')).strip().lower()
    if profile not in {'new', 'legacy'} or model not in {'modern', 'classic'}:
        raise ValueError('Invalid BILLY_PINS or BILLY_MODEL')
    if profile == 'legacy':
        defaults = (13, 12, 19 if model == 'classic' else 6, 27)
        mates = (5, 6, 26) if model == 'classic' else (5, None, None)
    else:
        defaults = (22, 17, 27, 24)
        mates = (None, None, None)

    pins = [
        _header_pin(values[key], key) if key in values else default
        for key, default in zip(OVERRIDE_KEYS, defaults)
    ]
    layout = GPIOLayout(*pins, *mates)
    device = str(values.get('BILLY_DEVICE', '')).strip() or default_device
    motors = str(values.get('MOTORS_ENABLED', 'auto')).strip().lower()
    if motors in {'true', '1', 'yes', 'on'}:
        enabled = True
    elif motors in {'false', '0', 'no', 'off'}:
        enabled = False
    elif motors == 'auto':
        enabled = device.lower() == 'fish'
    else:
        raise ValueError('Invalid MOTORS_ENABLED')

    used = {}

    def claim(pin, name):
        if pin is None:
            return
        if pin in used:
            raise ValueError(f'GPIO conflict: {name} and {used[pin]} use BCM{pin}')
        used[pin] = name

    reserved = str(values.get('GPIO_RESERVED_PINS', '')).strip()
    if reserved:
        for value in reserved.split(','):
            claim(_header_pin(value, 'GPIO_RESERVED_PINS'), 'GPIO_RESERVED_PINS')
    claim(layout.button, 'BUTTON_PIN')
    if enabled:
        for name, pin in zip(
            (*OVERRIDE_KEYS[:3], 'legacy mate 1', 'legacy mate 2', 'legacy mate 3'),
            (layout.head, layout.mouth, layout.tail, *mates),
        ):
            claim(pin, name)
    led_enabled = str(values.get('STATUS_LED_ENABLED', 'false')).lower() == 'true'
    if led_enabled and float(values.get('STATUS_LED_BRIGHTNESS', '0.2')) > 0:
        # Keep the upstream LED's supported range; it may be on another header.
        pin = int(values.get('STATUS_LED_PIN', '18'))
        if not 0 <= pin <= 53:
            raise ValueError('Invalid STATUS_LED_PIN')
        claim(pin, 'STATUS_LED_PIN')
    return layout
