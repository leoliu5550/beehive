# Active Directory

English | [繁體中文](./zh-TW/active-directory.md)

Beehive can work with Active Directory (AD) in two steps. The second needs the first:

1. **Sign-in:** people use their company account.
2. **Groups:** AD groups decide who has access, with which role, and who is in which project.

Both are off by default. Beehive only reads from the directory and never writes to it. Other LDAP servers can be used to sign in, but not for the groups.

Without AD, everything in Beehive works too. See [Getting started](./getting-started.md#without-active-directory).

## 1. Turn on the sign-in

This is done by whoever runs the server, in `apps/api/.env`:

```bash
IS_LDAP_ENABLED=1
LDAP_SERVER_URL='ldaps://dc01.example.local:636'
LDAP_BIND_DN='CN=Beehive Svc,OU=Service Accounts,DC=example,DC=local'
LDAP_BIND_PASSWORD='pa$$word#1'
LDAP_BASE_DN='DC=example,DC=local'
LDAP_CA_CERT_FILE='/certs/company-ca.pem'
```

| Setting                              | What to enter                                                                                                                        |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------ |
| `LDAP_SERVER_URL`                    | Must start with `ldaps://`, so that passwords are never sent unencrypted                                                             |
| `LDAP_BIND_DN`, `LDAP_BIND_PASSWORD` | A service account that may only read                                                                                                 |
| `LDAP_BASE_DN`                       | The part of the directory in which all people, and later all groups, are                                                             |
| `LDAP_CA_CERT_FILE`                  | The certificate authority (CA) that signed the server's certificate, see [CA files](#ca-files). Leave it empty if it is a public one |

Then run `docker compose up -d` in the folder of Beehive. See also [values with special characters](#values-with-special-characters).

> [!IMPORTANT]
> Try to sign in before you go on. If nobody can, `docker compose logs api` shows the cause. The sign-in page does not.

### What changes with it

- The sign-in page has one form, for the company account. People enter their mail address or user principal name, and their password from the directory.
- Signing up, codes by email, and setting or changing a password in Beehive are off, also on the server. Whoever is disabled in the directory cannot sign in another way.
- Local passwords only work for the platform admin at `/god-mode/`. That password is reset with `docker compose exec api python manage.py reset_password <email>`.
- People cannot change the mail address of their account, as it comes from the directory.
- The name is the display name in the directory. Without one, it is made from the family and given name, or else from the part of the mail address before the @. An empty name in the directory deletes none in Beehive.

Two things are not affected:

- API tokens keep working.
- Sign-in with Google, GitHub, GitLab or Gitea, if turned on, does not ask the directory. Turn them off at `/god-mode/` if only the directory should decide.

> [!WARNING]
> With the sign-in alone, somebody who is disabled in the directory stays signed in until their session ends. Only the groups sign them out.

## 2. Prepare the groups

In the directory you need:

- **Groups with the people in them.** The names do not matter. A group can give several roles, and a role can come from several groups. Groups within groups count, also the primary group of a person and distribution groups.
- **A group for the platform admins.** Whoever sets this up must be in it.
- **A mail address or user principal name for everybody.** No two accounts may share it.
- **`LDAP_BASE_DN`** must contain the groups and all people in them.
- **The service account** must be able to read the groups, their members, and `userAccountControl` of the people. It needs no right to write.

An example that is easy to manage:

| Group                                             | Gives                                       |
| ------------------------------------------------- | ------------------------------------------- |
| `Platform-Admins`                                 | Platform admin                              |
| `Directors`                                       | Director                                    |
| `All-Staff`                                       | Member                                      |
| `WMS-PM`, `WMS-System-Engineers`, `WMS-Engineers` | The roles in the project "Warehouse system" |

## 3. Choose the groups

Sign in with your directory account. Its mail address must be that of the platform admin who set up the workspace. Then open the workspace settings, **AD groups**.

![The page "AD groups" with the groups for each role](./images/en/ad-groups.png)

1. Click **Add group** (3) next to a role, search for the group and choose it. Do this for each role.
2. Click on a number (2) to see who is in the group. This is read from the directory at this moment.
3. Click **Preview and turn on**, or **Preview changes** if groups are already on. Beehive shows who gets access, who gets another role and who loses access.
4. Read the preview (1). Check that you are not among those who lose access.
5. Click **Turn on**, or **Apply changes** (2).

![The preview, which shows two people who would get another role](./images/en/ad-preview.png)

Not sure yet? **Save without turning on** keeps your choice, and nothing changes.

> [!WARNING]
> **Whoever is in no chosen group is removed from the workspace**, also people who were added by hand or have no directory account. The preview lists them under "Lose access to the workspace". Their work items and comments stay.

![The people in the group "Directors"](./images/en/ad-group-people.png)

## Groups for a project

Once groups are on, they can also be chosen for each project: project settings, **Members**, **AD groups**. Platform admins and people with "Create projects" can do this, also without being in the project.

- At least one group for the project lead is needed, and somebody who can lead must be in it. Disabled people and those without a mail address do not count.
- There is a row for **Project lead**, **System engineer**, **Project member** and **Guest**.
- After saving, whoever is in none of these groups leaves the project, also those added by hand, and you.
- Nobody can join such a project by themselves, not even a platform admin.
- Projects **without** groups stay as they are: their members are managed by hand.

Whoever is only in a group of a project becomes a member of the workspace as well, or a guest if it is a group of guests. A guest of the workspace is a guest in every project.

If you remove all groups of a project, its members stay and are managed by hand from then on.

## What happens then

- Beehive reads the groups **every hour**, those of a person when they **sign in**, and at once when you click **Sync now** (1).
- People in the groups have an account before they first sign in. They get no email.
- Whoever is disabled or deleted in the directory is removed and signed out. If they come back, so do their roles.
- Names that change in the directory change in Beehive too. People cannot change their name themselves.
- Roles that come from groups can only be changed in the directory. You can still add people by hand, but they stay only until the next sync if they are in no group.

**What protects you:**

| Case                                          | What happens                                                                                                                                                          |
| --------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| AD cannot be reached, or answers only in part | Nothing changes                                                                                                                                                       |
| A chosen group was deleted                    | What it decided on stays as it is until you choose another one: the members of the project, or the roles of the workspace. Disabled accounts are removed all the same |
| The group for platform admins is empty        | The last platform admin stays, and is told                                                                                                                            |
| A project loses its last lead                 | Platform admins, and people with "Follow changes of roles", are told in their inbox                                                                                   |

Groups of archived projects are not read.

## See what a sync has changed

The page **AD groups** shows at the top when the groups were last read, and whether it failed. Below, under **Sync history**, are the syncs. Those on schedule that changed nothing are left out. Click **Show changes** to see who came, left or got another role, and through which group. The newest 200 are kept.

![What a sync has changed: a member became director](./images/en/ad-history.png)

Why does somebody have access? Workspace settings, **Members**, menu next to the name, **Projects and groups**.

## Turn it off

**Turn off** stops using the groups. Nobody loses access or a role, and the chosen groups are kept. From then on, everything is managed by hand again.

## Problems

| What you see                                            | What to do                                                                                                          |
| ------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| Nobody can sign in                                      | `docker compose logs api`. Often it is the certificate: see [CA files](#ca-files)                                   |
| "AD refused the service account"                        | Check `LDAP_BIND_DN` and `LDAP_BIND_PASSWORD`, also for [special characters](#values-with-special-characters)       |
| "AD could not be reached, or did not answer completely" | Is the server running? The `worker` must reach it too, and needs the CA file. Details: `docker compose logs worker` |
| Somebody is missing, and is listed under "Left out"     | They have no mail address in the directory, or it belongs to another account                                        |
| A group is shown as "Not found"                         | It was deleted, or is outside `LDAP_BASE_DN`. Choose another one                                                    |
| Somebody still has their old role                       | Click **Sync now**, or let them sign in again                                                                       |

## Values with special characters

Put values in `apps/api/.env` in single quotes, as above. Without quotes, `$` and `#` change or cut the value. In double quotes, `$` still does.

- Inside single quotes everything is kept as written, except that a single quote is written `\'`: `'it\'s'`.
- To check a value, run `docker compose config api`. It shows every `$` as `$$`.

> [!WARNING]
> `docker compose config` prints passwords and secrets. Do not send its output to anybody.

## CA files

`LDAP_CA_CERT_FILE` and `GITLAB_CA_CERT_FILE` are paths **inside the containers**, so the file on your server has to be mounted there. `api` and `worker` both need it.

1. Create `docker-compose.override.yml` next to `docker-compose.yml`:

   ```yaml
   services:
     api:
       volumes:
         - /etc/ssl/company-ca.pem:/certs/company-ca.pem:ro
     worker:
       volumes:
         - /etc/ssl/company-ca.pem:/certs/company-ca.pem:ro
   ```

2. Check that the file on the left exists. Otherwise Docker creates an empty folder in its place.
3. With [prebuilt images](./install.md#prebuilt-images), add `:docker-compose.override.yml` at the end of `COMPOSE_FILE` in `.env`. Without this setting, Docker Compose reads the file by itself.
4. Run `docker compose up -d`.

Git ignores this file, so an upgrade does not touch it. After replacing the content of the certificate, run `docker compose restart api worker`.
