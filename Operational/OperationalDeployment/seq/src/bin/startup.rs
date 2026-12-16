//! Start-up: builds the data product catalog, so that the products stored on board are in the catalog before a
//! downlink is commanded and each new product is added as it is written. Run by the sequence scheduler from the
//! first row of `seqSched.json`.

#![no_std]
#![no_main]

use operational_sequences::*;

#[fprime_main]
pub fn main() {
    // `Checked` panics the sequence when the command does not return `OK`.
    set_fail_mode(FailMode::Checked);

    DataProducts.dpCat.BUILD_CATALOG();
    message(EventSeverity::ActivityHigh, "startup: catalog built");
}
