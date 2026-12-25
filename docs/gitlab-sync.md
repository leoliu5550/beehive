# GitLab sync

English | [繁體中文](./zh-TW/gitlab-sync.md)

Beehive keeps the work items of a project and the issues in GitLab the same, in both directions. Developers can stay in GitLab, and everybody else in Beehive. Each project has its own connection, with its own access token.

## Who may do what

| What                                                                                             | System engineer of the project | Platform admin | Project lead | Project member | Guest | Director |
| ------------------------------------------------------------------------------------------------ | ------------------------------ | -------------- | ------------ | -------------- | ----- | -------- |
| Connect, disconnect, replace the token                                                           | **Yes**                        | **Yes** ¹      | No           | No             | No    | No       |
| Choose the GitLab project or group, the default project, confidential issues, state labels, stop | **Yes**                        | **Yes** ¹      | No           | No             | No    | No       |
| Decide whether new work items are synced                                                         | **Yes**                        | **Yes** ¹      | No           | No             | No    | No       |
| **Sync now**                                                                                     | Yes                            | Yes ¹          | Yes          | No             | No    | No       |
| See the settings                                                                                 | Yes                            | Yes ¹          | Yes          | Yes            | No    | No ²     |
| Turn the sync of a work item on or off, enter time spent and the estimate                        | Yes                            | Yes ¹          | Yes          | Yes            | No    | No ²     |
| Name the system engineer                                                                         | No                             | Yes ³          | No           | No             | No    | Yes ³    |

¹ The settings open only for people who are in the project. A platform admin therefore joins it first, or is put into one of its AD groups.

² Unless they are in the project. Then what counts is their role there.

³ In projects they are in. Where AD groups decide, they choose the group for system engineers instead, also without being in the project. For directors, this comes from the right "Create projects".

> [!IMPORTANT]
> **A project lead cannot set up GitLab, only see the settings and start a sync.** A lead who shall do it also needs the role of system engineer. It is given in addition; they stay lead.

**Make somebody system engineer:**

- **By hand:** project settings, **Members**. Tick **System engineer** in the row of the person.
- **With AD groups:** put the person into the group that is chosen for **System engineer** in this project. It takes effect at the next sync.

Only leads and members can be system engineers, not guests.

## Before you start

1. **Can Beehive reach GitLab?** A server with a public address needs nothing. For one on a private network, whoever runs Beehive's server sets this in `apps/api/.env`, and then runs `docker compose up -d`:

   ```bash
   GITLAB_ALLOWED_HOSTS='gitlab.example.local'
   GITLAB_CA_CERT_FILE='/certs/company-ca.pem'
   ```

   - `GITLAB_ALLOWED_HOSTS`: the host names that may have a private address, separated by commas.
   - `GITLAB_CA_CERT_FILE`: only for a server with an internal CA. It replaces the public CAs. The file has to be mounted, see [CA files](./active-directory.md#ca-files).

2. **What belongs together?** One GitLab project, or a whole group with all its projects and subgroups, for one project in Beehive.

3. **Create an access token in GitLab.** We recommend one that belongs to the GitLab group or project, not to a person:

   | Choice | Value                                                                       |
   | ------ | --------------------------------------------------------------------------- |
   | Where  | GitLab group (or project), **Settings**, **Access tokens**                  |
   | Name   | For example `Beehive`. GitLab shows it as the author of what Beehive writes |
   | Role   | Maintainer                                                                  |
   | Scope  | `api`. Beehive refuses a token without it                                   |
   | Expiry | Note the date. See [when the token has expired](#problems-and-what-to-do)   |

   Give each project a token of its own. The system engineer can choose everything that the token can see. A personal token works too, but then Beehive writes in the name of this person, and stops when they leave.

## Set it up

### 1. Connect

Open the project settings, **GitLab**.

![The form to connect a project with GitLab](./images/en/gitlab-connect.png)

1. Enter the address of the GitLab server (1).
2. Paste the token (2). Beehive stores it encrypted and never shows it again.
3. Click **Connect** (3). Beehive checks at once whether the address and the token work.

### 2. Choose what to sync

![The settings of a connected project](./images/en/gitlab-settings.png)

1. Under **Sync with** (4), choose **A GitLab project** or **A GitLab group**, and then which one.
2. For a group, choose the **Default GitLab project**. New work items go there.
3. **Include confidential issues** is off. If you turn it on, every member of this project in Beehive sees confidential issues and internal notes.
4. Click **Start syncing**.

> [!IMPORTANT]
> **What the first sync does:** all issues of GitLab, open and closed, come to Beehive as work items. Work items that were already in the project stay only in Beehive. You can add single ones later, see [Per work item](#per-work-item).

After that, the page shows:

- **Edit connection** (1), for a new token or another address of the same server, and **Disconnect**
- **Sync now** and **Stop syncing** (2)
- **Sync new work items by default** (3). Turn it off if most work items have nothing to do with GitLab. Existing ones do not change.

At the bottom, **Recent changes** shows who changed what in these settings.

### 3. Labels for states

GitLab only knows open and closed. Beehive shows the state with a label on the issue.

![The labels that stand for the states](./images/en/gitlab-states.png)

- By default, the label is called `status::` and the name of the state, such as `status::In Progress`. Beehive creates it when it is needed.
- Two states need no label: the default state is just open, and the first completed one is just closed.
- States of the groups "Completed" and "Cancelled" close the issue.
- You already have labels of your own? Choose one (1), and click **Save labels** (2). It must exist in GitLab, and two states cannot share one. The issues get the new label with the next sync.

**With a GitLab board:** make a list for each of these labels. Moving a card to another list changes the state in Beehive. Closing an issue without a matching label sets the first completed state, and reopening it the default state.

## How the two sides interact

### What is synced

| In Beehive                                                  | In GitLab                              | Direction         | Good to know                                                                                                                                                                     |
| ----------------------------------------------------------- | -------------------------------------- | ----------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Title, description                                          | Title, description                     | Both              | Pictures in the text are copied, too                                                                                                                                             |
| State                                                       | Open or closed, and a label            | Both              | A change in Beehive is also written as a note with the name of the person                                                                                                        |
| Due date                                                    | Due date                               | Both              |                                                                                                                                                                                  |
| Labels                                                      | Labels                                 | Both              | Name and colour as well. If both changed those, GitLab wins                                                                                                                      |
| Assignees                                                   | Assignees                              | Both              | Only people who are [matched](#who-is-who). GitLab Free takes only one assignee                                                                                                  |
| Module                                                      | Milestone                              | Both              | An issue has only one milestone, so only one module is sent                                                                                                                      |
| Comments                                                    | Comments                               | Both              | Also changing and deleting                                                                                                                                                       |
| Attachments                                                 | Files in a note                        | Both              | Up to the largest size of an upload, 5 MB by default. If you delete a file that was attached in Beehive, its note in GitLab is deleted. No other deletion of a file is passed on |
| Relation "Relates to"                                       | Linked issue                           | Both              | If both are synced. Other relations stay in Beehive                                                                                                                              |
| Reactions (emoji)                                           | Reactions                              | Both              | Only emoji that both sides know                                                                                                                                                  |
| Time spent, time estimate                                   | Time tracking                          | Both              | Kept in GitLab. What you enter in Beehive is written there at once                                                                                                               |
| Parent                                                      | Parent of a task                       | GitLab to Beehive | A parent set in Beehive is not sent                                                                                                                                              |
| Priority, start date, estimate, cycle, links, planned hours | –                                      | **Not synced**    | They stay in Beehive                                                                                                                                                             |
| –                                                           | Weight, iteration, epic, health status | **Not synced**    | They stay in GitLab                                                                                                                                                              |

Of GitLab's work item types, issues, incidents and tasks are synced.

### How fast

| Change                                         | Is on the other side                                                 |
| ---------------------------------------------- | -------------------------------------------------------------------- |
| In Beehive                                     | After a few seconds. If a sync is running, after it has ended        |
| In GitLab                                      | Within about a minute                                                |
| Deleted comments, reactions, parents in GitLab | Within about ten minutes, as Beehive then reads everything once more |

**Sync now** starts it at once. The first sync of many issues takes longer.

### If both sides change the same

Beehive compares each field with what it was after the last sync:

- Changed on one side only: it goes to the other.
- Different fields changed: both changes are kept.
- The same field changed on both sides: **the side edited last wins.**

### Create, delete, move

| What happens                                       | Result                                                                                                                                                     |
| -------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| New issue in GitLab                                | A new work item                                                                                                                                            |
| New work item in Beehive                           | A new issue, if its sync is on. For a group in the default project, or in the one its label names, see below                                               |
| Work item deleted in Beehive                       | The issue **stays** in GitLab, and does not come back to Beehive                                                                                           |
| Issue deleted in GitLab                            | The work item **stays** in Beehive, and is not synced any more. Beehive notices it when the work item is changed                                           |
| Issue moved to another GitLab project              | GitLab closes the old issue and makes a new one. So the old work item is closed as well, and a new one appears if the other project is in the synced group |
| GitLab project archived, or taken out of the group | Its work items stay as they are and are not synced                                                                                                         |

**Choose the GitLab project for a new work item:** if you sync a group, Beehive makes a label for each of its projects, such as `gitlab:warehouse/app`. Put it on the work item **when you create it**. Later it has no effect, and it is not sent to GitLab.

### Who is who

Beehive matches people who are members of both projects:

1. by mail address, if it is the **public email** in their GitLab profile,
2. otherwise by name: the GitLab user name has to be the same as the part of the mail address before the @. `lisa.hart@example.com` is `lisa.hart` in GitLab.

| Written by                      | Is shown as                                                                                                    |
| ------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| Somebody in GitLab, matched     | This person in Beehive                                                                                         |
| Somebody in GitLab, not matched | "GitLab". Comments begin with the person's name                                                                |
| Somebody in Beehive             | In GitLab, the name of the token. Comments and notes about states begin with the person's name and "(Beehive)" |

A new issue does not say in GitLab who created it in Beehive.

### Labels of groups and projects

- If several GitLab projects have a label of the same name, it is one label in Beehive.
- A new label from Beehive is created where you sync: in the group, or in the project.
- Labels from a group **above** can be used. Beehive does not rename or delete them in GitLab.
- Renaming a label on one side renames it on the other.

> [!WARNING]
> Deleting a label in Beehive also deletes it in GitLab, and so from all issues there. The dialog says so before.

### Confidential issues and internal notes

They are not brought to Beehive unless you turn on **Include confidential issues**. If an issue becomes confidential later, its work item stays as it was and is no longer updated. Even with the option on, somebody who is not in the project sees only the number of such a work item in the project overview, not its title.

## Per work item

Not every piece of work belongs in GitLab. A synced project shows a section **GitLab** in each work item.

![The section "GitLab" of a work item](./images/en/gitlab-work-item.png)

1. **Sync to GitLab** turns it on or off. The dialog for a new work item has the same switch.
2. **Open in GitLab** leads to the issue.
3. Enter the time spent, such as `1h 30m`. With a minus sign you subtract time.

- **Off, before there was an issue:** the work item stays only in Beehive.
- **Off, with an issue:** both stay, but changes are no longer copied. Nothing is deleted.
- **On again:** it goes on with the same issue. Changes made meanwhile on both sides are brought together.
- **An older work item**, from before the sync: turn it on, and an issue is created for it.

## Change or stop

| You want to                      | Do this                                     | What happens                                                                                                                   |
| -------------------------------- | ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Replace the token                | **Edit connection**, enter the new token    | The sync goes on                                                                                                               |
| Pause                            | **Stop syncing**                            | Everything stays on both sides. You can start again at any time                                                                |
| Sync with another GitLab project | Choose it under **Sync with** and save      | All its issues are imported. Work items linked to issues outside of it stay in Beehive, but are not synced                     |
| End the connection               | **Disconnect**                              | Beehive deletes the token. Work items and issues stay. If you connect to the same server again, it goes on with the same links |
| Move to another GitLab server    | **Disconnect**, then connect to the new one | The links to the old issues are given up. The issues of the new server are imported as new work items                          |

If you archive the project in Beehive, the sync stops as well.

## Problems and what to do

The page **GitLab** shows "The last sync failed" with the reason. A single failure usually solves itself, as Beehive tries again every minute.

| What you see                                               | Reason and solution                                                                                                                                          |
| ---------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| "GitLab answered 401 …"                                    | The token has expired or was revoked. Nothing is lost: create a new one in GitLab, and enter it under **Edit connection**. The changes made meanwhile follow |
| "GitLab answered 403 …"                                    | The role of the token is too low. Use Maintainer                                                                                                             |
| "The token needs the "api" scope"                          | Create a new token with this scope                                                                                                                           |
| "The GitLab address cannot be used … GITLAB_ALLOWED_HOSTS" | The server has a private address. Enter its name as in [Before you start](#before-you-start)                                                                 |
| "GitLab could not be reached: SSLError"                    | The certificate is from an internal CA. Set `GITLAB_CA_CERT_FILE`, and mount the file in `api` **and** `worker`                                              |
| "The default GitLab project is archived …"                 | Choose another default project                                                                                                                               |
| "The stored GitLab token cannot be read"                   | `SECRET_KEY` in `apps/api/.env` has changed. Enter the token again                                                                                           |
| A file "is too large"                                      | It stays on its side. The limit is `FILE_SIZE_LIMIT`, see [Install](./install.md#more-settings)                                                              |
| "This GitLab is too old to sync reactions and parents"     | Everything else is synced. Pictures and files from GitLab also need version 17.4 or newer                                                                    |
| A work item does not appear in GitLab                      | Is **Sync to GitLab** on? Was it created before the sync began? Is it archived, a draft, or a request in intake?                                             |
| An issue does not appear in Beehive                        | Is it confidential? Is its project in the synced group, and not archived? Was its work item deleted in Beehive?                                              |
| An assignee is missing                                     | They are not matched, see [Who is who](#who-is-who), or are a guest in Beehive                                                                               |

More details are in the log of the server: `docker compose logs worker`.
