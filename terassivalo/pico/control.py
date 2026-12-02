"""Pure control logic, compatible with CPython and MicroPython."""
DEFAULTS = {"mode": "auto", "enabled": False, "brightness": 75, "threshold": 50}

def validate(settings):
    if not isinstance(settings, dict) or set(settings) != set(DEFAULTS):
        raise ValueError("Invalid settings fields")
    if settings["mode"] not in ("auto", "manual") or type(settings["enabled"]) is not bool:
        raise ValueError("Invalid mode or enabled")
    for key, lo, hi in (("brightness", 0, 100), ("threshold", 5, 2000)):
        if type(settings[key]) is not int or not lo <= settings[key] <= hi:
            raise ValueError("Invalid " + key)
    return dict(settings)

def output(lux, settings, active=False):
    """Returns (PWM percent, hysteresis state). Manual bypasses the light sensor."""
    if settings["mode"] == "manual":
        return (settings["brightness"] if settings["enabled"] else 0), False
    if lux is None:
        return 0, False
    threshold = settings["threshold"]
    # 10% hysteresis, at least 2 lx. Keeps LED from flickering at threshold.
    margin = max(2, threshold * 0.1)
    if active and lux >= threshold + margin:
        active = False
    elif not active and lux < threshold:
        active = True
    if not active:
        return 0, False
    # Linear adaptive dimming, 20% minimum of the selected maximum while active.
    factor = max(0.2, min(1.0, 1.0 - lux / threshold))
    return round(settings["brightness"] * factor), True
