# Notice

Beehive is a modified version of Plane Community Edition.

## Origin

- Original work: Plane, <https://github.com/makeplane/plane>
- Version it is based on: 1.5.2, upstream commit `eb31f147f`
- Copyright of the original work: Copyright (c) 2023-present Plane Software, Inc. and contributors
- Source code of this version: <https://github.com/leoliu5550/beehive>

The copyright notices of the original work are kept in its files. The changes are copyright of their authors; the Git history shows who made each one and when.

## License

The original work and the changes are licensed under the GNU Affero General Public License, version 3 only (AGPL-3.0-only). The full text is in [LICENSE.txt](./LICENSE.txt). There is no warranty.

Third-party packages that Beehive uses come under their own licenses.

## Modifications

Beehive has been modified since 23 December 2026. The Git history after commit `eb31f147f` is the complete record.

### Changes

Newest first. Add a line for each change that people who use or run Beehive notice.

- 2026-12-24: Projects can be kept in sync with GitLab issues, in both directions.
- 2026-12-24: People can sign in with LDAP / Active Directory.
- 2026-12-24: All code that reported data to Plane was removed, with its setting. The server no longer checks for new versions of Plane, and pages, demo content and emails no longer load files from Plane's or other public servers. "What's new" opens this file.
- 2026-12-24: The project is named Beehive in its documentation, settings and page titles, and has its own logo in place of Plane's.
- 2026-12-24: Without a configured sender, emails come from Beehive at the mail account's address or the domain of the server, no longer from Plane's address.
- 2026-12-24: The sign-in pages no longer show Plane's customers or ask people to agree to Plane's terms.
- 2026-12-24: The apps link to the source code of this version, and to its issues instead of Plane's support.
- 2026-12-24: Beehive is run from source with the `docker-compose.yml` in the root folder. The installers for Plane's published images were removed.
- 2026-12-23: Guests can confirm files they uploaded themselves through the API.

## Names and logos

"Plane", its logo and its other marks belong to their owner. The license of the code gives no right to them. They appear here only to say where the code comes from, and in places that have not been renamed yet.

The Beehive logo, icons and illustrations, the pictures of the bee, belong to their owner.

Beehive is not affiliated with, sponsored by or endorsed by Plane Software, Inc.
