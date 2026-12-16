//! `pass_open`, `pass_start` and `pass_end` sequence system tests. Run with `fprime-wasm test`.

use fprime_test::*;
use operational_sequences::*;

#[fprime_test(sequence = "pass_open")]
fn the_morning_pass_opens_the_link_only(t: Test) {
    t.expect_command(Operational.comStub.SET_LINK(OPEN));
    t.expect_event_containing("pass_open: link open");

    t.expect_ok();
}

#[fprime_test(sequence = "pass_start")]
fn a_data_pass_opens_the_link_then_starts_the_catalog(t: Test) {
    t.expect_command(Operational.comStub.SET_LINK(OPEN));
    t.expect_command(DataProducts.dpCat.START_XMIT_CATALOG(NO_WAIT, false));
    t.expect_event_containing("pass_start: link open, catalog downlink started");

    t.expect_ok();
}

#[fprime_test(sequence = "pass_start")]
fn a_link_that_does_not_open_starts_no_downlink(t: Test) {
    t.expect_command(Operational.comStub.SET_LINK(OPEN))
        .responds(Response::new(4, "EXECUTION_ERROR"));

    t.expect_panic(2); // PanicCode::CmdFailed
}

#[fprime_test(sequence = "pass_end")]
fn the_end_stops_the_catalog_waits_then_closes_the_link(t: Test) {
    t.expect_command(DataProducts.dpCat.STOP_XMIT_CATALOG());
    t.expect_sleep(sleep().of_secs(60.0).relative());
    t.expect_command(Operational.comStub.SET_LINK(CLOSED));

    t.expect_ok();
}

#[fprime_test(sequence = "pass_end")]
fn a_failed_stop_still_closes_the_link(t: Test) {
    t.expect_command(DataProducts.dpCat.STOP_XMIT_CATALOG()).responds(Response::new(4, "EXECUTION_ERROR"));
    t.expect_sleep(sleep().of_secs(60.0).relative());
    t.expect_command(Operational.comStub.SET_LINK(CLOSED));

    t.expect_panic_any();
}
