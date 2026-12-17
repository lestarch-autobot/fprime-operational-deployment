//! End of a pass, radio first: closes the downlink, stops the catalog downlink, freezes CFDP, then flushes the
//! downlink queues. Run by the pass scheduler (`seqScheduler`) shortly before the end of the pass.
//!
//! The file in flight is cut: `STOP_XMIT_CATALOG` leaves it with CFDP, the freeze stops its timers, and
//! `pass_start` thaws CFDP to finish it at the next pass. The flush returns the queued file buffers to CFDP
//! and discards the queued realtime packets. `ComQueue` cannot be held empty: packets queue again at once.

#![no_std]
#![no_main]

use operational_sequences::*;

#[fprime_main]
pub fn main() {
    // Every step runs even when one before it fails: a link left open sends into the void
    set_fail_mode(FailMode::Permissive);

    let results = [
        Operational.comStub.SET_LINK(Dict::Operational::LinkState::CLOSED),
        DataProducts.dpCat.STOP_XMIT_CATALOG(),
        FileHandlingCfdp.cfdpManager.SetChannelFlow(0, Dict::Svc::Ccsds::Cfdp::Flow::FROZEN),
        FileHandlingCfdp.cfdpManager.SetChannelFlow(1, Dict::Svc::Ccsds::Cfdp::Flow::FROZEN),
        ComCcsds.comQueue.FLUSH_ALL_QUEUES(),
    ];
    if results.iter().any(|result| *result != CmdResponse::Ok) {
        panic!("pass_end: a command failed");
    }
}
