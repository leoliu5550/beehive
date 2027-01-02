# Planning: who has time?

English | [繁體中文](./zh-TW/planning.md)

Planned hours say who works on which project, on which days, for how many hours. This way everybody sees at once whether somebody is still free. There are two ways to fill the planning, and they work together:

- **Work items** with an assignee, a start date, a due date and estimated hours appear by themselves. See [From work items](#from-work-items).
- **Planned hours** reserve time for a project, also before there are work items. See [Plan hours](#plan-hours).

Before you begin, a platform admin enters the [working hours and holidays](./holidays-and-absence.md).

## Two places

| Where                            | What it shows                        | Who sees it                                                                                          |
| -------------------------------- | ------------------------------------ | ---------------------------------------------------------------------------------------------------- |
| **Team overview** in the sidebar | People with all their projects       | Roles with "See the hours of everybody"; leads and system engineers for the people of their projects |
| **Planning** in a project        | The people and hours of this project | Everybody in the project except guests                                                               |

Leads see of other projects only the name and the hours, not what the work is about.

## Read the team overview

![The team overview for one week](./images/en/team-overview.png)

1. Choose the time: **Week**, **Month**, **4 weeks** or **8 weeks**.
2. Show only people who are free or overbooked, sort by who has the most time, or show one project.
3. **Export CSV** and **Print**.
4. **Plan hours**.
5. The load: how much of the week is taken. Chris Lane has 36 of 40 hours planned, so 4 are free.

Each colour stands for a project, and the number for the hours on this day.

### Look further ahead

![The team overview for four weeks](./images/en/team-overview-weeks.png)

**4 weeks** (1) and **8 weeks** show the hours that are left in each week.

- Red (2) means that somebody has too much. Here they are away for a day in a week that is full.
- **Full** (3) means that no hours are left.
- **Open positions** at the top are hours that nobody has been chosen for yet, from planned hours and from work items.

## From work items

You do not have to enter anything twice. Give a [work item](./work-items.md) four things:

1. an **assignee**,
2. a **start date**,
3. a **due date**,
4. **Estimated hours**: how long it takes all assignees together.

Beehive spreads the hours evenly over the working days: 16 hours from Monday to Thursday are 4 hours on each day. The work item shows this at once, and says what is still missing. If somebody has too little time, it warns you, but you can save it anyway.

- **No due date yet?** As soon as the hours and the start date are there, Beehive fills in the day on which the work can be done. It follows later changes until you choose a date yourself.
- **Several assignees** have an equal part of the hours each. With **Adjust** you give everybody their own, and with **Split equally** you go back.
- **Nobody assigned yet:** the hours appear under **Open positions**. Tick **Wanted: system engineer** if it has to be one.
- **Only days off:** Beehive asks whether the hours count as overtime. You can take this back in the work item.
- **Done:** the hours of the past stay, and the days after it are free. Cancelled and archived work items take no time.
- **Parts of a larger work item:** the parent and its sub-work items each count with their own hours. Enter the hours either in the parent or in its parts, otherwise they count twice.

In the planning of a project, work items have a thick edge, an icon and their number. Click on one to open it. **Not scheduled yet** at the top lists the work items that lack hours or a date.

### Work items and planned hours together

For the same person, project and day, both are not added up: **the larger one counts**. Overtime is compared with overtime only.

> [!NOTE]
> Lisa has 6 planned hours for the project on Monday, and a work item with 4 hours on this day. Together that is 6 hours: the work item is done in the time that is reserved. With a second work item of 4 hours it is 8.

## Plan hours

Project leads can do this for their projects, and roles with "Plan hours in all projects" for all.

1. Click **Plan hours**.
2. Choose the project (1) and the dates (2). A single entry can be up to 731 days long.
3. Enter the hours per day (3), in steps of a quarter of an hour. Leave out weekdays if you like, such as only Monday and Tuesday.
4. Look who has time (4). Everybody in the project is listed, with the hours that are left.
5. Choose a person and click **Save**.

![The dialog to plan hours, with a person who does not have enough time](./images/en/plan-hours.png)

Saved something wrong? Click **Undo** in the message that appears.

> [!TIP]
> You do not know yet who will do it? Enter a role such as "Backend engineer" and choose **Assign later**. This makes an open position. It takes nobody's time. Choose the person later with **Assign person**. If the position is called "System engineer", the system engineers are at the top of the list.

The person has to be in the project. Guests cannot be planned.

## When there is not enough time

In the picture, Lisa Hart does not have enough time (5). Beehive shows each day with the reason: "Production monitoring" has 6 hours on every day, "Purchase requests" has 2 on one of them, and on another day the person is away. It also names the leads of these projects.

What you can do:

1. Choose other days, fewer hours or somebody else.
2. Talk to the lead of the other project.
3. If your role has "Plan hours in all projects": **Book anyway** (6). The hours are then marked as over the limit. A project lead without this right cannot do it.

| Message                                             | Meaning                                                               |
| --------------------------------------------------- | --------------------------------------------------------------------- |
| "… does not have enough time"                       | Other projects have taken the hours                                   |
| "… is away"                                         | There would be enough time without the absence. You can still plan it |
| "These are days off. Count the hours as overtime?"  | All chosen days are holidays or weekends                              |
| "The person would have more than 24 hours on a day" | This cannot be saved                                                  |

## Overtime

Tick **Overtime** in the dialog for work on top of the working hours, or on days off. It takes nothing from the free hours and is shown separately. Without the tick, days off within the dates are left out, and the dialog says which.

## Change and delete

Click on planned hours to change or delete them. When you delete them, the time is free again.

## Export and print

- **Export CSV** contains what the page shows, with the chosen filter. It opens in Excel.
- **Print** shows the page ready for printing. In the dialog of the browser you can also save it as a PDF.

## Good habits

1. Plan a few weeks ahead, not the whole year.
2. Do not plan people to the last hour. Questions and defects always come.
3. Look at **4 weeks** once a week, and solve what is red.
