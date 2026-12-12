//! `checkout` sequence system tests. Run with `fprime-wasm test`.

use fprime_test::*;
use operational_sequences::*;

#[fprime_test(sequence = "checkout")]
fn runs_to_completion(t: Test) {
    t.initial_telemetry(CdhCore.cmdDisp.CommandsDispatched, 2);

    t.expect_event_containing("checkout: start");
    t.expect_command(CdhCore.cmdDisp.CMD_NO_OP());
    t.expect_command(CdhCore.cmdDisp.CMD_NO_OP_STRING("hello from wasm"));
    t.expect_sleep(sleep().of_secs(2.0).relative());
    t.expect_command(RpiCamera.rpiCameraManager.TAKE_IMAGE());
    t.expect_sleep(sleep().of_secs(2.0).relative());
    t.expect_event_containing("checkout: complete");

    t.expect_ok();
}
