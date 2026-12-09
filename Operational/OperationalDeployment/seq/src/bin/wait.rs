//! Holds a sequencer busy for three seconds: used to fill the seqDispatcher pool.

#![no_std]
#![no_main]

use operational_sequences::*;

#[fprime_main]
pub fn main() {
    set_fail_mode(FailMode::Checked);

    message(EventSeverity::ActivityHigh, "wait: start");
    rsleep(3_000_000);
    message(EventSeverity::ActivityHigh, "wait: complete");
}
