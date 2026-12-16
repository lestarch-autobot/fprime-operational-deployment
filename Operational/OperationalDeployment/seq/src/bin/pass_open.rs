//! Start of the morning pass: opens the downlink. No stored data is sent; the pass is for the upload of the next
//! days' rows and for direct commanding. Run by the pass scheduler (`seqScheduler`).

#![no_std]
#![no_main]

use operational_sequences::*;

#[fprime_main]
pub fn main() {
    set_fail_mode(FailMode::Checked);

    Operational.comStub.SET_LINK(Dict::Operational::LinkState::OPEN);
    message(EventSeverity::ActivityHigh, "pass_open: link open");
}
