# Getting started

English | [繁體中文](./zh-TW/getting-started.md)

Two parts: [set up a new workspace](#set-up-the-workspace), for platform admins, and [the first day](#your-first-day), for everybody.

Beehive is not installed yet? See [Install](./install.md).

## Set up the workspace

First read [how Beehive is managed](./management-model.md). One workspace is enough for a company.

1. Choose the working hours and enter the holidays: workspace settings, **Working days and holidays**. See [Holidays and absence](./holidays-and-absence.md). Without this, the planning counts Monday to Friday, 8 hours a day.
2. Decide which roles you need: workspace settings, **Roles**. "Director" is prepared. See [Roles and permissions](./roles-and-permissions.md).
3. Let people in, by one of the two ways below.
4. Create the first project and name its lead. See [Projects](./projects.md).

To open the workspace settings, click the name of the workspace at the top left and then **Settings**.

### With Active Directory

1. Whoever runs the server [turns on the sign-in](./active-directory.md#1-turn-on-the-sign-in).
2. A platform admin [chooses the groups](./active-directory.md#3-choose-the-groups) for each role, and looks at the preview.
3. People sign in with their company account. Nobody has to be invited.

> [!WARNING]
> Once groups are on, whoever is in none of the chosen groups loses access. Your own account must be in the group for platform admins.

### Without Active Directory

Everything works without it: roles, projects, planning and GitLab. You manage the people by hand.

1. Set up [mail](./install.md#mail), so that invitations can be sent.
2. Open the workspace settings, **Members**, and click **Add member**.
3. Enter the mail address and choose the role: **Member** for colleagues, **Guest** for people from outside. A role of your own can be chosen after they have joined.
4. Click **Send invitations**.
5. Until somebody has accepted, they are under **Pending invites**. If no mail arrives, choose **Copy link** in the menu there and send the link yourself.
6. Add them to projects: project settings, **Members**, **Add member**.

To give somebody another role later, change it in the **Role** column of the members.

## Your first day

### Sign in

Open the address that your company uses. If it asks for your company account, use its mail address and password. If you were invited, open the link in the mail.

> [!TIP]
> With the company account, Beehive cannot change your password. If you forgot it, ask a platform admin.

### Find your work

The **Home** page shows what you have to do.

![The home page of a member](./images/en/home.png)

1. **My work**: what is overdue, due today and due later this week. Click on one to open it.
2. **Add time away**: enter a holiday or an appointment. See [Absence](./holidays-and-absence.md#absence).

If you lead projects, you also see them here, with what is overdue and what has no assignee. Click on a number to see the work items.

![The projects that somebody leads, on the home page](./images/en/home-lead.png)

In the sidebar:

| Entry                | What it shows                                                                              |
| -------------------- | ------------------------------------------------------------------------------------------ |
| **Your work**        | Everything assigned to you, created by you or subscribed to, in all projects               |
| **Projects** (list)  | The projects you are in. Open one to see its work items, cycles, views, pages and planning |
| **Project overview** | The state of your projects, or of all if your role allows it                               |
| **Team overview**    | Who has how much time, if you lead a project or your role allows it                        |

A project is missing? Ask its lead to add you.

### During the day

1. Open the work item you begin with, and set its state to **In Progress**.
2. Write a comment if there is something others should know. Mention them with `@`.
3. Set it to **Done** when it is finished.

The [tutorial on work items](./work-items.md) explains the rest.

### Notifications and preferences

- The **Inbox**, the tray at the top right, shows what happened to work items you follow.
- Click your picture at the top right and then **Settings**. Under **Notifications** you choose the emails you get. Under **Preferences** you choose the language, the time zone, the theme and the first day of the week.
