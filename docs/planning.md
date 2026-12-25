# Planning: who has time?

English | [繁體中文](./zh-TW/planning.md)

Planned hours say who works on which project, on which days, for how many hours. This way everybody sees at once whether somebody is still free. They are independent of work items: a work item says **what** is to be done, planned hours say **who has time** for a project.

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
- **Open positions** at the top are hours that nobody has been chosen for yet.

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
> You do not know yet who will do it? Enter a role such as "Backend engineer" and choose **Assign later**. This makes an open position. It takes nobody's time. Choose the person later with **Assign person**.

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
