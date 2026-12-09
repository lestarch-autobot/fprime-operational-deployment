//! `wait` sequence system tests. Run with `fprime-wasm test`.

use fprime_test::*;
use operational_sequences::*;

#[fprime_test(sequence = "wait")]
fn runs_to_completion(t: Test) {
    t.expect_event_containing("wait: start");
    t.expect_sleep(sleep().of_secs(3.0).relative());
    t.expect_event_containing("wait: complete");

    t.expect_ok();
}
