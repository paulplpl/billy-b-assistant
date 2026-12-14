# C01-C03 — GPIO configuration initial implementation

Approved preferred connector: physical 4=5V driver supply, 6=driver ground,
8=BCM14 mouth, 10=BCM15 tail, 12=BCM18 head, 14=button ground, 16=BCM23 button.
Existing devices retain their explicit wiring; upstream new and legacy profiles
are unchanged when overrides are absent. All software pin values are BCM.

The pure billy_runtime/gpio_layout.py resolves motor and button overrides, retains
legacy bridge mates and rejects active conflicts with button, motor, mates, LED and
explicit GPIO_RESERVED_PINS. It limits overrides to exposed BCM2–27. The schema
validates saved settings; core.config also resolves the effective environment
before button or motor modules claim pins. The movement scheduler and watchdog
are untouched. The native .env editor is the initial configuration interface;
dedicated UI controls are deferred. Examples are commented out intentionally.

GPIO_RESERVED_PINS is a proposed manual reservation list for other active
hardware; it does not detect live OS pinmux ownership. UART TX/RX and I2S on
BCM14/15/18 and other attached peripherals must be verified and disabled or
reserved as appropriate before real actuation. Do not silently turn off a
peripheral. Full runtime pin ownership, UI/migration/rollback tests and actual
button wiring remain acceptance gates. No physical test performed.

Tests cover both profiles, preferred and swapped wiring, partial overrides,
duplicates, malformed/out-of-range values, legacy mates, inactive motors/LED and
declared reservations. CI execution must be checked before accepting this
implementation. No release or deployment authorized.
