# Work items: a tutorial

English | [繁體中文](./zh-TW/work-items.md)

A work item is one thing that somebody has to do: a task, a defect, a question. This page shows with one example how to create it, move it on, divide it and find it again. You need no experience with such tools.

The example: in the project "Warehouse system", Anna Keller wants Lisa Hart to **test the new label printers** by 30 December.

## 1. Create a work item

1. Click **New work item** in the sidebar on the left. The same dialog opens with **Add work item** in a project.
2. Choose the project at the top of the dialog.

![The dialog "Create new work item" with title, description and the row of fields](./images/en/work-item-create.png)

3. Write a **title** (1). Say what is to be done: "Test the new label printers", not "Printers".
4. Write a **description** (2) if the title does not say it all. It can hold lists, pictures and tables.
5. Fill in the **fields** (3). For the start, an assignee and a due date are enough. For the planning, also enter a start date and the estimated hours. The next section explains all of them.
6. Click **Save** (5). Beehive gives the work item a number, here `WMS-17`. With this number, everybody can find it.

**Several in a row:** turn on **Create more** (4). After saving, the dialog stays open for the next one.

**Not finished yet?** Click **Discard**. Beehive asks "Save this draft?". With **Save to Drafts** you find it later in the sidebar under **Drafts**. Only you see your drafts.

## 2. The fields

| Field               | What it is for                                                   | When to use it                                                                                                         |
| ------------------- | ---------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| **State**           | How far it is: Backlog, Todo, In Progress, Done, Cancelled       | Always. New ones get the default state of the project                                                                  |
| **Priority**        | Urgent, High, Medium, Low, None                                  | When somebody has to choose what comes first. If everything is urgent, it says nothing                                 |
| **Assignees**       | Who does it. They are notified, and find it on their home page   | Always. Better one person than five: then it is clear who takes care of it                                             |
| **Start date**      | When the work begins                                             | For work that takes several days. The timeline needs it                                                                |
| **Due date**        | By when it has to be done                                        | Whenever somebody relies on it                                                                                         |
| **Estimated hours** | How many hours it takes all assignees together                   | When the time of the people matters. With both dates, it fills the [planning](./planning.md#from-work-items) by itself |
| **Labels**          | Your own keywords, such as "Defect" or "Request"                 | To find work of the same kind, across all states                                                                       |
| **Estimate**        | How much effort it is, in points, sizes or hours                 | Only if the project has [estimates](./projects.md#estimates) turned on                                                 |
| **Cycle**           | The period it belongs to, for example two weeks in January       | If your team works in fixed periods                                                                                    |
| **Modules**         | The part of the project it belongs to, for example "Goods issue" | In large projects                                                                                                      |
| **Parent**          | The larger work item that this one is a part of                  | When you divide work, see [below](#4-divide-and-connect)                                                               |

**What a due date does:** when it has passed and the work item is not done or cancelled, the date turns red. The work item then counts as **overdue**: on the home page of the assignees, and in the [project overview](./projects.md#project-overview), which leads and directors look at.

**Beehive suggests a due date:** enter the estimated hours and a start date while the due date is empty, and Beehive fills it in. It counts working days, holidays and the daily hours of the assignees. The date moves along when you change the hours, the start date or the assignees, until you choose another one yourself. One that you clear stays empty.

**Estimated hours and estimate are two things:** the **estimated hours** take time of the assignees in the [planning](./planning.md#from-work-items), as soon as the work item has a start and a due date. The **estimate** only compares how large work items are, and takes no time of anybody. A parent and its sub-work items each count with their own estimated hours.

## 3. Move it through the states

There are three ways. All do the same.

**In the list:** click on the state in the row, and choose the new one.

**On the board:** open **Layout** and choose **Board**. Each column is a state. Drag the card (1) into the column of the new state (2).

![The board: the card WMS-17 is in the column "Todo", and the column "In Progress" is next to it](./images/en/work-items-board.png)

**In the work item:** click on its title. All fields can be changed there.

![The page of a work item](./images/en/work-item-detail.png)

1. State, priority, assignees and dates
2. Sub-work items, relations, links and files
3. All other fields
4. Subscribe or unsubscribe, see [Talk and follow](#5-talk-and-follow)
5. More: copy, archive, delete

**What the groups of states mean.** The project lead can [change the states](./projects.md#states) and give them other names. Each one belongs to a group, and Beehive counts by group:

| Group     | Meaning                   | Counts as                               |
| --------- | ------------------------- | --------------------------------------- |
| Backlog   | An idea, not yet decided  | Open                                    |
| Unstarted | Decided, nobody has begun | Open                                    |
| Started   | Somebody works on it      | Open, and "In progress" in the overview |
| Completed | Finished                  | Done                                    |
| Cancelled | Will not be done          | Neither open nor done; never overdue    |

> [!IMPORTANT]
> Set finished work to a completed state. Otherwise it soon appears as overdue, and the progress in the project overview is wrong.

## 4. Divide and connect

The printers have to be installed before they can be tested. And another work item, "Label printer loses its connection", has to be solved first.

![The buttons under the description of a work item](./images/en/work-item-connect.png)

- **Add sub-work item** (1) divides the work. Choose **Create new**, or **Add existing** for one that is already there. In the example: "Install the printer drivers" and "Print and scan test labels". Each part has its own assignee and date. The work item shows how many parts are done. It is not done by itself when all parts are.
- **Add relation** (2) says how two work items belong together:

  | Choose         | If                                                    |
  | -------------- | ----------------------------------------------------- |
  | **Relates to** | They have to do with each other, but none has to wait |
  | **Duplicates** | This one says the same as the other one               |
  | **Blocked by** | The other one has to be done **before** this one      |
  | **Blocking**   | The other one has to **wait** for this one            |

  Search for the other work item, tick it and click **Add selected work items**. For one of another project, turn on **Workspace level**. The other work item shows the relation too, from its side.

- **Add link** (3) is for an address on the web, such as a manual.
- **Attach** (4) is for files. Your server sets the largest size, 5 MB by default.

> [!NOTE]
> As long as a work item is **Blocked by** another one that is not completed, Beehive does not let you start or complete it. A cancelled one still blocks: remove the relation if nobody has to wait for it any more. The other relations are only hints for people.

## 5. Talk and follow

1. Write into the field at the bottom of the work item (1). With `@` and a name you mention somebody.
2. Click **Comment** (2).

![A comment that mentions Lisa Hart](./images/en/work-item-comment.png)

**Activity** shows who changed what and when. **Comments** shows only the comments. Only the author can change or delete a comment, and a platform admin who is in the project.

**Who is notified?** Everybody who has subscribed to the work item, except the person who made the change. You are subscribed automatically if you create it, are assigned, are mentioned, or change something in it. The buttons **Subscribe** and **Unsubscribe** at the top change this.

Notifications arrive in the **Inbox** (the tray at the top right) and by email. A changed description notifies nobody: write a comment if people should know. Which emails you get is set under your picture at the top right, **Settings**, **Notifications**.

## 6. Find work items again

![The list of the work items of a project](./images/en/work-items-list.png)

1. **Layout** changes how they are shown, see the table.
2. **Filters** shows only some of them.
3. **Display** groups and sorts them, and chooses which fields are shown.
4. **Add work item** creates a new one.
5. A red date is overdue.

| Layout       | Good for                                                                                          |
| ------------ | ------------------------------------------------------------------------------------------------- |
| **List**     | Go through everything                                                                             |
| **Board**    | See where the work is stuck, and move it                                                          |
| **Calendar** | See what is due, starts, or runs across a date range; choose the mode and weekends in **Options** |
| **Table**    | Compare and fill in many fields                                                                   |
| **Timeline** | See what runs at the same time. Needs start and due dates                                         |

**As a mind map:** see [the mind map](#the-mind-map).

**Filter and save as a view.** For example, everything that is overdue:

1. Click **Filters** and choose **Overdue** (1). You can add more, such as **Assignees** or **Priority**.
2. Click **Save as** (2) and give it a name. It is now a **view**, which you find in the project under **Views**. Others in the project can use it too.

![The list filtered by "Overdue"](./images/en/work-items-filter.png)

**Only my own work:** the **Home** page shows what is late, and what is due today and this week. **Your work** in the sidebar shows everything that is assigned to you, that you created or subscribed to, in all projects.

**By number or word:** use the search at the top of the page.

### The mind map

**Mind map** in the sidebar of a project shows all its parts as a tree: the project on the left, then its modules and the work items without one, then the sub-work items. Use it to divide a large task while you talk about it.

| You want to                                | Do this                                                                            |
| ------------------------------------------ | ---------------------------------------------------------------------------------- |
| Add something below the selected card      | `Tab`, or the **+** on the card                                                    |
| Add something next to the selected card    | `Enter`                                                                            |
| Add a module                               | `M`                                                                                |
| Rename                                     | Double-click the card, or `F2`                                                     |
| Move a work item                           | Drag it until its middle lies on another work item, a module or the project        |
| Fold a branch, and open it again           | `Space`, or the number on the card                                                 |
| Say that one has to be done before another | Click the icon on the line between them, then **Complete first only (same level)** |
| Delete                                     | `Delete`. Beehive asks first                                                       |

The arrow keys move from card to card. Guests can look at the map, but not change it. Modules appear only if the project has them [turned on](./projects.md).

## 7. Change several at once

1. In the list, move the mouse over a row and tick the box in front of it (1). Do this for each one.
2. Choose at the bottom what is to change (2): state, priority, assignees, labels or dates. **Empty a property** removes a value.
3. Click **Apply** (3).

![Two work items are ticked, and the bar at the bottom changes both](./images/en/work-items-bulk.png)

**Archive** and **Delete** (4) do this for all ticked work items. Leads and members can archive. Only project leads can delete several at once, and platform admins who are in the project; others do not see the button.

At most 100 can be changed at a time. Either all are changed or none.

## Archive and delete

**Archive** what is finished and should no longer be in the way. Only work items in a completed or cancelled state can be archived. They can be restored.

**Delete** only what was created by mistake.

> [!WARNING]
> Deleting cannot be undone. The sub-work items are deleted too. If a project member deletes a work item, only sub-work items that they created themselves go with it.

## Who may do what

| In a project                                     | Project lead | Project member | Guest                      |
| ------------------------------------------------ | ------------ | -------------- | -------------------------- |
| Create a work item                               | Yes          | Yes            | No                         |
| Change a work item, its links and sub-work items | Yes          | Yes            | Only those they created    |
| Comment                                          | Yes          | Yes            | Yes, where they can see it |
| Change several at once                           | Yes          | Yes            | No                         |
| Archive and restore                              | Yes          | Yes            | No                         |
| Delete one                                       | Yes          | Only their own | Only their own             |
| Delete several at once                           | Yes          | No             | No                         |
| Create labels and states                         | Yes          | No             | No                         |

A platform admin who is in the project can do what the lead can. Guests only see the work items that they created, unless the project [shows them all](./projects.md#members-and-leads).

## If the project is linked to GitLab

Then a work item can also be an issue in GitLab, and changes go both ways. The switch **Sync to GitLab** in the work item decides about each one. Turn it off for work that has nothing to do with the code, such as writing a manual. See [GitLab sync](./gitlab-sync.md#per-work-item).

## Our advice for a team

Agree on a few things and do them always:

1. **Title:** what is to be done.
2. **Assignee:** one person.
3. **Due date:** a real one.
4. **State:** changed on the day it changes.

Everything else is only worth it if somebody looks at it.
