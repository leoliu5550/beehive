# Roles and permissions

English | [繁體中文](./zh-TW/roles-and-permissions.md)

This page is for looking things up. Why it is built this way is in [How Beehive is managed](./management-model.md).

There are two levels. A **role in the workspace** says what somebody may do in the company. A **role in a project** says what they do there. Somebody has one role in the workspace, and one in each project they are in.

## Roles in the workspace

![The page "Roles" in the workspace settings](./images/en/roles.png)

1. **Fixed roles** are always there and cannot be changed:
   - **Platform admin**: manages settings, people and roles, and can delete projects.
   - **Member**: works in the projects they are in.
   - **Guest**: from outside the company. Sees only what is shared in their projects.
2. **Create role** makes a role of your own. It can do what a member can, and also what you choose.
3. Click on the number to see who has the role.
4. **Edit** changes its name or rights. This takes effect at once for everybody who has it.

Only platform admins see this page completely and can change it.

### Create a role of your own

1. Workspace settings, **Roles**, **Create role**.
2. Enter a name, such as "Resource manager".
3. Tick what this role may do.
4. Click **Save**.
5. Give it to somebody: workspace settings, **Members**, in the **Role** column. If [Active Directory groups](./active-directory.md) are on, choose a group for the role instead.

![The dialog to create a role with its rights](./images/en/role-create.png)

| Right                          | What it allows                                                                                                                                          |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **See all projects**           | The numbers of every project in the project overview                                                                                                    |
| **Join any project**           | Join a project without an invitation. Its leads are told. Needs "See all projects"                                                                      |
| **Create projects**            | Create projects. In the projects one is in: choose leads and system engineers, manage members, archive and restore. Choose the AD groups of any project |
| **See the hours of everybody** | The team overview with all people in all projects                                                                                                       |
| **Plan hours in all projects** | Plan hours for anybody, also over the daily limit, and enter absences for everybody. Needs "See the hours of everybody"                                 |
| **Follow changes of roles**    | Read the log of role changes, and be told when somebody gets another role                                                                               |

**Director** is a prepared role with all six rights. Nobody has it until you give it to somebody.

A role can only be deleted when nobody has it and no AD group gives it.

### Members and guests

By hand, somebody gets one role. From Active Directory groups, somebody can have several roles of your own, whose rights add up. If groups give different fixed roles, the highest counts.

> [!IMPORTANT]
> There must always be a platform admin. Beehive refuses to remove the last one. It is better to have two, for holidays and illness.

## Roles in a project

Choose them in the project settings, **Members**. See [Projects](./projects.md#members-and-leads).

- **Project lead**: responsible for the project, and can change every role in it. There can be several.
- **Project member**: works on the work items.
- **Guest**: sees only the work items they created, unless the project shows them all, and can comment.
- **System engineer**: an addition for a lead or member. Can [set up GitLab](./gitlab-sync.md).

A guest of the workspace can only be a guest in projects. A platform admin who is in a project always has the rights of a lead there.

## Who may do what

"In the project" means that the person must have joined it or been added.

### In the workspace

| What                                    | Platform admin | Role with the right        | Member       | Guest |
| --------------------------------------- | -------------- | -------------------------- | ------------ | ----- |
| Invite and remove people, give roles    | Yes            | –                          | –            | –     |
| Create and change roles                 | Yes            | –                          | –            | –     |
| Choose AD groups for the workspace      | Yes            | –                          | –            | –     |
| Working hours and holidays: change      | Yes            | –                          | –            | –     |
| Working hours and holidays: read        | Yes            | Yes                        | Yes          | –     |
| Create projects                         | Yes            | Create projects            | –            | –     |
| Choose AD groups for a project          | Yes            | Create projects            | –            | –     |
| Join a private project by oneself       | Yes ¹          | Join any project ¹         | –            | –     |
| Join a public project by oneself        | Yes ¹          | Yes ¹                      | Yes ¹        | –     |
| Numbers of all projects                 | Yes            | See all projects           | Own projects | –     |
| Hours of everybody                      | Yes            | See the hours of everybody | –            | –     |
| Plan hours in all projects              | Yes            | Plan hours in all projects | –            | –     |
| Read the log of role changes            | Yes            | Follow changes of roles    | –            | –     |
| Export work items of one's own projects | Yes            | Yes                        | Yes          | –     |

¹ Not if AD groups decide who is in the project. Then nobody can join by themselves.

### In a project

| What                               | Project lead | Project member | Guest                 | Others                                              |
| ---------------------------------- | ------------ | -------------- | --------------------- | --------------------------------------------------- |
| See the work items                 | Yes          | Yes            | Own, or all if chosen | –                                                   |
| Create work items                  | Yes          | Yes            | –                     | –                                                   |
| Change work items                  | Yes          | Yes            | Own                   | –                                                   |
| Comment                            | Yes          | Yes            | Yes                   | –                                                   |
| Change a comment                   | Own          | Own            | Own                   | Platform admin in the project: all                  |
| Delete a work item                 | Yes          | Own            | Own                   | –                                                   |
| Delete several work items at once  | Yes          | –              | –                     | –                                                   |
| Archive finished work items        | Yes          | Yes            | –                     | –                                                   |
| States and labels                  | Yes          | –              | –                     | –                                                   |
| Create cycles and modules          | Yes          | Yes            | –                     | –                                                   |
| Save views                         | Yes          | Yes            | Yes                   | –                                                   |
| Project settings                   | Yes          | –              | –                     | –                                                   |
| Add and remove members             | Yes          | –              | –                     | "Create projects", in the project                   |
| Change roles, choose leads         | Yes          | –              | –                     | "Create projects" or platform admin, in the project |
| Choose system engineers            | –            | –              | –                     | "Create projects" or platform admin, in the project |
| See the planning of the project    | Yes          | Yes            | –                     | "Plan hours in all projects"                        |
| Plan hours                         | Yes          | –              | –                     | "Plan hours in all projects"                        |
| Archive and restore the project    | Yes          | –              | –                     | "Create projects", in the project                   |
| Delete the project, make it public | –            | –              | –                     | Platform admin                                      |
| Set up GitLab                      | –            | –              | –                     | System engineer; platform admin                     |
| Start a GitLab sync                | Yes          | –              | –                     | System engineer; platform admin                     |
| See the GitLab settings            | Yes          | Yes            | –                     | Platform admin                                      |

More on GitLab is in [its own table](./gitlab-sync.md#who-may-do-what).

> [!NOTE]
> The settings of a project open only for people who are in it. The one exception is the choice of its AD groups. So a platform admin first joins the project, or is put into one of its groups.

## See who has access, and why

1. Workspace settings, **Members**.
2. Open the menu next to the name and choose **Projects and groups**.

It shows the projects of this person, the role in each, and which AD groups gave it.

**Recent changes** on the page **Roles** shows who changed roles and when. Whose role changes is told in the inbox.
