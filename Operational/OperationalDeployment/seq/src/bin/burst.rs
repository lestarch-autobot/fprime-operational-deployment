//! Starts a burst of data products: 10 products of 4096 bytes, written as fast as product buffers are
//! available, sent after the sensor and image products (priority 20). The scheduler runs it while the catalog is sent and
//! while the link is closed, to load DpWriter and DpCatalog with products arriving together.
//!
//! The sequence ends when the burst is accepted; dpBurst reports BurstComplete or BurstAborted.

#![no_std]
#![no_main]

use operational_sequences::*;

#[fprime_main]
pub fn main() {
    set_fail_mode(FailMode::Checked);

    Operational.dpBurst.BURST(10, 4096, 20);
}
