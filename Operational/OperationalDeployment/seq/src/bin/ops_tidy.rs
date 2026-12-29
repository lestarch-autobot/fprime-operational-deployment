//! Operator clean-up: forget the record of products already sent, so the state table of DpCatalog (one slot for
//! each product sent, freed by DELETE_DP or the next build) does not fill. Products still on board are cataloged again by the build.
//! Run with the link closed and the catalog not sending: CLEAR_CATALOG aborts a send in progress.

#![no_std]
#![no_main]

use operational_sequences::*;

#[fprime_main]
pub fn main() {
    set_fail_mode(FailMode::Checked);

    DataProducts.dpCat.CLEAR_CATALOG();
    DataProducts.dpCat.BUILD_CATALOG();
    message(EventSeverity::ActivityHigh, "ops_tidy: catalog cleared and built again");
}
