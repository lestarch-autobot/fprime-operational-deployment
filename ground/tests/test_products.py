import struct
import zlib

import pytest

from fprime_operational_ground import launch, products
from fprime_operational_ground.cli import main


def product(
    data: bytes, proc_types: int = 0, descriptor: int = products.PACKET_DESCRIPTOR_DP
) -> bytes:
    header = products.HEADER.pack(
        descriptor, 0xD1, 7, 1, 0, 100, 200, proc_types, bytes(32), 0, len(data)
    )
    return (
        header
        + struct.pack(">I", zlib.crc32(header))
        + data
        + struct.pack(">I", zlib.crc32(data))
    )


def camera(jpeg: bytes, jpeg_id: int = 11) -> bytes:
    data = struct.pack(">I", 10) + products.IMAGE_INFO.pack(1920, 1080, 90, 5000, 1.5)
    return product(data + struct.pack(">IQ", jpeg_id, len(jpeg)) + jpeg)


def test_parse_reads_header_fields_and_data():
    parsed = products.parse(
        product(b"abc", 0x01)
    )  # Fw.DpCfg.ProcType.PROC_TYPE_ZLIB_DEFLATE
    assert (
        parsed.container_id,
        parsed.priority,
        parsed.seconds,
        parsed.microseconds,
    ) == (0xD1, 7, 100, 200)
    assert parsed.data == b"abc" and parsed.compressed


def test_parse_reports_uncompressed():
    assert not products.parse(product(b"abc")).compressed
    assert not products.parse(
        product(b"abc", 0x06)
    ).compressed  # other processing types


@pytest.mark.parametrize(
    "packet, message",
    [
        (b"short", "shorter"),
        (product(b"abc", descriptor=1), "descriptor"),
        (product(b"abc")[:10] + b"\x55" + product(b"abc")[11:], "header hash"),
        (product(b"abc") + b"x", "file is"),
        (product(b"abc")[:-5] + b"X" + product(b"abc")[-4:], "data hash"),
    ],
)
def test_parse_rejects_malformed_products(packet, message):
    with pytest.raises(products.ProductError, match=message):
        products.parse(packet)


def test_extract_jpeg_returns_image_and_information():
    jpeg = b"\xff\xd8image\xff\xd9"
    image, info = products.extract_jpeg(camera(jpeg))
    assert image == jpeg
    assert (info["width"], info["height"], info["quality"], info["jpeg_bytes"]) == (
        1920,
        1080,
        90,
        len(jpeg),
    )


@pytest.mark.parametrize(
    "packet, message",
    [
        (product(b"abc"), "shorter"),
        (camera(b"\xff\xd8image\xff\xd9", jpeg_id=99), "record ids"),
        (camera(b"not a jpeg"), "not a JPEG"),
        (product(products.parse(camera(b"\xff\xd8i\xff\xd9")).data + b"zz"), "follow"),
    ],
)
def test_extract_jpeg_rejects_other_products(packet, message):
    with pytest.raises(products.ProductError, match=message):
        products.extract_jpeg(packet)


def test_dp_check_writes_jpeg_and_fails_on_a_corrupt_file(tmp_path, capsys):
    good, bad = tmp_path / "good.fdp", tmp_path / "bad.fdp"
    good.write_bytes(camera(b"\xff\xd8image\xff\xd9"))
    bad.write_bytes(camera(b"\xff\xd8image\xff\xd9")[:-1] + b"\x00")
    assert main(["dp-check", "--jpeg", str(good)]) == 0
    assert (tmp_path / "good.jpg").read_bytes() == b"\xff\xd8image\xff\xd9"
    assert main(["dp-check", str(bad)]) == 1
    assert "INVALID: data hash mismatch" in capsys.readouterr().out


def test_emulator_is_placed_between_flight_endpoint_and_bridge(tmp_path):
    command = launch.emulator_command(
        tmp_path / "d.json",
        tmp_path / "l.yml",
        "listen:10.0.0.1:52050",
        52051,
        "127.0.0.1:52100",
        tmp_path,
    )
    assert command[command.index("--flight") + 1] == "listen:10.0.0.1:52050"
    assert command[command.index("--ground") + 1] == "connect:127.0.0.1:52051"
    assert command[command.index("--config") + 1] == str(tmp_path / "l.yml")
    yamcs = launch.yamcs_command(
        tmp_path / "d.json", 52051, tmp_path, ["--yamcs-data-dir", "x"]
    )
    assert yamcs[yamcs.index("--tcp-fast-port") + 1] == "52051"
    assert yamcs[yamcs.index("--tcp-fast-address") + 1] == "127.0.0.1"
    assert yamcs[-2:] == ["--yamcs-data-dir", "x"]
