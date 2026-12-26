# Security and privacy

RoleAtlas is for local use by one trusted desktop user. The server binds to loopback. Do not expose it on a network or treat it as a multi-user service. The offline demo is the default.

## Data flow and threat model

* Spoofing. Live mode uses HTTPS with certificate checks, fixed Arbeitnow and Ashby origins, public address checks and no redirect following. Only listed Ashby jobs on the configured boards are considered. Manually reviewed destinations use a separate browser allowlist. The server never fetches individual employer links. Listings may still be inaccurate.
* Tampering. Treat source fields as data. Enforce size limits, a restricted URL format and an exact server file list. Only use trusted local files and a private writable directory. Cache replacement is atomic.
* Repudiation. The board does not perform transactions. Only the source and snapshot time are displayed. No application is recorded or sent.
* Disclosure. The server stores selected public listing metadata in an ignored cache. The browser stores bookmarked listing IDs. Clear site data to erase bookmarks. Other processes on the same host may access the loopback feed. Live requests expose the client IP to the provider. External links open only on user action.
* Denial of service. Sampling is bounded and sequential with socket timeouts. Close the server when idle. A stale snapshot is possible during outages.
* Elevation of privilege. No remote commands, writable HTTP routes, file uploads, arbitrary URLs or third-party scripts. The local user controls the files and runtime.

Never include credentials, user profiles, real applications, browser exports or local caches in issues, screenshots or commits. Review tracked files and history before sharing forks. Provide a minimal fictional reproduction for bugs. A hosted version would need separate authentication, isolation, abuse controls and a security review.
