# Security policy

This policy covers Beehive, the code in this repository. Beehive is a separate project from Plane, on which it is based: do not send reports about Beehive to Plane.

## Report a vulnerability

Report it privately with [GitHub's form for security advisories](https://github.com/leoliu5550/beehive/security/advisories/new) (the **Security** tab of the repository, then **Report a vulnerability**). Do not open a public issue or pull request that describes it.

If the form is not available, open an [issue](https://github.com/leoliu5550/beehive/issues) that only asks for a private way to report a security problem, without any details of it.

Please include:

- the commit or version of Beehive, and how you run it
- the steps to reproduce the problem, and what an attacker gains
- whether you know it to exist in an unmodified version of Plane, too

If it does, Plane's users are affected as well, and Plane has its [own security policy](https://github.com/makeplane/plane/security/policy). Tell us in your report whether you have informed them.

## What we ask

- Keep the problem confidential until it is fixed or a date to publish it is agreed.
- Test only on your own installation. Others run Beehive on their own servers, and this project cannot give permission to test those.
- Do not read, change or keep data of other people.

## What to expect

Beehive is maintained by a small number of people, without a guaranteed response time. We will answer in the advisory, work on a fix there with you, and name you in the published advisory if you want that.

Fixes are made on the main branch. There are no separate security releases for older versions.

## Out of scope

- Attacks that need physical access to a device or control of the network between the user and the server
- Spoofed content or text injection without a way to change HTML or CSS
- Email spoofing, and missing DNSSEC, CAA or CSP records
- Missing `Secure` or `HttpOnly` flags on cookies that are not sensitive
