# EmpManage — Employee Management System

A role-based HR and workforce management web application built with Python, Flask and PostgreSQL. EmpManage brings employee records, organizational structure, projects, attendance, leave, timesheets, internal communication and monthly payroll into one application.

**Live application:** [EmpManage on Vercel](https://empmanage-woad.vercel.app)

**Project status:** Deployed portfolio demonstration on Vercel with a separate Neon PostgreSQL database. The core payroll lifecycle has been exercised locally with demonstration records, including submission, approval, payment recording, payslip publishing and report downloads. Online workflow testing is still pending. See [Known limitations](#known-limitations) before using the application with real personnel data. Public visitors may access the login page; accounts are provisioned by an administrator.

## Documentation

- [User manual](USER_MANUAL.md) — instructions for Admin, HR, Manager and Employee.
- This README — architecture, installation, configuration, developer reference, testing and deployment preparation.

## Features

| Module | Capabilities |
| --- | --- |
| Authentication | Login/logout, role-based dashboards and permissions, account activation, password reset/change, session handling |
| Employee management | Employee and personal records, search, profile, onboarding/activation, offboarding |
| Organization | Departments, designations, reporting hierarchy, manager/team and manager/project assignments |
| Projects | Create/update projects, assign/reassign/unassign employees, view assignments and project details |
| Attendance | Check-in/out, monthly calendar, daily attendance, work timings and grace period, missing checkout handling, manual correction and absence confirmation, correction history |
| Leave | Leave types and eligibility policies, balances and credits, paid/unpaid leave, half-day requests, supporting documents, approval/rejection and cancellation where permitted |
| Timesheets | Weekly timesheet entry, submission and review by authorized reviewers |
| Communication | Notifications, direct messages, group creation, attachments, organizational file sharing, authorized downloads and image previews |
| Profile | Personal profile, profile photo upload/removal, password change for employee/manager |
| Payroll | Salary structures with effective dates, policy configuration, monthly calculation and proration, attendance/leave deductions, adjustments, verification, HR submission, Admin approval, payment recording, payslip PDF, Excel/CSV exports and audit records |
| Admin assistant | Database-backed employee/project questions; optional AI answer rephrasing |

## Technology stack

- Backend: Python, Flask, Jinja2, psycopg2, PostgreSQL.
- Frontend: HTML, CSS, JavaScript; server-rendered templates.
- Authentication/security: Werkzeug password hashing, Flask sessions, Flask-WTF CSRF protection, Flask-Limiter.
- Files and reports: Pillow, filetype, ReportLab and Excel export support (verify the installed Excel library against the current source).
- Development: VS Code, pgAdmin, Git/GitHub.
- Planned hosting: Vercel and a separate Neon PostgreSQL database for a personal demo.

## Architecture

```mermaid
flowchart TD
    B[Browser: Admin / HR / Manager / Employee] --> F[Flask routes and role checks]
    F --> T[Jinja templates and JSON responses]
    F --> S[Validation and business logic]
    S --> D[(PostgreSQL)]
    S --> R[PDF / Excel / CSV export]
    S -. optional .-> A[AI rephrasing service]
```

Flask handles requests and authorization. Business rules are implemented in Python; parameterized SQL, database constraints and transactions protect relational data. The application uses request-scoped connections (`get_db`, `close_db`), `db_cursor`, `fetchone`, `fetchall`, and explicit `commit()` calls. The current application is primarily organized around a large `app.py`, rather than separate Flask blueprints.

## Local installation

### Prerequisites

- Python (the project has been run on Python 3.13 locally)
- PostgreSQL and pgAdmin or PostgreSQL command-line tools
- Git and a code editor
- A complete schema and initialization data matching the current application

Clone your authorized repository and open its project folder in VS Code. In a Windows PowerShell terminal:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If a dependency file has not yet been committed, create one from a clean, working project environment after checking all imports. Observed dependencies include `Flask`, `psycopg2` (or compatible `psycopg2-binary`), `Flask-WTF`, `Flask-Limiter`, `Pillow`, `filetype` and `reportlab`; include the Excel export dependency used by the current implementation. Avoid blindly copying unrelated global packages.

### Database setup

1. For an existing local installation, retain the current database and back it up before any schema change.
2. For a new installation, create an empty PostgreSQL database named `employee_details` (or choose a different name and configure `DB_NAME`).
3. Restore the project's complete **schema-only** SQL export or apply the versioned migrations, if present. Include tables, constraints, sequences, functions, triggers and extensions required by the schema (including `btree_gist` for salary date range exclusion if used).
4. Initialize only required reference records: attendance/payroll policies, organization configuration, leave policies and other required settings. Create a fresh administrator using the application's compatible password hashing and account schema. Do not restore real employee records or reuse existing credentials for a demo.
5. Verify database permissions and confirm that the application can connect.

Example schema export from a local database (requires PostgreSQL command-line tools):

```powershell
pg_dump -h localhost -U postgres -d employee_details --schema-only --no-owner --no-privileges -f schema.sql
```

Import into an **empty development database** after reviewing the file:

```powershell
psql -h localhost -U postgres -d empmanage_dev -v ON_ERROR_STOP=1 -f schema.sql
```

A schema-only export does not create initial users or configuration rows. The schema and seed scripts have not been independently verified as present in the GitHub repository; do not expect a new database to work until these prerequisites are supplied.

### Environment configuration

Create a local `.env` in the project root. `app.py` loads it without overriding environment variables already set by the operating system.

```dotenv
DB_HOST=localhost
DB_NAME=employee_details
DB_USER=postgres
DB_PASSWORD=REPLACE_WITH_LOCAL_PASSWORD
DB_PORT=5432
SECRET_KEY=REPLACE_WITH_RANDOM_SECRET
FLASK_DEBUG=0
```

Generate a secret with `python -c "import secrets; print(secrets.token_hex(32))"`. Never commit actual passwords or secrets.

| Variable | Purpose |
| --- | --- |
| `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_PORT` | Local PostgreSQL connection |
| `SECRET_KEY` | Flask session and CSRF signing secret; set a unique strong value |
| `FLASK_DEBUG` | Local debug flag; keep `0` for deployment |
| `EMPMANAGE_AI_KEY` | Optional AI API key; leave unset to disable external rephrasing |
| `EMPMANAGE_AI_BASE_URL`, `EMPMANAGE_AI_MODEL` | Optional AI endpoint and model |
| `DATABASE_URL` | Planned cloud connection configuration; requires the proposed connection change to be applied first |

Start the server:

```powershell
python app.py
```

Open `http://127.0.0.1:5000` and sign in using an authorized account. This is a development server, not a production web server.

## Project organization

Representative layout (check the current checkout for exact filenames):

```text
EmpManage/
├── app.py
├── templates/
│   ├── base.html
│   ├── login.html
│   ├── admin/
│   ├── hr/
│   ├── employee/
│   ├── leave/
│   └── payroll/
├── static/
├── requirements.txt       # prepare/verify before distribution
├── .env                   # local only; never commit
├── .gitignore
├── README.md
└── USER_MANUAL.md
```

## Roles and access

| Responsibility | Admin | HR | Manager | Employee |
| --- | --- | --- | --- | --- |
| Employee records and organizational administration | Manage | Authorized management | Scoped team view | Own profile |
| Account activation, roles and password resets | Manage | Request activation | Own password | Own password |
| Projects | Manage | View where allowed | Assigned scope | Own assignments |
| Attendance | Review/correct | Review/correct | Own attendance | Own attendance |
| Leave policy | Manage | View/authorized operations | — | — |
| Leave review | Approve/reject | As configured | Authorized team review | Submit own |
| Timesheet review | Review | — | Authorized review | Submit own |
| Salary structure/payroll policy | Configure | View | — | — |
| Generate/verify payroll | Yes | Yes | — | — |
| Submit monthly payroll | No | Yes | — | — |
| Final payroll approval/payment/publishing | Yes | No | — | — |
| Payslips | Manage publishing | Payroll access | Own published slips | Own published slips |

Actual access is determined by route decorators, endpoint allowlists, ownership and team checks, not by whether a sidebar link is visible. The current demo workflow uses Admin for individual approvals and HR for final payroll submission; manager leave/timesheet review routes also exist.

## Developer route reference

Representative route groups; not an exhaustive API contract. Most pages render HTML, while selected `/api/` endpoints return JSON.

| Area | Routes |
| --- | --- |
| Authentication | `/login`, `/logout`, `/`, `/employee/change-password` |
| Employees | `/add-employee`, `/view-employees`, `/update-employee`, `/employee/<employee_id>`, `/personal-details`, `/search` |
| Organization | `/departments`, `/designations`, `/reporting-hierarchy`, `/admin/manage-roles`, `/admin/team-assignments`, `/admin/manager-projects` |
| Lifecycle | `/activation-requests`, `/request-activation/<employee_id>`, `/activate-employee/<employee_id>`, `/offboard-employee/<employee_id>`, `/admin/user-accounts` |
| Projects | `/projects`, `/view-projects`, `/employee-projects`, `/reassign-project`, `/unassign-project` |
| Attendance | `/employee/attendance`, `/hr/attendance`, `/attendance-policy`, `/attendance/regularize/<employee_id>`, `/attendance/confirm-absence/<employee_id>`, `/my-attendance-requests` |
| Leave | `/leave-types`, `/leave-balances`, `/my-leaves`, `/my-leaves/apply`, `/manager/leave-requests`, `/leave-documents/<request_id>` |
| Timesheet | `/my-timesheet`, `/timesheets/review` |
| Communication | `/notifications`, `/api/notifications`, `/send-notification`, `/messages`, `/messages/groups/create`, `/api/messages/<contact_id>`, `/files`, `/files/share` |
| Profile/assistant | `/my-profile-photo`, `/profile-photo/upload`, `/profile-photo/remove`, `/ask` |
| Payroll | `/payroll`, `/payroll/policy`, `/payroll/salary-structures`, `/payroll/generate`, `/payroll/records/<id>/adjustments`, `/payroll/records/<id>/verify`, `/payroll/runs/<id>/submit`, `/payroll/runs/<id>/review`, `/payroll/runs/<id>/pay`, `/payroll/runs/<id>/publish`, `/payroll/runs/<id>/download`, `/my-payslips`, `/my-payslips/<id>/download` |

Use `python -m flask --app app routes` to obtain the exact current route and method inventory.

## Database and business rules

Core entities include `employee`, `emp_personal`, `users`, `project`, `emp_project`, `manager_team`, `attendance`, `attendance_policy`, `attendance_correction_history`, `attendance_regularization_requests`, `public_holidays`, `leave_types`, `leave_balances`, `leave_requests`, and payroll tables. Organization, communication and timesheet modules have additional related tables; inspect the current schema for exact definitions.

Payroll tables:

| Table | Purpose |
| --- | --- |
| `payroll_policy` | Calculation basis, workdays and deduction switches |
| `salary_structures` | Effective-dated earnings and fixed deductions |
| `payroll_runs` | Monthly run, policy snapshot, approvals and payment state |
| `payroll_records` | Per-employee calculated amounts, review flags and verification |
| `payroll_adjustments` | Proposed and approved additional earnings/deductions |
| `payroll_audit_logs` | Recorded payroll operations and actors |

### Payroll lifecycle

```mermaid
flowchart LR
    D[Draft / review] --> V[Verify employees]
    V --> S[HR submits]
    S --> A[Admin approves]
    S --> X[Admin rejects]
    X --> D
    A --> P[Record payment]
    P --> L[Publish payslips]
```

- Gross = sum of earning components. Net = total earnings minus total deductions.
- Salary rates depend on the policy calculation basis (calendar, working or fixed days). Effective salary and employment dates determine eligible earnings; do not assume every month uses 30 days.
- Approved paid leave does not create a loss-of-pay deduction. Unpaid leave and verified absence deductions follow enabled policy rules.
- Missing attendance is not automatically proof of absence. Automatic checkout is an estimated value requiring review.
- Only approved adjustments affect totals. Regeneration/adjustment changes reset verification; repeated generation must not duplicate amounts.
- Verification and submission require a completed month, resolved blocking flags, consistent recalculation and no pending salary adjustments. Acknowledged partial-month warnings may remain with verification remarks.
- HR submits the monthly run; Admin authorizes it. Approved/paid payroll is locked. Payment recording documents a payment made outside EmpManage; it does not transfer funds.
- Late arrivals currently produce review proposals, not automatic monetary penalties. Half-day and other edge cases need further validation.

## Developer workflow and testing

Use a separate development database and fictional records. Run `python -m py_compile app.py` after code edits. Check routes using the command above and exercise the application from each role.

| Test | Expected result |
| --- | --- |
| Login and access control | Invalid credentials rejected; unauthorized endpoints and other users' records denied |
| Onboarding/offboarding | Account and eligibility state updated appropriately |
| Attendance/leave | No duplicate check-ins; missing data reviewed; approved leave updates balances correctly |
| Timesheets | Valid submissions reviewed; restricted edits rejected |
| Communication/files | Only authorized recipients can read or download attachments |
| Payroll dates | Effective salary dates respected; unfinished months cannot be verified/finalized |
| Payroll calculations | Earnings, proration, paid/unpaid leave and approved adjustments reconcile |
| Payroll approvals | Unverified, stale or unresolved records blocked; HR submits, Admin approves |
| Payroll exports | Published own payslip and authorized reports match recorded amounts |

For full-cycle testing, choose a completed month with a valid historical salary structure and verified fictional attendance. Use separate HR and Admin accounts. Do not regenerate between verification and submission unless underlying data changed. Never insert fake attendance or payment records into a real workforce database.

The user has confirmed the core October demo lifecycle through PDF/Excel/CSV downloads. This is not a comprehensive automated test suite or a production security/compliance certification.

## Security and deployment preparation

- Do not commit `.env`, database dumps containing data, credentials, real attachments, employee details or payroll reports. A private repository is not a substitute for permission to publish internship code.
- Replace the development fallback secret, disable debug, use HTTPS and secure cookies, and use least-privilege database credentials.
- Review every authorization path (including admin bypass behavior), object ownership, team filtering, file access and audit coverage. In-memory rate limiting is not a shared distributed limiter.
- Keep the optional AI service disabled for sensitive data unless explicitly authorized; its rephrasing path can send factual employee/project information externally. The legacy assistant salary total may differ from the new payroll records.
- Maintain schema migrations, verified backups, retention rules and sanitized demonstration data.
- For online hosting, use a new cloud database with schema and minimal seeds, separate from local PostgreSQL. Configure cloud credentials only in the hosting environment. Do not share public writable Admin credentials or allow unrelated organizations to share sensitive data.
- Vercel/Neon deployment is planned. Confirm current plan terms, quotas, dependencies, file storage, upload size and function execution constraints before publishing. A commercial multi-organization service requires tenant isolation and appropriate hosting/security controls.

Suggested `.gitignore` entries:

```gitignore
.env
.env.*
!.env.example
.venv/
venv/
__pycache__/
*.py[cod]
.vercel/
*.dump
*.backup
backups/
```

## Troubleshooting

| Issue | Check |
| --- | --- |
| Database connection refused | PostgreSQL service, host, port and credentials |
| Relation/column does not exist | Restore complete schema and apply current migrations |
| Permission denied | Role, endpoint allowlist, ownership and account activation |
| CSRF failure | Refresh form and verify the CSRF field/session secret |
| Jinja undefined variable | Match template names to `render_page` context (e.g. `payroll_run`) |
| No salary for historical month | Effective dates and joining/exit dates |
| Payroll requires review | Resolve attendance/leave/adjustment flags, regenerate and verify |
| Verification resets | Check whether regeneration or an adjustment occurred |
| Payslip missing | Confirm paid status, publication and employee ownership |

## Known limitations

- Employee attendance correction requests can be submitted, but the dedicated request approval workflow is unfinished; direct authorized HR/Admin correction exists separately.
- Late-arrival monetary deductions, certain half-day cases, and broader exception resolution are incomplete. Do not treat proposals as finalized deductions.
- Statutory deductions are configured manually; the application does not establish legal payroll compliance.
- Automatic checkout is triggered by application activity, not a guaranteed background schedule.
- Finalized-period protection across all source-record edits, concurrency, comprehensive security and automated regression testing require further review.
- Public hosting, multi-tenant registration, and production bank integration are not implemented.

## Ownership and contribution

EmpManage is a development/internship project. Confirm ownership and permission before redistributing source or adding a license. No open-source license is asserted by this documentation. Submit changes through reviewed commits, include relevant migration notes and test results, and never include real HR data.
