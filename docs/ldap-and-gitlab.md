# LDAP sign-in and GitLab issue sync

Both are off by default. Their settings are in `apps/api/.env`, which `./setup.sh` creates. After a change, run `docker compose up -d` again.

## LDAP / Active Directory sign-in

People sign in with their directory email or user principal name, and their directory password. Local passwords then only work for the instance admin at `/god-mode/`.

The sign-in page then has one form for the company account. Signing up, codes by email, and resetting, setting or changing a password in Beehive are off, and the server refuses them too: whoever is disabled in the directory cannot sign in another way. People cannot change the email address of their account either, as it comes from the directory. Two things are not affected:

- API tokens keep working.
- Google, GitHub, GitLab and Gitea sign-in, if the instance admin turned them on, do not ask the directory. Turn them off at `/god-mode/` if only the directory should decide.

The name in Beehive is the display name in the directory. Without one, it is the family and given name, written together if one of them has Chinese, Japanese or Korean characters, and else the part of the mail address before the @. With [roles from groups](#roles-from-active-directory-groups), Beehive takes over changed names whenever it reads the groups and when people sign in, and they cannot change them themselves. A name that is empty in the directory deletes none in Beehive. Without roles from groups, the name is only taken over at the first sign-in.

Somebody who is already signed in stays signed in until their session ends, unless [roles from groups](#roles-from-active-directory-groups) are on. People who forget their password ask whoever runs the directory. The instance admin's own password is reset with `docker compose exec api python manage.py reset_password <email>`.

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

## Roles from Active Directory groups

Beehive can take over who is in the workspace and its projects, and with which role, from groups in Active Directory. It only reads. This is off until a platform admin turns it on, and needs the sign-in above. Other LDAP servers can be used to sign in, but not for this.

What to prepare in Active Directory:

- Groups with the people in them. Their names do not matter, as they are chosen in Beehive. A group can give several roles, and a role can come from several groups. Groups within groups count, and so does the primary group of a person. Distribution groups count like security groups.
- A group for the platform admins. Whoever sets this up must be in it.
- A mail address or user principal name for everybody. No two accounts may share it.
- `LDAP_BASE_DN` must contain the groups and all the people in them.
- The account in `LDAP_BIND_DN` must be able to read the groups, their members, and `userAccountControl` of the people. It needs no right to write.

The first setup:

1. Sign in with your directory account. Its mail must be that of the platform admin who set up the workspace.
2. In the workspace settings, choose the groups for each role. The preview shows who would come, change and go, and who is in none of these groups but stays because of a project. Nothing has changed yet.
3. Turn it on. From then on, groups can also be chosen for each project, with at least one for its leads. Somebody who can be a member must be in it: disabled people and those without a mail address do not count.

What happens then:

- Beehive reads the groups every hour, and those of a person when they sign in. A platform admin can start it at any time.
- People in the groups get an account before they first sign in. They get no email.
- **Whoever is in no chosen group is removed from the workspace**, also people who were added by hand or have no directory account. The same goes for each project with groups. Projects without groups keep their members, as long as these are in the workspace.
- Nobody joins a project with groups by themselves, also not platform admins and people with the right to join any project. Projects without groups are managed by hand and can be joined as before.
- Whoever is only in a group of a project becomes a member of the workspace, or a guest if it is a group of guests. A guest of the workspace is a guest in every project.
- Whoever is disabled or deleted in the directory is removed too, and signed out. If they come back, so do their roles.
- Roles that come from groups cannot be changed in Beehive. People can still be added by hand, until the next time the groups are read.
- The last platform admin always stays, so that somebody can repair the groups.
- If Active Directory cannot be reached or answers only in part, nothing changes.
- If a chosen group was deleted, what it decided on stays as it is until another group is chosen: for a group of a project, the members of this project; for a group of the workspace, its roles and who is in it. Disabled and deleted accounts are removed all the same. Groups of archived projects are not read.

The page in the workspace settings shows when the groups were last read and what went wrong. `docker compose logs worker` has the details.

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

The two `*_CA_CERT_FILE` settings are paths inside the containers, so the file on your server has to be mounted there. LDAP and GitLab need it in both `api` and `worker`. Create `docker-compose.override.yml` next to `docker-compose.yml`:

```yaml
services:
  api:
    volumes:
      - /etc/ssl/company-ca.pem:/certs/company-ca.pem:ro
  worker:
    volumes:
      - /etc/ssl/company-ca.pem:/certs/company-ca.pem:ro
```

Docker Compose adds this file to `docker-compose.yml` by itself. Git ignores it, so `git pull` neither changes it nor conflicts with it. The file on the left must exist: Docker otherwise creates an empty folder in its place. After replacing its content, run `docker compose restart api worker`.
