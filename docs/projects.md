# Projects

English | [繁體中文](./zh-TW/projects.md)

A project holds the work items of one undertaking, the people who work on it, and its settings. Only the people in it see its contents.

## Create a project

Platform admins can do this, and everybody whose role has the right "Create projects".

1. Open **Projects** in the sidebar and click **Add Project**.
2. Enter the name (1). The **Project ID** next to it is made from the name. It stands in front of the number of every work item, such as `WMS-17`, so keep it short.
3. Choose the **project lead** (2). This can also be you.
4. Click **Create project** (3).

![The dialog to create a project](./images/en/project-create.png)

If Active Directory groups are on, Beehive then asks for the groups of the project. You can skip this. After that it offers to connect GitLab, if you may do that.

A new project is **private**. A platform admin can change it to **Public** in the project settings, **General**: then every member of the workspace can find and join it, but not guests.

## Project settings

Open the menu next to the name of the project in the sidebar and choose **Settings**.

![The project settings, with the page for states](./images/en/project-states.png)

1. **Features**: which functions the project uses
2. **Work structure**: states, labels and estimates
3. The state that new work items get

Only project leads change these settings, and platform admins who are in the project. Others can look at some of them.

### Members and leads

![The page for members of the project settings](./images/en/project-members.png)

1. **Project lead**: who is responsible. The person chosen here gets the role of project lead. Project leads can choose it, and platform admins and people with "Create projects" if they are in the project.
2. **Default assignee**: gets new work items that have no assignee.
3. **Guests see all work items**: without it, a guest only sees the work items that they created.
4. **AD groups**: if groups are chosen here, they decide who is in the project. See [Active Directory](./active-directory.md#groups-for-a-project).

Without groups, add people by hand further down on this page:

1. Click **Add member** and choose the person and the role. The person must already be in the workspace.
2. To make somebody **System engineer**, tick the box in this column of the list. This allows them to [connect GitLab](./gitlab-sync.md). Only platform admins and people with "Create projects" can do this, if they are in the project.
3. To change a role, choose another one in the list. Project leads can change every role, also that of other leads and their own. Beehive asks before you give up your own lead, as afterwards somebody else may have to give it back.

| Role           | For                                                                        |
| -------------- | -------------------------------------------------------------------------- |
| Project lead   | Manages members, roles and settings, plans the hours. There can be several |
| Project member | Works on the work items                                                    |
| Guest          | For people from outside. Sees little and comments                          |

> [!NOTE]
> A project always needs a lead. To replace the last one, first make somebody else project lead.

### Features

Turn on only what you use. Everything else disappears from the sidebar.

| Feature     | What it is                                                                  | When it helps                             |
| ----------- | --------------------------------------------------------------------------- | ----------------------------------------- |
| **Cycles**  | Periods with a start and an end. Each shows how much of its work is done    | You plan in steps of one or a few weeks   |
| **Modules** | Parts of the project, with their own lead and dates                         | Large projects                            |
| **Views**   | Saved filters, that everybody in the project can use                        | Almost always                             |
| **Pages**   | Texts that several people can write at the same time, such as minutes       | Notes and decisions in the same place     |
| **Intake**  | Requests that the project accepts or declines before they become work items | Many wishes come from outside the project |

Cycles, views and pages are on in new projects.

Two cycles of a project cannot overlap. If a cycle ends with open work items, you can transfer them to the next one.

### States

A project begins with Backlog, Todo, In Progress, Done and Cancelled.

- Click **+** in a group to add a state, for example "In review" under **Started**.
- The menu **⋯** of a state changes or deletes it, or makes it the default for new work items.
- Choose the **group** with care: it decides whether work counts as open or as done. See [what the groups mean](./work-items.md#3-move-it-through-the-states).

### Labels

Click **Add label**, and enter a name and a colour. If the project is linked to GitLab, labels are kept the same on both sides.

### Estimates

Estimates say how much effort a work item is. They are off until you set them up:

1. Open **Estimates** and click **Add estimate system**.
2. Choose points, categories (such as T-shirt sizes) or hours.
3. Change the values if you like, and create it. Every work item then has the field **Estimate**.

## Project overview

**Project overview** in the sidebar shows your projects in one table. With the right "See all projects", it shows all of them.

![The project overview with progress and overdue work items of five projects](./images/en/project-overview.png)

1. Click on a number to see the work items behind it, here the ones that are **overdue**.
2. **Planned this week** comes from the [planning](./planning.md) and leads there.
3. **Export CSV** opens in Excel. **Print** also makes a PDF.

Click on the title of a column to sort by it. The list behind a number shows at most 100 work items.

![The overdue work items of a project](./images/en/project-overview-items.png)

If you are not in the project, you only see titles, people and due dates.

| Column            | What it counts                                                                |
| ----------------- | ----------------------------------------------------------------------------- |
| Progress          | Completed work items of all. Cancelled ones do not count                      |
| In progress       | In a state of the group "Started"                                             |
| Overdue           | The due date has passed, and the work item is neither completed nor cancelled |
| Due this week     | Open, and due from today to the end of this week                              |
| Unassigned        | Open, and without an assignee                                                 |
| Planned this week | Hours planned in this week                                                    |

## Export work items

1. Open the workspace settings, **Exports**.
2. Choose the projects and the format: CSV, Excel or JSON.
3. Start the export. Download the file under **Previous exports** when it is ready.

It holds only projects that you are in. Guests cannot export.

> [!IMPORTANT]
> This is no backup of Beehive. For that, see [Back up and restore](./backup-and-restore.md).

## Archive or delete a project

Both are at the end of the project settings, **General**.

- **Archive** a project that is over. It leaves the sidebar, and its planned hours no longer count. You find it on the projects page under the archived projects, and can restore it at any time. Project leads can do this, and people with "Create projects" who are in it.
- **Delete** a project only if it was a mistake. Only platform admins can do this.

> [!WARNING]
> Deleting removes the project with everything in it, for good.
