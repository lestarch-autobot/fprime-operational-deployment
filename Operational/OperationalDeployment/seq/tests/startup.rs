//! `startup` sequence system tests. Run with `fprime-wasm test`.

use fprime_test::*;
use operational_sequences::*;

#[fprime_test(sequence = "startup")]
fn builds_the_catalog(t: Test) {
    t.expect_command(DataProducts.dpCat.BUILD_CATALOG());
    t.expect_event_containing("startup: catalog built");

    t.expect_ok();
}

#[fprime_test(sequence = "startup")]
fn a_failed_build_fails_the_sequence(t: Test) {
    t.expect_command(DataProducts.dpCat.BUILD_CATALOG()).responds(Response::new(4, "EXECUTION_ERROR"));

    t.expect_panic(2); // PanicCode::CmdFailed
}
