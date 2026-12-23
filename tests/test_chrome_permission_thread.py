from pathlib import Path


def test_chrome_permission_checks_stay_behind_bounded_probe():
    client = Path(__file__).resolve().parents[1] / "app/Sources/SkyfallClient"
    direct = [p.name for p in client.glob("*.swift") if "AEDeterminePermissionToAutomateTarget(" in p.read_text()]
    assert direct == ["ChromePermission.swift"], direct
