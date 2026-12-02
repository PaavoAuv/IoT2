"""Pico W + BH1750 + low-voltage LED. MicroPython, no external packages."""
import machine, network, time, socket, json, os
from control import DEFAULTS, validate, output
import config

LED = machine.PWM(machine.Pin(15)); LED.freq(1000); LED.duty_u16(0)
i2c = machine.I2C(0, sda=machine.Pin(4), scl=machine.Pin(5), freq=100000)
ADDR = 0x23
wlan = network.WLAN(network.STA_IF); wlan.active(True)
try:
    with open('settings.json') as f:
        settings = validate(json.load(f))
except (OSError, ValueError, TypeError):
    settings = dict(DEFAULTS)

def persist(value):
    try:
        with open('settings.tmp', 'w') as f: json.dump(value, f)
        os.rename('settings.tmp', 'settings.json')
    except OSError as exc:
        print('Settings save failed:', exc)

def read_lux():
    try:
        # One-time high-resolution mode, default measurement time ~120 ms.
        i2c.writeto(ADDR, b'\x01'); i2c.writeto(ADDR, b'\x20')
        time.sleep_ms(200)
        data = i2c.readfrom(ADDR, 2)
        return round(((data[0] << 8) | data[1]) / 1.2, 1)
    except OSError as exc:
        print('BH1750:', exc); return None

def exchange(lux, duty, applied):
    payload = json.dumps({'lux': lux, 'output': duty, 'applied': applied}).encode()
    # Numeric IPv4 avoids DNS delay; HTTP is intentionally LAN-only.
    req = ('POST /api/device HTTP/1.0\r\nHost: %s\r\nX-Device-Token: %s\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n' % (config.SERVER_IP, config.DEVICE_TOKEN, len(payload))).encode() + payload
    s = socket.socket(); s.settimeout(2)
    try:
        s.connect((config.SERVER_IP, config.SERVER_PORT)); s.write(req)
        response = b''
        while True:
            part = s.recv(512)
            if not part: break
            response += part
            if len(response) > 8192: raise ValueError('Response too large')
        header, body = response.split(b'\r\n\r\n', 1)
        if header.split(b' ')[1] != b'200': raise ValueError('HTTP rejected')
        return validate(json.loads(body)['settings'])
    finally:
        s.close()

active = False; last_attempt = time.ticks_add(time.ticks_ms(), -5000)
last_wifi = time.ticks_add(time.ticks_ms(), -20000)
while True:
    lux = read_lux()
    duty, active = output(lux, settings, active)
    LED.duty_u16(round(duty * 65535 / 100))
    now = time.ticks_ms()
    if not wlan.isconnected() and time.ticks_diff(now, last_wifi) >= 20000:
        last_wifi = now
        try: wlan.disconnect(); wlan.connect(config.WIFI_SSID, config.WIFI_PASSWORD)
        except OSError as exc: print('WiFi:', exc)
    if wlan.isconnected() and time.ticks_diff(now, last_attempt) >= 5000:
        last_attempt = now
        try:
            new = exchange(lux, duty, settings)
            if new != settings:
                settings = new; persist(settings)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print('Backend unavailable; local control continues:', exc)
    time.sleep_ms(320)
