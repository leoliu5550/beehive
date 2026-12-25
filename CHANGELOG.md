# Changelog

What people who use or run Beehive notice, newest first. Add a line for each such change.

The Git history has every change, with its author and date.

- 2026-12-25: The preview of the Active Directory groups also lists the people who are in none of the chosen groups but stay, and because of which projects.
- 2026-12-25: Groups with nobody in them can no longer be chosen to lead a project. Beehive says so at once, also when a project is created, instead of leaving the project without a lead.
- 2026-12-25: In Chinese, the relations of work items say the right direction: which items have to be done first, and which ones wait for this one. Notification emails also tell which items block this one, and when such a relation is removed.
- 2026-12-25: Names come from the company account and are the same from the first sign-in on. Whoever has their role from Active Directory groups can no longer change their name in Beehive, and is not asked for it after the first sign-in. Chinese, Japanese and Korean names are written with the family name first and without a space.
- 2026-12-25: Pages say when you see nothing because you are not in a project, instead of showing zeros or asking you to create your first project. With Active Directory groups on, they say who decides about projects. Only people who may create projects are asked to.
- 2026-12-25: Opening a work item no longer shows the current time as the time of its last change.
- 2026-12-25: An export with no project in it is refused, instead of being reported as done with an empty file. It holds only projects you are in, and the page says so, and that it is no backup of Beehive.
- 2026-12-25: With Active Directory groups on, the page for roles says that groups decide who is in a project, and the button to join is gone where they do.
- 2026-12-25: Beehive opens in the language of the browser instead of English, as long as nobody has chosen one. New people keep that language, and the time zone of their browser, when they finish the first steps after signing in. Both can be changed in the preferences; for everybody else nothing changes.
- 2026-12-25: With LDAP / Active Directory on, the sign-in page asks for the company account and its password in one form. Signing up, codes by email, and resetting or changing a password in Beehive are off, also on the server, so nobody who is disabled in the directory can sign in with a mailed code. People can no longer change the email address of their account themselves, as it belongs to the directory. The instance admin still signs in at `/god-mode/` with the local password. API tokens, and sign-in with Google, GitHub, GitLab or Gitea if turned on, work as before.
- 2026-12-25: The greeting on the home page no longer says the time of day twice in Chinese, and "Projects" in the sidebar is translated.
- 2026-12-25: Roles can come from groups in Active Directory. Platform admins choose which groups give which role in the workspace, and with people who may create projects also in each project. Once it is on, whoever is in no chosen group is removed, and these roles can only be changed in the directory. It is off until a platform admin turns it on; a preview shows what would change, and the log of role changes shows who came and who left. If LDAP needs a CA file, mount it in `worker` as well. See [the guide](./docs/ldap-and-gitlab.md#roles-from-active-directory-groups).
- 2026-12-25: The platform admin (workspace admin until now) can define roles for the company, with a choice of rights, and give them to members. "Director" is prepared; nobody has it until a platform admin assigns it. A log shows who changed roles, and people are notified when a role changes.
- 2026-12-25: Platform admins alone invite people to the workspace, delete projects, publish them and change who can see them. Only they and people whose role allows it create projects. Existing projects and invitations that were already sent do not change.
- 2026-12-25: Only platform admins, and people whose role lets them create projects, decide who leads a project; for this they must be in it. A project always keeps at least one lead: the last one cannot leave, be removed or get a lower role before somebody else leads it. Whoever is named as the lead in the project settings now gets the role of a lead as well, and is no longer named when they stop leading. Members of a project can no longer archive it.
- 2026-12-25: Members and leads of a project can also be its system engineers. Whoever decides who leads the project names them. The system engineers and platform admins set up GitLab for the project. Project leads who changed these settings until now can still see them and start a sync.
- 2026-12-25: GitLab is connected per project instead of per workspace. Every project that was set up to sync, also one where the sync is paused, gets a copy of the connection of its workspace with its token, and goes on as before. All other projects have to be connected anew. In a workspace where no project was set up to sync, the stored token is deleted. Give each project a token of its own if its system engineers must not see the GitLab groups of other projects.
- 2026-12-25: Project leads and system engineers can open the "Team overview" for the people in their projects. Of other projects it only tells the name and the hours. All members of a project can see who in it has time.
- 2026-12-25: Comments can only be changed and deleted by who wrote them and by platform admins in the project.
- 2026-12-24: The dialog for joining a project is translated, and says so when joining fails.
- 2026-12-24: The new "Project overview" in the sidebar shows the state of every project on one page: progress, overdue work items, what is due this week and the planned hours. Workspace admins see all projects, everyone else the projects they take part in.
- 2026-12-24: Beehive has the colors of its logo: honey buttons with navy text, a cream background in the light themes and navy grounds in the dark ones. Emails and PDF exports follow. Custom themes keep the colors people chose.
- 2026-12-24: In a project that syncs with GitLab, everyone who creates a work item can choose whether it goes to GitLab or stays only in Beehive, and change that later in the work item. Project admins set what applies to new work items.
- 2026-12-24: Hours can be planned. The new "Planning" page of a project shows who is planned for what and when, also for positions that nobody is assigned to yet. Whoever plans a person sees at once who has time, and which project and project manager already took it. Only a workspace admin can book more than 8 hours a day.
- 2026-12-24: Workspace admins have a "Team overview" in the sidebar: for every person the hours per project and day, and who is free, full or overbooked.
- 2026-12-24: Only a workspace admin can search GitLab, choose what a project syncs with, and include confidential issues. Project admins still change the other settings, run the sync and stop it. Workspace admins can connect GitLab while creating a project.
- 2026-12-24: New projects are private unless somebody chooses otherwise. Existing projects do not change.
- 2026-12-24: Beehive has no editions: the billing page, prices, upgrade buttons and "Pro" badges are gone, and so is the "Active cycles" page, which only advertised a paid feature.
- 2026-12-24: The interface, emails and documents call the product Beehive. Links to documentation, a forum, a status page and sales contacts of others were removed, and new users are no longer asked to agree to marketing emails.
- 2026-12-24: Projects can be kept in sync with GitLab issues, in both directions.
- 2026-12-24: People can sign in with LDAP / Active Directory.
- 2026-12-24: All code that reported usage data was removed, with its setting. The server no longer checks for new versions, and pages, demo content and emails no longer load files from public servers. "What's new" opens this file.
- 2026-12-24: The project is named Beehive and has its own logo.
- 2026-12-24: Without a configured sender, emails come from Beehive at the mail account's address or the domain of the server.
- 2026-12-24: The sign-in pages no longer show customers or ask people to agree to terms of a company.
- 2026-12-24: The apps link to the source code of this version, and to its issues.
- 2026-12-24: Beehive is run from source with the `docker-compose.yml` in the root folder. The installers for published images were removed.
- 2026-12-23: Guests can confirm files they uploaded themselves through the API.
