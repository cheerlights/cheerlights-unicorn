"""The computer side: the setup helpers, firmware selection, and reading the board's info."""

import hashlib
import itertools
from pathlib import Path

import pytest

from cheerlights_unicorn import board, firmware, wizard

# --- secrets.py


@pytest.mark.parametrize(
    "ssid, password",
    [("home-network", "plain"), ('Café "Wi-Fi"', 'it\'s\\a "test"'), ("x", "")]
    + [("net", "".join(p)) for p in itertools.islice(itertools.permutations("'\"\\#\n"), 5)],
)
def test_secrets_file_reads_back_exactly(ssid, password):
    ns = {}
    exec(wizard.secrets_file(ssid, password).decode(), ns)  # the board reads it as Python the same way
    assert ns["WIFI_SSID"] == ssid
    assert ns["WIFI_PASSWORD"] == password


# --- firmware

RELEASE = firmware.Release(
    tag="v1.29.0",
    published="2026-08-29",
    url="",
    assets=[
        {"name": "pico_w_galactic-v1.29.0-micropython-with-filesystem.uf2", "digest": "sha256:aa"},
        {"name": "pico_w_galactic-v1.29.0-micropython.uf2", "digest": "sha256:bb", "browser_download_url": "u"},
        {"name": "pico2_w_galactic-v1.29.0-micropython.uf2", "digest": "sha256:cc"},
        {"name": "pico_w_stellar-v1.29.0-micropython.uf2", "digest": "sha256:dd"},
    ],
)


def test_picks_the_plain_firmware_for_this_board():
    assert RELEASE.asset_for("pico_w_galactic")["digest"] == "sha256:bb"
    assert RELEASE.asset_for("pico2_w_galactic")["digest"] == "sha256:cc"
    with pytest.raises(firmware.FirmwareError):
        RELEASE.asset_for("pico_w_cosmic")


@pytest.mark.parametrize(
    "board_date, outdated",
    [
        (None, True),
        ("2022-10-19", True),
        ("2026-08-20", True),
        ("2026-08-26", False),
        ("2026-08-29", False),
        ("2026-10-01", False),
    ],
)
def test_is_outdated(board_date, outdated):
    assert firmware.is_outdated(board_date, RELEASE) is outdated


def test_check_digest():
    data = b"firmware"
    good = "sha256:" + hashlib.sha256(data).hexdigest()
    firmware.check_digest(data, good)
    firmware.check_digest(data, good.upper().replace("SHA256", "sha256"))
    with pytest.raises(firmware.FirmwareError, match="does not match"):
        firmware.check_digest(data + b"!", good)
    with pytest.raises(firmware.FirmwareError, match="no checksum"):
        firmware.check_digest(data, None)


def test_download_checks_and_caches(tmp_path, monkeypatch):
    data = b"\x00uf2 image"
    asset = {"name": "x.uf2", "digest": "sha256:" + hashlib.sha256(data).hexdigest(), "browser_download_url": "u"}
    calls = []
    monkeypatch.setattr(firmware, "_get", lambda url: calls.append(url) or data)
    path = firmware.download(asset, tmp_path)
    assert path.read_bytes() == data
    firmware.download(asset, tmp_path)
    assert len(calls) == 1  # the second time comes from the cache
    path.write_bytes(b"corrupt")
    firmware.download(asset, tmp_path)
    assert len(calls) == 2 and path.read_bytes() == data  # a bad cached copy is fetched again


def test_download_refuses_a_bad_file(tmp_path, monkeypatch):
    monkeypatch.setattr(firmware, "_get", lambda url: b"tampered")
    asset = {"name": "x.uf2", "digest": "sha256:" + "0" * 64, "browser_download_url": "u"}
    with pytest.raises(firmware.FirmwareError):
        firmware.download(asset, tmp_path)
    assert not (tmp_path / "x.uf2").exists()


def test_boot_drives(tmp_path):
    rp2040, rp2350, other, empty = (tmp_path / n for n in ("a", "b", "c", "d"))
    for d in (rp2040, rp2350, other, empty):
        d.mkdir()
    (rp2040 / "INFO_UF2.TXT").write_text("UF2 Bootloader v3.0\nModel: Raspberry Pi RP2\nBoard-ID: RPI-RP2\n")
    (rp2350 / "INFO_UF2.TXT").write_text("UF2 Bootloader v1.0\nModel: Raspberry Pi RP2350\nBoard-ID: RP2350\n")
    (other / "INFO_UF2.TXT").write_text("Board-ID: SAMD21\n")
    assert firmware.boot_drives([rp2040, rp2350, other, empty]) == [rp2040, rp2350]


# --- the board's info

OLD = (
    None,
    "Raspberry Pi Pico W with RP2040",
    "1.19.1",
    "9dfabcd on 2022-10-19 (GNU 9.2.1 MinSizeRel)",
    1,
    1,
    ["fire.py", "main.py"],
    False,
)
NEW = ("RPI_PICO_W", "Raspberry Pi Pico W (Galactic Unicorn) with RP2040", "1.29.0", "x on 2026-08-29 (GNU 14)", 1, 1)


def test_parse_info_2022_firmware():
    info = board.parse_info(repr(OLD))
    assert info.name == "Galactic Unicorn (Pico W)"
    assert info.firmware_date == "2022-10-19"
    assert info.firmware_build == "pico_w_galactic"
    assert info.ready and not info.has_program


def test_has_program_needs_our_main():
    files = list(board.PROGRAM_FILES)
    assert board.parse_info(repr((*NEW, files, True))).has_program
    assert not board.parse_info(repr((*NEW, files, False))).has_program  # someone else's main.py
    assert not board.parse_info(repr((*NEW, files[1:], True))).has_program


def test_a_board_from_an_earlier_version_has_our_program():
    files = [f for f in board.PROGRAM_FILES if f != "watch.py"]
    assert board.parse_info(repr((*NEW, files, True))).has_program


def test_pico_2_w_gets_its_own_firmware():
    info = board.parse_info(repr(("RPI_PICO2_W", "Raspberry Pi Pico 2 W with RP2350", *NEW[2:], [], False)))
    assert info.firmware_build == "pico2_w_galactic"


def test_refuses_a_plasma_board():
    info = board.parse_info(
        repr(("plasma_stick_2040_w", "Plasma Stick 2040 W with RP2040", "1.27.0", "", 0, 1, [], False))
    )
    with pytest.raises(wizard.Stop, match="Plasma"):
        wizard.check_board(info)


def test_asks_before_flashing_an_unknown_board(monkeypatch):
    info = board.parse_info(repr((None, "Raspberry Pi Pico W with RP2040", "1.27.0", "", 0, 1, [], False)))
    monkeypatch.setattr(wizard.Confirm, "ask", lambda *a, **k: False)
    with pytest.raises(wizard.Stop):
        wizard.check_board(info)


def test_every_board_file_is_installed():
    files = board.program_files()
    folder = Path(board.__file__).parent / "device"
    assert set(files) == {p.name for p in folder.glob("*.py")}
    assert board.OURS in files["main.py"][:400]
    assert board.PROGRAM_FILES[-1] == "main.py"


# --- updating the firmware


@pytest.mark.parametrize("wiped", [True, False])
def test_wifi_settings_survive_an_update(monkeypatch, tmp_path, wiped):
    files = {"secrets.py": b"old wifi", "config.json": b"{}", "main.py": b"x"}

    class FakeBoard:
        def __init__(self, port):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def read(self, name):
            return files.get(name)

        def write(self, name, data):
            files[name] = data

        def bootloader(self):
            drives.append(tmp_path)

    drives = []

    def flash(uf2, drive):
        if wiped:
            files.clear()

    monkeypatch.setattr(wizard, "Board", FakeBoard)
    monkeypatch.setattr(wizard.firmware, "download", lambda asset, cache: tmp_path / "fw.uf2")
    monkeypatch.setattr(wizard.firmware, "boot_drives", lambda: list(drives))
    monkeypatch.setattr(wizard.firmware, "flash", flash)
    monkeypatch.setattr(wizard.boards, "wait_for_port", lambda seconds: "COM9")
    monkeypatch.setattr(wizard.time, "sleep", lambda s: None)
    assert wizard.update_firmware("COM9", "pico_w_galactic", RELEASE) == "COM9"
    assert files["secrets.py"] == b"old wifi" and files["config.json"] == b"{}"
    assert ("main.py" in files) is not wiped


# --- what the terminal shows


@pytest.mark.parametrize(
    "rssi, word",
    [
        (-40, "strong"),
        (-60, "strong"),
        (-61, "good"),
        (-70, "good"),
        (-71, "fair"),
        (-80, "fair"),
        (-81, "weak"),
        (-100, "weak"),
    ],
)
def test_signal_word(rssi, word):
    assert wizard.signal_word(rssi) == f"{word} signal"


def test_host_text_is_ascii():
    # Consolas, Lucida Console and Courier New, the Windows console fonts, lack many symbols
    # (the block-element signal bars showed as boxes), so the computer side prints plain ASCII.
    import cheerlights_unicorn

    package = Path(cheerlights_unicorn.__file__).parent
    for path in package.glob("*.py"):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            assert line.isascii(), f"{path.name}:{n} has a character the Windows console fonts may not have"


class _Stdin:
    def __init__(self, tty):
        self.tty = tty

    def isatty(self):
        return self.tty


@pytest.mark.parametrize(
    "platform, tty, hides",
    [("win32", True, True), ("win32", False, False), ("linux", False, True), ("darwin", True, True)],
)
def test_can_hide_typing(monkeypatch, platform, tty, hides):
    # Git Bash's own window gives Python a pipe, not a console; getpass then waits forever on Windows.
    monkeypatch.setattr(wizard.sys, "platform", platform)
    monkeypatch.setattr(wizard.sys, "stdin", _Stdin(tty))
    assert wizard.can_hide_typing() is hides
    if not hides:
        with pytest.raises(wizard.Stop, match="cannot hide a password"):
            wizard.check_hidden_typing()


# --- the wifi command


def test_watch_reports_a_lost_port(monkeypatch):
    def broken(*args, **kwargs):
        raise board.serial.SerialException("Cannot configure port, something went wrong.")

    monkeypatch.setattr(board.serial, "Serial", broken)
    with pytest.raises(board.BoardError, match="lost the board on COM13.*plug it back in"):
        board.watch("COM13", 1, lambda line: False, restart=True)


@pytest.mark.parametrize("has_program", [True, False])
def test_wifi_watches_only_our_program(monkeypatch, has_program):
    class FakeBoard:
        def __init__(self, port):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def info(self):
            files = list(board.PROGRAM_FILES) if has_program else ["main.py"]
            return board.Info(None, "Pico W", "1.19.1", None, True, True, files, has_program)

    watched = []
    monkeypatch.setattr(wizard, "Board", FakeBoard)
    monkeypatch.setattr(wizard, "setup_wifi", lambda b, ask_keep: None)
    monkeypatch.setattr(wizard, "run_and_watch", lambda port, seconds: watched.append(port))
    wizard.wifi("COM13")
    assert watched == (["COM13"] if has_program else [])


def test_spinner_is_ascii():
    from rich.spinner import SPINNERS

    assert "".join(SPINNERS[wizard.SPINNER]["frames"]).isascii()
    assert wizard.working("Testing...").renderable.name == wizard.SPINNER
