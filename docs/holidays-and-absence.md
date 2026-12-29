# Holidays and absence

English | [繁體中文](./zh-TW/holidays-and-absence.md)

Beehive has to know when people work, so that the [planning](./planning.md) is right. There are two parts: what applies to everybody, and when a single person is away.

## Working hours and holidays

They apply to the whole workspace. Only platform admins can change them.

![The page "Working days and holidays"](./images/en/working-days.png)

Open the workspace settings, **Working days and holidays**.

1. Choose the **working days**, when work starts and ends, and the lunch break. Click **Save**.
2. Beehive calculates the hours per day from this. That is the default maximum that can be planned for a member on a day without overtime. If a person has a different daily limit (for example 10 hours, or 4 hours part-time), a platform admin can set it individually under Workspace Settings › **Members** in the **Daily hours** column.
3. **Import file** takes the holidays from a file.
4. **Add day** enters a single day.

A day is one of two types:

- **Holiday**: nobody works. Planned hours skip it.
- **Working day**: work is done although the day would be free, for example on a Saturday to make up for a bridge day.

These days take precedence over the weekly working days. If you change them later, the planned hours are counted anew.

### Import holidays

1. Click **Import file**, then **Choose file** (1).
2. Look at what would change. Nothing has been saved yet.
3. Click **Save days** (2).

![The preview of an import of holidays](./images/en/holidays-import.png)

These files work:

- **.ics**: a calendar file with all-day events, such as public holiday calendars from the web. Events that repeat are skipped.
- **.csv**: a table with the columns `date`, `name` and `kind`. The kind is `off` or `working`:

  ```csv
  date,name,kind
  2027-01-01,New Year,off
  2027-02-20,Make-up day,working
  ```

- The office calendar of Taiwan's government as a .csv file, without any changes.

At most 1 MB and 2,000 days per file. Days already entered for the same date are replaced. Do this once a year, when the holidays of the next year are known.

## Absence

Holiday, illness, an appointment: enter the time you are away, so that nobody plans you then.

1. On the **Home** page, click **Add time away**.
2. Choose the first and the last day.
3. Choose **All day**, **Morning**, **Afternoon** or **Custom times**.
4. Click **Save**.

![The dialog to enter time away](./images/en/absence.png)

Others only see "Away", not a reason. There is no field for one.

**For somebody else:** open the **Team overview**, click on the person and then on **Add time away**. Project leads can do this for the people in their projects, and roles with "Plan hours in all projects" for everybody. Guests have no absences.

**Change or delete it:** your own absences are listed on the **Home** page and under **Your work**.

**Is work already planned for this time?** The absence is saved anyway, and Beehive lists the planned hours. They stay as they are. Talk to the project lead, who moves them or gives them to somebody else.

A single entry can be up to 366 days long.

> [!NOTE]
> This is not a request for leave: nobody approves it, and Beehive does not count your remaining days.
