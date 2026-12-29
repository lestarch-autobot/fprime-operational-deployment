//! Operator request: list the product and uplink directories. The listing is reported as events, one per file;
//! with the link closed they are read from the recorded-event product at a later pass.

#![no_std]
#![no_main]

use operational_sequences::*;

#[fprime_main]
pub fn main() {
    set_fail_mode(FailMode::Checked);

    FileHandlingCfdp.fileManager.ListDirectory("DpCat");
    FileHandlingCfdp.fileManager.ListDirectory("uplink");
}
