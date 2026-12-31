"""The command-line check, run through its real ``main()``.

Nothing leaves the machine: ``urlopen`` is replaced, or the check talks to a
server on 127.0.0.1. The key, the bed and the people are invented.
"""

from __future__ import annotations

import io
import json
import socket
import urllib.request
from email.message import Message
from functools import partial
from socketserver import StreamRequestHandler, ThreadingTCPServer
from threading import Thread
from urllib.error import HTTPError, URLError
from urllib.parse import quote

import pytest

from conftest import REPO_ROOT, _load_by_path

KEY = "os_test_invented_key_1234"
OTHER_KEY = "os_test_other_key_5678"

DEVICES = {
    "devices": [
        {
            "id": "dev-test-1",
            "name": "Test bed",
            "zones": [{"id": "zone_a", "user": {"id": "user-test-a"}}, {"id": "zone_b"}],
            "temperature_range": {"min": 10, "max": 45},
            "permissions": {"role": "owner"},
        },
        {"id": "dev-test-2", "name": "Spare bed"},
    ]
}
LIVE = {
    "zones": [{"id": "zone_a", "temp": 20.5, "on": True}],
    "led_brightness": 40,
    "quiet_mode": False,
    "water_fill": "ok",
    "status": {"online": True, "zones": [{"id": "zone_a", "temp": 21.9}], "safety": {}},
}
SLEEP_CONFIGURATION = {"configuration": {"away": {"is_away": False}, "zone_split_mode": "split"}}
SCHEDULES = {
    "schedules": {
        "user-test-a": {
            "user_id": "user-test-a",
            "today": "2026-01-05",
            "week": [
                {
                    "day": "monday",
                    "enabled": True,
                    "phases": [{"phase": "bedtime", "time": "22:30", "temp_c": 19.5}],
                }
            ],
        }
    }
}
INSIGHTS = {
    "user_id": "user-test-a",
    "granularities": {
        "day": {
            "data": {
                "2026-01-05": {
                    "overview": {"score": 81, "rating": "good"},
                    "metrics": {"hrv": {"value": 52}},
                }
            }
        }
    },
}
CHANGES = {"changes": [{"status": "suggested", "phase": "night", "actions": [{}]}]}

# What a run without options asks for, in order, and what it gets.
ONE_RUN = [
    ("/v1/devices", DEVICES),
    ("/v1/devices/dev-test-1", LIVE),
    ("/v1/devices/dev-test-2", LIVE),
    ("/v1/sleep-configuration", SLEEP_CONFIGURATION),
    ("/v1/schedules?days=1", SCHEDULES),
    ("/v1/insights", INSIGHTS),
    ("/v1/intelligence/changes?limit=20", CHANGES),
]
TITLES = [
    "devices",
    "live state Test bed",
    "live state Spare bed",
    "sleep configuration",
    "schedules",
    "insights",
    "intelligence changes",
]


def refusal(code, body=b"", headers=None):
    """An HTTP error as ``urlopen`` raises it."""
    message = Message()
    for name, value in (headers or {}).items():
        message[name] = value
    if not isinstance(body, bytes):
        body = json.dumps(body).encode()
    return HTTPError("https://example.invalid", code, "refused", message, io.BytesIO(body))


class FakeOrion:
    """Stands in for ``urlopen`` and answers only the requests a test expects.

    An answer is a JSON body, raw bytes, an exception to raise, or the
    arguments of ``refusal`` as a tuple.
    """

    def __init__(self, base_url):
        self._base_url = base_url
        self._expected = []
        self.requests = []

    def expect(self, *answers):
        self._expected = list(answers)

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        if not self._expected:
            pytest.fail(f"unexpected request: {request.full_url}")
        path, answer = self._expected.pop(0)
        assert request.full_url == self._base_url + path
        if isinstance(answer, tuple):
            raise refusal(*answer)
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer if isinstance(answer, bytes) else json.dumps(answer).encode())

    @property
    def keys(self):
        return {request.get_header("Authorization") for request in self.requests}

    @property
    def all_sent(self):
        return not self._expected


@pytest.fixture(scope="module")
def cli():
    return _load_by_path("orion_info", REPO_ROOT / "orion_info.py")


@pytest.fixture
def orion(cli, monkeypatch):
    fake = FakeOrion(cli.API_BASE_URL)
    monkeypatch.setattr(cli, "urlopen", fake)
    monkeypatch.setenv("ORION_API_KEY", KEY)
    return fake


class LocalOrion(ThreadingTCPServer):
    """A server on 127.0.0.1. Answers like ``ONE_RUN``, or with the bytes in ``answers``."""

    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), LocalAnswer)
        self.url = f"http://127.0.0.1:{self.server_address[1]}"
        self.answers = {}
        self.stays_open = False  # after an answer, until the check hangs up
        self.requests = []


class LocalAnswer(StreamRequestHandler):
    def handle(self):
        path = self.rfile.readline().decode().split()[1]
        while self.rfile.readline().strip():
            pass
        self.server.requests.append(path)
        answer = self.server.answers.get(path)
        if answer is None:
            answer = http_answer("200 OK", json.dumps(dict(ONE_RUN)[path]))
        self.wfile.write(answer)
        if path in self.server.answers and self.server.stays_open:
            self.rfile.read()


def http_answer(status, body="", **headers):
    head = [f"HTTP/1.1 {status}", f"Content-Length: {len(body.encode())}"]
    head += [f"{name}: {value}" for name, value in headers.items()]
    return "\r\n".join([*head, "", body]).encode()


@pytest.fixture
def local_server(monkeypatch):
    """Starts servers; with it, only 127.0.0.1 can be reached."""
    real = socket.getaddrinfo

    def only_local(host, *args, **kwargs):
        assert host == "127.0.0.1", host
        return real(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", only_local)
    monkeypatch.setattr(urllib.request, "getproxies", dict)
    servers = []

    def start():
        server = LocalOrion()
        Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        servers.append(server)
        return server

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.fixture
def local_orion(cli, local_server, monkeypatch):
    """The server that the check asks, with the real ``urlopen``."""
    server = local_server()
    monkeypatch.setattr(cli, "OrionClient", partial(cli.OrionClient, base_url=server.url))
    monkeypatch.setenv("ORION_API_KEY", KEY)
    return server


def titles(out):
    return [line[3:] for line in out.splitlines() if line.startswith("== ")]


# --- Where the key comes from ----------------------------------------------


def test_key_from_the_variable(cli, orion, monkeypatch):
    monkeypatch.setenv("ORION_API_KEY", f"  {KEY}\n")
    orion.expect(*ONE_RUN)
    assert cli.main([]) == 0
    assert orion.keys == {f"Bearer {KEY}"}


@pytest.mark.parametrize("variable", [None, OTHER_KEY])
def test_key_from_a_file(cli, orion, monkeypatch, tmp_path, variable):
    if variable is None:
        monkeypatch.delenv("ORION_API_KEY")
    else:
        monkeypatch.setenv("ORION_API_KEY", variable)
    path = tmp_path / "key"
    path.write_text(f"\n{KEY} \n", encoding="utf-8")
    orion.expect(*ONE_RUN)
    assert cli.main(["--api-key-file", str(path)]) == 0
    assert orion.keys == {f"Bearer {KEY}"}


def test_empty_file_beats_the_variable(cli, orion, tmp_path, capsys):
    path = tmp_path / "key"
    path.write_text("\n", encoding="utf-8")
    assert cli.main(["--api-key-file", str(path)]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err.startswith("error: no API key")
    assert orion.requests == []


@pytest.mark.parametrize("value", [None, "", "  \n"])
def test_no_key(cli, orion, monkeypatch, capsys, value):
    if value is None:
        monkeypatch.delenv("ORION_API_KEY")
    else:
        monkeypatch.setenv("ORION_API_KEY", value)
    assert cli.main([]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err.startswith("error: no API key")
    assert orion.requests == []


def test_no_such_file(cli, orion, tmp_path, capsys):
    assert cli.main(["--api-key-file", str(tmp_path / "missing")]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err.startswith("error: cannot read the API key file")
    assert orion.requests == []


@pytest.mark.parametrize("value", ["abc", "OS_abc", "os_two words", "os_two\nlines"])
def test_not_an_orion_key(cli, orion, monkeypatch, capsys, value):
    monkeypatch.setenv("ORION_API_KEY", value)
    assert cli.main([]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err.startswith("error: that is not an Orion API key")
    assert value not in err
    assert orion.requests == []


@pytest.mark.parametrize("from_file", [False, True], ids=["variable", "file"])
def test_key_with_a_character_that_cannot_be_sent(
    cli, orion, monkeypatch, tmp_path, capsys, from_file
):
    options = []
    if from_file:
        path = tmp_path / "key"
        path.write_text(f"{KEY}…", encoding="utf-8")
        options = ["--api-key-file", str(path)]
    else:
        monkeypatch.setenv("ORION_API_KEY", f"{KEY}…")
    assert cli.main(options) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err == "error: that is not an Orion API key (it has a character that cannot be sent)\n"
    assert orion.requests == []


def test_file_that_is_not_utf8(cli, orion, tmp_path, capsys):
    path = tmp_path / "key"
    path.write_text(KEY, encoding="utf-16")
    assert cli.main(["--api-key-file", str(path)]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err == "error: cannot read the API key file: it is not UTF-8 text\n"
    assert orion.requests == []


def test_unknown_home_folder(cli, orion, capsys):
    assert cli.main(["--api-key-file", "~no-such-user-here/key"]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err == "error: cannot read the API key file: no such home folder\n"
    assert orion.requests == []


# --- Usage errors ----------------------------------------------------------


@pytest.mark.parametrize(
    "arguments",
    [
        [KEY],
        ["--key", KEY],
        ["--days", KEY],
        ["--count", KEY],
        ["--granularity", KEY],
        [f"--a={KEY}"],
        [f"--raw={KEY}"],
    ],
    ids=lambda arguments: " ".join(arguments).replace(KEY, "K"),
)
def test_usage_error(cli, orion, capsys, arguments):
    with pytest.raises(SystemExit) as stopped:
        cli.main(arguments)
    assert stopped.value.code == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert err.splitlines()[-1].startswith("error: an argument is unknown")
    assert KEY not in err
    assert orion.requests == []


def test_help(cli, orion, capsys):
    with pytest.raises(SystemExit) as stopped:
        cli.main(["--help"])
    assert stopped.value.code == 0
    out, err = capsys.readouterr()
    assert "--api-key-file PATH" in out
    assert err == ""
    assert orion.requests == []


# --- What it prints --------------------------------------------------------


def test_summary(cli, orion, capsys):
    orion.expect(*ONE_RUN)
    assert cli.main([]) == 0
    out, err = capsys.readouterr()
    assert err == ""
    assert titles(out) == TITLES
    for text in (
        "Test bed: id dev-test-1",
        "zone_a: on True, setpoint 20.5 °C, measured 21.9 °C",
        "other status fields: safety",
        "away False",
        "bedtime 22:30 19.5°C",
        "score 81 (good)",
        "1 changes, 1 suggested",
    ):
        assert text in out
    # Five requests and one per bed, and it only reads.
    assert orion.all_sent
    assert len(orion.requests) == 5 + 2
    assert {(r.get_method(), r.data) for r in orion.requests} == {("GET", None)}


def test_raw(cli, orion, capsys):
    orion.expect(*ONE_RUN)
    assert cli.main(["--raw"]) == 0
    out, _ = capsys.readouterr()
    assert titles(out) == TITLES
    sections = [part.split("\n", 1)[1] for part in ("\n" + out).split("\n== ")[1:]]
    assert [json.loads(section) for section in sections] == [body for _, body in ONE_RUN]


def test_account_without_beds_or_data(cli, orion, capsys):
    orion.expect(*((path, {}) for path, _ in ONE_RUN if "/devices/" not in path))
    assert cli.main([]) == 0
    out, err = capsys.readouterr()
    assert err == ""
    assert titles(out) == [title for title in TITLES if not title.startswith("live state")]
    for text in ("(no devices)", "(no sleep configuration)", "(no schedules)", "0 changes"):
        assert text in out
    assert orion.all_sent


def test_options(cli, orion):
    paths = [path for path, _ in ONE_RUN]
    paths[4] = "/v1/schedules?days=7"
    paths[5] = "/v1/insights?granularity=day&anchor=2026-01-05&count=2&include_all_sessions=true"
    paths[6] = "/v1/intelligence/changes?limit=5"
    orion.expect(*zip(paths, (body for _, body in ONE_RUN)))
    options = "--days 7 --granularity day --anchor 2026-01-05 --count 2 --sessions --changes-limit 5"
    assert cli.main(options.split()) == 0
    assert orion.all_sent


# --- When Orion doesn't answer ---------------------------------------------


@pytest.mark.parametrize(
    ("headers", "wait"),
    [({"Retry-After": "42"}, "42 s"), ({}, "not given (assume 60 s)")],
)
def test_rate_limit(cli, orion, capsys, headers, wait):
    orion.expect(*ONE_RUN[:4], (ONE_RUN[4][0], (429, b"", headers)))
    assert cli.main([]) == 1
    out, err = capsys.readouterr()
    assert titles(out) == TITLES[:4]
    assert err == f"error: GET /v1/schedules: 429 rate_limited; Retry-After: {wait}\n"
    assert len(orion.requests) == 5


ENVELOPE = {"error": {"code": "unauthorized", "message": "Unknown key"}}


@pytest.mark.parametrize(
    ("failure", "text"),
    [
        ((401, ENVELOPE), "401 unauthorized: Unknown key"),
        ((502, b"<html>"), "502 (no error body)"),
        (URLError("no route"), "connection failed (no route)"),
        (TimeoutError(), "timed out"),
        (b"<html>", "answer is not JSON"),
    ],
    ids=["refused", "refused-without-reason", "connection", "timeout", "not-json"],
)
@pytest.mark.parametrize("done", [0, 3], ids=["first-request", "later-request"])
def test_other_failures(cli, orion, capsys, failure, text, done):
    path = ONE_RUN[done][0]
    orion.expect(*ONE_RUN[:done], (path, failure))
    assert cli.main([]) == 1
    out, err = capsys.readouterr()
    assert titles(out) == TITLES[:done]
    assert err == f"error: GET {path}: {text}\n"
    assert len(orion.requests) == done + 1


# Fifty bytes are promised and one is sent.
CUT_ANSWER = b"HTTP/1.1 200 OK\r\nContent-Length: 50\r\n\r\n{"
CUT_REFUSAL = b"HTTP/1.1 401 Unauthorized\r\nContent-Length: 50\r\n\r\n{"


@pytest.mark.parametrize(
    ("answer", "stays_open", "text"),
    [
        (b"", False, "connection dropped"),
        (CUT_ANSWER, False, "connection dropped"),
        (CUT_ANSWER, True, "timed out"),
        (b"SSH-2.0-test\r\n", False, "request failed (the answer is not HTTP)"),
        (CUT_REFUSAL, False, "401 (the reason could not be read)"),
        (CUT_REFUSAL, True, "401 (the reason could not be read)"),
    ],
    ids=[
        "drop-before-answer",
        "drop-in-answer",
        "timeout-in-answer",
        "not-http",
        "drop-in-refusal",
        "timeout-in-refusal",
    ],
)
@pytest.mark.parametrize("done", [0, 3], ids=["first-request", "later-request"])
def test_broken_answers(cli, local_orion, monkeypatch, capsys, answer, stays_open, text, done):
    paths = [path for path, _ in ONE_RUN]
    if stays_open:
        monkeypatch.setattr(cli, "TIMEOUT_SECONDS", 0.5)
    local_orion.answers[paths[done]] = answer
    local_orion.stays_open = stays_open
    assert cli.main([]) == 1
    out, err = capsys.readouterr()
    assert titles(out) == TITLES[:done]
    assert err == f"error: GET {paths[done]}: {text}\n"
    assert local_orion.requests == paths[: done + 1]


# --- Redirects -------------------------------------------------------------


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_redirect_to_another_address(cli, local_orion, local_server, capsys, status):
    other = local_server()
    target = f"{other.url}/v1/devices"
    local_orion.answers["/v1/devices"] = http_answer(
        f"{status} Moved", json.dumps({"error": {"message": target}}), Location=target
    )
    assert cli.main([]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err == f"error: GET /v1/devices: {status} redirect, not followed\n"
    assert local_orion.requests == ["/v1/devices"]
    assert other.requests == []


def test_redirect_to_the_same_address(cli, local_orion, capsys):
    paths = [path for path, _ in ONE_RUN]
    local_orion.answers[paths[4]] = http_answer("307 Moved", Location="/v1/insights")
    assert cli.main([]) == 1
    out, err = capsys.readouterr()
    assert titles(out) == TITLES[:4]
    assert err == "error: GET /v1/schedules: 307 redirect, not followed\n"
    assert local_orion.requests == paths[:5]


# --- The key is never printed ----------------------------------------------


@pytest.mark.parametrize(
    ("key", "options", "answers", "code"),
    [
        (KEY, [], ONE_RUN, 0),
        (KEY, ["--raw"], ONE_RUN, 0),
        (f"{KEY} x", [], [], 1),
        (KEY, [], [("/v1/devices", (401, ENVELOPE))], 1),
        (KEY, [], [("/v1/devices", (429, b""))], 1),
        (KEY, [], [("/v1/devices", URLError("no route"))], 1),
    ],
    ids=["summary", "raw", "bad-key", "refused", "rate-limited", "no-connection"],
)
def test_key_is_never_printed(cli, orion, monkeypatch, capsys, key, options, answers, code):
    monkeypatch.setenv("ORION_API_KEY", key)
    orion.expect(*answers)
    assert cli.main(options) == code
    out, err = capsys.readouterr()
    assert out or err
    assert KEY not in out + err


# The second one looks different inside JSON and inside a path.
REPEATED_KEYS = pytest.mark.parametrize(
    "key", [KEY, 'os_test"quoted\\key'], ids=["plain", "quoted"]
)


@REPEATED_KEYS
@pytest.mark.parametrize(
    ("failure", "text"),
    [
        (
            lambda key: (401, {"error": {"code": "unknown", "message": f"No {key}, {key}"}}),
            "401 unknown: No ***, ***",
        ),
        (lambda key: (401, {"error": {"code": f"no-{key}"}}), "401 no-***"),
        (
            lambda key: (401, {"error": {"message": json.dumps({"key": key})}}),
            '401 ?: {"key": "***"}',
        ),
        (lambda key: (429, b"", {"Retry-After": key}), "429 rate_limited; Retry-After: *** s"),
        (lambda key: URLError(f"no route for {key}"), "connection failed (no route for ***)"),
    ],
    ids=["message", "code", "json-in-message", "wait", "connection"],
)
def test_error_that_repeats_the_key(cli, orion, monkeypatch, capsys, key, failure, text):
    monkeypatch.setenv("ORION_API_KEY", key)
    orion.expect(("/v1/devices", failure(key)))
    assert cli.main([]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err == f"error: GET /v1/devices: {text}\n"


@REPEATED_KEYS
def test_bed_id_that_repeats_the_key(cli, orion, monkeypatch, capsys, key):
    monkeypatch.setenv("ORION_API_KEY", key)
    orion.expect(
        ("/v1/devices", {"devices": [{"id": f"dev-{key}"}]}),
        (f"/v1/devices/dev-{quote(key, safe='')}", TimeoutError()),
    )
    assert cli.main([]) == 1
    out, err = capsys.readouterr()
    assert "id dev-***," in out
    assert err == "error: GET /v1/devices/dev-***: timed out\n"


@pytest.mark.parametrize(
    "key",
    [KEY, 'os_test"quoted\\key', "os_test'quoted\\key", "os_test'both\"quoted\\key"],
    ids=["plain", "double", "single", "both"],
)
@pytest.mark.parametrize("around", ["", "'", '"'], ids=["alone", "single", "double"])
def test_list_that_repeats_the_key(cli, orion, monkeypatch, capsys, key, around):
    """A list where text belongs is printed as Python writes it."""
    monkeypatch.setenv("ORION_API_KEY", key)
    names = [f"{around}{key}{around}"]
    orion.expect(
        ("/v1/devices", {"devices": [{"id": names, "name": names}]}),
        (f"/v1/devices/{quote(str(names), safe='')}", TimeoutError()),
    )
    assert cli.main([]) == 1
    out, err = capsys.readouterr()
    assert out.count("***") == 2
    assert err.count("***") == 1
    assert "os_test" not in out + err


@REPEATED_KEYS
@pytest.mark.parametrize("options", [[], ["--raw"]], ids=["summary", "raw"])
def test_answer_that_repeats_the_key(cli, orion, monkeypatch, capsys, key, options):
    monkeypatch.setenv("ORION_API_KEY", key)

    def answers(text):
        devices = {"devices": [{"id": "dev-test-1", "name": f"Bed {text}, {text}"}]}
        live = {"status": {"online": True, f"about {text}": text}}
        return [("/v1/devices", devices), ("/v1/devices/dev-test-1", live), *ONE_RUN[3:]]

    orion.expect(*answers(key))
    assert cli.main(options) == 0
    out, err = capsys.readouterr()
    assert err == ""

    # The same as for an account that has *** in those places.
    orion.expect(*answers("***"))
    assert cli.main(options) == 0
    assert out == capsys.readouterr().out
    assert "== live state Bed ***, ***\n" in out
    if options:
        sections = [part.split("\n", 1)[1] for part in ("\n" + out).split("\n== ")[1:]]
        assert [json.loads(section) for section in sections] == [body for _, body in answers("***")]
