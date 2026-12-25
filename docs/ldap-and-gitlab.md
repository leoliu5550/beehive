# LDAP sign-in and GitLab issue sync

Both are off by default. Their settings are in `apps/api/.env`, which `./setup.sh` creates. After a change, run `docker compose up -d` again.

## LDAP / Active Directory sign-in

People sign in with their directory email or user principal name, and their directory password. Local passwords then only work for the instance admin at `/god-mode/`.

```bash
IS_LDAP_ENABLED=1
LDAP_SERVER_URL='ldaps://dc01.example.local:636'
LDAP_BIND_DN='CN=Beehive Svc,OU=Service Accounts,DC=example,DC=local'
LDAP_BIND_PASSWORD='pa$$word#1'
LDAP_BASE_DN='DC=example,DC=local'
LDAP_CA_CERT_FILE='/certs/company-ca.pem'
```

- `LDAP_SERVER_URL` must start with `ldaps://`, so that passwords are never sent unencrypted.
- `LDAP_BIND_DN` is an account that may only read. It is used to look people up under `LDAP_BASE_DN`.
- `LDAP_CA_CERT_FILE` is the certificate authority (CA) that signed the server's certificate. Leave it empty if it is a public one.

If nobody can sign in, `docker compose logs api` shows the cause; the sign-in page does not.

## GitLab issue sync

Each project has its own connection to GitLab, with its own token. A system engineer of the project or a platform admin sets it up in the project's settings. A GitLab server with a public address needs nothing in `apps/api/.env`. For one on a private network:

```bash
GITLAB_ALLOWED_HOSTS='gitlab.example.local'
GITLAB_CA_CERT_FILE='/certs/company-ca.pem'
```

- `GITLAB_ALLOWED_HOSTS` lists the host names that may resolve to a private address, separated by commas.
- `GITLAB_CA_CERT_FILE` is only for a server with an internal CA. It replaces the public CAs.

## Values with special characters

Put values in single quotes, as above. Without quotes, `$` and `#` change or cut the value; in double quotes, `$` still does.

- Inside single quotes everything is kept as written, except that a single quote is written `\'`: `'it\'s'`.
- To check a value, run `docker compose config api`. It prints secrets, and it shows every `$` as `$$`.

## CA files

The two `*_CA_CERT_FILE` settings are paths inside the containers, so the file on your server has to be mounted there. LDAP needs it in `api`, GitLab in both `api` and `worker`. Create `docker-compose.override.yml` next to `docker-compose.yml`:

```yaml
services:
  api:
    volumes:
      - /etc/ssl/company-ca.pem:/certs/company-ca.pem:ro
  worker: # only for GitLab
    volumes:
      - /etc/ssl/company-ca.pem:/certs/company-ca.pem:ro
```

Docker Compose adds this file to `docker-compose.yml` by itself. Git ignores it, so `git pull` neither changes it nor conflicts with it. The file on the left must exist: Docker otherwise creates an empty folder in its place. After replacing its content, run `docker compose restart api worker`.
