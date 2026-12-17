//! Start of a data pass: opens the downlink, then starts the downlink of the data product catalog in priority
//! order. A product written while the catalog is still sending is sent too; one written after it finishes waits
//! for the next pass. Run by the pass scheduler (`seqScheduler`).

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
    // remainActive is false: STOP_XMIT_CATALOG does not clear it, so with true a product written after
    // pass_end would restart the catalog into a closed link, and the next pass_start would fail
    DataProducts.dpCat.START_XMIT_CATALOG(Dict::Fw::Wait::NO_WAIT, false);
    message(EventSeverity::ActivityHigh, "pass_start: link open, catalog downlink started");
}
