//! End of a pass: stops the catalog downlink, waits for the file in flight, then closes the downlink. Run by the
//! pass scheduler (`seqScheduler`) ahead of the end of the pass, so that it completes before the link is lost.

#![no_std]
#![no_main]

use operational_sequences::*;

/// Time given to the file in flight after the catalog is stopped, in microseconds. `STOP_XMIT_CATALOG` returns at
/// once and no telemetry channel reports the catalog idle, so the wait is a fixed time.
const DRAIN_US: u64 = 60 * 1_000_000;

#[fprime_main]
pub fn main() {
    // The link is closed even when the stop fails: a link left open sends into the void
    set_fail_mode(FailMode::Permissive);

    let stop = DataProducts.dpCat.STOP_XMIT_CATALOG();
    rsleep(DRAIN_US);
    let close = Operational.comStub.SET_LINK(Dict::Operational::LinkState::CLOSED);
    if stop != CmdResponse::Ok || close != CmdResponse::Ok {
        panic!("pass_end: a command failed");
    }
}
