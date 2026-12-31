# Security policy

This integration holds an Orion API key. The key acts as its owner: whoever has it
can change the bed's temperature, power and schedule, and read the owner's sleep
data. So please report anything that looks wrong, even if you aren't sure.

**If your own key got out,** revoke it first at
[docs.orionsleep.com/api-keys](https://docs.orionsleep.com/api-keys). Home Assistant
then asks for a new one.

## Report a problem in private

Don't open a public issue or pull request for a security problem.

On GitHub, open the repository's **Security** tab and choose **Report a
vulnerability**. Only the maintainer can read the report. If the button isn't there,
open an issue that says only that you want to report a security problem, with no
details, and the maintainer will arrange a private way.

Please include:

- the versions of this integration and of Home Assistant;
- what you did, what happened, and what should have happened;
- steps that show it, if you have them.

Never send an API key, not even in a private report, and replace ids, names and
serial numbers with made-up ones.

This is a small volunteer project. There is no bounty and no fixed response time.
Please give the maintainer a fair chance to fix the problem before you publish it.

## Which versions get fixes

Only the latest release. A fix comes as a new release, which HACS offers as an
update; older releases don't get it.

## What counts

Report it here if the integration or `orion_info.py`:

- lets an API key get out, for example into a log, an error text or a request to
  somewhere other than Orion's API;
- changes the bed when nobody asked for it, or changes a different side, setting or
  bed than the one you chose;
- shows one person's sleep data as another's;
- can be made to do any of this by a crafted answer from the network.

Problems in other projects belong to them: Orion's API, app and bed to Orion, and
[Home Assistant](https://www.home-assistant.io/security/) and
[HACS](https://github.com/hacs/integration) to those projects. If you can't tell
whose problem it is, report it here.

## What the integration doesn't protect against

These are known limits, not vulnerabilities:

- **Access to your Home Assistant.** Home Assistant stores the API key unencrypted in
  its configuration folder, and so do its backups unless they are encrypted. Everyone
  who can use its dashboards can control the bed.
- **What a key may do.** An Orion key acts as its owner's account. The integration
  can't limit it further.
