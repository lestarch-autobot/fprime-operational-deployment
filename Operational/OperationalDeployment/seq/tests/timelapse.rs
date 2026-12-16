//! `timelapse` sequence system tests. Run with `fprime-wasm test`.

use fprime_test::*;
use operational_sequences::*;

#[fprime_test(sequence = "timelapse")]
fn full_day_takes_48_pictures(t: Test) {
    t.expect_event_containing("timelapse: start");
    for _ in 0..48 {
        t.expect_command(RpiCamera.rpiCameraManager.TAKE_IMAGE());
        t.expect_sleep(sleep().of_secs(600.0).relative());
    }
    t.expect_event_containing("timelapse: complete, 48 taken, 0 failed");

    t.expect_ok();
}

#[fprime_test(sequence = "timelapse")]
fn a_failed_picture_does_not_end_the_run(t: Test) {
    t.expect_event_containing("timelapse: start");
    t.expect_command(RpiCamera.rpiCameraManager.TAKE_IMAGE()).responds(Response::new(4, "EXECUTION_ERROR"));
    t.expect_sleep(sleep().of_secs(600.0).relative());
    for _ in 0..47 {
        t.expect_command(RpiCamera.rpiCameraManager.TAKE_IMAGE());
        t.expect_sleep(sleep().of_secs(600.0).relative());
    }
    t.expect_event_containing("timelapse: complete, 47 taken, 1 failed");

    t.expect_ok();
}
