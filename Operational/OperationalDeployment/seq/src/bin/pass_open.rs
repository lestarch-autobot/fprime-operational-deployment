//! Start of the morning pass: opens the downlink. No stored data is sent; the pass is for the upload of the next
//! days' rows and for direct commanding. Run by the pass scheduler (`seqScheduler`).

#![no_std]
#![no_main]

use operational_sequences::*;

#[fprime_main]
pub fn main() {
    set_fail_mode(FailMode::Checked);

    Operational.comStub.SET_LINK(Dict::Operational::LinkState::OPEN);
    // pass_end froze CFDP; a file it cut is finished from here, and an uplinked file needs the timers
    FileHandlingCfdp.cfdpManager.SetChannelFlow(0, Dict::Svc::Ccsds::Cfdp::Flow::NOT_FROZEN);
    FileHandlingCfdp.cfdpManager.SetChannelFlow(1, Dict::Svc::Ccsds::Cfdp::Flow::NOT_FROZEN);
    message(EventSeverity::ActivityHigh, "pass_open: link open");
}
