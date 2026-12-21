"""One YAMCS instance of the deployment: commands, events, telemetry, CFDP and buckets."""

from __future__ import annotations

import contextlib
import io
import time

from yamcs.client import YamcsClient
from yamcs.client.core.exceptions import TimeoutError as YamcsTimeout
from yamcs.client.core.exceptions import YamcsError

# Slowest file data rate an uplink is waited for: half of what YAMCS sends on the 4 kbit/s link of moon.yml
UPLINK_MIN_BYTES_PER_S = 200.0


def uplink_timeout(size: int) -> float:
    """Seconds to wait for the uplink of size bytes: two minutes and the time of the data."""
    return 120.0 + size / UPLINK_MIN_BYTES_PER_S


DEPLOYMENT = "/Operational_OperationalDeployment/"
UPLINK_BUCKET = "fprimeFilesIn"
DOWNLINK_BUCKET = "cfdpDown"
CFDP_SERVICE = "CfdpService"


def command_name(name: str) -> str:
    """YAMCS qualified name of an F Prime command, e.g. CdhCore.cmdDisp.CMD_NO_OP."""
    return name if name.startswith("/") else DEPLOYMENT + name.replace(".", "/")


def parse_argument(text: str):
    """Command argument from the command line: integer, boolean, else string."""
    if text in ("true", "false"):
        return text == "true"
    try:
        return int(text, 0)
    except ValueError:
        return text


class Session:
    def __init__(
        self,
        address: str = "localhost:8090",
        instance: str = "fprime-project",
        processor: str = "realtime",
    ):
        self.client = YamcsClient(address)
        self.instance = instance
        self.processor = self.client.get_processor(instance, processor)
        self.archive = self.client.get_archive(instance)
        self.storage = self.client.get_storage_client()

    def command(self, name: str, **arguments):
        return self.processor.issue_command(command_name(name), args=arguments)

    def events(self, count: int = 15) -> list:
        """The latest events, oldest first."""
        events = list(self.archive.list_events(descending=True, page_size=count))[
            :count
        ]
        return list(reversed(events))

    def telemetry(self, *substrings: str) -> list[tuple[str, object]]:
        """Current value of every channel whose name holds one of the substrings."""
        values = []
        for parameter in self.client.get_mdb(self.instance).list_parameters():
            name = parameter.qualified_name
            if not any(substring in name for substring in substrings):
                continue
            try:
                value = self.processor.get_parameter_value(name, timeout=2)
            except YamcsError:  # a channel without a value yet
                value = None
            values.append(
                (name.replace(DEPLOYMENT, ""), value.eng_value if value else None)
            )
        return values

    def _cfdp(self):
        transfers = self.client.get_file_transfer_client(self.instance)
        return next(
            service
            for service in transfers.list_services()
            if service.name == CFDP_SERVICE
        )

    def uplink(
        self,
        data: bytes,
        destination: str,
        reliable: bool = False,
        timeout: float | None = None,
        cancel_unfinished: bool = False,
    ) -> str:
        """Uplink a file by CFDP and return the transfer state the ground reports.

        Waits up to timeout seconds for the transfer to end, by default uplink_timeout of the size.

        With `cancel_unfinished`, a transfer still under way at the timeout is cancelled.

        Unreliable (class 1) transfers are unacknowledged: COMPLETED only says the ground sent every PDU.
        The flight software rejects a destination outside its receive directory with the event
        cfdpManager.RxDestPathRejected, which is the only evidence of the rejection.
        """
        name = destination.strip("/").replace("/", "_") or "uplink"
        self.storage.upload_object(UPLINK_BUCKET, name, io.BytesIO(data))
        transfer = self._cfdp().upload(
            UPLINK_BUCKET, name, destination, options={"reliable": reliable}
        )
        if timeout is None:
            timeout = uplink_timeout(len(data))
        with contextlib.suppress(
            YamcsTimeout
        ):  # the state says how far the transfer got
            transfer.await_complete(timeout=timeout)
        if cancel_unfinished and transfer.state not in ("COMPLETED", "FAILED", "CANCELLING"):
            with contextlib.suppress(Exception):  # it may have ended meanwhile
                transfer.cancel()
        return transfer.state

    def downlinked(self, substring: str = "") -> list:
        """Objects the flight software has downlinked by CFDP."""
        objects = self.storage.list_objects(DOWNLINK_BUCKET).objects
        return [item for item in objects if substring in item.name]

    def discard(self, name: str) -> None:
        """Remove one downlinked object from the bucket, which holds a limited number of objects."""
        self.storage.remove_object(DOWNLINK_BUCKET, name)

    def fetch(self, name: str, timeout: float = 0.0) -> bytes:
        """Download one downlinked object, waiting up to timeout seconds for it to arrive."""
        deadline = time.monotonic() + timeout
        while True:
            if any(item.name == name for item in self.downlinked()):
                return self.storage.download_object(DOWNLINK_BUCKET, name)
            if time.monotonic() >= deadline:
                raise FileNotFoundError(f"{name} is not in bucket {DOWNLINK_BUCKET}")
            time.sleep(1)
