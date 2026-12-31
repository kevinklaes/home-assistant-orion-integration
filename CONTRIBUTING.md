# Contributing

Bug reports, fixes and checks with a real bed are all welcome. Found a security
problem? Don't open an issue: [SECURITY.md](SECURITY.md) says how to report it
in private.

## Report a bug

[Open an issue](https://github.com/kevinklaes/home-assistant-orion-integration/issues)
and say:

- which versions of Home Assistant and of this integration you use;
- what you did, what happened, and what should have happened;
- what the log says. The README's
  [Troubleshooting](README.md#troubleshooting) shows how to turn on debug logging.

Issues are public. Never post an API key, and never post what
`orion_info.py --raw` prints: it is your account's own data. Read everything you
paste or attach first, and replace ids, names and serial numbers with made-up ones.

## Before a large change

Open an issue first, so that nobody writes something that can't be merged.
Requests go only to operations of Orion's official API, as listed in
[`openapi.json`](openapi.json); a test checks this.

## How a pull request gets in

Development happens on the maintainer's own server, which isn't open to others.
GitHub has a copy of `main`, and it is the place for issues, pull requests and
private security reports.

A pull request on GitHub gets the checks of
[`github.yml`](.github/workflows/github.yml): the lint, the unit tests, and the
checks of Home Assistant (hassfest) and HACS. They may have to wait until the
maintainer allows them. It isn't merged with GitHub's button:

1. The maintainer takes an accepted change over to that server, where the specs are
   checked too.
2. Once it is merged there, it reaches GitHub's `main` with the next copy. You stay
   named as the author of the commit.
3. Your pull request is then closed with a note. Closed doesn't mean rejected.

## Set up

You need [uv](https://docs.astral.sh/uv/) and Python 3.11 or later.

```bash
uv sync --locked
```

## Checks

The unit tests need no Home Assistant, no bed and no API key, and they never leave
your machine:

```bash
uv run pytest
```

The lint checks that the JSON files load and the Python files compile:

```bash
uv run python -c "import json; json.load(open('custom_components/orion_sleep/manifest.json')); json.load(open('hacs.json'))" \
  && uv run python -m py_compile custom_components/orion_sleep/*.py \
  && uv run python -c "import orion_info"
```

The entities, the setup dialog and the upgrade from 1.x aren't run by any test,
because that takes Home Assistant itself. If you change them, try them in a Home
Assistant of your own, or say that you couldn't.

[AGENTS.md](AGENTS.md) describes the code: the files, the API operations it uses,
where each entity gets its value, and what isn't confirmed yet.

## Specs

- [`openspec/specs/`](openspec/specs/) says what the integration does today, one
  `<area>/spec.md` per area.
- A pull request that changes behaviour adds `openspec/changes/<name>/` (a
  proposal, the spec changes and a task list) and archives it with the pinned
  OpenSpec before merging. The `specs` job on the maintainer's server checks this.
- `scripts/check-specs.sh` runs the same check locally. It needs Node 22.20.0 or
  later and installs OpenSpec into `bin/`.
- CI, docs and dependency changes need no spec.

If OpenSpec is new to you, describe the change in the pull request, and the
maintainer helps with the spec.

## What a pull request needs

1. **One topic.** Describe what it was like before, and what it is like after.
2. **The unit tests and the lint pass.**
3. **A test** for what you changed, where the tests can reach it.
4. **The spec, if behaviour changes**, as above.
5. **A bullet under `## Unreleased`** at the top of [CHANGELOG.md](CHANGELOG.md),
   written for people who use the integration. Add the heading if it isn't there.
   Leave the version alone: raising it in `manifest.json` makes a release.

## Rules for the code

- **Only made-up data in tests.** Never put an API key or a real answer from Orion
  into a test, not even a shortened one. Use invented ids such as `dev-test-1`.
- **The API key stays out of logs and error texts.**
- **`api_errors.py`, `parsing.py`, `migration.py`, `hub_health.py` and `faults.py`
  use only the standard library** and no relative imports, so that they can be tested
  without Home Assistant. Entity classes hold no logic of their own.
- **`strings.json` and `translations/en.json` are identical.** Change both.

## License of your contribution

This fork's own work is licensed under the GNU General Public License, version 3 or
any later version ([LICENSE](LICENSE)); [NOTICE](NOTICE) says what comes from the
original project. By submitting something for inclusion you agree that it is
licensed under GPL-3.0-or-later too. You keep the copyright in what you wrote.
