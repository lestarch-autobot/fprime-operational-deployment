//! Checkout of the operational deployment: commands the dispatcher, reads telemetry,
//! takes a picture with the Raspberry Pi camera and reports with events.

#![no_std]
#![no_main]

use operational_sequences::*;

#[fprime_main]
pub fn main() {
    // `Checked` panics the sequence when a command does not return `OK`.
    set_fail_mode(FailMode::Checked);

    message(EventSeverity::ActivityHigh, "checkout: start");
    CdhCore.cmdDisp.CMD_NO_OP();
    CdhCore.cmdDisp.CMD_NO_OP_STRING("hello from wasm");

    // The dispatcher has counted the two commands above; it writes its count once per rate group cycle
    rsleep(2_000_000);
    let (dispatched, _) = Tlm::CdhCore.cmdDisp.CommandsDispatched();
    if dispatched == 0 {
        exit(1);
    }

    // Take a picture and give the data product writer time to store it
    RpiCamera.rpiCameraManager.TAKE_IMAGE();
    rsleep(2_000_000);

    message(EventSeverity::ActivityHigh, "checkout: complete");
}
