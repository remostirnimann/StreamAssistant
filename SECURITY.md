# Security policy

## Supported versions

Security fixes go into the newest release of Stream Assistant. The integration and the
bridge share one version, so update both. While a beta is the newest release, fixes go
into the next beta and the next stable release.

| Version | Supported |
| --- | --- |
| Newest release (stable or beta) | Yes |
| Older releases | No, please update |

## Reporting a vulnerability

Please do **not** open a public issue for a security problem. Report it privately on
GitHub instead:
[Report a vulnerability](https://github.com/remostirnimann/StreamAssistant/security/advisories/new)
(*Security → Report a vulnerability*).

Helpful in the report:

- the affected part (Home Assistant integration, bridge, add-on, installer) and version
- what an attacker can do, and what they need for it (network access, a Home Assistant
  user, an admin user, physical access to the computer)
- steps to reproduce, or a proof of concept

You get an answer within a week. Stream Assistant is maintained in spare time, so a fix
may take longer; you will be told how it goes and credited in the advisory unless you
prefer not to be.

## Scope

Stream Assistant is meant for a local network (see the [terms of use](docs/terms.md)). The
bridge only accepts paired clients and the editor only admins of Home Assistant; reports
that break these boundaries are especially welcome.
