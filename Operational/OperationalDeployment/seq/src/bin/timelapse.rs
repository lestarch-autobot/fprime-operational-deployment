//! Daily capture: takes a picture every 10 minutes for 8 hours, and stops early when the BMP280
//! temperature is below the night limit. Each picture is stored as a data product; the time-lapse
//! is assembled on the ground.

#![no_std]
#![no_main]

use operational_sequences::*;

/// Pictures of a full run: 8 hours at one every 10 minutes
const PICTURES: u32 = 48;
/// Time between two pictures, in microseconds
const PERIOD_US: u64 = 600 * 1_000_000;
/// Night limit in degrees Celsius: the BMP280 reading of the bench on 2026-12-15 at 17:40 PST
const NIGHT_LIMIT_C: f32 = 23.27;

#[fprime_main]
pub fn main() {
    // A picture that fails is counted and the run continues
    set_fail_mode(FailMode::Permissive);

    message(EventSeverity::ActivityHigh, "timelapse: start");
    let mut taken: u32 = 0;
    let mut failed: u32 = 0;
    let mut night = false;
    for _ in 0..PICTURES {
        let (reading, _) = Tlm::Bmp280.bmpManager.Reading();
        if reading.temperature < NIGHT_LIMIT_C {
            night = true;
            break;
        }
        match RpiCamera.rpiCameraManager.TAKE_IMAGE() {
            CmdResponse::Ok => taken += 1,
            _ => failed += 1,
        }
        rsleep(PERIOD_US);
    }
    if night {
        messagef!(ActivityHigh, "timelapse: night, {} taken, {} failed", taken, failed);
    } else {
        messagef!(ActivityHigh, "timelapse: complete, {} taken, {} failed", taken, failed);
    }
}
