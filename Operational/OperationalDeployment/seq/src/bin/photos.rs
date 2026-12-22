//! Photo activity of a wake: takes a picture every minute for about 15 minutes. Each picture is stored as a data
//! product. It opens no link and sends nothing: the pictures wait on board for a later pass. Run by the
//! collection scheduler (`collectScheduler`).

#![no_std]
#![no_main]

use operational_sequences::*;

/// Pictures of one activity
const PICTURES: u32 = 15;
/// Time between two pictures, in microseconds
const PERIOD_US: u64 = 60 * 1_000_000;

#[fprime_main]
pub fn main() {
    // A picture that fails is counted and the activity continues
    set_fail_mode(FailMode::Permissive);

    message(EventSeverity::ActivityHigh, "photos: start");
    let mut taken: u32 = 0;
    let mut failed: u32 = 0;
    for number in 0..PICTURES {
        match RpiCamera.rpiCameraManager.TAKE_IMAGE() {
            CmdResponse::Ok => taken += 1,
            _ => failed += 1,
        }
        // No wait after the last picture: the device is switched off soon after the activity
        if number + 1 < PICTURES {
            rsleep(PERIOD_US);
        }
    }
    messagef!(ActivityHigh, "photos: complete, {} taken, {} failed", taken, failed);
}
