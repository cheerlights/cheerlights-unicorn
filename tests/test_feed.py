"""The board's color and MQTT code, run on a computer."""

import colors
import mqtt
import pytest

# --- colors


@pytest.mark.parametrize(
    "text, rgb",
    [("#800080", (128, 0, 128)), (b"#00FFFF", (0, 255, 255)), (" #ffa500\n", (255, 165, 0))],
)
def test_parse_hex(text, rgb):
    assert colors.parse_hex(text) == rgb
    assert colors.parse_hex(colors.hex_of(rgb)) == rgb


@pytest.mark.parametrize("text", ["purple", "#12345", "#gg0000", "", None, b"\xff\xfe", 42])
def test_parse_hex_refuses(text):
    assert colors.parse_hex(text) is None


# --- mqtt


@pytest.mark.parametrize(
    "n, encoded",
    # the examples in the MQTT 3.1.1 spec, section 2.2.3
    [
        (0, b"\x00"),
        (127, b"\x7f"),
        (128, b"\x80\x01"),
        (16383, b"\xff\x7f"),
        (16384, b"\x80\x80\x01"),
        (2097151, b"\xff\xff\x7f"),
        (2097152, b"\x80\x80\x80\x01"),
    ],
)
def test_remaining_length(n, encoded):
    assert mqtt._length(n) == encoded
    packet = b"\x30" + encoded + bytes(n)
    first, body, rest = mqtt.take_packet(packet)
    assert first == 0x30 and len(body) == n and rest == b""


def test_connect_packet():
    p = mqtt.connect_packet("abc", 75)
    assert p == b"\x10\x0f\x00\x04MQTT\x04\x02\x00\x4b\x00\x03abc"


def test_subscribe_packet():
    p = mqtt.subscribe_packet("cheerlightsRGB")
    assert p == b"\x82\x13\x00\x01\x00\x0echeerlightsRGB\x00"


def test_connack():
    assert mqtt.connack_ok(b"\x20\x02\x00\x00")
    assert not mqtt.connack_ok(b"\x20\x02\x00\x05")  # not authorized
    assert not mqtt.connack_ok(b"")
    assert not mqtt.connack_ok(None)


def publish(topic, payload, retain=False, qos=0, packet_id=7):
    t = topic.encode()
    body = len(t).to_bytes(2, "big") + t + (packet_id.to_bytes(2, "big") if qos else b"") + payload
    return bytes((0x30 | (qos << 1) | int(retain),)) + mqtt._length(len(body)) + body


def test_publish_round_trip():
    buf = publish("cheerlightsRGB", b"#ff0000", retain=True) + publish("cheerlightsRGB", b"#00ff00") + b"\x30"
    first, body, buf = mqtt.take_packet(buf)
    assert mqtt.read_publish(first, body) == ("cheerlightsRGB", b"#ff0000", True)
    first, body, buf = mqtt.take_packet(buf)
    assert mqtt.read_publish(first, body) == ("cheerlightsRGB", b"#00ff00", False)
    assert mqtt.take_packet(buf) is None  # half a packet waits for more


def test_publish_with_qos1_skips_packet_id():
    first, body, _ = mqtt.take_packet(publish("t", b"#0000ff", qos=1))
    assert mqtt.read_publish(first, body) == ("t", b"#0000ff", False)


def test_packet_split_anywhere():
    data = publish("cheerlightsRGB", b"#800080") + b"\xd0\x00"  # a publish, then a ping response
    for cut in range(len(data)):
        buf = data[:cut]
        got = mqtt.take_packet(buf)
        if got is not None:
            assert got[0] == 0x30
        buf = data
        kinds = []
        while (got := mqtt.take_packet(buf)) is not None:
            kinds.append(got[0] >> 4)
            buf = got[2]
        assert kinds == [3, 13]
