# Security policy

## Supported versions

Only the latest release (the newest `v*` tag) gets fixes. Before the first tag, `main` is the supported version.

## Reporting a vulnerability

Report it privately through GitHub: **Security** tab → **Report a vulnerability**
(<https://github.com/evocaslab/machine-stress/security/advisories/new>). Do not open a public issue for it. If you
cannot use GitHub, email **[security@evocaslab.com](mailto:security@evocaslab.com)**.

Include what you found, how to reproduce it and the version. A first answer comes within a week.

## Scope

machine-stress runs loads on the local machine and reads sensors; it never sends data anywhere and never runs `sudo`.
A way to bypass the temperature limits, to leave a load running after the tool exits, or to make the Docker backend
less isolated than documented counts as a vulnerability.
