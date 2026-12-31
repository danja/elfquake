import json
import os
import shutil
import subprocess

import pytest

from elfquake import forecast_ledger as ledger

pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="needs openssl")

CONFIG = """
[req]
distinguished_name = name
[name]
[tsa]
default_tsa = local
[local]
serial = {0}/serial
signer_digest = sha256
default_policy = 1.2.3.4
digests = sha256
accuracy = secs:1
"""


@pytest.fixture(scope="module")
def authority(tmp_path_factory):
    """A small local time authority, so that no test uses the network."""
    home = tmp_path_factory.mktemp("tsa")
    (home / "c.cnf").write_text(CONFIG.format(home))
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", home / "k.pem", "-out", home / "c.pem",
                    "-subj", "/CN=test", "-days", "2", "-config", home / "c.cnf",
                    "-addext", "extendedKeyUsage=critical,timeStamping"], check=True, capture_output=True)

    def request(query, reply, service):
        subprocess.run(["openssl", "ts", "-reply", "-queryfile", query, "-signer", home / "c.pem", "-inkey", home / "k.pem",
                        "-out", reply, "-config", home / "c.cnf"], check=True, capture_output=True)
    return home / "c.pem", request


def forecast(reports, path, start, value=1, order=0):
    file = reports / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({"start_utc": start, "expected": value}))
    os.utime(file, (order, order))
    return file


def test_ledger_dates_forecasts_and_finds_changes(tmp_path, authority):
    certificate, request = authority
    home = tmp_path / "forecast_ledger"
    late = forecast(tmp_path, "etas_live/forecasts/2020-01-01_1d.json", "2020-01-01T00:00:00Z", order=1)
    forecast(tmp_path, "seismic_cycle/2020-01-01.score.json", "2020-01-01T00:00:00Z")
    assert ledger.add(tmp_path, home) == 1
    assert ledger.stamp(home, certificate=certificate, request=request)
    future = forecast(tmp_path, "etas_live/forecasts/2999-01-01_1d.json", "2999-01-01T00:00:00Z", order=2)
    assert ledger.verify(tmp_path, home, certificate)["not_listed"] == ["etas_live/forecasts/2999-01-01_1d.json"]
    assert ledger.add(tmp_path, home) == 1 and ledger.add(tmp_path, home) == 0
    assert ledger.verify(tmp_path, home, certificate)["proven"] == []
    assert ledger.stamp(home, certificate=certificate, request=request)
    assert ledger.stamp(home, certificate=certificate, request=request) is None
    found = ledger.verify(tmp_path, home, certificate)
    assert found["proven"] == ["etas_live/forecasts/2999-01-01_1d.json"]
    assert found["not_proven"] == ["etas_live/forecasts/2020-01-01_1d.json"]
    assert not (found["changed"] or found["missing"] or found["bad_stamps"])

    late.write_text(late.read_text() + " ")
    future.unlink()
    found = ledger.verify(tmp_path, home, certificate)
    assert len(found["changed"]) == 1 and len(found["missing"]) == 1

    lines = (home / "ledger.txt").read_text().splitlines(keepends=True)
    (home / "ledger.txt").write_text("".join(lines[::-1]))
    assert ledger.verify(tmp_path, home, certificate)["bad_stamps"] == ["000001.tsr", "000002.tsr"]


def test_a_token_from_another_authority_is_refused(tmp_path, authority):
    home = tmp_path / "forecast_ledger"
    forecast(tmp_path, "etas_live/forecasts/2999-01-01_1d.json", "2999-01-01T00:00:00Z")
    ledger.add(tmp_path, home)
    with pytest.raises(RuntimeError):
        ledger.stamp(home, request=authority[1])
    assert not list((home / "stamps").glob("*"))


def test_public_copy_only_grows(tmp_path, authority):
    certificate, request = authority
    home, public = tmp_path / "forecast_ledger", tmp_path / "public"
    for number in (1, 2):
        forecast(tmp_path, f"etas_live/forecasts/2999-01-0{number}_1d.json", f"2999-01-0{number}T00:00:00Z", order=number)
        ledger.add(tmp_path, home)
        ledger.stamp(home, certificate=certificate, request=request)
        assert ledger.publish(home, public) == number
    assert ledger.verify(tmp_path, public, certificate)["bad_stamps"] == []
    before = (public / "ledger.txt").read_bytes()
    (home / "ledger.txt").write_text("another list\n")
    with pytest.raises(RuntimeError):
        ledger.publish(home, public)
    assert (public / "ledger.txt").read_bytes() == before
