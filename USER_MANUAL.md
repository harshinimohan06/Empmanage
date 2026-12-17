# EmpManage — User Manual

[Back to developer README](README.md)

This guide explains how to use EmpManage as an Admin, HR officer, Manager or Employee. Menu labels may differ slightly between builds. Use only authorized accounts and verified employee information. The application is currently a local prototype; online hosting is planned.

## 1. Getting started

1. Open the application URL provided by the administrator (local development: `http://127.0.0.1:5000`).
2. Enter the username and password assigned to you.
3. Sign in. The application opens the dashboard for your assigned role.
4. Use the sidebar to navigate available modules. An unavailable option may be restricted to another role.
5. Sign out when finished, especially on shared devices.

If login fails, verify your username, account activation and password. Contact Admin for a reset. Never share your password or another user's payroll information.

## 2. Roles at a glance

| Role | Main responsibilities |
| --- | --- |
| Admin | Account and role management, organization configuration, approvals, payroll authorization, payment records and payslip publishing |
| HR | Employee records, onboarding/offboarding operations, attendance administration, payroll preparation and final monthly submission |
| Manager | Authorized team/project management, team leave/timesheet review and own self-service |
| Employee | Own profile, attendance, leave, timesheet, projects, messages and published payslips |

In the tested payroll workflow, Admin handles individual approvals and HR sends the completed monthly payroll to Admin. Manager review features are also available where authorized.

## 3. Admin guide

### 3.1 Dashboard and organization

Open the dashboard for workforce and project summaries. Use Departments and Designations to create or edit organizational reference records and manage their active status. Set up departments before dependent designations and employee records. Use Reporting Hierarchy to inspect manager relationships.

### 3.2 Employee records and account activation

1. Open Add Employee and enter required employment details, department, designation, joining date and other requested fields.
2. Add or update Personal Details separately where needed.
3. Open View Employees to search/filter records and inspect an employee profile.
4. Review Activation Requests and create a unique username and temporary password for eligible employees.
5. Use Manage Roles to assign permitted roles, Team Assignments to maintain reporting relationships and Manager Projects to configure project responsibility.
6. Use User Accounts for account administration and authorized password resets.
7. When an employee leaves, use Offboarding and ensure the exit date is correct. Do not delete historical employee records merely to deactivate an account. Destructive deletion is restricted and should be used only when genuinely appropriate.

### 3.3 Projects and assignments

Open Projects to create a project and set its details and dates. Open Employee Projects/Assignments, select the employee and project, and save. Review assignment lists; use reassign or unassign when work changes. Update existing project details rather than creating unnecessary duplicates. Managers may manage projects within their authorized scope.

### 3.4 Attendance policy and daily review

Configure Attendance Policy with work start/end times, grace period, full-day/half-day thresholds and organization timezone. Open Daily Attendance, select a date and inspect check-in, checkout, duration, status and actions.

| Situation | Correct action |
| --- | --- |
| Employee attended normally | Leave the accurate record unchanged |
| No attendance but employee was present | Verify actual times and use Regularize Attendance |
| Missing or automatically generated checkout | Verify actual timings and regularize |
| Employee actually absent | Confirm Absence for an eligible previous date after checking leave and evidence |
| Locked attendance | Contact the authorized administrator; do not bypass the lock |
| Approved leave or pending leave | Resolve any conflict before an absence correction |

For manual regularization, enter actual check-in, checkout and a reason. Save and check the status. Corrections are recorded in correction history. The app currently restricts certain locked records and same-day/overnight corrections. An automatic checkout is an estimate, not proof of time worked.

### 3.5 Leave management

Open Leave Types to configure policies, annual/monthly credit, paid status, eligibility, notice, carry-forward, duration and other supported rules. Review Leave Balances to confirm allocations and credits. Use the leave requests page to inspect dates, type, reason, supporting document and balance; approve or reject according to company policy. Pending applications are not approved leave. Do not manually deduct salary for the same leave twice.

### 3.6 Timesheet review

Open Timesheet Review, choose the relevant employee/week and review submitted entries against assigned work. Approve accurate timesheets or return/reject incorrect ones using the available controls and remarks. Only review records you are authorized to see.

### 3.7 Payroll configuration

Open Payroll Policy and choose the salary calculation basis (calendar days, working days or fixed days), working days and applicable deduction options. Missing attendance and late-arrival policy switches are configurable, but late deductions are currently proposals and certain half-day rules require further validation.

Open Salary Structures, choose an eligible employee, enter earnings and fixed deductions, choose Effective From, and provide a revision reason when appropriate. A new structure only applies on eligible dates; a December salary structure will not automatically cover October. Preserve actual salary history rather than backdating a real record to force a test.

### 3.8 Salary adjustments

Open Payroll Dashboard, choose an editable payroll month, then open an employee's Adjustments page. Enter earning/deduction type, category, amount, reason and any required reference. A separate authorized Admin reviewer approves or rejects the pending adjustment. The same creator cannot approve their own adjustment. Only approved adjustments affect salary totals.

### 3.9 Final monthly payroll approval

After HR submits the verified monthly payroll, open the correct month using View Payroll. Review the figures and warnings. Select Approve if correct, or Reject with a reason if corrections are required. Approval locks the payroll. Rejected runs must be corrected and verified again.

### 3.10 Payment recording and payslip publishing

1. After actual salary payments are completed outside the application, open an approved payroll run.
2. Select Mark as Paid, enter the actual payment date and transaction/batch reference, confirm payment completion, and submit.
3. Verify that the run is Paid.
4. Click Publish Payslips in the paid payroll section.
5. Employees and managers can now view their own published payslips.
6. Use the Excel/CSV report download options to export authorized payroll records.

EmpManage records payment information only. Clicking Mark as Paid does not initiate a bank transfer. Do not enter fictional payment information in a real payroll run.

## 4. HR guide

### 4.1 Employee administration

Use the HR dashboard to inspect employee and department summaries. Create and update employee records and personal details where authorized. Request account activation from Admin; manage offboarding according to policy. View reporting hierarchy, projects and employee assignments as permitted.

### 4.2 Attendance and leave

Open Daily Attendance, choose a date, review missing/incorrect entries and use authorized correction actions with a reason. Consult the Admin attendance decision table above. Review leave policies and balances; send approval matters to the assigned reviewer. Never treat missing check-in alone as proof of absence.

### 4.3 Prepare and submit monthly payroll

1. Open Payroll Dashboard and select the month.
2. Confirm that salary structures and employment dates are correct and that attendance and leave are complete.
3. Generate Payroll (or Regenerate after corrections). Resolve skipped employee exceptions and pending adjustments.
4. Open View Details for each employee. Inspect salary breakdown, paid/unpaid leave, attendance deductions, payable days, adjustments and net salary.
5. Resolve blocking review flags. For partial-month employment, check proration and applicable deductions, then provide meaningful verification remarks before Verify.
6. Verify all employee records, or confirm that records already verified by Admin still show Verified.
7. Once all records are verified, click Send for Approval. Only HR submits the final monthly payroll in this workflow.
8. Confirm Submitted status and inform Admin that review is required.

Do not regenerate simply to open a saved run: select the month and click View Payroll. Regeneration resets verification. Final verification requires the payroll month to be over. If Admin rejects the run, correct the issues, regenerate as needed, verify and submit again.

## 5. Manager guide

- Dashboard / My Team: view assigned employees and authorized project/team information.
- Projects: view and manage assigned project details and employee assignments where permitted.
- Leave Requests: review authorized team requests, check reasons and balances, approve/reject as assigned.
- Timesheet Review: review and act on submitted timesheets for the authorized scope.
- Self-service: use My Attendance, My Leaves, My Timesheet, Attendance Requests, My Payslips and password/profile settings where available.
- Communication: use notifications, direct messages and authorized group/file-sharing features.

Never use a team-management screen to access personnel information outside your assigned scope.

## 6. Employee guide

### 6.1 Dashboard, profile and projects

View your personal dashboard and My Profile to inspect employment details and reporting manager. Contact HR if official information is incorrect. Use My Projects to view assigned projects. Update/remove your profile photo through the available photo settings. Use Change Password to update your own password securely.

### 6.2 Daily attendance

1. Open Attendance and click Check In when starting work.
2. Click Check Out when finishing work.
3. Review daily status, working duration and the monthly attendance calendar.

The system uses the configured organization timezone. A forgotten checkout may be automatically estimated on later application activity, and may require regularization. Always report incorrect times rather than leaving them unresolved.

### 6.3 Request attendance regularization

1. Open Attendance Requests.
2. Choose a previous attendance date.
3. Enter the actual check-in and checkout times and a clear reason.
4. Click Submit Request and check My Requests for the Pending status.

Submitting a request does not immediately correct attendance or salary. A duplicate pending request for the same date is blocked. Locked attendance and submitted/finalized payroll periods may prevent requests. **Current limitation:** the dedicated HR/Admin approval page for employee requests is unfinished. Contact HR/Admin for verified direct correction; do not assume a pending request will automatically update your payroll.

### 6.4 Apply for leave

1. Open My Leaves and review available balances and eligible leave types.
2. Select Apply Leave, choose the type and start/end dates, and select half-day/session if applicable.
3. Enter a reason and upload a supporting document if the policy requires one.
4. Submit and check Recent Requests for status.
5. Cancel a request only when cancellation is allowed. Contact the authorized reviewer if a request is rejected or needs correction.

Paid leave, unpaid leave, notice periods, holiday/weekend exclusion and credits depend on the configured policy. Pending leave may reserve balance; final usage depends on the review outcome.

### 6.5 Weekly timesheet

Open My Timesheet, select the applicable week and enter actual project/work details and hours in the available fields. Save as draft where supported, review all entries, then submit. Submitted/approved entries may be locked. If returned for correction, follow the reviewer remarks and resubmit where allowed.

### 6.6 View and download payslips

1. Open My Payslips from the sidebar.
2. Find the required salary month.
3. Check gross earnings, deductions, net salary and payment details.
4. Click Download PDF and save the document securely.

Payslips appear only after Admin records payment and publishes them. Only your own published payslips should be accessible. Contact HR for discrepancies; do not share payslips publicly.

## 7. Communication and file sharing (all roles)

- **Notifications:** Open the notification center to read announcements and action updates. Authorized Admin/HR users can send notifications.
- **Messages:** Select an available contact, type your message and send. Contact lists are permission-dependent. Authorized Admin/HR/Manager users can create groups.
- **Attachments:** Attach supported documents/images when permitted. The observed application allows PDF, DOCX, XLSX, PNG and JPEG attachments, with a 5 MB attachment limit; actual deployment limits may be lower.
- **Files:** Open Files, choose Share File, enter the requested details and select the allowed recipients or sharing scope. Download only files you are authorized to access.
- **Admin assistant:** Ask supported employee/project questions, for example “How many employees are there?” or “Which employees have no project assignment?” Answers are based on database queries, with optional external AI rephrasing. Verify results against official records; the legacy salary total may not match finalized payroll.

Do not upload confidential files to a public demonstration environment.

## 8. Payroll terminology

| Term | Meaning |
| --- | --- |
| Basic / HRA / DA | Basic pay, house rent allowance, dearness allowance |
| Gross salary | Sum of base salary components before deductions |
| Total earnings | Applicable earnings including approved additions |
| Fixed deductions | Configured deductions such as PF, ESI, professional tax, TDS or other deductions |
| LOP | Loss of pay for eligible unpaid days |
| Proration | Salary adjusted for applicable employment/salary dates |
| Net salary | Total earnings minus total deductions |
| Review flag | Issue or warning to be resolved or explicitly acknowledged where allowed |
| Verified | Individual payroll checked; not yet final approval or payment |
| Submitted | Monthly run sent by HR to Admin |
| Approved | Admin authorization; payroll locked |
| Paid | Payment recorded in the system |
| Published | Payslip available for the authorized employee |

## 9. Common problems

| Message or issue | What to do |
| --- | --- |
| Permission denied | Confirm role/account and contact Admin; do not attempt to bypass restrictions |
| Attendance is locked. Contact HR. | Ask HR/Admin to review the verified history |
| No attendance action available | Check date, status, lock state and whether the record belongs to you |
| Auto checkout | Provide verified actual times for correction |
| Leave request rejected | Read reviewer remarks and submit a corrected request if permitted |
| No salary structure for month | Ask Admin to check effective dates and employment eligibility |
| Payroll month has not ended | Use a completed month for final verification/submission |
| Resolve payroll review flags | Inspect View Details, correct underlying records and regenerate |
| Partial-month warning | Verify salary proration/deductions and enter meaningful remarks |
| Employee payroll requires verification | Ensure all records are verified and no blocking flags remain; avoid regenerating unnecessarily |
| Payslip unavailable | Confirm that payroll is paid and payslips have been published |
| Download fails | Check login, authorization, network and selected month; report the error to Admin |

## 10. Safe use and current scope

Keep employee data confidential. Use the correct date, employee and reason for every change. Review figures before approving payroll, keep actual payment references, and report incorrect records rather than hiding warnings. Log out on shared systems.

The core payroll workflow was tested with demonstration data. Employee regularization request approval, late-arrival deductions, certain half-day/exception cases and production security/compliance are not fully implemented or validated. This manual does not claim statutory payroll compliance, automated banking or public multi-organization support.
