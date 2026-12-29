# Security policy

## Supported versions

Only the latest release receives fixes.

## Reporting a vulnerability

Please do not open a public issue. Report it privately through [GitHub security advisories](https://github.com/Joni-Lover/wyoming-tinyasr/security/advisories/new). Include the app version, what an attacker can do and how to reproduce it. You can expect an answer within two weeks.

## Scope

The app listens for Wyoming requests on the internal Home Assistant network without authentication, as the protocol has none. No port is published on your local network unless you change the app's configuration.
