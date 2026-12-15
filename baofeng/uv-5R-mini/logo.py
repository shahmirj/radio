"""Experimental, unverified UV-5R Mini startup-image protocol."""

import binascii
from pathlib import Path
import struct
import time


WIDTH = 128
PAYLOAD_HEIGHT = 128
SUPPORTED_HEIGHTS = (PAYLOAD_HEIGHT, 138)
CHUNK_SIZE = 1024
FLASH_ADDRESS = 0x000C0000


def prepare_bitmap(path):
    data = Path(path).read_bytes()
    if len(data) < 54 or data[:2] != b"BM":
        raise ValueError("Expected an uncompressed 24-bit BMP")
    offset = struct.unpack_from("<I", data, 10)[0]
    dib_size = struct.unpack_from("<I", data, 14)[0]
    width, height, planes, depth, compression = struct.unpack_from("<iiHHI", data, 18)
    if (
        dib_size < 40 or offset < 14 + dib_size or width != WIDTH
        or abs(height) not in SUPPORTED_HEIGHTS or planes != 1 or depth != 24 or compression != 0
    ):
        raise ValueError("Expected a 128x128 or 128x138, uncompressed 24-bit BMP")
    stride = (width * 3 + 3) & ~3
    image_height = abs(height)
    if len(data) < offset + stride * image_height:
        raise ValueError("BMP pixel data is incomplete")

    pixels = bytearray()
    top = (image_height - PAYLOAD_HEIGHT) // 2
    for y in range(top, top + PAYLOAD_HEIGHT):
        stored_y = y if height < 0 else image_height - 1 - y
        row = offset + stored_y * stride
        for x in range(WIDTH):
            blue, green, red = data[row + x * 3:row + x * 3 + 3]
            rgb565 = (red >> 3) << 11 | (green >> 2) << 5 | blue >> 3
            pixels.extend(struct.pack("<H", rgb565))
    return bytes(pixels)


def frame(command, index, payload):
    header = struct.pack(">BBHH", 0xA5, command, index, len(payload))
    checksum = binascii.crc_hqx(header[1:] + payload, 0)
    return header + payload + struct.pack(">H", checksum)


def read_exact(connection, count):
    data = connection.read(count)
    if len(data) != count:
        raise ValueError(f"Radio response timed out: received {len(data)} of {count} bytes")
    return data


def exchange(connection, command, index, payload):
    request = frame(command, index, payload)
    if connection.write(request) != len(request):
        raise ValueError("Incomplete serial write")
    header = read_exact(connection, 6)
    if header[0] != 0xA5:
        raise ValueError("Unexpected response frame")
    length = int.from_bytes(header[4:6], "big")
    if length > 4096:
        raise ValueError("Unexpected response length")
    body = read_exact(connection, length + 2)
    expected = binascii.crc_hqx(header[1:] + body[:-2], 0)
    if int.from_bytes(body[-2:], "big") != expected:
        raise ValueError("Response checksum mismatch")
    return header[1], body[:-2]


def flash(port, payload):
    import serial

    if len(payload) != WIDTH * PAYLOAD_HEIGHT * 2:
        raise ValueError("Unexpected image payload length")
    with serial.Serial(
        port=port, baudrate=115200, timeout=2, write_timeout=2,
        rtscts=False, dsrdtr=False,
    ) as connection:
        connection.dtr = True
        connection.rts = True
        connection.reset_input_buffer()
        connection.reset_output_buffer()
        handshake = b"PROGRAMCOLORPROU"
        if connection.write(handshake) != len(handshake):
            raise ValueError("Incomplete serial handshake")
        if read_exact(connection, 1) != b"\x06":
            raise ValueError("Radio rejected the experimental handshake")
        if connection.write(b"D") != 1:
            raise ValueError("Incomplete serial handshake")
        time.sleep(0.1)

        def send(command, index, data):
            response, body = exchange(connection, command, index, data)
            print(f"Response: command=0x{response:02x}, payload={body.hex() or '(empty)'}")

        send(0x02, 0, b"PROGRAM")
        send(0x04, 0x4504, struct.pack("<I", FLASH_ADDRESS) + struct.pack(">H", 1))
        send(0x03, 0, struct.pack("<I", FLASH_ADDRESS))
        for index, start in enumerate(range(0, len(payload), CHUNK_SIZE)):
            send(0x57, index, payload[start:start + CHUNK_SIZE])
            print(f"Sent image block {index + 1}/{len(payload) // CHUNK_SIZE}")
        request = frame(0x06, 0, b"Over")
        if connection.write(request) != len(request):
            raise ValueError("Incomplete completion write")
        connection.flush()
