"""Data product files (.fdp) on the ground: check, decode, and extract the JPEG of a camera product.

Assumes the default F Prime type configuration of the deployment: FwPacketDescriptorType U16, FwDpIdType and
FwDpPriorityType U32, FwSizeStoreType U64, time base U16, time context U8, 32 bytes of user data, CRC-32 hashes.
"""

from __future__ import annotations

import dataclasses
import struct
import subprocess
import zlib
from pathlib import Path

# descriptor, id, priority, time (base, context, s, us), processing types, user data, state, data size
HEADER = struct.Struct(">HIIHBIIB32sBQ")
HASH = struct.Struct(">I")
RECORD_ID = struct.Struct(">I")
IMAGE_INFO = struct.Struct(
    ">IIBIf"
)  # width, height, quality, exposure time, analog gain
COUNT = struct.Struct(">Q")
PACKET_DESCRIPTOR_DP = 5  # ComCfg.Apid.FW_PACKET_DP
PROC_TYPE_ZLIB_DEFLATE = 0x01  # Fw.DpCfg.ProcType.PROC_TYPE_ZLIB_DEFLATE


class ProductError(Exception):
    """The file is not a well-formed data product."""


@dataclasses.dataclass
class Product:
    container_id: int
    priority: int
    seconds: int
    microseconds: int
    proc_types: int
    data: (
        bytes  # as stored: compressed when proc_types requests it and DpCompression ran
    )

    @property
    def compressed(self) -> bool:
        return bool(self.proc_types & PROC_TYPE_ZLIB_DEFLATE)


def parse(packet: bytes) -> Product:
    """Check the framing and both hashes of a data product, and return its header fields and data."""
    if len(packet) < HEADER.size + 2 * HASH.size:
        raise ProductError(f"{len(packet)} bytes is shorter than a data product header")
    (
        descriptor,
        container_id,
        priority,
        _,
        _,
        seconds,
        microseconds,
        proc_types,
        _,
        _,
        data_size,
    ) = HEADER.unpack_from(packet)
    if descriptor != PACKET_DESCRIPTOR_DP:
        raise ProductError(
            f"packet descriptor {descriptor}, expected {PACKET_DESCRIPTOR_DP}"
        )
    (header_hash,) = HASH.unpack_from(packet, HEADER.size)
    if header_hash != zlib.crc32(packet[: HEADER.size]):
        raise ProductError("header hash mismatch")
    data_offset = HEADER.size + HASH.size
    if len(packet) != data_offset + data_size + HASH.size:
        raise ProductError(
            f"file is {len(packet)} bytes, header says {data_offset + data_size + HASH.size}"
        )
    data = packet[data_offset : data_offset + data_size]
    (data_hash,) = HASH.unpack_from(packet, data_offset + data_size)
    if data_hash != zlib.crc32(data):
        raise ProductError("data hash mismatch")
    return Product(container_id, priority, seconds, microseconds, proc_types, data)


def extract_jpeg(packet: bytes) -> tuple[bytes, dict]:
    """Return the JPEG and the image information of a camera (RpiCameraManager Image) data product."""
    product = parse(packet)
    data = product.data
    offset = RECORD_ID.size + IMAGE_INFO.size
    if len(data) < offset + RECORD_ID.size + COUNT.size:
        raise ProductError("data is shorter than the records of a camera product")
    (info_id,) = RECORD_ID.unpack_from(data)
    width, height, quality, exposure, gain = IMAGE_INFO.unpack_from(
        data, RECORD_ID.size
    )
    (jpeg_id,) = RECORD_ID.unpack_from(data, offset)
    (count,) = COUNT.unpack_from(data, offset + RECORD_ID.size)
    jpeg = data[offset + RECORD_ID.size + COUNT.size :]
    if jpeg_id != info_id + 1:
        raise ProductError(
            f"record ids {info_id}, {jpeg_id} are not those of a camera product"
        )
    if count != len(jpeg):
        raise ProductError(f"JPEG record holds {count} bytes, {len(jpeg)} follow")
    if jpeg[:2] != b"\xff\xd8" or jpeg[-2:] != b"\xff\xd9":
        raise ProductError("record is not a JPEG")
    info = {
        "container_id": product.container_id,
        "seconds": product.seconds,
        "microseconds": product.microseconds,
        "width": width,
        "height": height,
        "quality": quality,
        "exposure_us": exposure,
        "analog_gain": gain,
        "jpeg_bytes": count,
    }
    return jpeg, info


def decode(path: Path, dictionary: Path, output: Path | None = None) -> Path:
    """Decode a data product to JSON with fprime-dp, which also decompresses it."""
    output = output or path.with_suffix(path.suffix + ".json")
    subprocess.run(
        [
            "fprime-dp",
            "decode",
            "-b",
            str(path),
            "-d",
            str(dictionary),
            "-o",
            str(output),
        ],
        check=True,
    )
    return output
