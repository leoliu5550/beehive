# How Beehive is managed

English | [繁體中文](./zh-TW/management-model.md)

This page explains the logic behind the rules. The full table of rights is in [Roles and permissions](./roles-and-permissions.md), and the steps are in the other chapters.

## The idea in five sentences

1. The whole company works in **one workspace**, and every piece of work belongs to a **project**.
2. A project is **private**: only the people in it see what its work items say.
3. There are **two levels of roles**: one for the company, one for each project.
4. **Numbers may cross the border of a project, contents may not**: who plans people sees hours, not work items.
5. Each fact is kept **in one place**, for example in Active Directory or in GitLab, and Beehive follows it.

```mermaid
flowchart TB
  AD["Active Directory<br>who works here, in which groups"] -.->|gives roles| C
  AD -.->|gives roles| P
  subgraph W["Workspace: the company"]
    C["Company level<br>platform admin, own roles, member, guest"]
    C --> P["Projects<br>lead, system engineer, member, guest"]
    P --> I["Work items<br>state, assignees, due date"]
    H["Planning<br>hours, holidays, absence"]
    P --> H
  end
  I <-.->|both directions| G["GitLab issues"]
```

Active Directory and GitLab are optional. Without them, everything is managed by hand in Beehive.

## One company, one workspace

Do not make a workspace for each department. People, planned hours, holidays and roles belong to one workspace and are not shared with another one. Somebody who works in two workspaces would look free in both.

Projects do what departments need: a new project is private, and people who are not in it cannot open it. A project that everybody may find and join can be made public in its settings by a platform admin.

## Two levels of roles

| Level   | Answers the question                               | Roles                                                             |
| ------- | -------------------------------------------------- | ----------------------------------------------------------------- |
| Company | What may this person do beyond their own projects? | Platform admin, roles of your own such as Director, Member, Guest |
| Project | What does this person do in this project?          | Project lead, System engineer, Project member, Guest              |

Why two? Somebody can lead one project and only help in another. And somebody who runs the platform need not read every project.

- **One person can have several roles.** Being lead in one project says nothing about the others. With Active Directory, somebody can also have several roles of your own at the company level; their rights add up.
- **Every project needs a lead.** The lead manages members and their roles, states and labels, and plans the hours. Beehive therefore refuses to remove the last lead by hand.
- **The system engineer is chosen per project.** This is an addition to being a member or lead. It allows one thing: to [connect the project with GitLab](./gitlab-sync.md). The access token belongs to somebody who knows GitLab, and this is often not the lead.
- **A platform admin manages, and does not automatically take part.** See [who sees what](#who-sees-what).

## Who decides what

| Decision                                  | Who                                                                                                                     | More                                                  |
| ----------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------- |
| Who has access to Beehive                 | Platform admins, or the groups in Active Directory                                                                      | [Getting started](./getting-started.md)               |
| Which roles there are, who has them       | Platform admins, or the groups                                                                                          | [Roles](./roles-and-permissions.md)                   |
| Creating a project                        | Platform admins, and roles with "Create projects"                                                                       | [Projects](./projects.md)                             |
| Who leads a project                       | Its leads; platform admins and roles with "Create projects", once they are in the project; or the groups of the project | [Projects](./projects.md#members-and-leads)           |
| Who the system engineers of a project are | Platform admins and roles with "Create projects", once they are in the project; or the groups of the project            | [Projects](./projects.md#members-and-leads)           |
| Who is in a project                       | Its leads, or the groups of the project                                                                                 | [Projects](./projects.md#members-and-leads)           |
| The connection with GitLab                | System engineers of the project, and platform admins                                                                    | [GitLab sync](./gitlab-sync.md#who-may-do-what)       |
| Planned hours                             | Project leads for their projects; roles with "Plan hours in all projects" for all                                       | [Planning](./planning.md)                             |
| Working hours and holidays                | Platform admins                                                                                                         | [Holidays](./holidays-and-absence.md)                 |
| An absence                                | The person; the leads of their projects; roles with "Plan hours in all projects"                                        | [Absence](./holidays-and-absence.md#absence)          |
| Archiving a project                       | Its leads; people with "Create projects" who are in it                                                                  | [Projects](./projects.md#archive-or-delete-a-project) |
| Deleting a project                        | Only platform admins                                                                                                    | [Projects](./projects.md#archive-or-delete-a-project) |
| Deleting a work item                      | Its creator and the project leads; several at once only project leads                                                   | [Work items](./work-items.md#archive-and-delete)      |

Directors are not built in as people: "Director" is a prepared role with all six additional rights. Nobody has it until a platform admin gives it to somebody. You can change or delete it, or make other roles.

## Who sees what

|                               | The contents of work items                        | The numbers of a project    | The hours of a person                                                         |
| ----------------------------- | ------------------------------------------------- | --------------------------- | ----------------------------------------------------------------------------- |
| Member of the project         | Yes                                               | Yes                         | Of the people in the project                                                  |
| Project lead, system engineer | Yes                                               | Yes                         | Of the people in the project; from other projects only its name and the hours |
| Director (all six rights)     | Only in their own projects                        | Of all projects             | Of everybody                                                                  |
| Platform admin                | Only in their own projects                        | Of all projects             | Of everybody                                                                  |
| Guest of the project          | Only their own, unless the project shows them all | Not in the project overview | No                                                                            |

What this means in practice:

- A lead who needs somebody sees that this person is taken on Monday for 6 hours by "Production monitoring", and who leads that project. They do **not** see which work items it is about. They can talk to the other lead.
- In the project overview, somebody with the right to see all projects can click on a number. For a project that they are not in, they see titles, people and due dates, and cannot open the work items.
- Platform admins and people with "Join any project" can join a project by themselves. The leads of the project are then told in their inbox. If groups in Active Directory decide about the project, nobody can join by themselves, not even a platform admin.

> [!NOTE]
> Who runs the server has access to the database, and so technically to everything. The rules above are about the app.

## Where the truth lies

| Fact                             | With the connection                                  | Without it       |
| -------------------------------- | ---------------------------------------------------- | ---------------- |
| Who has which role               | **Active Directory.** The groups are the only source | Beehive, by hand |
| Name and mail address            | **Active Directory**                                 | Beehive          |
| Work items                       | **Beehive and GitLab**, both sides may be changed    | Beehive          |
| Planned hours, holidays, absence | Beehive                                              | Beehive          |

- **Active Directory:** once groups are on, roles that come from them can only be changed in the directory. You can still add somebody by hand, but the next sync takes them out again if they are in no chosen group. The sync runs every hour. For a project, this counts once groups are chosen for it.
- **GitLab:** a change on one side goes to the other. If both sides changed the same field since the last sync, the side edited last wins. See [how the two sides interact](./gitlab-sync.md#how-the-two-sides-interact).

## Hours

The free hours of somebody on a day are calculated like this:

> Working hours of the day − absence − ordinary planned hours of all projects = free hours

- The **working hours** are the same for everybody: by default Monday to Friday, 09:00 to 18:00 with an hour of lunch, so 8 hours. On a holiday there are none, on an extra working day there are.
- **Planned hours of a project** are what is booked for it or what its [work items](./planning.md#from-work-items) take, whichever is more on that day.
- **Overtime** is planned separately and takes nothing from the free hours.
- **Open positions**, hours planned without a person, take nobody's time.
- Archived projects do not count.

| Situation                                            | What Beehive does                                                                               |
| ---------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| More hours than are free                             | Refuses. Only who has "Plan hours in all projects" can choose "Book anyway"                     |
| Enough time, if the person were not away             | Asks. Everybody who may plan can still do it                                                    |
| All chosen days are days off                         | Asks whether the hours count as overtime                                                        |
| More than 24 hours on a day                          | Refuses, for everybody                                                                          |
| Somebody enters an absence, and work is planned then | Saves the absence and lists what is planned. The planned hours stay: people decide, not Beehive |

## Safeguards

- **There is always a platform admin.** The last one cannot be removed, also not by the groups.
- **A project does not lose its lead unnoticed.** By hand it is refused. If a change in Active Directory does it, platform admins and people with "Follow changes of roles" are told in their inbox.
- **Active Directory cannot be reached or answers only in part?** Then nothing is changed. If a chosen group has been deleted, what it decided on stays as it is.
- **Before groups take effect,** a preview shows who gets, changes and loses access.
- **People are told** in their inbox when their own role changes. Platform admins and people with "Follow changes of roles" are told of the roles of others.

Where to look up what happened:

| What                                         | Where                                                                           |
| -------------------------------------------- | ------------------------------------------------------------------------------- |
| Who changed roles                            | Workspace settings, **Roles**, **Recent changes**                               |
| What each sync with Active Directory changed | Workspace settings, **AD groups**, **Sync history**                             |
| Which access somebody has, and why           | Workspace settings, **Members**, menu next to the name, **Projects and groups** |
| Who changed the GitLab connection            | Project settings, **GitLab**, **Recent changes**                                |
| Who changed a work item                      | The work item, **Activity**                                                     |

## Typical cases

**Somebody new**

1. With Active Directory: put the person into the group for members, and into the group of the project. The account is there after the next sync, or when they sign in.
2. Without: a platform admin invites them, and the project lead adds them to the project.

**A new project**

1. Somebody with the right creates it and names the lead.
2. The lead adds members, or groups are chosen.
3. If GitLab is used, a system engineer is named, who connects it.
4. The lead plans the hours.

**Somebody moves to another project**

1. Give their open work items to somebody else.
2. Look for hours planned after the last day, and delete or reassign them.
3. Take them out of the old project and add them to the new one, by hand or with the groups.

**Somebody leaves**

1. Do they lead a project? Name another lead first.
2. Reassign their work items and planned hours.
3. Disable the account in Active Directory. With groups on, the next sync removes them and signs them out. Without groups, a platform admin removes them from the members.

**A lead is replaced**

1. The old lead makes the new person project lead. If this is not possible, it is done by somebody with "Create projects" who is in the project, or a platform admin in it. With groups: put the new person into the group for the lead.
2. Then take the role away from the old one. In this order, the project always has a lead.

**Somebody is ill**

1. If the person cannot do it, the lead enters the absence: **Team overview**, click on the person, **Add time away**.
2. Beehive lists the hours that are planned in this time.
3. The lead moves them or gives them to somebody else. The team overview shows who has time.
