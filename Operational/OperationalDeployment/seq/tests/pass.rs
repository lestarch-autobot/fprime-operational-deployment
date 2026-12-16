//! `pass_open`, `pass_start` and `pass_end` sequence system tests. Run with `fprime-wasm test`.

use fprime_test::*;
use operational_sequences::*;

#[fprime_test(sequence = "pass_open")]
fn the_morning_pass_opens_the_link_only(t: Test) {
    t.expect_command(Operational.comStub.SET_LINK(OPEN));
    t.expect_command(FileHandlingCfdp.cfdpManager.SetChannelFlow(0, NOT_FROZEN));
    t.expect_command(FileHandlingCfdp.cfdpManager.SetChannelFlow(1, NOT_FROZEN));
    t.expect_event_containing("pass_open: link open");

    t.expect_ok();
}

#[fprime_test(sequence = "pass_start")]
fn a_data_pass_opens_the_link_then_starts_the_catalog(t: Test) {
    t.expect_command(Operational.comStub.SET_LINK(OPEN));
    t.expect_command(FileHandlingCfdp.cfdpManager.SetChannelFlow(0, NOT_FROZEN));
    t.expect_command(FileHandlingCfdp.cfdpManager.SetChannelFlow(1, NOT_FROZEN));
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
fn the_end_closes_the_link_stops_the_catalog_freezes_cfdp_then_flushes(t: Test) {
    t.expect_command(Operational.comStub.SET_LINK(CLOSED));
    t.expect_command(DataProducts.dpCat.STOP_XMIT_CATALOG());
    t.expect_command(FileHandlingCfdp.cfdpManager.SetChannelFlow(0, FROZEN));
    t.expect_command(FileHandlingCfdp.cfdpManager.SetChannelFlow(1, FROZEN));
    t.expect_command(ComCcsds.comQueue.FLUSH_ALL_QUEUES());

    t.expect_ok();
}

#[fprime_test(sequence = "pass_end")]
fn a_failed_step_does_not_stop_the_steps_after_it(t: Test) {
    t.expect_command(Operational.comStub.SET_LINK(CLOSED)).responds(Response::new(4, "EXECUTION_ERROR"));
    t.expect_command(DataProducts.dpCat.STOP_XMIT_CATALOG()).responds(Response::new(4, "EXECUTION_ERROR"));
    t.expect_command(FileHandlingCfdp.cfdpManager.SetChannelFlow(0, FROZEN));
    t.expect_command(FileHandlingCfdp.cfdpManager.SetChannelFlow(1, FROZEN));
    t.expect_command(ComCcsds.comQueue.FLUSH_ALL_QUEUES());

    t.expect_panic_any();
}

#[fprime_test(sequence = "burst")]
fn the_burst_sequence_starts_one_burst(t: Test) {
    t.expect_command(Operational.dpBurst.BURST(10, 4096, 20));

    t.expect_ok();
}

#[fprime_test(sequence = "burst")]
fn a_refused_burst_fails_the_sequence(t: Test) {
    t.expect_command(Operational.dpBurst.BURST(10, 4096, 20)).responds(Response::new(5, "BUSY"));

    t.expect_panic(2); // PanicCode::CmdFailed
}
