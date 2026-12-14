from pathlib import Path

from fprime_operational_ground import launch, yamcs_config

ARGUMENTS = (Path("dict.json"), Path("link.yml"), "listen:10.0.0.1:50001", 50000, "127.0.0.1:50100", Path("logs"))


def write_stock(directory: Path, services: str) -> Path:
    (directory / "etc").mkdir(parents=True)
    (directory / "etc" / yamcs_config.INSTANCE_FILE).write_text(f"services:\n{services}")
    return directory


def test_has_cfdp_tells_the_two_fprime_yamcs_generations_apart(tmp_path: Path):
    old = write_stock(tmp_path / "old", "  - class: org.yamcs.archive.XtceTmRecorder\n")
    new = write_stock(tmp_path / "new", "  - class: org.yamcs.cfdp.CfdpService\n")
    assert not yamcs_config.has_cfdp(old)
    assert yamcs_config.has_cfdp(new)


def test_plugin_capable_fprime_yamcs_starts_the_emulator_itself():
    started = launch.commands(*ARGUMENTS, ["--yamcs-data-dir", "data"], True)
    assert list(started) == ["fprime-yamcs"]
    command = started["fprime-yamcs"]
    for option, value in (
        ("--link-emulator-flight", "listen:10.0.0.1:50001"),
        ("--link-emulator-control", "127.0.0.1:50100"),
        ("--link-emulator-config", "link.yml"),
        ("--tcp-fast-port", "50000"),
        ("--yamcs-data-dir", "data"),
    ):
        assert command[command.index(option) + 1] == value


def test_fprime_yamcs_without_plugins_gets_a_separate_emulator():
    started = launch.commands(*ARGUMENTS, [], False)
    assert list(started) == ["fprime-yamcs", "fprime-link-emulator"]
    assert "--link-emulator-flight" not in started["fprime-yamcs"]
    emulator = started["fprime-link-emulator"]
    assert emulator[emulator.index("--ground") + 1] == "connect:127.0.0.1:50000"
