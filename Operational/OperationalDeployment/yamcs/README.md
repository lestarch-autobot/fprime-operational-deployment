# YAMCS configuration of the run on hardware

A copy of the configuration that ships with fprime-yamcs 0.3.0a2 (`fprime_yamcs/yamcs/src/main/yamcs`),
selected by `yamcs-config-dir` in [`fprime-gds.yml`](../fprime-gds.yml). The native run uses the shipped
configuration.

The only difference is the `CfdpService` of `etc/yamcs.fprime-project.yaml`, set for the link of
[`link/moon.yml`](../link/moon.yml):

| Argument | Shipped (YAMCS default) | Here | Reason |
| --- | --- | --- | --- |
| `sleepBetweenPdus` | 500 ms | 1250 ms | A 512 byte PDU every 1.25 s is about 420 bytes per second in TC frames (394 of file data), under the 500 of the 4 kbit/s uplink |
| `eofAckTimeout` | 5 s | 10 s | The round trip is 2.4 s, and the flight software answers on its next 1 Hz cycle |
| `nakTimeout` | 5 s | 10 s | As above |
| `inactivityTimeout` | 10 s | 30 s | A burst of lost frames and a retransmission must not end a downlink |
| `pendingAfterCompletion` | 10 min | 30 s | `CfdpManager` numbers transactions from 1 again after a restart (deployment issue 10); YAMCS ignores a number it finished within this time, so the first files after a restart failed and the catalog halted. Not covered: a restart within 30 s of a finished file, or during one |

fprime-yamcs has no option for these arguments, hence the copy. When fprime-yamcs is updated, copy its
configuration again and reapply the table.
