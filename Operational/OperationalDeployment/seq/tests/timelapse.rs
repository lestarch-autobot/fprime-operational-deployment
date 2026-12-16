//! `timelapse` sequence system tests. Run with `fprime-wasm test`.

use fprime_test::*;
use operational_sequences::Dict::Bmp280::Bmp280Data;
use operational_sequences::*;

fn reading(temperature: f32) -> Bmp280Data {
    Bmp280Data { pressure: 99_750.0, temperature, altitude: 131.0 }
}

#[fprime_test(sequence = "timelapse")]
fn full_day_takes_48_pictures(t: Test) {
    t.initial_telemetry(Bmp280.bmpManager.Reading, reading(25.0));

    t.expect_event_containing("timelapse: start");
    for _ in 0..48 {
        t.expect_command(RpiCamera.rpiCameraManager.TAKE_IMAGE());
        t.expect_sleep(sleep().of_secs(600.0).relative());
    }
    t.expect_event_containing("timelapse: complete, 48 taken, 0 failed");

    t.expect_ok();
}

#[fprime_test(sequence = "timelapse")]
fn stops_when_the_temperature_falls_below_the_limit(t: Test) {
    t.initial_telemetry_each(Bmp280.bmpManager.Reading, [reading(25.0), reading(23.27), reading(23.26)]);

    t.expect_event_containing("timelapse: start");
    for _ in 0..2 {
        t.expect_command(RpiCamera.rpiCameraManager.TAKE_IMAGE());
        t.expect_sleep(sleep().of_secs(600.0).relative());
    }
    t.expect_event_containing("timelapse: night, 2 taken, 0 failed");

    t.expect_ok();
}

#[fprime_test(sequence = "timelapse")]
fn takes_no_picture_at_night(t: Test) {
    t.initial_telemetry(Bmp280.bmpManager.Reading, reading(10.0));
    t.never_command(RpiCamera.rpiCameraManager.TAKE_IMAGE);

    t.expect_event_containing("timelapse: start");
    t.expect_event_containing("timelapse: night, 0 taken, 0 failed");

    t.expect_ok();
}

#[fprime_test(sequence = "timelapse")]
fn a_failed_picture_does_not_end_the_run(t: Test) {
    t.initial_telemetry_each(Bmp280.bmpManager.Reading, [reading(25.0), reading(25.0), reading(10.0)]);

    t.expect_event_containing("timelapse: start");
    t.expect_command(RpiCamera.rpiCameraManager.TAKE_IMAGE()).responds(Response::new(4, "EXECUTION_ERROR"));
    t.expect_sleep(sleep().of_secs(600.0).relative());
    t.expect_command(RpiCamera.rpiCameraManager.TAKE_IMAGE());
    t.expect_sleep(sleep().of_secs(600.0).relative());
    t.expect_event_containing("timelapse: night, 1 taken, 1 failed");

    t.expect_ok();
}
