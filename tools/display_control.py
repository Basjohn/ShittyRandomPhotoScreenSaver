"""Display scale and console display power for the D10 rehearsal (lead only, Windows).

DISRUPTIVE (operator, 29 Nov): it changes a real display's scale and turns every display off. Use it very sparingly,
only with the operator's yes on the day, one combined round at most, never in a test, recipe or agent run. A sleep
can drop a display out of Windows' topology (the LG TV left and rejoined about 10 s later on 29 Nov).

``lose`` takes that display alone out of the desktop for a few seconds and puts the exact configuration back, as its
power button does over DisplayPort; the other displays stay lit and where they are. Nothing is saved, so a sign-out or
Win+P restores it too. ``check`` asks Windows whether it would accept both steps and changes nothing. ``lose-swap`` is the
return Windows sometimes makes at a wake (R-300): the same picture, with the two displays' device names (``DISPLAY1``,
``DISPLAY2``) exchanged; done twice, they are back.

Usage: python tools/display_control.py get|set <percent>|off|on|check|lose <seconds>|lose-swap <seconds>
(the display named "LG TV")
"""
import ctypes
import ctypes.wintypes as w
import sys
import time

u32 = ctypes.windll.user32
SCALES = [100, 125, 150, 175, 200, 225, 250, 300, 350, 400, 450, 500]


class LUID(ctypes.Structure):
    _fields_ = [("Low", w.DWORD), ("High", w.LONG)]


class SRC(ctypes.Structure):
    _fields_ = [("adapterId", LUID), ("id", ctypes.c_uint32), ("modeInfoIdx", ctypes.c_uint32), ("statusFlags", ctypes.c_uint32)]


class TGT(ctypes.Structure):
    _fields_ = [("adapterId", LUID), ("id", ctypes.c_uint32), ("modeInfoIdx", ctypes.c_uint32), ("tech", ctypes.c_uint32),
                ("rot", ctypes.c_uint32), ("scal", ctypes.c_uint32), ("rn", ctypes.c_uint32), ("rd", ctypes.c_uint32),
                ("slo", ctypes.c_uint32), ("avail", w.BOOL), ("statusFlags", ctypes.c_uint32)]


class PATH(ctypes.Structure):
    _fields_ = [("src", SRC), ("tgt", TGT), ("flags", ctypes.c_uint32)]


class MODE(ctypes.Structure):
    _fields_ = [("raw", ctypes.c_byte * 64)]


class HDR(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int32), ("size", ctypes.c_uint32), ("adapterId", LUID), ("id", ctypes.c_uint32)]


class TNAME(ctypes.Structure):
    _fields_ = [("h", HDR), ("flags", ctypes.c_uint32), ("tech", ctypes.c_uint32), ("m", ctypes.c_uint16),
                ("p", ctypes.c_uint16), ("ci", ctypes.c_uint32), ("name", ctypes.c_wchar * 64), ("path", ctypes.c_wchar * 128)]


class GETDPI(ctypes.Structure):
    _fields_ = [("h", HDR), ("minRel", ctypes.c_int32), ("curRel", ctypes.c_int32), ("maxRel", ctypes.c_int32)]


class SETDPI(ctypes.Structure):
    _fields_ = [("h", HDR), ("rel", ctypes.c_int32)]


def configuration():
    """The active paths and their modes, as Windows has them now."""
    np_, nm = ctypes.c_uint32(), ctypes.c_uint32()
    assert u32.GetDisplayConfigBufferSizes(2, ctypes.byref(np_), ctypes.byref(nm)) == 0
    paths, modes = (PATH * np_.value)(), (MODE * nm.value)()
    assert u32.QueryDisplayConfig(2, ctypes.byref(np_), paths, ctypes.byref(nm), modes, None) == 0
    return paths, modes, np_.value, nm.value


def find(name="LG TV", paths=None):
    if paths is None:
        paths, _modes, count, _ = configuration()
        paths = paths[:count]
    for p in paths:
        t = TNAME(); t.h.type, t.h.size, t.h.adapterId, t.h.id = 2, ctypes.sizeof(TNAME), p.tgt.adapterId, p.tgt.id
        if u32.DisplayConfigGetDeviceInfo(ctypes.byref(t)) == 0 and t.name == name:
            return p
    raise SystemExit(f"no display named {name}")


def get_scale(p):
    g = GETDPI(); g.h.type, g.h.size, g.h.adapterId, g.h.id = -3, ctypes.sizeof(GETDPI), p.src.adapterId, p.src.id
    assert u32.DisplayConfigGetDeviceInfo(ctypes.byref(g)) == 0
    rec = abs(g.minRel)
    return SCALES[rec + g.curRel], rec


def set_scale(p, percent):
    _, rec = get_scale(p)
    s = SETDPI(); s.h.type, s.h.size, s.h.adapterId, s.h.id = -4, ctypes.sizeof(SETDPI), p.src.adapterId, p.src.id
    s.rel = SCALES.index(percent) - rec
    assert u32.DisplayConfigSetDeviceInfo(ctypes.byref(s)) == 0


SDC_SUPPLIED, SDC_VALIDATE, SDC_APPLY, SDC_ALLOW_CHANGES, SDC_DATABASE_CURRENT = 0x20, 0x40, 0x80, 0x400, 0xF
PATH_ACTIVE, NO_MODE = 0x1, 0xFFFFFFFF


def exchange_names(paths, modes, count, mode_count):
    """The same configuration with the two displays' source ids, so their ``DISPLAYn`` names, exchanged, in place."""
    if count != 2:
        raise SystemExit("the names are exchanged between exactly two displays")
    first, second = paths[0].src.id, paths[1].src.id
    other = {first: second, second: first}
    for index in range(mode_count):
        kind, ident = (ctypes.c_uint32.from_buffer(modes[index], offset) for offset in (0, 4))
        if kind.value == 1 and ident.value in other:        # DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE
            ident.value = other[ident.value]
    paths[0].src.id, paths[1].src.id = second, first


def lose(seconds, *, only_check=False, swap=False):
    """The display out of the desktop for ``seconds``, then the configuration read before, back as it was (``swap``: but
    for the two device names)."""
    paths, modes, count, mode_count = configuration()
    if count < 2:
        raise SystemExit("it is the only display")
    without = (PATH * count).from_buffer_copy(paths)
    gone = find(paths=without[:count])
    index = next(i for i in range(count) if (without[i].tgt.id, without[i].tgt.adapterId.Low)
                 == (gone.tgt.id, gone.tgt.adapterId.Low))
    without[index].flags &= ~PATH_ACTIVE
    without[index].src.modeInfoIdx = without[index].tgt.modeInfoIdx = NO_MODE

    modes_without = (MODE * mode_count).from_buffer_copy(modes)
    if swap:
        exchange_names(paths, modes, count, mode_count)

    def configure(which, action):
        mode = modes_without if which is without else modes
        return u32.SetDisplayConfig(count, which, mode_count, mode, SDC_SUPPLIED | SDC_ALLOW_CHANGES | action)

    checked = configure(without, SDC_VALIDATE), configure(paths, SDC_VALIDATE)
    print("Windows accepts: without it", checked[0] == 0, "| back", checked[1] == 0, checked, flush=True)
    if only_check or any(checked):
        return not any(checked)
    try:
        print(time.strftime("%H:%M:%S"), "out", configure(without, SDC_APPLY), flush=True)
        time.sleep(seconds)
    finally:
        back = configure(paths, SDC_APPLY)
        if back:
            back = u32.SetDisplayConfig(0, None, 0, None, SDC_APPLY | SDC_DATABASE_CURRENT)
        print(time.strftime("%H:%M:%S"), "back", back, flush=True)
    return back == 0


def monitors(on):
    HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER = 0xFFFF, 0x0112, 0xF170
    u32.PostMessageW(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, -1 if on else 2)
    if on:
        ctypes.windll.kernel32.SetThreadExecutionState(0x00000002)  # ES_DISPLAY_REQUIRED
        u32.mouse_event(0x0001, 0, 0, 0, 0)  # a zero relative move: wakes without moving the cursor


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "get":
        print(get_scale(find())[0])
    elif cmd == "set":
        set_scale(find(), int(sys.argv[2])); print(get_scale(find())[0])
    elif cmd == "off":
        monitors(False)
    elif cmd == "on":
        monitors(True)
    elif cmd in ("check", "lose", "lose-swap"):
        raise SystemExit(0 if lose(min(30.0, float((sys.argv[2:] or ["8"])[0])), only_check=cmd == "check",
                                   swap=cmd == "lose-swap") else 1)
