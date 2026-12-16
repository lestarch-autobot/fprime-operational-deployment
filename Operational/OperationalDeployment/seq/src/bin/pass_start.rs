//! Start of a data pass: opens the downlink, then starts the downlink of the data product catalog in priority
//! order. The catalog stays active, so a product written during the pass is sent too. Run by the pass scheduler
//! (`seqScheduler`).

#![no_std]
#![no_main]

use operational_sequences::*;

#[fprime_main]
pub fn main() {
    set_fail_mode(FailMode::Checked);

    Operational.comStub.SET_LINK(Dict::Operational::LinkState::OPEN);
    DataProducts.dpCat.START_XMIT_CATALOG(Dict::Fw::Wait::NO_WAIT, true);
    message(EventSeverity::ActivityHigh, "pass_start: link open, catalog downlink started");
}
