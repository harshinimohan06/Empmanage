import json
import os
import calendar
import re
import csv
import secrets
import filetype
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from calendar import monthrange
from decimal import ROUND_HALF_UP
from decimal import Decimal, InvalidOperation
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from urllib import error as urlerror
from urllib import request as urlrequest
from flask import session
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle
)
from xml.sax.saxutils import escape
import io
import zipfile
from PIL import Image, ImageOps
from decimal import Decimal, InvalidOperation
from flask import send_file
from werkzeug.utils import secure_filename
from werkzeug.security import (
    check_password_hash,
    generate_password_hash
)
from flask_wtf.csrf import CSRFProtect, CSRFError
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from functools import wraps

import psycopg2
from flask import Flask, flash, g, jsonify, redirect, render_template, request, url_for
from psycopg2 import IntegrityError

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
ROLES = (
    "Developer",
    "Frontend Developer",
    "Backend Developer",
    "Full Stack Developer",
    "Tester",
    "Project Manager",
    "UI/UX Designer",
    "Data Analyst",
)
GENDERS = ("Male", "Female", "Other")


def load_env_file():
    path = os.path.join(BASE_DIR, ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_file()

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024

MAX_ATTACHMENT_SIZE = 5 * 1024 * 1024

ALLOWED_ATTACHMENT_EXTENSIONS = {
    "pdf",
    "docx",
    "xlsx",
    "png",
    "jpg",
    "jpeg"
}
app.secret_key = os.environ.get("SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("SECRET_KEY must be configured.")
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(minutes=30)

app.config["SESSION_REFRESH_EACH_REQUEST"] = True

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("VERCEL") == "1"

app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

app.config["WTF_CSRF_ENABLED"] = True

csrf = CSRFProtect(app)

limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    storage_uri="memory://",
    default_limits=[]
)
@app.errorhandler(CSRFError)
def handle_csrf_error(error):

    return render_template(
        "csrf_error.html",
        reason=error.description
    ), 400

@app.errorhandler(429)
def handle_rate_limit(error):

    return render_template(
        "rate_limit.html"
    ), 429

def db_settings():
    return {
        "host": os.environ.get("DB_HOST", "localhost"),
        "database": os.environ.get("DB_NAME", "employee_details"),
        "user": os.environ.get("DB_USER", "postgres"),
        "password": os.environ.get("DB_PASSWORD", ""),
        "port": os.environ.get("DB_PORT", "5432"),
    }


def get_db():
    if "db" not in g:
        database_url = os.environ.get("DATABASE_URL")
        if database_url:
            g.db = psycopg2.connect(database_url, sslmode="require", connect_timeout=10)
        elif os.environ.get("VERCEL") == "1":
            raise RuntimeError("DATABASE_URL must be configured on Vercel.")
        else:
            g.db = psycopg2.connect(**db_settings())
    return g.db


@app.teardown_appcontext
def close_db(_error):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@contextmanager
def db_cursor():
    conn = get_db()
    cur = conn.cursor()
    try:
        yield cur
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def commit():
    get_db().commit()


def fetchall(sql, params=()):
    with db_cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def fetchone(sql, params=()):
    with db_cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def render_page(template, active, **context):
    context.setdefault("today", date.today().isoformat())
    context.setdefault("active", active)
    context.setdefault("roles", ROLES)
    return render_template(template, **context)
def log_payroll_action(
    cur,
    action,
    entity_type,
    entity_id=None,
    payroll_run_id=None,
    payroll_record_id=None,
    employee_id=None,
    previous_values=None,
    new_values=None,
    remarks=None
):

    cur.execute("""
        INSERT INTO payroll_audit_logs (

            payroll_run_id,
            payroll_record_id,
            employee_id,
            performed_by,
            action,
            entity_type,
            entity_id,
            previous_values,
            new_values,
            remarks

        )

        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s::jsonb, %s::jsonb, %s
        )
    """, (
        payroll_run_id,
        payroll_record_id,
        employee_id,
        g.current_user["user_id"],
        action,
        entity_type,
        entity_id,
        json.dumps(previous_values, default=str)
            if previous_values is not None else None,
        json.dumps(new_values, default=str)
            if new_values is not None else None,
        remarks
    ))
def export_report(filename, sheet_name, headers, rows,
                  file_format="xlsx"):

    def safe_cell(value):

        if value is None:
            return ""

        # Prevent spreadsheet formula injection

        if isinstance(value, str):

            if value.lstrip().startswith(
                ("=", "+", "-", "@")
            ):
                return "'" + value

            return value

        # Convert timezone-aware timestamps

        if isinstance(value, datetime):
            return value.isoformat(sep=" ")

        return value

    headers = [safe_cell(value) for value in headers]

    rows = [
        [safe_cell(value) for value in row]
        for row in rows
    ]

    # =====================================
    # CSV EXPORT
    # =====================================

    if file_format == "csv":

        output = io.StringIO(newline="")

        writer = csv.writer(output)

        writer.writerow(headers)

        writer.writerows(rows)

        file_data = io.BytesIO(
            output.getvalue().encode("utf-8-sig")
        )

        file_data.seek(0)

        response = send_file(
            file_data,
            mimetype="text/csv",
            as_attachment=True,
            download_name=f"{filename}.csv",
            max_age=0
        )

        response.headers["Cache-Control"] = "no-store"

        return response

    # =====================================
    # EXCEL EXPORT
    # =====================================

    if file_format != "xlsx":
        return "Invalid export format.", 400

    workbook = Workbook()

    worksheet = workbook.active

    worksheet.title = sheet_name

    worksheet.append(headers)

    # Style the header row

    for cell in worksheet[1]:

        cell.font = Font(
            bold=True,
            color="FFFFFF",
            size=11
        )

        cell.fill = PatternFill(
            fill_type="solid",
            fgColor="1E293B"
        )

        cell.alignment = Alignment(
            horizontal="center",
            vertical="center"
        )

    worksheet.row_dimensions[1].height = 28

    # Add report records

    for row in rows:

        worksheet.append(row)

    # Style data rows

    for row in worksheet.iter_rows(min_row=2):

        for cell in row:

            cell.alignment = Alignment(
                vertical="center",
                wrap_text=True
            )

            if cell.row % 2 == 0:

                cell.fill = PatternFill(
                    fill_type="solid",
                    fgColor="F1F5F9"
                )

            if isinstance(cell.value, date):

                cell.number_format = "dd mmm yyyy"

    # Automatically adjust column widths

    for column in worksheet.columns:

        max_length = max(
            (
                len(str(cell.value))
                for cell in column
                if cell.value is not None
            ),
            default=10
        )

        column_letter = get_column_letter(
            column[0].column
        )

        worksheet.column_dimensions[
            column_letter
        ].width = min(
            max(max_length + 4, 15),
            55
        )

    # Freeze header and enable filters

    worksheet.freeze_panes = "A2"

    worksheet.auto_filter.ref = worksheet.dimensions

    # Save workbook in memory

    output = io.BytesIO()

    workbook.save(output)

    output.seek(0)

    response = send_file(
        output,
        mimetype=(
            "application/vnd.openxmlformats-"
            "officedocument.spreadsheetml.sheet"
        ),
        as_attachment=True,
        download_name=f"{filename}.xlsx",
        max_age=0
    )

    response.headers["Cache-Control"] = "no-store"

    return response
@app.template_filter("inr")
def inr(value):
    try:
        return "₹{:,.0f}".format(float(value))
    except (TypeError, ValueError):
        return "—"


@app.template_filter("pretty_date")
def pretty_date(value):
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.strftime("%d %b %Y")
    return value or "—"


def clean_text(value):
    return (value or "").strip()


def as_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def iso(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def parse_positive_int(value, label):
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None, f"{label} must be a whole number."
    if number <= 0:
        return None, f"{label} must be a positive number."
    return number, None


def parse_salary(value):
    try:
        salary = float(str(value).strip())
    except (TypeError, ValueError):
        return None, "Salary must be a number."
    if salary <= 0:
        return None, "Salary must be greater than zero."
    return salary, None


def validate_email(value):
    email = clean_text(value)
    if not EMAIL_RE.match(email):
        return None, "Invalid email format."
    return email, None


def parse_date(value, label):
    text = clean_text(value)
    if not text:
        return None, f"{label} is required."
    try:
        return date.fromisoformat(text), None
    except ValueError:
        return None, f"{label} is not a valid date."


def validate_doj(value):
    joined, error = parse_date(value, "Date of joining")
    if error:
        return None, error
    if joined > date.today():
        return None, "Date of joining cannot be in the future."
    return joined, None


def validate_phone(value):
    phone = clean_text(value)
    if not phone.isdigit() or len(phone) != 10:
        return None, "Phone number must contain exactly 10 digits."
    return phone, None


def validate_dob(value):
    birth, error = parse_date(value, "Date of birth")
    if error:
        return None, error
    if birth > date.today():
        return None, "Date of birth cannot be in the future."
    age = date.today().year - birth.year
    if (date.today().month, date.today().day) < (birth.month, birth.day):
        age -= 1
    if age < 18:
        return None, "Employee must be at least 18 years old."
    return birth, None


def admin_failure(password):

    user_id = session.get("user_id")

    if not user_id:
        return "Authentication required."

    user = fetchone(
        """
        SELECT password_hash, role, is_active
        FROM users
        WHERE user_id = %s
        """,
        (user_id,)
    )

    if not user or user[1] != "admin" or not user[2]:
        return "Unauthorized access."

    if not check_password_hash(user[0], password or ""):
        return "Incorrect admin password."

    return None


def like_pattern(value):
    cleaned = clean_text(value).replace("%", "").replace("_", "")
    return f"%{cleaned}%"


def assignment_bundle():
    employees = fetchall(
    """
    SELECT id, name
    FROM employee
    WHERE employment_status = 'active'
    ORDER BY name, id
    """
)
    projects = fetchall("SELECT pid, pname FROM project ORDER BY pname, pid")
    assignments = fetchall(
    """
    SELECT ep.employee_id, e.name, ep.pid,
           p.pname, ep.assigned_date, ep.role
    FROM emp_project ep
    JOIN employee e ON ep.employee_id = e.id
    JOIN project p ON ep.pid = p.pid
    WHERE e.employment_status = 'active'
    ORDER BY e.name, p.pname
    """
)
    hint_rows = fetchall(
        """
        SELECT e.id, e.name,
               COALESCE(string_agg(DISTINCT ep.role, ', '), ''),
               COUNT(ep.pid)
        FROM employee e
        LEFT JOIN emp_project ep ON ep.employee_id = e.id
        GROUP BY e.id, e.name
        ORDER BY e.name
        """
    )
    hints = [
        {
            "id": row[0],
            "name": row[1],
            "roles": [part.strip() for part in row[2].split(",") if part.strip()],
            "assignment_count": row[3],
        }
        for row in hint_rows
    ]
    return employees, projects, assignments, hints
def department_analytics():

    department_rows = fetchall(
        """
        SELECT dep.department_name,
               COUNT(e.id),
               COALESCE(SUM(e.salary), 0),
               dep.is_active
        FROM department dep
        LEFT JOIN designation d
            ON dep.department_id = d.department_id
        LEFT JOIN employee e
            ON d.designation_id = e.designation_id
            AND e.employment_status = 'active'
        GROUP BY dep.department_id,
                 dep.department_name,
                 dep.is_active
        HAVING dep.is_active = TRUE OR COUNT(e.id) > 0
        ORDER BY COUNT(e.id) DESC,
                 dep.department_name
        """
    )

    unassigned = fetchone(
        """
        SELECT COUNT(e.id),
               COALESCE(SUM(e.salary), 0)
        FROM employee e
        LEFT JOIN designation d
            ON e.designation_id = d.designation_id
        WHERE e.employment_status = 'active'
          AND d.department_id IS NULL
        """
    )

    active_departments = sum(
        1 for row in department_rows if row[3]
    )

    workforce = [
        (
            row[0] if row[3] else row[0] + " (Inactive)",
            row[1],
            row[2]
        )
        for row in department_rows
    ]

    if unassigned[0] > 0:

        workforce.append(
            ("Not assigned", unassigned[0], unassigned[1])
        )

    total_employees = sum(
        row[1] for row in workforce
    )

    total_salary = sum(
        row[2] for row in workforce
    )

    max_count = max(
        (row[1] for row in workforce),
        default=1
    ) or 1

    return {
        "active_departments": active_departments,
        "total_employees": total_employees,
        "total_salary": total_salary,
        "unassigned": unassigned[0],
        "workforce": workforce,
        "max_count": max_count
    }

def dashboard_stats():

    employees = fetchone(
        """
        SELECT COUNT(*)
        FROM employee
        WHERE employment_status = 'active'
        """
    )[0]

    projects = fetchone(
        "SELECT COUNT(*) FROM project"
    )[0]

    assignments = fetchone(
        """
        SELECT COUNT(*)
        FROM emp_project ep
        JOIN employee e ON ep.employee_id = e.id
        WHERE e.employment_status = 'active'
        """
    )[0]

    payroll = fetchone(
        """
        SELECT COALESCE(SUM(salary), 0)
        FROM employee
        WHERE employment_status = 'active'
        """
    )[0]

    unassigned = fetchall(
        """
        SELECT e.id, e.name
        FROM employee e
        WHERE e.employment_status = 'active'
          AND NOT EXISTS (
              SELECT 1
              FROM emp_project ep
              WHERE ep.employee_id = e.id
          )
        ORDER BY e.name
        """
    )

    missing_personal = fetchall(
        """
        SELECT e.id, e.name
        FROM employee e
        WHERE e.employment_status = 'active'
          AND NOT EXISTS (
              SELECT 1
              FROM emp_personal p
              WHERE p.employee_id = e.id
          )
        ORDER BY e.name
        """
    )

    ending = fetchall(
        """
        SELECT pid, pname, end_date
        FROM project
        WHERE end_date >= CURRENT_DATE
          AND end_date <= CURRENT_DATE + INTERVAL '30 days'
        ORDER BY end_date
        """
    )

    recent = fetchall(
        """
        SELECT id, name, doj
        FROM employee
        WHERE employment_status = 'active'
        ORDER BY doj DESC NULLS LAST, id DESC
        LIMIT 5
        """
    )

    workload = fetchall(
        """
        SELECT p.pid, p.pname, COUNT(e.id)
        FROM project p
        LEFT JOIN emp_project ep ON ep.pid = p.pid
        LEFT JOIN employee e
            ON e.id = ep.employee_id
            AND e.employment_status = 'active'
        GROUP BY p.pid, p.pname
        ORDER BY COUNT(e.id) DESC, p.pname
        """
    )

    max_load = max(
        (row[2] for row in workload),
        default=1
    ) or 1

    return {
        "employees": employees,
        "projects": projects,
        "assignments": assignments,
        "payroll": payroll,
        "unassigned": unassigned,
        "missing_personal": missing_personal,
        "ending": ending,
        "recent": recent,
        "workload": workload,
        "max_load": max_load,
    }

def clean_project_name(name):
    name = clean_text(name).strip(" ?.!\"'")
    name = re.sub(r"^(the|project)\s+", "", name)
    name = re.sub(r"\s+project$", "", name)
    return name.strip()


def interpret(question):
    raw = (question or "").strip()
    q = " ".join(raw.lower().split())
    if not q:
        return {"intent": "empty"}
    if any(phrase in q for phrase in ("unassigned", "no project", "without a project", "not assigned")):
        return {"intent": "unassigned"}
    if "personal" in q and any(phrase in q for phrase in ("missing", "without", "incomplete", "no personal")):
        return {"intent": "missing_personal"}
    if "ending" in q or any(phrase in q for phrase in ("end soon", "end this month", "next 30", "end date")):
        return {"intent": "ending_soon"}
    if any(phrase in q for phrase in ("payroll", "total salary", "salary bill", "wage bill")):
        return {"intent": "payroll"}
    if any(phrase in q for phrase in (
        "how many project", "project count", "number of project",
        "list project", "show project", "all project",
    )):
        return {"intent": "list_projects"}
    if any(phrase in q for phrase in ("how many assignment", "assignment count", "number of assignment")):
        return {"intent": "assignment_count"}
    if any(phrase in q for phrase in (
        "how many employee", "headcount", "total employee",
        "number of employee", "employee count",
    )):
        return {"intent": "headcount"}
    team = re.search(
        r"(?:who is on|who works on|which employees are on|team for|people on|staff on|assigned to)\s+(.+)",
        q,
    )
    if team:
        project = clean_project_name(team.group(1))
        if project:
            return {"intent": "project_team", "project": project}
    if q.startswith("find ") or q.startswith("search "):
        return {"intent": "find", "text": raw.split(None, 1)[1].strip()}
    return {"intent": "find", "text": raw}


def rephrase_answer(question, factual):
    key = os.environ.get("EMPMANAGE_AI_KEY", "").strip()
    if not key or "₹" in factual:
        return factual, False
    base = os.environ.get("EMPMANAGE_AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("EMPMANAGE_AI_MODEL", "gpt-4o-mini")
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You rewrite answers for an employee dashboard. "
                    "Use only the factual answer. Do not invent names, dates, counts, or projects. "
                    "Keep it to two short sentences."
                ),
            },
            {
                "role": "user",
                "content": f"Question: {question}\nFactual answer: {factual}",
            },
        ],
    }
    req = urlrequest.Request(
        base + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlrequest.urlopen(req, timeout=20) as response:
            body = json.loads(response.read().decode())
        text = body["choices"][0]["message"]["content"].strip()
    except (urlerror.URLError, KeyError, IndexError, json.JSONDecodeError, TimeoutError, ValueError):
        return factual, False
    if not text:
        return factual, False
    return text, True


def run_ask(question):
    parsed = interpret(question)
    intent = parsed["intent"]
    columns = []
    records = []

    if intent == "empty":
        factual = "Ask about headcount, projects, assignments, unassigned employees, or a person's name."
    elif intent == "headcount":
        count = fetchone("SELECT COUNT(*) FROM employee")[0]
        factual = f"There are {count} employees in EmpManage."
    elif intent == "assignment_count":
        count = fetchone("SELECT COUNT(*) FROM emp_project")[0]
        factual = f"There are {count} project assignments."
    elif intent == "payroll":
        total = fetchone("SELECT COALESCE(SUM(salary), 0) FROM employee")[0]
        factual = f"The current payroll total is ₹{float(total):,.0f}."
    elif intent == "unassigned":
        rows = fetchall(
            """
            SELECT e.id, e.name
            FROM employee e
            WHERE NOT EXISTS (
                SELECT 1 FROM emp_project ep WHERE ep.employee_id = e.id
            )
            ORDER BY e.name
            """
        )
        factual = (
            f"{len(rows)} employees have no project assignment."
            if rows else "Every employee is assigned to at least one project."
        )
        columns = ["Employee"]
        records = [
            {"values": [f"{row[1]} (ID {row[0]})"], "href": url_for("employee_profile", employee_id=row[0])}
            for row in rows
        ]
    elif intent == "missing_personal":
        rows = fetchall(
            """
            SELECT e.id, e.name
            FROM employee e
            WHERE NOT EXISTS (
                SELECT 1 FROM emp_personal p WHERE p.employee_id = e.id
            )
            ORDER BY e.name
            """
        )
        factual = (
            f"{len(rows)} employees are missing personal details."
            if rows else "Every employee has personal details."
        )
        columns = ["Employee"]
        records = [
            {"values": [f"{row[1]} (ID {row[0]})"], "href": url_for("employee_profile", employee_id=row[0])}
            for row in rows
        ]
    elif intent == "ending_soon":
        rows = fetchall(
            """
            SELECT pid, pname, end_date
            FROM project
            WHERE end_date >= CURRENT_DATE
              AND end_date <= CURRENT_DATE + INTERVAL '30 days'
            ORDER BY end_date
            """
        )
        factual = (
            f"{len(rows)} projects end within the next 30 days."
            if rows else "No projects end within the next 30 days."
        )
        columns = ["Project", "End date"]
        records = [
            {"values": [f"{row[1]} (ID {row[0]})", pretty_date(row[2])], "href": None}
            for row in rows
        ]
    elif intent == "list_projects":
        rows = fetchall(
            """
            SELECT p.pid, p.pname, p.start_date, p.end_date, COUNT(ep.employee_id)
            FROM project p
            LEFT JOIN emp_project ep ON ep.pid = p.pid
            GROUP BY p.pid, p.pname, p.start_date, p.end_date
            ORDER BY p.pname
            """
        )
        factual = f"There are {len(rows)} projects."
        columns = ["Project", "Dates", "People"]
        records = [
            {
                "values": [
                    f"{row[1]} (ID {row[0]})",
                    f"{pretty_date(row[2])} – {pretty_date(row[3])}",
                    row[4],
                ],
                "href": None,
            }
            for row in rows
        ]
    elif intent == "project_team":
        project = parsed["project"]
        rows = fetchall(
            """
            SELECT e.id, e.name, ep.role, p.pname
            FROM emp_project ep
            JOIN employee e ON e.id = ep.employee_id
            JOIN project p ON p.pid = ep.pid
            WHERE CAST(p.pid AS TEXT) = %s OR p.pname ILIKE %s
            ORDER BY e.name
            """,
            (project, like_pattern(project)),
        )
        if rows:
            factual = f"{len(rows)} people are assigned to projects matching “{project}”."
        else:
            factual = f"No employees are assigned to a project matching “{project}”."
        columns = ["Employee", "Role", "Project"]
        records = [
            {
                "values": [row[1], row[2], row[3]],
                "href": url_for("employee_profile", employee_id=row[0]),
            }
            for row in rows
        ]
    else:
        term = parsed.get("text") or question
        people = fetchall(
            """
            SELECT id, name, email, doj
            FROM employee
            WHERE CAST(id AS TEXT) ILIKE %s
               OR name ILIKE %s
               OR email ILIKE %s
            ORDER BY name
            LIMIT 20
            """,
            (like_pattern(term), like_pattern(term), like_pattern(term)),
        )
        projects = fetchall(
            """
            SELECT pid, pname, start_date, end_date
            FROM project
            WHERE CAST(pid AS TEXT) ILIKE %s OR pname ILIKE %s
            ORDER BY pname
            LIMIT 10
            """,
            (like_pattern(term), like_pattern(term)),
        )
        factual = f"Found {len(people)} employees and {len(projects)} projects matching “{term}”."
        columns = ["Match", "Detail"]
        records = [
            {
                "values": [row[1], row[2]],
                "href": url_for("employee_profile", employee_id=row[0]),
            }
            for row in people
        ]
        records.extend(
            {"values": [row[1], f"Project ID {row[0]}"], "href": None}
            for row in projects
        )

    answer, used_ai = rephrase_answer(question, factual)
    return {
        "answer": answer,
        "factual": factual,
        "used_ai": used_ai,
        "columns": columns,
        "records": records,
        "intent": intent,
    }


@app.errorhandler(psycopg2.Error)
def handle_db_error(_exc):

    # Display detailed database error in terminal
    app.logger.error(
        "Database error: %s",
        _exc,
        exc_info=True
    )

    if request.path.startswith("/api/"):
        return jsonify({"error": "Database request failed."}), 500

    return render_page("db_error.html", "dashboard"), 500

def roles_required(*allowed_roles):

    def decorator(func):

        @wraps(func)
        def wrapper(*args, **kwargs):

            user = getattr(g, "current_user", None)

            if not user:
                return redirect(url_for("login"))
            print("Current role:", repr(user["role"]))
            print("Allowed roles:", allowed_roles)
            print("Requested path:", request.path)
            if user["role"] not in allowed_roles:
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Access denied"}), 403
                return render_template("access_denied.html"), 403

            return func(*args, **kwargs)

        return wrapper

    return decorator

@app.before_request
def require_login():

    if request.endpoint in ("login", "static", None):
        return

    user_id = session.get("user_id")

    if user_id:

        user = fetchone(
            """
            SELECT
                u.user_id,
                u.username,
                u.role,
                u.is_active,
                u.employee_id,
                u.must_change_password,
                u.session_version,
                e.employment_status

            FROM users u

            LEFT JOIN employee e
                ON u.employee_id = e.id

            WHERE u.user_id = %s
            """,
            (user_id,)
        )

        if (
            user
            and user[3]
            and user[2] in (
                "admin", "hr", "employee", "manager"
            )
        ):

            # Validate current session

            if (
                session.get("session_version") != user[6]
                or session.get("role") != user[2]
            ):

                session.clear()

                if request.path.startswith("/api/"):
                    return jsonify({
                        "error": "Authentication required"
                    }), 401

                return redirect(url_for("login"))


            # Validate employee-linked accounts

            if user[2] in ("employee", "manager"):

                if (
                    user[4] is None
                    or user[7] != "active"
                ):

                    session.clear()

                    if request.path.startswith("/api/"):
                        return jsonify({
                            "error": "Authentication required"
                        }), 401

                    return redirect(url_for("login"))


            g.current_user = {
                "user_id": user[0],
                "username": user[1],
                "role": user[2],
                "employee_id": user[4],
                "must_change_password": user[5]
            }


            # Compulsory password change

            if user[2] in ("employee", "manager"):

                if user[5] and request.endpoint not in (
                    "employee_change_password",
                    "logout"
                ):

                    if request.path.startswith("/api/"):
                        return jsonify({
                            "error": "Password change required"
                        }), 403

                    return redirect(
                        url_for("employee_change_password")
                    )


            # EMPLOYEE PERMISSIONS

            if user[2] == "employee":

                allowed_endpoints = {

                    "home",
                    "employee_dashboard",
                    "employee_my_profile",
                    "employee_my_projects",
                    "employee_attendance",
                    "employee_change_password",
                    "notification_feed",
                    "logout","notification_center","messages_page",
"message_conversation","upload_message_attachment",
"download_message_attachment","message_image_preview","files_page",
"download_shared_file","share_file","open_notification","my_timesheet","my_leaves_page","apply_leave_page","apply_leave_request","cancel_leave_request","download_leave_document","my_profile_photo",
"upload_profile_photo",
"my_profile_photo_image",
"remove_profile_photo","my_payslips","download_payslip","my_attendance_requests",

                }


            # MANAGER PERMISSIONS

            elif user[2] == "manager":

                allowed_endpoints = {

                    "home",
                    "manager_dashboard",
                    "manager_my_team",
                    "employee_change_password",
                    "logout","notification_center","messages_page",
"message_conversation","upload_message_attachment",
"download_message_attachment","message_image_preview","create_chat_group","files_page",
"download_shared_file","share_file","open_notification","my_timesheet","notification_feed","review_timesheets","review_daily_timesheets","my_leaves_page","manager_leave_requests_page","apply_leave_request","review_leave_request","cancel_leave_request","download_leave_document","my_profile_photo",
"upload_profile_photo",
"my_profile_photo_image",
"remove_profile_photo","employee_attendance","my_payslips","download_payslip","my_attendance_requests",

                }


            # HR PERMISSIONS

            elif user[2] == "hr":

                allowed_endpoints = {

                    "home",
                    "hr_dashboard",
                    "logout",

                    "view_employees",
                    "add_employee",
                    "update_employee",
                    "employee_profile",

                    "view_personal",
                    "personal_details",
                    "update_personal",

                    "view_projects",
                    "view_emp_projects",

                    "search",
                    "api_employee",
                    "api_personal",
                    "api_project",

                    "request_activation",
                    "offboard_employee",

                    "departments",
                    "edit_department",
                    "department_status",

                    "designations",
                    "edit_designation",
                    "designation_status",

                    "attendance_policy",
                    "hr_attendance","download_attendance_report","download_timesheet_report","send_notification","notification_center","messages_page",
"message_conversation","upload_message_attachment",
"download_message_attachment","message_image_preview","create_chat_group","files_page",
"download_shared_file","share_file","open_notification","notification_feed","leave_types_page","leave_balances_page","my_leaves_page","account_my_leaves_page","download_leave_document","reporting_hierarchy","my_profile_photo","reports_page",
"upload_profile_photo",
"my_profile_photo_image",
"remove_profile_photo","confirm_missing_absence","payroll_policy_page","salary_structures_page",
"employee_salary_structure","payroll_dashboard",
"generate_monthly_payroll","payroll_adjustments_page","verify_employee_payroll","submit_payroll_run","download_payroll_report","regularize_attendance",

                }


            # ADMIN PERMISSIONS

            else:

                return


            # Enforce role restrictions

            if request.endpoint not in allowed_endpoints:

                if request.path.startswith("/api/"):

                    return jsonify({
                        "error": "Access denied"
                    }), 403

                return render_template(
                    "access_denied.html"
                ), 403

            return


    if user_id is not None:

        session.clear()

    if request.path.startswith("/api/"):

        return jsonify({
            "error": "Authentication required"
        }), 401

    return redirect(url_for("login"))
@app.after_request
def prevent_caching(response):

    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"

    return response

@app.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def login():

    error = None

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get(
            "password", ""
        )

        user = fetchone(
            """
            SELECT
                u.user_id,
                u.username,
                u.password_hash,
                u.role,
                u.is_active,
                u.session_version,
                e.employment_status

            FROM users u

            LEFT JOIN employee e
                ON u.employee_id = e.id

            WHERE u.username = %s
            """,
            (username,)
        )

        if (
            user
            and user[4]
           and user[3] in ("admin", "hr", "employee", "manager")
and (
    user[3] not in ("employee", "manager")
    or user[6] == "active"
)
            and check_password_hash(user[2], password)
        ):

            session.clear()

            session.permanent = True

            session["user_id"] = user[0]

            session["username"] = user[1]

            session["role"] = user[3]

            session["session_version"] = user[5]

            return redirect(url_for("home"))

        error = "Invalid credentials or unauthorized account."

    return render_template(
        "login.html",
        error=error
    )

@app.route("/logout", methods=["POST"])
def logout():

    session.clear()

    return redirect(url_for("login"))


@app.route("/")
@roles_required("admin", "hr", "employee", "manager")
def home():

    if g.current_user["role"] == "hr":

        return redirect(url_for("hr_dashboard"))

    if g.current_user["role"] == "employee":

        return redirect(url_for("employee_dashboard"))

    if g.current_user["role"] == "manager":

        return redirect(url_for("manager_dashboard"))

    return render_page(
        "index.html",
        "dashboard",
        stats=dashboard_stats()
    )

@app.route("/edit-department/<int:department_id>", methods=["POST"])
@roles_required("admin", "hr")
def edit_department(department_id):

    name = request.form.get(
        "department_name", ""
    ).strip()

    description = request.form.get(
        "description", ""
    ).strip()

    if not name or len(name) > 100:

        flash("Enter a valid department name.", "error")
        return redirect(url_for("departments"))

    try:

        with db_cursor() as cur:

            cur.execute(
                """
                UPDATE department
                SET department_name = %s,
                    description = %s
                WHERE department_id = %s
                """,
                (name, description, department_id)
            )

            if cur.rowcount == 0:

                flash("Department not found.", "error")
                return redirect(url_for("departments"))

            commit()

        flash("Department updated successfully.", "success")

    except IntegrityError:

        flash("Department name already exists.", "error")

    return redirect(url_for("departments"))

@app.route("/department-status/<int:department_id>", methods=["POST"])
@roles_required("admin", "hr")
def department_status(department_id):

    action = request.form.get("action")

    if action not in ("activate", "deactivate"):

        flash("Invalid action.", "error")
        return redirect(url_for("departments"))

    with db_cursor() as cur:

        cur.execute(
            """
            SELECT is_active
            FROM department
            WHERE department_id = %s
            FOR UPDATE
            """,
            (department_id,)
        )

        department = cur.fetchone()

        if department is None:

            flash("Department not found.", "error")
            return redirect(url_for("departments"))

        if action == "deactivate":

            # Check for active employees in this department
            cur.execute(
                """
                SELECT COUNT(*)
                FROM employee e
                JOIN designation d
                    ON e.designation_id = d.designation_id
                WHERE d.department_id = %s
                  AND e.employment_status = 'active'
                """,
                (department_id,)
            )

            employee_count = cur.fetchone()[0]

            if employee_count > 0:

                flash(
                    "Cannot deactivate a department with active employees.",
                    "error"
                )

                return redirect(url_for("departments"))

        cur.execute(
            """
            UPDATE department
            SET is_active = %s
            WHERE department_id = %s
            """,
            (action == "activate", department_id)
        )

        commit()

    flash("Department status updated successfully.", "success")

    return redirect(url_for("departments"))

@app.route("/edit-designation/<int:designation_id>", methods=["POST"])
@roles_required("admin", "hr")
def edit_designation(designation_id):

    name = request.form.get(
        "designation_name", ""
    ).strip()

    if not name or len(name) > 100:

        flash("Enter a valid designation name.", "error")
        return redirect(url_for("designations"))

    try:

        with db_cursor() as cur:

            cur.execute(
                """
                UPDATE designation
                SET designation_name = %s
                WHERE designation_id = %s
                """,
                (name, designation_id)
            )

            if cur.rowcount == 0:

                flash("Designation not found.", "error")
                return redirect(url_for("designations"))

            commit()

        flash("Designation updated successfully.", "success")

    except IntegrityError:

        flash(
            "Designation already exists in this department.",
            "error"
        )

    return redirect(url_for("designations"))

@app.route("/designation-status/<int:designation_id>", methods=["POST"])
@roles_required("admin", "hr")
def designation_status(designation_id):

    action = request.form.get("action")

    if action not in ("activate", "deactivate"):

        flash("Invalid action.", "error")
        return redirect(url_for("designations"))

    with db_cursor() as cur:

        # Retrieve designation and department status
        cur.execute(
            """
            SELECT d.is_active, dep.is_active
            FROM designation d
            JOIN department dep
                ON d.department_id = dep.department_id
            WHERE d.designation_id = %s
            FOR UPDATE OF d, dep
            """,
            (designation_id,)
        )

        designation = cur.fetchone()

        if designation is None:

            flash("Designation not found.", "error")
            return redirect(url_for("designations"))

        # Prevent activation under inactive department
        if action == "activate" and not designation[1]:

            flash(
                "Reactivate the department first.",
                "error"
            )

            return redirect(url_for("designations"))

        # Check for active employees
        if action == "deactivate":

            cur.execute(
                """
                SELECT COUNT(*)
                FROM employee
                WHERE designation_id = %s
                  AND employment_status = 'active'
                """,
                (designation_id,)
            )

            employee_count = cur.fetchone()[0]

            if employee_count > 0:

                flash(
                    "Cannot deactivate a designation with active employees.",
                    "error"
                )

                return redirect(url_for("designations"))

        # Update designation status
        cur.execute(
            """
            UPDATE designation
            SET is_active = %s
            WHERE designation_id = %s
            """,
            (action == "activate", designation_id)
        )

        commit()

    flash(
        "Designation status updated successfully.",
        "success"
    )

    return redirect(url_for("designations"))

@app.route("/designations", methods=["GET", "POST"])
@roles_required("admin", "hr")
def designations():

    if request.method == "POST":

        department_id, error = parse_positive_int(
            request.form.get("department_id"),
            "Department"
        )

        name = request.form.get(
            "designation_name", ""
        ).strip()

        if error:
            flash(error, "error")
            return redirect(url_for("designations"))

        if not name or len(name) > 100:
            flash("Enter a valid designation name.", "error")
            return redirect(url_for("designations"))

        try:

            with db_cursor() as cur:

                # Check whether the department is active
                cur.execute(
                    """
                    SELECT department_id
                    FROM department
                    WHERE department_id = %s
                      AND is_active = TRUE
                    FOR UPDATE
                    """,
                    (department_id,)
                )

                if cur.fetchone() is None:

                    flash(
                        "Select an active department.",
                        "error"
                    )

                    return redirect(url_for("designations"))

                # Insert new designation
                cur.execute(
                    """
                    INSERT INTO designation (
                        department_id,
                        designation_name
                    )
                    VALUES (%s, %s)
                    """,
                    (department_id, name)
                )

                commit()

            flash(
                "Designation added successfully.",
                "success"
            )

        except IntegrityError:

            flash(
                "Designation already exists in this department.",
                "error"
            )

        return redirect(url_for("designations"))

    # Retrieve active departments
    department_list = fetchall(
        """
        SELECT department_id, department_name
        FROM department
        WHERE is_active = TRUE
        ORDER BY department_name
        """
    )

    # Retrieve existing designations
    designation_list = fetchall(
        """
        SELECT d.designation_id,
               d.designation_name,
               dep.department_name,
               d.is_active,
               dep.is_active
        FROM designation d
        JOIN department dep
            ON d.department_id = dep.department_id
        ORDER BY dep.department_name,
                 d.designation_name
        """
    )

    return render_page(
        "hr/designations.html",
        "designations",
        departments=department_list,
        designations=designation_list
    )

@app.route("/departments", methods=["GET", "POST"])
@roles_required("admin", "hr")
def departments():

    if request.method == "POST":

        name = request.form.get(
            "department_name", ""
        ).strip()

        description = request.form.get(
            "description", ""
        ).strip()

        if not name or len(name) > 100:

            flash(
                "Enter a valid department name.",
                "error"
            )

            return redirect(url_for("departments"))

        try:

            with db_cursor() as cur:

                cur.execute(
                    """
                    SELECT department_id
                    FROM department
                    WHERE LOWER(department_name) = LOWER(%s)
                    """,
                    (name,)
                )

                if cur.fetchone():

                    flash(
                        "Department already exists.",
                        "error"
                    )

                    return redirect(url_for("departments"))

                cur.execute(
                    """
                    INSERT INTO department
                    (department_name, description)
                    VALUES (%s, %s)
                    """,
                    (name, description)
                )

                commit()

            flash(
                "Department added successfully.",
                "success"
            )

        except IntegrityError:

            flash("Department already exists.", "error")

        return redirect(url_for("departments"))

    department_list = fetchall(
        """
        SELECT department_id,
               department_name,
               description,
               is_active
        FROM department
        ORDER BY department_name
        """
    )

    return render_page(
        "hr/departments.html",
        "departments",
        departments=department_list
    )



@app.route("/hr/dashboard")
@roles_required("admin", "hr")
def hr_dashboard():

    return render_page(
        "hr/dashboard.html",
        "dashboard",
        stats=dashboard_stats(),
        analytics=department_analytics()
    )
@app.route("/ask")
@roles_required("admin")
def ask():
    question = clean_text(request.args.get("q"))
    result = run_ask(question) if question else None
    return render_page("ask.html", "ask", question=question, result=result)


@app.route("/search", methods=["GET", "POST"])
@app.route("/search-employee", methods=["GET", "POST"])
@roles_required("admin", "hr")
def search():

    term = clean_text(
        request.values.get("q") or
        request.values.get("search")
    )

    employees = []
    projects = []

    if term:

        pattern = like_pattern(term)

        employees = fetchall(
            """
            SELECT e.id,
                   e.name,
                   e.email,
                   e.salary,
                   e.doj,
                   dep.department_name,
                   d.designation_name,
                   e.employment_status
            FROM employee e
            LEFT JOIN designation d
                ON e.designation_id = d.designation_id
            LEFT JOIN department dep
                ON d.department_id = dep.department_id
            WHERE CAST(e.id AS TEXT) ILIKE %s
               OR e.name ILIKE %s
               OR e.email ILIKE %s
               OR dep.department_name ILIKE %s
               OR d.designation_name ILIKE %s
            ORDER BY e.name, e.id
            """,
            (pattern, pattern, pattern, pattern, pattern)
        )

        projects = fetchall(
            """
            SELECT pid, pname, start_date, end_date
            FROM project
            WHERE CAST(pid AS TEXT) ILIKE %s
               OR pname ILIKE %s
            ORDER BY pname
            """,
            (pattern, pattern)
        )

        if len(employees) == 1 and not projects:

            return redirect(
                url_for(
                    "employee_profile",
                    employee_id=employees[0][0]
                )
            )

    return render_page(
        "search_result.html",
        "employees",
        term=term,
        employees=employees,
        projects=projects
    )

@app.route("/add-employee", methods=["GET", "POST"])
@roles_required("admin", "hr")
def add_employee():
    form = request.form if request.method == "POST" else None
    errors = []
    if request.method == "POST":
        emp_id, error = parse_positive_int(request.form.get("id"), "Employee ID")
        if error:
            errors.append(error)
        name = clean_text(request.form.get("name"))
        if not name:
            errors.append("Employee name is required.")
        email, error = validate_email(request.form.get("email"))
        if error:
            errors.append(error)
        salary, error = parse_salary(request.form.get("salary"))
        if error:
            errors.append(error)
        doj, error = validate_doj(request.form.get("doj"))
        if error:
            errors.append(error)
        if not errors:
            try:
                with db_cursor() as cur:
                    cur.execute("SELECT id FROM employee WHERE id = %s", (emp_id,))
                    if cur.fetchone():
                        errors.append("Employee ID already exists.")
                    cur.execute(
                        "SELECT email FROM employee WHERE LOWER(email) = LOWER(%s)",
                        (email,),
                    )
                    if cur.fetchone():
                        errors.append("Email already registered.")
                    if not errors:
                        cur.execute(
                            """
                            INSERT INTO employee (id, name, email, salary, doj)
                            VALUES (%s, %s, %s, %s, %s)
                            """,
                            (emp_id, name, email, salary, doj),
                        )
                        commit()
            except IntegrityError:
                errors.append("Employee ID or email already exists.")
        if not errors:

            flash(
                "Employee added successfully.",
                "success"
            )

            # Automatic leave initialization

            try:

                leave_result = initialize_employee_leave(
                    emp_id
                )

                credited = leave_result[
                    "total_days_credited"
                ]

                if credited > 0:

                    flash(
                        f"Automatically credited "
                        f"{credited} leave days "
                        f"based on applicable policies.",
                        "success"
                    )

                else:

                    flash(
                        "Leave eligibility checked. "
                        "No leave credits are currently due.",
                        "success"
                    )

            except Exception:

                app.logger.exception(
                    "Automatic leave initialization "
                    "failed for employee ID %s",
                    emp_id
                )

                flash(
                    "Employee saved successfully, "
                    "but automatic leave allocation failed. "
                    "Leave allocation needs to be retried.",
                    "error"
                )

            return redirect(
                url_for("view_employees")
            )
       # Retrieve active departments
    department_list = fetchall(
        """
        SELECT department_id, department_name
        FROM department
        WHERE is_active = TRUE
        ORDER BY department_name
        """
    )

    # Retrieve active designations
    designation_list = fetchall(
        """
        SELECT d.designation_id,
               d.designation_name,
               d.department_id
        FROM designation d
        JOIN department dep
            ON d.department_id = dep.department_id
        WHERE d.is_active = TRUE
          AND dep.is_active = TRUE
        ORDER BY d.designation_name
        """
    )

    return render_page(
        "employee.html",
        "add-employee",
        errors=errors,
        form_data=form,
        departments=department_list,
        designations=designation_list
    )

@app.route("/personal-details", methods=["GET", "POST"])
@app.route("/add-personal", methods=["POST"])
@roles_required("admin", "hr")
def personal_details():
    form = request.form if request.method == "POST" else None
    errors = []
    if request.method == "POST":
        emp_id, error = parse_positive_int(request.form.get("employee_id"), "Employee ID")
        if error:
            errors.append(error)
        phone, error = validate_phone(request.form.get("phone"))
        if error:
            errors.append(error)
        dob, error = validate_dob(request.form.get("date_of_birth"))
        if error:
            errors.append(error)
        gender = clean_text(request.form.get("gender"))
        if gender not in GENDERS:
            errors.append("Select a gender.")
        address = clean_text(request.form.get("address"))
        if not address:
            errors.append("Address is required.")
        if not errors:
            try:
                with db_cursor() as cur:
                    cur.execute("SELECT id FROM employee WHERE id = %s", (emp_id,))
                    if cur.fetchone() is None:
                        errors.append("Employee ID does not exist.")
                    cur.execute(
                        "SELECT employee_id FROM emp_personal WHERE employee_id = %s",
                        (emp_id,),
                    )
                    if cur.fetchone():
                        errors.append("Personal details already exist for this employee.")
                    if not errors:
                        cur.execute(
                            """
                            INSERT INTO emp_personal
                            (employee_id, phone, date_of_birth, gender, address)
                            VALUES (%s, %s, %s, %s, %s)
                            """,
                            (emp_id, phone, dob, gender, address),
                        )
                        cur.execute(
                              """
                              UPDATE employee
                              SET onboarding_status = 'in_progress',
                              updated_at = CURRENT_TIMESTAMP
                              WHERE id = %s
          AND onboarding_status = 'pending'
          AND employment_status = 'active'
        """,
        (emp_id,)
    )

                        commit()
            except IntegrityError:
                errors.append("Personal details already exist for this employee.")
        if not errors:
            flash("Personal details saved successfully.", "success")
            return redirect(url_for("view_personal"))
    employee_ids = fetchall("SELECT id, name FROM employee ORDER BY name, id")
    return render_page(
        "personal.html",
        "add-personal",
        errors=errors,
        form_data=form,
        employee_ids=employee_ids,
    )


@app.route("/projects", methods=["GET", "POST"])
@app.route("/add-project", methods=["POST"])
@roles_required("admin", "manager")
def projects():
    form = request.form if request.method == "POST" else None
    errors = []
    if request.method == "POST":
        pid, error = parse_positive_int(request.form.get("pid"), "Project ID")
        if error:
            errors.append(error)
        pname = clean_text(request.form.get("pname"))
        if not pname:
            errors.append("Project name is required.")
        start, error = parse_date(request.form.get("start_date"), "Start date")
        if error:
            errors.append(error)
        end, error = parse_date(request.form.get("end_date"), "End date")
        if error:
            errors.append(error)
        if start and end and end < start:
            errors.append("End date cannot be before the start date.")
        if not errors:
            try:
                with db_cursor() as cur:
                    cur.execute("SELECT pid FROM project WHERE pid = %s", (pid,))
                    if cur.fetchone():
                        errors.append("Project ID already exists.")
                    cur.execute(
                        "SELECT pname FROM project WHERE LOWER(pname) = LOWER(%s)",
                        (pname,),
                    )
                    if cur.fetchone():
                        errors.append("Project name already exists.")
                    if not errors:
                        cur.execute(
                            """
                            INSERT INTO project (pid, pname, start_date, end_date)
                            VALUES (%s, %s, %s, %s)
                            """,
                            (pid, pname, start, end),
                        )
                        commit()
            except IntegrityError:
                errors.append("Project ID or name already exists.")
        if not errors:
            flash("Project added successfully.", "success")
            return redirect(url_for("view_projects"))
    project_details = fetchall("SELECT pid, pname FROM project ORDER BY pname")
    return render_page(
        "project.html",
        "add-project",
        errors=errors,
        form_data=form,
        project_details=project_details,
    )


@app.route("/employee-projects")
@roles_required("admin", "manager")
def employee_projects():
    employees, projects, assignments, hints = assignment_bundle()
    return render_page(
        "emp_project.html",
        "assign",
        employees=employees,
        projects=projects,
        assignments=assignments,
        staff_hints=hints,
        reassign_mode=False,
    )


@app.route("/add-emp-project", methods=["POST"])
@roles_required("admin", "manager")
def add_emp_project():
    form = request.form
    errors = []
    emp_id, error = parse_positive_int(form.get("employee_id"), "Employee ID")
    if error:
        errors.append(error)
    pid, error = parse_positive_int(form.get("pid"), "Project ID")
    if error:
        errors.append(error)
    assigned, error = parse_date(form.get("assigned_date"), "Assigned date")
    if error:
        errors.append(error)
    role = clean_text(form.get("role"))
    if role not in ROLES:
        errors.append("Select a valid role.")
    if not errors:
        try:
            with db_cursor() as cur:
                cur.execute(
                    """
                    SELECT employment_status
                    FROM employee
                    WHERE id=%s
                    FOR UPDATE
                    """,
                    (emp_id,)
                )
                employee=cur.fetchone()
                if employee is None:
                    errors.append("Employee ID does not exist.")
                elif employee[0]!="active":
                    errors.append(
                        "Only active employees can be assigned to projects."
                    )
                cur.execute(
                    "SELECT start_date, end_date FROM project WHERE pid = %s",
                    (pid,),
                )
                project = cur.fetchone()
                if project is None:
                    errors.append("Project ID does not exist.")
                elif assigned and not (as_date(project[0]) <= assigned <= as_date(project[1])):
                    errors.append("Assigned date must be within the project's duration.")
                cur.execute(
                    """
                    SELECT 1 FROM emp_project
                    WHERE employee_id = %s AND pid = %s
                    """,
                    (emp_id, pid),
                )
                if cur.fetchone():
                    errors.append("This employee is already assigned to this project.")
                if not errors:
                    cur.execute(
                        """
                        INSERT INTO emp_project (employee_id, pid, assigned_date, role)
                        VALUES (%s, %s, %s, %s)
                        """,
                        (emp_id, pid, assigned, role),
                    )
                    commit()
        except IntegrityError:
            errors.append("This employee is already assigned to this project.")
    if errors:
        employees, projects, assignments, hints = assignment_bundle()
        return render_page(
            "emp_project.html",
            "assign",
            employees=employees,
            projects=projects,
            assignments=assignments,
            staff_hints=hints,
            reassign_mode=False,
            errors=errors,
            form_data=form,
        )
    flash("Project assigned successfully.", "success")
    return redirect(url_for("view_emp_projects",completed_draft="assign"))


@app.route("/reassign-project", methods=["GET", "POST"])
@app.route("/save-reassignment", methods=["POST"])
@roles_required("admin", "manager")
def reassign_project():
    form = request.form if request.method == "POST" else None
    errors = []
    if request.method == "POST":
        assignment = clean_text(request.form.get("employee_id"))
        new_pid, pid_error = parse_positive_int(request.form.get("new_pid"), "New project")
        assigned, date_error = parse_date(request.form.get("assigned_date"), "Assigned date")
        role = clean_text(request.form.get("role"))
        employee_id = old_pid = None
        if "|" not in assignment:
            errors.append("Select an employee assignment.")
        else:
            employee_id, old_pid = assignment.split("|", 1)
            parsed_employee, error = parse_positive_int(employee_id, "Employee ID")
            parsed_old, old_error = parse_positive_int(old_pid, "Current project")
            if error:
                errors.append(error)
            if old_error:
                errors.append(old_error)
            employee_id, old_pid = parsed_employee, parsed_old
        if pid_error:
            errors.append(pid_error)
        if date_error:
            errors.append(date_error)
        if role not in ROLES:
            errors.append("Select a valid role.")
        if not errors:
            with db_cursor() as cur:
                        cur.execute(
            """
            SELECT employment_status
            FROM employee
            WHERE id = %s
            FOR UPDATE
            """,
            (employee_id,)
        )

        employee = cur.fetchone()

        if employee is None:
            errors.append("Employee not found.")

        elif employee[0] != "active":
            errors.append(
                "Only active employees can be reassigned."
            )

            cur.execute(
                    "SELECT start_date, end_date FROM project WHERE pid = %s",
                    (new_pid,),
                )
            project = cur.fetchone()
            if not project:
                errors.append("Selected project does not exist.")
            elif not (as_date(project[0]) <= assigned <= as_date(project[1])):
                    errors.append("Assigned date must be within the project's duration.")
            if old_pid == new_pid:
                    errors.append("Employee is already assigned to this project.")
            else:
                    cur.execute(
                        """
                        SELECT 1 FROM emp_project
                        WHERE employee_id = %s AND pid = %s
                        """,
                        (employee_id, new_pid),
                    )
                    if cur.fetchone():
                        errors.append("Employee is already assigned to the selected project.")
            if not errors:
                    cur.execute(
                        """
                        UPDATE emp_project
                        SET pid = %s, assigned_date = %s, role = %s
                        WHERE employee_id = %s AND pid = %s
                        """,
                        (new_pid, assigned, role, employee_id, old_pid),
                    )
                    if cur.rowcount == 0:
                        errors.append("Assignment not found.")
                    else:
                        commit()
        if not errors:
            flash("Project reassigned successfully.", "success")
            return redirect(url_for("view_emp_projects",completed_draft="reassign"))
    employees, projects, assignments, hints = assignment_bundle()
    return render_page(
        "emp_project.html",
        "reassign",
        employees=employees,
        projects=projects,
        assignments=assignments,
        staff_hints=hints,
        reassign_mode=True,
        errors=errors,
        form_data=form,
    )


@app.route("/unassign-project", methods=["POST"])
@roles_required("admin", "manager")
def unassign_project():
    emp_id, error = parse_positive_int(request.form.get("employee_id"), "Employee ID")
    pid, pid_error = parse_positive_int(request.form.get("pid"), "Project ID")
    if error or pid_error:
        flash(error or pid_error, "error")
        return redirect(url_for("view_emp_projects"))
    with db_cursor() as cur:
        cur.execute(
            "DELETE FROM emp_project WHERE employee_id = %s AND pid = %s",
            (emp_id, pid),
        )
        if cur.rowcount == 0:
            flash("Assignment not found.", "error")
        else:
            commit()
            flash("Assignment removed.", "success")
    return redirect(request.referrer or url_for("view_emp_projects"))


@app.route("/update-employee", methods=["GET", "POST"])
@app.route("/save-update", methods=["POST"])
@roles_required("admin", "hr")
def update_employee():

    form = request.form if request.method == "POST" else None
    errors = []

    if request.method == "POST":

        emp_id, error = parse_positive_int(
            request.form.get("id"), "Employee ID"
        )
        if error:
            errors.append(error)

        name = clean_text(request.form.get("name"))
        if not name:
            errors.append("Employee name is required.")

        email, error = validate_email(request.form.get("email"))
        if error:
            errors.append(error)

        salary, error = parse_salary(request.form.get("salary"))
        if error:
            errors.append(error)

        doj, error = validate_doj(request.form.get("doj"))
        if error:
            errors.append(error)

        # Department and designation selection
        department_value = request.form.get("department_id", "")
        designation_value = request.form.get("designation_id", "")

        department_id = None
        designation_id = None

        if department_value or designation_value:

            department_id, error = parse_positive_int(
                department_value, "Department"
            )
            if error:
                errors.append(error)

            designation_id, error = parse_positive_int(
                designation_value, "Designation"
            )
            if error:
                errors.append(error)

        if not errors:

            try:

                with db_cursor() as cur:

                    # Retrieve existing employee
                    cur.execute(
                        """
                        SELECT designation_id, employment_status
                        FROM employee
                        WHERE id = %s
                        FOR UPDATE
                        """,
                        (emp_id,)
                    )

                    employee = cur.fetchone()

                    if employee is None:
                        errors.append("Employee ID not found.")

                    else:

                        # Retain existing designation if no new one is selected
                        if designation_id is None:
                            designation_id = employee[0]

                        elif designation_id != employee[0]:

                            if employee[1] != "active":
                                errors.append(
                                    "Only active employees can change designation."
                                )

                            cur.execute(
                                """
                                SELECT d.designation_id
                                FROM designation d
                                JOIN department dep
                                    ON d.department_id = dep.department_id
                                WHERE d.designation_id = %s
                                  AND dep.department_id = %s
                                  AND d.is_active = TRUE
                                  AND dep.is_active = TRUE
                                FOR UPDATE OF d, dep
                                """,
                                (designation_id, department_id)
                            )

                            if cur.fetchone() is None:
                                errors.append(
                                    "Select a valid active department and designation."
                                )

                        else:
                            # Verify the existing designation belongs
                            # to the submitted department
                            cur.execute(
                                """
                                SELECT 1
                                FROM designation
                                WHERE designation_id = %s
                                  AND department_id = %s
                                """,
                                (designation_id, department_id)
                            )

                            if cur.fetchone() is None:
                                errors.append(
                                    "Designation does not belong to the selected department."
                                )

                    # Check duplicate email
                    cur.execute(
                        """
                        SELECT email FROM employee
                        WHERE LOWER(email) = LOWER(%s)
                          AND id <> %s
                        """,
                        (email, emp_id)
                    )

                    if cur.fetchone():
                        errors.append("Email already registered.")

                    # Update employee
                    if not errors:

                        cur.execute(
                            """
                            UPDATE employee
                            SET name = %s,
                                email = %s,
                                salary = %s,
                                doj = %s,
                                designation_id = %s,
                                updated_at = CURRENT_TIMESTAMP
                            WHERE id = %s
                            """,
                            (
                                name,
                                email,
                                salary,
                                doj,
                                designation_id,
                                emp_id
                            )
                        )

                        commit()

            except IntegrityError:
                errors.append(
                    "Email already registered or invalid designation."
                )

        if not errors:

            flash("Employee updated successfully.", "success")

            return redirect(
                url_for("employee_profile", employee_id=emp_id)
            )

    employees = fetchall(
        "SELECT id, name FROM employee ORDER BY name, id"
    )

    department_list = fetchall(
        """
        SELECT department_id, department_name
        FROM department
        WHERE is_active = TRUE
        ORDER BY department_name
        """
    )

    designation_list = fetchall(
        """
        SELECT d.designation_id,
               d.designation_name,
               d.department_id
        FROM designation d
        JOIN department dep
            ON d.department_id = dep.department_id
        WHERE d.is_active = TRUE
          AND dep.is_active = TRUE
        ORDER BY d.designation_name
        """
    )

    return render_page(
        "update_employee.html",
        "update-employee",
        employees=employees,
        errors=errors,
        form_data=form,
        departments=department_list,
        designations=designation_list
    )

@app.route("/update-personal", methods=["GET", "POST"])
@app.route("/save-personal-update", methods=["POST"])
@roles_required("admin", "hr")
def update_personal():
    form = request.form if request.method == "POST" else None
    errors = []
    if request.method == "POST":
        emp_id, error = parse_positive_int(request.form.get("employee_id"), "Employee ID")
        if error:
            errors.append(error)
        phone, error = validate_phone(request.form.get("phone"))
        if error:
            errors.append(error)
        dob, error = validate_dob(request.form.get("date_of_birth"))
        if error:
            errors.append(error)
        gender = clean_text(request.form.get("gender"))
        if gender not in GENDERS:
            errors.append("Select a gender.")
        address = clean_text(request.form.get("address"))
        if not address:
            errors.append("Address is required.")
        if not errors:
            with db_cursor() as cur:
                cur.execute(
                    """
                    UPDATE emp_personal
                    SET phone = %s, date_of_birth = %s, gender = %s, address = %s
                    WHERE employee_id = %s
                    """,
                    (phone, dob, gender, address, emp_id),
                )
                if cur.rowcount == 0:
                    errors.append("Personal details not found for this employee.")
                else:
                    commit()
        if not errors:
            flash("Personal details updated successfully.", "success")
            return redirect(url_for("employee_profile", employee_id=emp_id))
    employees = fetchall(
        """
        SELECT e.id, e.name
        FROM employee e
        JOIN emp_personal p ON e.id = p.employee_id
        ORDER BY e.name
        """
    )
    return render_page(
        "update_personal.html",
        "update-personal",
        employees=employees,
        errors=errors,
        form_data=form,
    )


@app.route("/update-project", methods=["GET", "POST"])
@app.route("/save-project-update", methods=["POST"])
@roles_required("admin", "manager")
def update_project():
    form = request.form if request.method == "POST" else None
    errors = []
    if request.method == "POST":
        pid, error = parse_positive_int(request.form.get("pid"), "Project ID")
        if error:
            errors.append("Select a project." if not clean_text(request.form.get("pid")) else error)
        pname = clean_text(request.form.get("pname"))
        if not pname:
            errors.append("Project name cannot be empty.")
        start, error = parse_date(request.form.get("start_date"), "Start date")
        if error:
            errors.append(error)
        end, error = parse_date(request.form.get("end_date"), "End date")
        if error:
            errors.append(error)
        if start and end and end < start:
            errors.append("End date cannot be before the start date.")
        if not errors:
            try:
                with db_cursor() as cur:
                    cur.execute(
                        """
                        SELECT pid FROM project
                        WHERE LOWER(pname) = LOWER(%s) AND pid <> %s
                        """,
                        (pname, pid),
                    )
                    if cur.fetchone():
                        errors.append("This project name already exists.")
                    cur.execute(
                        """
                        SELECT COUNT(*) FROM emp_project
                        WHERE pid = %s
                          AND (assigned_date < %s OR assigned_date > %s)
                        """,
                        (pid, start, end),
                    )
                    outside = cur.fetchone()[0]
                    if outside:
                        errors.append(
                            "Some assignments fall outside the new dates. Change those assignments first."
                        )
                    if not errors:
                        cur.execute(
                            """
                            UPDATE project
                            SET pname = %s, start_date = %s, end_date = %s
                            WHERE pid = %s
                            """,
                            (pname, start, end, pid),
                        )
                        if cur.rowcount == 0:
                            errors.append("Project not found.")
                        else:
                            commit()
            except IntegrityError:
                errors.append("This project name already exists.")
        if not errors:
            flash("Project details updated successfully.", "success")
            return redirect(url_for("view_projects"))
    project_rows = fetchall("SELECT pid, pname FROM project ORDER BY pname")
    return render_page(
        "update_project.html",
        "update-project",
        projects=project_rows,
        errors=errors,
        form_data=form,
    )


@app.route("/delete-personal", methods=["POST"])
@roles_required("admin")
def delete_personal():
    emp_id, error = parse_positive_int(request.form.get("employee_id"), "Employee ID")
    if error:
        flash(error, "error")
        return redirect(url_for("view_personal"))
    failure = admin_failure(request.form.get("admin_password"))
    if failure:
        flash(failure, "error")
        return redirect(request.referrer or url_for("view_personal"))
    with db_cursor() as cur:
        cur.execute("DELETE FROM emp_personal WHERE employee_id = %s", (emp_id,))
        if cur.rowcount == 0:
            flash("Personal details not found.", "error")
        else:
            commit()
            flash("Personal details removed.", "success")
    return redirect(request.referrer or url_for("view_personal"))


@app.route("/delete-employee", methods=["GET", "POST"])
@roles_required("admin")
def delete_employee():
    if request.method == "POST":
        failure = admin_failure(request.form.get("admin_password"))
        if failure:
            flash(failure, "error")
            return redirect(url_for("delete_employee"))
        emp_id, error = parse_positive_int(request.form.get("id"), "Employee ID")
        if error:
            flash(error, "error")
            return redirect(url_for("delete_employee"))
        with db_cursor() as cur:
            cur.execute("SELECT 1 FROM emp_personal WHERE employee_id = %s", (emp_id,))
            personal = cur.fetchone()
            cur.execute("SELECT 1 FROM emp_project WHERE employee_id = %s", (emp_id,))
            assignments = cur.fetchone()
            if personal or assignments:
                blocks = []
                if personal:
                    blocks.append("personal details")
                if assignments:
                    blocks.append("project assignments")
                flash(
                    "Cannot delete this employee yet. Remove "
                    + " and ".join(blocks)
                    + " from their profile first.",
                    "error",
                )
            else:
                cur.execute("DELETE FROM employee WHERE id = %s", (emp_id,))
                if cur.rowcount == 0:
                    flash("Employee ID not found.", "error")
                else:
                    commit()
                    flash("Employee deleted successfully.", "success")
        return redirect(url_for("delete_employee"))
    employees = fetchall("SELECT id, name FROM employee ORDER BY name, id")
    return render_page("delete_employee.html", "delete-employee", employees=employees)


@app.route("/delete-project", methods=["GET", "POST"])
@roles_required("admin")
def delete_project():
    if request.method == "POST":
        failure = admin_failure(request.form.get("admin_password"))
        if failure:
            flash(failure, "error")
            return redirect(url_for("delete_project"))
        pid, error = parse_positive_int(request.form.get("pid"), "Project ID")
        if error:
            flash(error, "error")
            return redirect(url_for("delete_project"))
        with db_cursor() as cur:
            cur.execute("SELECT 1 FROM emp_project WHERE pid = %s", (pid,))
            if cur.fetchone():
                flash(
                    "Cannot delete this project yet. Remove every employee assignment first.",
                    "error",
                )
            else:
                cur.execute("DELETE FROM project WHERE pid = %s", (pid,))
                if cur.rowcount == 0:
                    flash("Project not found.", "error")
                else:
                    commit()
                    flash("Project deleted successfully.", "success")
        return redirect(url_for("delete_project"))
    projects = fetchall("SELECT pid, pname FROM project ORDER BY pname")
    return render_page("delete_project.html", "delete-project", projects=projects)


@app.route("/view-employees")
@roles_required("admin", "hr")
def view_employees():

    selected_manager = request.args.get("manager", "").strip()
    search = request.args.get("search", "").strip()

    employees = fetchall("""
        SELECT
            e.id,
            e.name,
            e.email,
            e.salary,
            e.doj,
            e.onboarding_status,
            e.employment_status,
            dep.department_name,
            d.designation_name,

            COALESCE((
                SELECT STRING_AGG(
                    DISTINCT m.name, ', ' ORDER BY m.name
                )
                FROM manager_team mt
                JOIN employee m
                    ON m.id = mt.manager_employee_id
                WHERE mt.employee_id = e.id
            ), 'Not assigned') AS reporting_manager

        FROM employee e

        LEFT JOIN designation d
            ON e.designation_id = d.designation_id

        LEFT JOIN department dep
            ON d.department_id = dep.department_id

        WHERE (
            %s = ''
            OR (
                %s = 'unassigned'
                AND NOT EXISTS (
                    SELECT 1
                    FROM manager_team mt
                    WHERE mt.employee_id = e.id
                )
            )
            OR EXISTS (
                SELECT 1
                FROM manager_team mt
                WHERE mt.employee_id = e.id
                  AND CAST(mt.manager_employee_id AS TEXT) = %s
            )
        )

        AND (
            e.name ILIKE %s
            OR EXISTS (
                SELECT 1
                FROM manager_team mt
                JOIN employee m
                    ON m.id = mt.manager_employee_id
                WHERE mt.employee_id = e.id
                  AND m.name ILIKE %s
            )
        )

        ORDER BY e.name, e.id

    """, (
        selected_manager,
        selected_manager,
        selected_manager,
        f"%{search}%",
        f"%{search}%"
    ))

    managers = fetchall("""
        SELECT DISTINCT e.id, e.name

        FROM employee e

        JOIN users u
            ON u.employee_id = e.id

        WHERE u.role = 'manager'
          AND u.is_active = TRUE
          AND e.employment_status = 'active'

        ORDER BY e.name, e.id
    """)

    return render_page(
        "view_employees.html",
        "employees",
        employees=employees,
        managers=managers,
        selected_manager=selected_manager,
        search=search
    )
@app.route("/view-personal")
@roles_required("admin", "hr")
def view_personal():
    personal_details = fetchall(
        """
        SELECT p.employee_id, e.name, p.phone, p.date_of_birth, p.gender, p.address
        FROM emp_personal p
        JOIN employee e ON e.id = p.employee_id
        ORDER BY e.name
        """
    )
    return render_page("view_personal.html", "personal", personal_details=personal_details)


@app.route("/view-projects")
@roles_required("admin", "hr", "manager")
def view_projects():
    projects = fetchall(
        """
        SELECT p.pid, p.pname, p.start_date, p.end_date, COUNT(ep.employee_id)
        FROM project p
        LEFT JOIN emp_project ep ON ep.pid = p.pid
        GROUP BY p.pid, p.pname, p.start_date, p.end_date
        ORDER BY p.pname
        """
    )
    return render_page("view_projects.html", "projects", projects=projects)


@app.route("/view-emp-projects")
@roles_required("admin", "hr", "manager")
def view_emp_projects():

    pid = request.args.get("pid")
    selected_project = None

    query = """
        SELECT ep.employee_id, e.name, ep.pid,
               p.pname, ep.assigned_date, ep.role
        FROM emp_project ep
        JOIN employee e ON ep.employee_id = e.id
        JOIN project p ON ep.pid = p.pid
    """

    params = ()

    if pid is not None:

        pid, error = parse_positive_int(pid, "Project ID")

        if error:
            flash(error, "error")
            return redirect(url_for("view_projects"))

        selected_project = fetchone(
            "SELECT pid, pname FROM project WHERE pid = %s",
            (pid,)
        )

        if selected_project is None:
            flash("Project not found.", "error")
            return redirect(url_for("view_projects"))

        query += " WHERE ep.pid = %s"
        params = (pid,)

    query += " ORDER BY e.name, p.pname"

    assignments = fetchall(query, params)

    return render_page(
        "view_emp_projects.html",
        "assignments",
        assignments=assignments,
        selected_project=selected_project
    )
@app.route("/activate-employee/<int:employee_id>", methods=["POST"])
@roles_required("admin")
def activate_employee(employee_id):

    username = request.form.get("username", "").strip().lower()
    password = request.form.get("password", "")

    profile_url = url_for(
        "employee_profile",
        employee_id=employee_id
    )

    # Validate username
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{3,50}", username):

        flash(
            "Enter a valid username with 3 to 50 characters.",
            "error"
        )

        return redirect(profile_url)

    # Validate temporary password
    if not 8 <= len(password) <= 128:

        flash(
            "Password must contain 8 to 128 characters.",
            "error"
        )

        return redirect(profile_url)

    try:

        with db_cursor() as cur:

            # Retrieve and lock the employee record
            cur.execute(
                """
                SELECT id, email, onboarding_status,
                       employment_status
                FROM employee
                WHERE id = %s
                FOR UPDATE
                """,
                (employee_id,)
            )

            employee = cur.fetchone()

            if (
                not employee
                or employee[2] != "ready_for_activation"
                or employee[3] != "active"
            ):

                flash(
                    "Employee is not eligible for activation.",
                    "error"
                )

                return redirect(profile_url)

            # Verify personal details
            cur.execute(
                """
                SELECT 1
                FROM emp_personal
                WHERE employee_id = %s
                """,
                (employee_id,)
            )

            if not cur.fetchone():

                flash(
                    "Employee personal details are incomplete.",
                    "error"
                )

                return redirect(profile_url)

            # Check whether an account already exists
            cur.execute(
                """
                SELECT 1
                FROM users
                WHERE employee_id = %s
                   OR LOWER(username) = %s
                   OR LOWER(email) = LOWER(%s)
                """,
                (employee_id, username, employee[1])
            )

            if cur.fetchone():

                flash(
                    "Employee account, username or email already exists.",
                    "error"
                )

                return redirect(profile_url)

            # Hash the temporary password
            password_hash = generate_password_hash(password)

            # Create employee login account
            cur.execute(
                """
                INSERT INTO users (
                    username,
                    email,
                    password_hash,
                    role,
                    is_active,
                    employee_id,
                    must_change_password
                )
                VALUES (
                    %s, %s, %s, 'employee',
                    TRUE, %s, TRUE
                )
                """,
                (
                    username,
                    employee[1],
                    password_hash,
                    employee_id
                )
            )

            # Complete onboarding
            cur.execute(
                """
                UPDATE employee
                SET onboarding_status = 'completed',
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (employee_id,)
            )

            commit()

    except IntegrityError:

        flash(
            "Unable to create account. An account may already exist.",
            "error"
        )

        return redirect(profile_url)    # Initialize or reconcile leave credits

    try:
        initialize_employee_leave(employee_id)

    except Exception:
        app.logger.exception(
            "Leave initialization failed for employee %s",
            employee_id
        )

        flash(
            "Account activated, but leave allocation "
            "will be retried when My Leaves is opened.",
            "warning"
        )

    

    flash(
        "Employee account activated successfully.",
        "success"
    )

    return redirect(url_for("activation_requests"))
@app.route("/activation-requests")
@roles_required("admin")
def activation_requests():

    employees = fetchall(
        """
        SELECT e.id, e.name, e.email, e.doj,
               e.onboarding_status
        FROM employee e
        WHERE e.onboarding_status = 'ready_for_activation'
          AND e.employment_status = 'active'
          AND EXISTS (
              SELECT 1
              FROM emp_personal p
              WHERE p.employee_id = e.id
          )
          AND NOT EXISTS (
              SELECT 1
              FROM users u
              WHERE u.employee_id = e.id
          )
        ORDER BY e.name
        """
    )

    return render_page(
        "admin/activation_requests.html",
        "activation-requests",
        employees=employees
    )

@app.route("/offboard-employee/<int:employee_id>", methods=["POST"])
@roles_required("admin", "hr")
def offboard_employee(employee_id):

    profile_url = url_for(
        "employee_profile",
        employee_id=employee_id
    )

    with db_cursor() as cur:

        # Lock and retrieve employee record
        cur.execute(
            """
            SELECT employment_status
            FROM employee
            WHERE id = %s
            FOR UPDATE
            """,
            (employee_id,)
        )

        employee = cur.fetchone()

        if not employee:
            flash("Employee not found.", "error")
            return redirect(url_for("view_employees"))

        if employee[0] == "offboarded":
            flash("Employee is already offboarded.", "error")
            return redirect(profile_url)

        # Protect privileged accounts
        cur.execute(
            """
            SELECT role
            FROM users
            WHERE employee_id = %s
            FOR UPDATE
            """,
            (employee_id,)
        )

        account = cur.fetchone()

        if account and account[0] != "employee":
            flash(
                "Privileged accounts require separate administrative review.",
                "error"
            )
            return redirect(profile_url)

        # Update employment status
        cur.execute(
    """
    UPDATE employee

    SET employment_status = 'offboarded',

        exit_date = COALESCE(
            exit_date,
            CURRENT_DATE
        ),

        updated_at = CURRENT_TIMESTAMP

    WHERE id = %s
    """,
    (employee_id,)
)

        # Deactivate employee login account
        cur.execute(
            """
            UPDATE users
            SET is_active = FALSE
            WHERE employee_id = %s
              AND role = 'employee'
            """,
            (employee_id,)
        )

        commit()

    flash(
        "Employee offboarded successfully.",
        "success"
    )

    return redirect(profile_url)

@app.route("/request-activation/<int:employee_id>", methods=["POST"])
@roles_required("admin", "hr")
def request_activation(employee_id):

    with db_cursor() as cur:

        cur.execute(
            """
            UPDATE employee
            SET onboarding_status = 'ready_for_activation',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = %s
              AND onboarding_status = 'in_progress'
              AND employment_status = 'active'
              AND EXISTS (
                  SELECT 1
                  FROM emp_personal
                  WHERE employee_id = employee.id
              )
              AND NOT EXISTS (
                  SELECT 1
                  FROM users
                  WHERE employee_id = employee.id
              )
            """,
            (employee_id,)
        )

        if cur.rowcount == 1:

            commit()

            flash(
                "Account activation requested successfully.",
                "success"
            )

        else:

            flash(
                "Employee is not eligible for account activation.",
                "error"
            )

    return redirect(
        url_for("employee_profile", employee_id=employee_id)
    )

@app.route("/employee/<int:employee_id>")
@roles_required("admin", "hr")
def employee_profile(employee_id):
    employee = fetchone(
        """
        SELECT e.id,
               e.name,
               e.email,
               e.salary,
               e.doj,
               e.onboarding_status,
               e.employment_status,
               dep.department_name,
               d.designation_name
        FROM employee e
        LEFT JOIN designation d
            ON e.designation_id = d.designation_id
        LEFT JOIN department dep
            ON d.department_id = dep.department_id
        WHERE e.id = %s
        """,
        (employee_id,)
    )
    if employee is None:
        flash("Employee not found.", "error")
        return redirect(url_for("view_employees"))

    personal = fetchone(
        """
        SELECT phone, date_of_birth, gender, address
        FROM emp_personal
        WHERE employee_id = %s
        """,
        (employee_id,),
    )

    assignments = fetchall(
        """
        SELECT p.pid, p.pname, ep.assigned_date, ep.role, p.start_date, p.end_date
        FROM emp_project ep
        JOIN project p ON p.pid = ep.pid
        WHERE ep.employee_id = %s
        ORDER BY p.pname
        """,
        (employee_id,),
    )

       # Retrieve reporting managers

    reporting_managers = fetchall("""
        SELECT DISTINCT
            m.id,
            m.name,
            dep.department_name,
            d.designation_name

        FROM manager_team mt

        JOIN employee m
            ON m.id = mt.manager_employee_id

        LEFT JOIN designation d
            ON d.designation_id = m.designation_id

        LEFT JOIN department dep
            ON dep.department_id = d.department_id

        WHERE mt.employee_id = %s

        ORDER BY m.name, m.id

    """, (employee_id,))


    # Retrieve direct reports

    direct_reports = fetchall("""
        SELECT DISTINCT
            e.id,
            e.name,
            dep.department_name,
            d.designation_name

        FROM manager_team mt

        JOIN employee e
            ON e.id = mt.employee_id

        LEFT JOIN designation d
            ON d.designation_id = e.designation_id

        LEFT JOIN department dep
            ON dep.department_id = d.department_id

        WHERE mt.manager_employee_id = %s
          AND e.employment_status = 'active'

        ORDER BY e.name, e.id

    """, (employee_id,))

    # Check whether employee has a manager role

    is_manager = fetchone("""
        SELECT EXISTS (
            SELECT 1
            FROM users
            WHERE employee_id = %s
              AND role = 'manager'
              AND is_active = TRUE
        )
    """, (employee_id,))[0]
    print("Employee ID:", employee_id)
    print("Is Manager:", is_manager)
    return render_page(
        "profile.html",
        "employees",
        employee=employee,
        personal=personal,
        assignments=assignments,
        reporting_managers=reporting_managers,
        direct_reports=direct_reports,
        is_manager=is_manager

    )


@app.route("/api/employee/<int:employee_id>")
@roles_required("admin", "hr")
def api_employee(employee_id):

    row = fetchone(
        """
        SELECT e.id,
               e.name,
               e.email,
               e.salary,
               e.doj,
               e.designation_id,
               d.department_id,
               d.designation_name,
               dep.department_name,
               e.employment_status
        FROM employee e
        LEFT JOIN designation d
            ON e.designation_id = d.designation_id
        LEFT JOIN department dep
            ON d.department_id = dep.department_id
        WHERE e.id = %s
        """,
        (employee_id,)
    )

    if row is None:
        return jsonify({"error": "Employee not found."}), 404

    return jsonify({
        "id": row[0],
        "name": row[1],
        "email": row[2],
        "salary": float(row[3]) if row[3] is not None else None,
        "doj": iso(row[4]),
        "designation_id": row[5],
        "department_id": row[6],
        "designation_name": row[7],
        "department_name": row[8],
        "employment_status": row[9]
    })


@app.route("/api/personal/<int:employee_id>")
@roles_required("admin", "hr")
def api_personal(employee_id):
    row = fetchone(
        """
        SELECT employee_id, phone, date_of_birth, gender, address
        FROM emp_personal
        WHERE employee_id = %s
        """,
        (employee_id,),
    )
    if row is None:
        return jsonify({"error": "Personal details not found."}), 404
    return jsonify({
        "employee_id": row[0],
        "phone": row[1],
        "date_of_birth": iso(row[2]),
        "gender": row[3],
        "address": row[4],
    })


@app.route("/api/project/<int:pid>")
@roles_required("admin", "hr", "manager")
def api_project(pid):
    row = fetchone(
        "SELECT pid, pname, start_date, end_date FROM project WHERE pid = %s",
        (pid,),
    )
    if row is None:
        return jsonify({"error": "Project not found."}), 404
    return jsonify({
        "pid": row[0],
        "pname": row[1],
        "start_date": iso(row[2]),
        "end_date": iso(row[3]),
    })

@app.route("/attendance-policy", methods=["GET", "POST"])
@roles_required("admin", "hr")
def attendance_policy():

    from datetime import time

    errors = []

    policy = fetchone(
        """
        SELECT work_start_time,
               work_end_time,
               grace_period_minutes,
               full_day_minutes,
               half_day_minutes,
               timezone
        FROM attendance_policy
        WHERE policy_id = 1
        """
    )

    if policy is None:

        flash("Attendance policy has not been initialized.", "error")

        return redirect(url_for("hr_dashboard"))

    form_data = {
        "work_start_time": policy[0].strftime("%H:%M"),
        "work_end_time": policy[1].strftime("%H:%M"),
        "grace_period_minutes": policy[2],
        "full_day_minutes": policy[3],
        "half_day_minutes": policy[4]
    }

    if request.method == "POST":

        for field in form_data:

            form_data[field] = request.form.get(field, "").strip()

        # Validate office timings
        try:

            start_time = time.fromisoformat(
                form_data["work_start_time"]
            )

            end_time = time.fromisoformat(
                form_data["work_end_time"]
            )

            if start_time.tzinfo or end_time.tzinfo:

                errors.append("Enter local office timings.")

            elif end_time <= start_time:

                errors.append(
                    "Office end time must be after start time."
                )

        except ValueError:

            errors.append("Enter valid office timings.")

        # Validate attendance duration
        try:

            grace = int(form_data["grace_period_minutes"])

            full_day = int(form_data["full_day_minutes"])

            half_day = int(form_data["half_day_minutes"])

            if not 0 <= grace <= 120:

                errors.append(
                    "Grace period must be between 0 and 120 minutes."
                )

            if not 0 < half_day < full_day <= 1440:

                errors.append(
                    "Half-day duration must be less than full-day duration."
                )

        except ValueError:

            errors.append("Enter valid attendance durations.")

        # Validate against scheduled working hours
        if not errors:

            start_minutes = start_time.hour * 60 + start_time.minute

            end_minutes = end_time.hour * 60 + end_time.minute

            shift_minutes = end_minutes - start_minutes

            if full_day > shift_minutes:

                errors.append(
                    "Full-day duration cannot exceed scheduled office hours."
                )

            if grace >= shift_minutes:

                errors.append(
                    "Grace period must be shorter than office hours."
                )

        # Save policy
        if not errors:

            with db_cursor() as cur:

                cur.execute(
                    """
                    UPDATE attendance_policy
                    SET work_start_time = %s,
                        work_end_time = %s,
                        grace_period_minutes = %s,
                        full_day_minutes = %s,
                        half_day_minutes = %s,
                        updated_by = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE policy_id = 1
                    """,
                    (
                        start_time,
                        end_time,
                        grace,
                        full_day,
                        half_day,
                        g.current_user["user_id"]
                    )
                )

                commit()

            flash(
                "Attendance policy updated successfully.",
                "success"
            )

            return redirect(url_for("attendance_policy"))

    return render_page(
        "hr/attendance_policy.html",
        "attendance-policy",
        errors=errors,
        form_data=form_data,
        timezone=policy[5]
    )
@app.route("/attendance/<int:attendance_id>/mark-absent",
           methods=["POST"])
@roles_required("admin", "hr")
def mark_attendance_absent(attendance_id):

    reason = request.form.get("reason", "").strip()

    if not reason or len(reason) > 500:

        flash("Enter a valid correction reason.", "error")

        return redirect(url_for("hr_attendance"))

    with db_cursor() as cur:

        # Retrieve and lock the attendance record

        cur.execute("""
            SELECT
                a.employee_id,
                a.attendance_date,
                a.is_locked,
                to_jsonb(a)::text

            FROM attendance a

            WHERE a.attendance_id = %s

            FOR UPDATE OF a

        """, (attendance_id,))

        record = cur.fetchone()

        if not record:

            flash("Attendance record not found.", "error")

            return redirect(url_for("hr_attendance"))

        employee_id, attendance_date, is_locked, old_record = record

        # Prevent self-correction

        if employee_id == g.current_user["employee_id"]:

            flash(
                "You cannot correct your own attendance.",
                "error"
            )

            return redirect(url_for("hr_attendance"))

        if is_locked:

            flash("Attendance is already locked.", "error")

            return redirect(url_for("hr_attendance"))

        # Correct the attendance record

        cur.execute("""
            UPDATE attendance

            SET status = 'absent',
                check_in = NULL,
                check_out = NULL,
                is_auto_checkout = FALSE,
                needs_regularization = FALSE,
                is_locked = TRUE,
                updated_at = CURRENT_TIMESTAMP

            WHERE attendance_id = %s

            RETURNING to_jsonb(attendance)::text

        """, (attendance_id,))

        new_record = cur.fetchone()[0]

        # Preserve original and corrected records

        cur.execute("""
            INSERT INTO attendance_correction_history (
                attendance_id,
                corrected_by,
                previous_record,
                new_record,
                reason
            )

            VALUES (%s, %s, %s::jsonb, %s::jsonb, %s)

        """, (
            attendance_id,
            g.current_user["user_id"],
            old_record,
            new_record,
            reason
        ))

        commit()

    flash(
        "Attendance marked absent and locked successfully.",
        "success"
    )

    return redirect(url_for(
        "hr_attendance",
        date=attendance_date.isoformat()
    ))
SALARY_EARNING_FIELDS = (

    "basic_salary",
    "hra",
    "da",
    "conveyance_allowance",
    "medical_allowance",
    "special_allowance",
    "other_allowances"

)


SALARY_DEDUCTION_FIELDS = (

    "pf_deduction",
    "esi_deduction",
    "professional_tax",
    "tds_deduction",
    "other_fixed_deductions"

)


SALARY_COMPONENT_FIELDS = (
    SALARY_EARNING_FIELDS
    + SALARY_DEDUCTION_FIELDS
)
def parse_payroll_amount(value, label):

    try:

        amount = Decimal(
            str(value or "0").strip()
        )

        if not amount.is_finite():

            raise ValueError

        if amount < 0:

            raise ValueError

        if amount > Decimal("9999999999.99"):

            raise ValueError

        amount = amount.quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP
        )

        return amount, None

    except (InvalidOperation, ValueError, TypeError):

        return None, f"Enter a valid amount for {label}."
def payroll_round(value):

    return Decimal(str(value)).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )


def payroll_date_range(start_date, end_date):

    current_date = start_date

    while current_date <= end_date:

        yield current_date

        current_date += timedelta(days=1)


def get_payroll_month_dates(payroll_month):

    month_start = payroll_month.replace(day=1)

    last_day = calendar.monthrange(
        month_start.year,
        month_start.month
    )[1]

    month_end = month_start.replace(day=last_day)

    return month_start, month_end
def calculate_payroll_attendance(
    cur,
    employee_id,
    month_start,
    month_end,
    policy
):

    ZERO = Decimal("0.00")
    HALF = Decimal("0.50")
    ONE = Decimal("1.00")

    review_flags = []
    daily_details = []

    # =====================================
    # 1. EMPLOYEE ELIGIBILITY
    # =====================================

    cur.execute("""
        SELECT
            doj,
            exit_date,
            employment_status

        FROM employee

        WHERE id = %s

    """, (employee_id,))

    employee = cur.fetchone()

    if not employee:

        raise ValueError("Employee not found.")

    joining_date = employee[0]
    exit_date = employee[1]
    employment_status = employee[2]

    if (
        employment_status == "offboarded"
        and exit_date is None
    ):

        raise ValueError(
            "Offboarded employee requires a verified exit date."
        )

    eligible_start = max(
        joining_date,
        month_start
    )

    eligible_end = min(
        exit_date or month_end,
        month_end
    )

    if eligible_start > eligible_end:

        raise ValueError(
            "Employee is not eligible for this payroll month."
        )

    # =====================================
    # 2. RETRIEVE PUBLIC HOLIDAYS
    # =====================================

    cur.execute("""
        SELECT holiday_date

        FROM public_holidays

        WHERE holiday_date BETWEEN %s AND %s
          AND is_active = TRUE

    """, (
        month_start,
        month_end
    ))

    holidays = {
        row[0] for row in cur.fetchall()
    }

    working_days = set(
        policy["working_days"]
    )

    # =====================================
    # 3. RETRIEVE ATTENDANCE
    # =====================================

    cur.execute("""
        SELECT
            a.attendance_date,
            a.status,
            a.check_in,
            a.check_out,

            COALESCE(a.is_auto_checkout, FALSE),

            COALESCE(a.needs_regularization, FALSE),

            COALESCE(a.is_locked, FALSE),

            CASE
                WHEN a.check_in IS NOT NULL
                THEN (
                    a.check_in AT TIME ZONE ap.timezone
                ) > (
                    a.attendance_date
                    + ap.work_start_time
                    + ap.grace_period_minutes
                      * INTERVAL '1 minute'
                )
                ELSE FALSE
          END AS is_late,

          COALESCE(a.absence_from_missing, FALSE)

        FROM attendance a

        CROSS JOIN attendance_policy ap

        WHERE a.employee_id = %s

          AND a.attendance_date BETWEEN %s AND %s

          AND ap.policy_id = 1

    """, (
        employee_id,
        eligible_start,
        eligible_end
    ))

    attendance_map = {
        row[0]: {

            "status": row[1],
            "check_in": row[2],
            "check_out": row[3],
            "auto_checkout": row[4],
            "needs_regularization": row[5],
            "is_locked": row[6],
            "is_late": row[7],
            "absence_from_missing": row[8]

        }

        for row in cur.fetchall()

    }
    # =====================================
    # 4. RETRIEVE LEAVE REQUESTS
    # =====================================

    cur.execute("""
        SELECT

            lr.leave_request_id,
            lr.start_date,
            lr.end_date,
            lr.is_half_day,
            lr.status,
            lt.is_paid,
            lt.leave_name,
            lt.exclude_weekends,
            lt.exclude_public_holidays,
            lr.total_days,
            lr.half_day_session

        FROM leave_requests lr

        JOIN leave_types lt
            ON lt.leave_type_id = lr.leave_type_id

        WHERE lr.employee_id = %s

          AND lr.start_date <= %s

          AND lr.end_date >= %s

          AND lr.status IN (
              'approved',
              'pending'
          )

    """, (
        employee_id,
        eligible_end,
        eligible_start
    ))

    leave_rows = cur.fetchall()

    leave_map = {}

    # Retrieve holidays covering full leave periods
    # to support requests spanning multiple months.

    if leave_rows:

        earliest_leave = min(
            row[1] for row in leave_rows
        )

        latest_leave = max(
            row[2] for row in leave_rows
        )

        cur.execute("""
            SELECT holiday_date

            FROM public_holidays

            WHERE holiday_date BETWEEN %s AND %s

              AND is_active = TRUE

        """, (
            earliest_leave,
            latest_leave
        ))

        leave_holidays = {
            row[0] for row in cur.fetchall()
        }

    else:

        leave_holidays = set()

        # 5. INITIALIZE MONTHLY COUNTERS
    summary = {

        "present_days": ZERO,
        "paid_leave_days": ZERO,
        "unpaid_leave_days": ZERO,
        "absent_days": ZERO,
        "half_days": ZERO,
        "holiday_days": ZERO,
        "weekend_days": ZERO,
        "missing_attendance_days": ZERO,

        "unpaid_deduction_days": ZERO,
        "absence_deduction_days": ZERO,
        "half_day_deduction_days": ZERO,

        "late_arrival_count": 0,
        "late_deduction_days": ZERO,
        "proposed_late_deductions": []

    }
    cur.execute("""
        SELECT
            (CURRENT_TIMESTAMP AT TIME ZONE timezone)::date
        FROM attendance_policy
        WHERE policy_id = 1
    """)

    attendance_policy_row = cur.fetchone()

    if not attendance_policy_row:

        raise ValueError(
            "Attendance policy is not configured."
        )

    today = attendance_policy_row[0]

    if month_end >= today:

        review_flags.append(
            "Payroll month has not fully elapsed."
        )

    # =====================================
    # 6. DATE-WISE CALCULATION
    # =====================================

    for work_date in payroll_date_range(
        eligible_start,
        eligible_end
    ):

        attendance = attendance_map.get(work_date)

        leaves = leave_map.get(work_date, [])

        day = {

            "date": work_date.isoformat(),
            "status": "",
            "deduction_days": ZERO,
            "reason": ""

        }

        # Do not calculate future attendance.

        if work_date > today:

            day["status"] = "future"

            daily_details.append(day)

            continue

        # Public holidays

        if work_date in holidays:

            summary["holiday_days"] += ONE

            day["status"] = "holiday"

            if leaves:

                review_flags.append(
                    f"{work_date}: Leave overlaps a holiday."
                )

            daily_details.append(day)

            continue

        # Non-working days

        if work_date.isoweekday() not in working_days:

            summary["weekend_days"] += ONE

            day["status"] = "non_working_day"

            if leaves:

                review_flags.append(
                    f"{work_date}: Leave overlaps a "
                    "scheduled non-working day."
                )

            daily_details.append(day)

            continue

        # Pending leave or attendance discrepancies

        pending_leave = any(
            leave["status"] == "pending"
            for leave in leaves
        )

        if pending_leave:

            review_flags.append(
                f"{work_date}: Pending leave approval."
            )

        approved_leaves = [

            leave for leave in leaves

            if leave["status"] == "approved"

        ]

        paid_units = sum(
            (
                leave["units"]
                for leave in approved_leaves
                if leave["is_paid"]
            ),
            ZERO
        )

        unpaid_units = sum(
            (
                leave["units"]
                for leave in approved_leaves
                if not leave["is_paid"]
            ),
            ZERO
        )

        total_leave = paid_units + unpaid_units

        # Prevent overlapping leave deductions.

        sessions = [

            leave["session"]

            for leave in approved_leaves

            if leave["units"] == HALF

        ]

        invalid_leave = (

            total_leave > ONE

            or any(
                not leave["consistent"]
                for leave in approved_leaves
            )

            or len(sessions) != len(set(sessions))

            or any(
                not session for session in sessions
            )

        )

        if invalid_leave:

            review_flags.append(
                f"{work_date}: Conflicting leave records."
            )

            day["status"] = "requires_review"

            daily_details.append(day)

            continue

        summary["paid_leave_days"] += paid_units

        summary["unpaid_leave_days"] += unpaid_units

        # Check attendance issues.

        if attendance:

            if (
                attendance["auto_checkout"]
                or attendance["needs_regularization"]
            ):

                review_flags.append(
                    f"{work_date}: Attendance "
                    "regularization required."
                )

            if (
                attendance["check_in"]
                and not attendance["check_out"]
            ):

                review_flags.append(
                    f"{work_date}: Missing checkout."
                )

        # =====================================
        # APPROVED FULL-DAY LEAVE
        # =====================================

        if total_leave == ONE:

            day["status"] = "approved_leave"

            if attendance and (
                attendance["check_in"]
                or attendance["status"] == "present"
            ):

                review_flags.append(
                    f"{work_date}: Full-day leave "
                    "conflicts with attendance."
                )

            if (
                unpaid_units > ZERO
                and policy["deduct_unpaid_leave"]
                and not pending_leave
            ):

                summary[
                    "unpaid_deduction_days"
                ] += unpaid_units

                day["deduction_days"] = unpaid_units

                day["reason"] = "Approved unpaid leave"

            daily_details.append(day)

            continue

        # =====================================
        # APPROVED HALF-DAY LEAVE
        # =====================================

        if total_leave == HALF:

            day["status"] = "half_day_leave"

            summary["half_days"] += ONE

            if (
                unpaid_units > ZERO
                and policy["deduct_unpaid_leave"]
                and policy["deduct_half_day"]
                and not pending_leave
            ):

                summary[
                    "unpaid_deduction_days"
                ] += unpaid_units

                day["deduction_days"] = unpaid_units

                day["reason"] = (
                    "Approved unpaid half-day leave"
                )

            if (
                attendance
                and attendance["status"] == "present"
                and attendance["check_in"]
                and attendance["check_out"]
            ):

                summary["present_days"] += HALF

            else:

                review_flags.append(
                    f"{work_date}: Verify attendance "
                    "for remaining half-day."
                )

            daily_details.append(day)

            continue

        # =====================================
        # MISSING ATTENDANCE
        # =====================================

        if not attendance:

            summary[
                "missing_attendance_days"
            ] += ONE

            review_flags.append(
                f"{work_date}: Missing attendance."
            )

            day["status"] = "not_recorded"

            daily_details.append(day)

            continue

               # =====================================
        # PRESENT
        # =====================================

        if attendance["status"] == "present":

            summary["present_days"] += ONE

            day["status"] = "present"

            if attendance.get("is_late", False):

                day["status"] = "late_arrival"

                summary["late_arrival_count"] += 1

                if policy["deduct_late_arrival"]:

                    allowed_late = int(
                        policy["late_arrival_limit"]
                    )

                    late_count = summary["late_arrival_count"]

                    if late_count > allowed_late:

                        proposed_days = Decimal(
                            str(policy["late_deduction_days"])
                        )

                        if (
                            attendance["check_in"]
                            and attendance["check_out"]
                            and not attendance["needs_regularization"]
                            and not attendance["auto_checkout"]
                            and not pending_leave
                            and total_leave == ZERO
                        ):

                            summary["proposed_late_deductions"].append({
                                "date": work_date.isoformat(),
                                "proposed_days": str(proposed_days),
                                "reason": "Excess late arrival"
                            })

                            day["reason"] = (
                                "Excess late arrival - review proposed deduction"
                            )

                        else:

                            day["reason"] = (
                                "Late arrival requires attendance verification"
                            )

        
        # =====================================
        # CONFIRMED ABSENCE
        # =====================================

        elif attendance["status"] == "absent":

            summary["absent_days"] += ONE

            day["status"] = "absent"

            if (

                attendance["is_locked"]

                and not attendance["needs_regularization"]

                and not attendance["auto_checkout"]

                and not attendance["check_in"]

                and not attendance["check_out"]

                and not pending_leave

            ):

                if (
                    (
                        attendance["absence_from_missing"]
                        and policy["deduct_missing_attendance"]
                    )
                    or (
                        not attendance["absence_from_missing"]
                        and policy["deduct_confirmed_absence"]
                    )
                ):

                    summary["absence_deduction_days"] += ONE

                    day["deduction_days"] = ONE

                    day["reason"] = "Confirmed absence"

                else:

                    review_flags.append(
                        f"{work_date}: Absence requires "
                        "verification."
                    )

        # =====================================
        # HALF-DAY ATTENDANCE
        # =====================================

        elif attendance["status"] == "half_day":

            summary["half_days"] += ONE

            day["status"] = "half_day"

            review_flags.append(
                f"{work_date}: Verify whether "
                "remaining half-day is unpaid."
            )

        else:

            day["status"] = attendance["status"]

            review_flags.append(
                f"{work_date}: Review attendance status "
                f"{attendance['status']}."
            )

        daily_details.append(day)

    # =====================================
    # 7. TOTAL DEDUCTION DAYS
    # =====================================

    summary["total_deduction_days"] = (

        summary["unpaid_deduction_days"]

        + summary["absence_deduction_days"]

        + summary["half_day_deduction_days"]

    )

    summary["eligible_start"] = eligible_start

    summary["eligible_end"] = eligible_end

    summary["review_flags"] = review_flags

    summary["requires_review"] = bool(
        review_flags
    )

    summary["daily_details"] = daily_details

    return summary

def get_payroll_calculation_days(
    cur,
    month_start,
    month_end,
    policy
):

    calendar_days = (
        month_end - month_start
    ).days + 1

    cur.execute("""
        SELECT holiday_date

        FROM public_holidays

        WHERE holiday_date BETWEEN %s AND %s

          AND is_active = TRUE

    """, (
        month_start,
        month_end
    ))

    holidays = {
        row[0] for row in cur.fetchall()
    }

    scheduled_days = set(
        policy["working_days"]
    )

    working_days = sum(

        1

        for work_date in payroll_date_range(
            month_start,
            month_end
        )

        if (
            work_date.isoweekday() in scheduled_days

            and work_date not in holidays
        )

    )

    basis = policy["calculation_basis"]

    if basis == "calendar_days":

        calculation_days = Decimal(
            calendar_days
        )

    elif basis == "working_days":

        calculation_days = Decimal(
            working_days
        )

    elif basis == "fixed_days":

        calculation_days = Decimal(
            str(policy["fixed_days"])
        )

    else:

        raise ValueError(
            "Invalid payroll calculation basis."
        )

    if calculation_days <= 0:

        raise ValueError(
            "Payroll calculation days must be positive."
        )

    return {

        "calendar_days": calendar_days,

        "working_days": working_days,

        "calculation_days": calculation_days

    }

def calculate_employee_payroll(
    cur,
    employee_id,
    payroll_month,
    policy
):

    ZERO = Decimal("0.00")

    # =====================================
    # 1. PAYROLL PERIOD
    # =====================================

    month_start, month_end = get_payroll_month_dates(
        payroll_month
    )

    basis_details = get_payroll_calculation_days(
        cur,
        month_start,
        month_end,
        policy
    )

    calculation_days = basis_details[
        "calculation_days"
    ]

    attendance = calculate_payroll_attendance(
        cur,
        employee_id,
        month_start,
        month_end,
        policy
    )

    review_flags = list(
        attendance["review_flags"]
    )

    eligible_start = attendance["eligible_start"]

    eligible_end = attendance["eligible_end"]

    # =====================================
    # 2. RETRIEVE EMPLOYEE INFORMATION
    # =====================================

    cur.execute("""
        SELECT
            e.id,
            e.name,

            COALESCE(
                dep.department_name,
                'Not assigned'
            ),

            COALESCE(
                d.designation_name,
                'Not assigned'
            )

        FROM employee e

        LEFT JOIN designation d
            ON e.designation_id = d.designation_id

        LEFT JOIN department dep
            ON d.department_id = dep.department_id

        WHERE e.id = %s

    """, (employee_id,))

    employee = cur.fetchone()

    if not employee:

        raise ValueError("Employee not found.")

    # =====================================
    # 3. RETRIEVE SALARY STRUCTURES
    # =====================================

    cur.execute("""
        SELECT to_jsonb(s)

        FROM salary_structures s

        WHERE s.employee_id = %s

          AND s.effective_from <= %s

          AND (
                s.effective_until IS NULL
                OR s.effective_until >= %s
          )

          AND s.is_active = TRUE

        ORDER BY s.effective_from

    """, (
        employee_id,
        eligible_end,
        eligible_start
    ))

    structures = [
        row[0] for row in cur.fetchall()
    ]

    if not structures:

        raise ValueError(
            "Salary structure is not configured "
            "for this payroll period."
        )

    # =====================================
    # 4. RETRIEVE PUBLIC HOLIDAYS
    # =====================================

    cur.execute("""
        SELECT holiday_date

        FROM public_holidays

        WHERE holiday_date BETWEEN %s AND %s

          AND is_active = TRUE

    """, (
        month_start,
        month_end
    ))

    holidays = {
        row[0] for row in cur.fetchall()
    }

    working_days = set(
        policy["working_days"]
    )

    basis = policy["calculation_basis"]

    # =====================================
    # 5. IDENTIFY SALARY BASIS DATES
    # =====================================

    all_month_dates = list(
        payroll_date_range(
            month_start,
            month_end
        )
    )

    if basis == "working_days":

        basis_dates = [

            day for day in all_month_dates

            if (
                day.isoweekday() in working_days
                and day not in holidays
            )

        ]

    else:

        basis_dates = all_month_dates

    if not basis_dates:

        raise ValueError(
            "No calculation dates are available."
        )

    eligible_dates = [

        day for day in basis_dates

        if eligible_start <= day <= eligible_end

    ]

    if not eligible_dates:

        raise ValueError(
            "No eligible salary days are available."
        )

    # =====================================
    # 6. SALARY STRUCTURE FOR EACH DATE
    # =====================================

    salary_by_date = {}

    for work_date in payroll_date_range(
        eligible_start,
        eligible_end
    ):

        matching_structure = None

        for structure in structures:

            effective_from = date.fromisoformat(
                structure["effective_from"]
            )

            effective_until = (

                date.fromisoformat(
                    structure["effective_until"]
                )

                if structure["effective_until"]

                else date.max

            )

            if (
                effective_from
                <= work_date
                <= effective_until
            ):

                matching_structure = structure

                break

        if matching_structure is None:

            raise ValueError(
                f"No salary structure is effective "
                f"on {work_date}."
            )

        salary_by_date[
            work_date
        ] = matching_structure

    # =====================================
    # 7. INITIALIZE SALARY COMPONENTS
    # =====================================

    components = {

        field: ZERO

        for field in SALARY_COMPONENT_FIELDS

    }

    revision_details = {}

    # =====================================
    # 8. CALCULATE ELIGIBLE SALARY
    # =====================================

    allocation_divisor = Decimal(
        len(basis_dates)
    )

    for work_date in eligible_dates:

        structure = salary_by_date[
            work_date
        ]

        structure_id = structure[
            "salary_structure_id"
        ]

        # Accumulate applicable monthly components.

        for field in SALARY_COMPONENT_FIELDS:

            monthly_amount = Decimal(
                str(structure[field])
            )

            components[field] += (

                monthly_amount
                / allocation_divisor

            )

        if structure_id not in revision_details:

            revision_details[structure_id] = {

                "salary_structure_id": structure_id,

                "effective_from": structure[
                    "effective_from"
                ],

                "monthly_gross": structure[
                    "gross_salary"
                ],

                "applicable_days": 0

            }

        revision_details[
            structure_id
        ]["applicable_days"] += 1

    # Review partial-month statutory deductions.

    if len(eligible_dates) != len(basis_dates):

        review_flags.append(
            "Partial-month employment: verify "
            "salary proration and statutory deductions."
        )

        if not policy["prorate_new_joiners"]:

            review_flags.append(
                "Automatic proration is disabled. "
                "Review partial-month salary manually."
            )

    if len(revision_details) > 1:

        review_flags.append(
            "Mid-month salary revision: verify "
            "salary component allocation."
        )

    # Round each component to two decimal places.

    components = {

        field: payroll_round(amount)

        for field, amount in components.items()

    }

    gross_salary = sum(

        components[field]

        for field in SALARY_EARNING_FIELDS

    )

    fixed_deductions = sum(

        components[field]

        for field in SALARY_DEDUCTION_FIELDS

    )

    # =====================================
    # 9. VARIABLE SALARY DEDUCTIONS
    # =====================================

    unpaid_leave_deduction = ZERO

    absence_deduction = ZERO

    half_day_deduction = ZERO

    late_arrival_deduction = ZERO

    calculation_details = []

    for day in attendance["daily_details"]:

        work_date = date.fromisoformat(
            day["date"]
        )

        deduction_days = Decimal(
            str(day["deduction_days"])
        )

        structure = salary_by_date.get(
            work_date
        )

        deduction_amount = ZERO

        if structure and deduction_days > ZERO:

            monthly_gross = Decimal(
                str(structure["gross_salary"])
            )

            daily_rate = (

                monthly_gross
                / calculation_days

            )

            deduction_amount = (

                daily_rate
                * deduction_days

            )

            reason = day["reason"]

            if reason in (

                "Approved unpaid leave",

                "Approved unpaid half-day leave"

            ):

                unpaid_leave_deduction += (
                    deduction_amount
                )

            elif reason == (
                "Confirmed unauthorized absence"
            ):

                absence_deduction += (
                    deduction_amount
                )

            else:

                review_flags.append(
                    f"{work_date}: "
                    "Unknown deduction category."
                )

                deduction_amount = ZERO

        calculation_details.append({

            "date": day["date"],

            "status": day["status"],

            "reason": day["reason"],

            "deduction_days": str(
                deduction_days
            ),

            "deduction_amount": str(
                payroll_round(deduction_amount)
            )

        })

    unpaid_leave_deduction = payroll_round(
        unpaid_leave_deduction
    )

    absence_deduction = payroll_round(
        absence_deduction
    )

    half_day_deduction = payroll_round(
        half_day_deduction
    )

    # =====================================
    # 10. CALCULATE PAYABLE DAYS
    # =====================================

    eligible_days = (

        calculation_days

        * Decimal(len(eligible_dates))

        / Decimal(len(basis_dates))

    )

    eligible_days = payroll_round(
        eligible_days
    )

    total_deduction_days = attendance[
        "total_deduction_days"
    ]

    payable_days = (

        eligible_days
        - total_deduction_days

    )

    if payable_days < ZERO:

        review_flags.append(
            "Deduction days exceed eligible days."
        )

        payable_days = ZERO

    payable_days = payroll_round(
        payable_days
    )

    # =====================================
    # 11. FINAL SALARY CALCULATION
    # =====================================

    total_deductions = (

        fixed_deductions

        + unpaid_leave_deduction

        + absence_deduction

        + half_day_deduction

        + late_arrival_deduction

    )

    net_salary = payroll_round(

        gross_salary - total_deductions

    )

    if net_salary < ZERO:

        review_flags.append(
            "Net salary is negative. "
            "Payroll cannot be finalized."
        )

    average_daily_rate = (

        gross_salary / eligible_days

        if eligible_days > ZERO

        else ZERO

    )

    # Remove duplicate flags.

    review_flags = list(
        dict.fromkeys(review_flags)
    )

    # =====================================
    # 12. RETURN CALCULATED PAYROLL
    # =====================================

    result = {

        "employee_id": employee[0],

        "employee_name": employee[1],

        "department_name": employee[2],

        "designation_name": employee[3],

        "salary_structure_id": (

            next(iter(revision_details))

            if len(revision_details) == 1

            else None

        ),

        **components,

        "gross_salary": gross_salary,

        "calendar_days": basis_details[
            "calendar_days"
        ],

        "working_days": basis_details[
            "working_days"
        ],

        "calculation_days": calculation_days,

        "eligible_days": eligible_days,

        "present_days": attendance[
            "present_days"
        ],

        "paid_leave_days": attendance[
            "paid_leave_days"
        ],

        "unpaid_leave_days": attendance[
            "unpaid_leave_days"
        ],

        "absent_days": attendance[
            "absent_days"
        ],

        "half_days": attendance[
            "half_days"
        ],

        "holiday_days": attendance[
            "holiday_days"
        ],

        "weekend_days": attendance[
            "weekend_days"
        ],

        "missing_attendance_days": attendance[
            "missing_attendance_days"
        ],

        "late_arrival_count": 0,

        "total_deduction_days": (
            total_deduction_days
        ),

        "payable_days": payable_days,

        "daily_salary_rate": (
            average_daily_rate.quantize(
                Decimal("0.000001"),
                rounding=ROUND_HALF_UP
            )
        ),

        "joining_exit_proration": ZERO,

        "unpaid_leave_deduction": (
            unpaid_leave_deduction
        ),

        "absence_deduction": absence_deduction,

        "half_day_deduction": half_day_deduction,

        "late_arrival_deduction": (
            late_arrival_deduction
        ),

        "total_fixed_deductions": (
            fixed_deductions
        ),

        "total_deductions": total_deductions,

        "net_salary": net_salary,

        "requires_review": bool(
            review_flags
        ),

        "review_flags": review_flags,

        "calculation_details": {

            "calculation_basis": basis,

            "eligible_start": (
                eligible_start.isoformat()
            ),

            "eligible_end": (
                eligible_end.isoformat()
            ),

            "daily_details": (
                calculation_details
            )

        },

        "salary_snapshot": {

            "structures": structures,

            "revision_details": list(
                revision_details.values()
            )

        }

    }

    return result

PAYROLL_RECORD_FIELDS = (

    "employee_id",
    "employee_name",
    "department_name",
    "designation_name",
    "salary_structure_id",

    *SALARY_COMPONENT_FIELDS,

    "gross_salary",

    "calendar_days",
    "working_days",
    "calculation_days",
    "eligible_days",

    "present_days",
    "paid_leave_days",
    "unpaid_leave_days",
    "absent_days",
    "half_days",
    "holiday_days",
    "weekend_days",
    "missing_attendance_days",

    "late_arrival_count",
    "total_deduction_days",
    "payable_days",
    "daily_salary_rate",

    "joining_exit_proration",
    "unpaid_leave_deduction",
    "absence_deduction",
    "half_day_deduction",
    "late_arrival_deduction",

    "requires_review",
    "review_flags",
    "calculation_details",
    "salary_snapshot"

)


PAYROLL_JSON_FIELDS = (

    "review_flags",
    "calculation_details",
    "salary_snapshot"

)
PAYROLL_ADJUSTMENT_CATEGORIES = {

    "earning": {

        "bonus": "Bonus",

        "incentive": "Incentive",

        "overtime": "Overtime Payment",

        "reimbursement": "Reimbursement",

        "other_earning": "Other Earnings"

    },

    "deduction": {

        "manual_deduction": "Manual Deduction",

        "salary_advance_recovery": "Salary Advance Recovery",

        "other_deduction": "Other Authorized Deduction"

    }

}


PAYROLL_EDITABLE_STATUSES = (

    "draft",

    "under_review",

    "rejected"

)
def save_calculated_payroll(
    cur,
    payroll_run_id,
    result
):

    columns = (
        "payroll_run_id",
        *PAYROLL_RECORD_FIELDS
    )

    values = [payroll_run_id]

    placeholders = ["%s"]

    for field in PAYROLL_RECORD_FIELDS:

        value = result[field]

        if field in PAYROLL_JSON_FIELDS:

            values.append(
                json.dumps(value, default=str)
            )

            placeholders.append("%s::jsonb")

        else:

            values.append(value)

            placeholders.append("%s")

    update_fields = [

        f"{field} = EXCLUDED.{field}"

        for field in PAYROLL_RECORD_FIELDS

        if field != "employee_id"

    ]

    # Regeneration invalidates previous verification.

    update_fields.extend([

        "verified_by = NULL",

        "verified_at = NULL",

        "requires_review = TRUE",

        "updated_at = CURRENT_TIMESTAMP"

    ])

    # Remove duplicate assignment to requires_review.

    update_fields = [

        field for field in update_fields

        if field != "requires_review = EXCLUDED.requires_review"

    ]

    query = (

        "INSERT INTO payroll_records ("

        + ", ".join(columns)

        + ") VALUES ("

        + ", ".join(placeholders)

        + ") ON CONFLICT (payroll_run_id, employee_id) "

        + "DO UPDATE SET "

        + ", ".join(update_fields)

        + " RETURNING payroll_record_id"

    )

    cur.execute(
        query,
        tuple(values)
    )

    return cur.fetchone()[0]
def sync_payroll_adjustments(
    cur,
    payroll_record_id
):

    ZERO = Decimal("0.00")

    amounts = {

        "bonus": ZERO,

        "incentives": ZERO,

        "overtime_amount": ZERO,

        "reimbursements": ZERO,

        "other_earnings": ZERO,

        "manual_deductions": ZERO

    }

    # Retrieve only approved salary adjustments.

    cur.execute("""
        SELECT

            adjustment_type,

            category,

            SUM(amount)

        FROM payroll_adjustments

        WHERE payroll_record_id = %s

          AND status = 'approved'

        GROUP BY
            adjustment_type,
            category

    """, (payroll_record_id,))

    adjustments = cur.fetchall()

    earning_fields = {

        "bonus": "bonus",

        "incentive": "incentives",

        "overtime": "overtime_amount",

        "reimbursement": "reimbursements",

        "other_earning": "other_earnings"

    }

    for adjustment in adjustments:

        adjustment_type = adjustment[0]

        category = adjustment[1]

        amount = Decimal(
            str(adjustment[2])
        )

        if adjustment_type == "earning":

            field = earning_fields.get(
                category
            )

            if field:

                amounts[field] += amount

        elif adjustment_type == "deduction":

            amounts[
                "manual_deductions"
            ] += amount

    # Update employee payroll amounts.

    cur.execute("""
        UPDATE payroll_records

        SET

            bonus = %s,

            incentives = %s,

            overtime_amount = %s,

            reimbursements = %s,

            other_earnings = %s,

            manual_deductions = %s,

            verified_by = NULL,

            verified_at = NULL,

            requires_review = TRUE,

            updated_at = CURRENT_TIMESTAMP

        WHERE payroll_record_id = %s

        RETURNING

            total_earnings,

            total_deductions,

            net_salary

    """, (

        amounts["bonus"],

        amounts["incentives"],

        amounts["overtime_amount"],

        amounts["reimbursements"],

        amounts["other_earnings"],

        amounts["manual_deductions"],

        payroll_record_id

    ))

    updated_record = cur.fetchone()

    if not updated_record:

        raise ValueError(
            "Payroll record not found."
        )

    if updated_record[2] < ZERO:

        raise ValueError(
            "Adjustments cannot result in negative net salary."
        )

    return {

        **amounts,

        "total_earnings": updated_record[0],

        "total_deductions": updated_record[1],

        "net_salary": updated_record[2]

    }
@app.route(
    "/payroll/records/<int:payroll_record_id>/adjustments",
    methods=["GET", "POST"]
)
@roles_required("admin", "hr")
def payroll_adjustments_page(payroll_record_id):

    user_id = g.current_user["user_id"]

    record = fetchone("""
        SELECT

            to_jsonb(pr),

            to_jsonb(r)

        FROM payroll_records pr

        JOIN payroll_runs r
            ON r.payroll_run_id = pr.payroll_run_id

        WHERE pr.payroll_record_id = %s

    """, (payroll_record_id,))

    if not record:

        flash(
            "Payroll record not found.",
            "error"
        )

        return redirect(
            url_for("payroll_dashboard")
        )

    payroll_record = record[0]

    payroll_run = record[1]

    editable = (

        payroll_run["status"]
        in PAYROLL_EDITABLE_STATUSES

        and not payroll_run["is_locked"]

    )

    if request.method == "POST":

        adjustment_type = request.form.get(

            "adjustment_type", ""

        ).strip()

        category = request.form.get(

            "category", ""

        ).strip()

        reason = request.form.get(

            "reason", ""

        ).strip()

        reference_number = request.form.get(

            "reference_number", ""

        ).strip()

        redirect_url = url_for(

            "payroll_adjustments_page",

            payroll_record_id=payroll_record_id

        )

        # Validate adjustment category.

        valid_categories = (

            PAYROLL_ADJUSTMENT_CATEGORIES.get(

                adjustment_type, {}

            )

        )

        if category not in valid_categories:

            flash(
                "Invalid adjustment category.",
                "error"
            )

            return redirect(redirect_url)

        # Validate amount.

        try:

            amount, error = parse_payroll_amount(
                request.form.get("amount"),
                "Adjustment amount"
            )

            if error:
                raise ValueError(error)

            if amount <= 0:
                raise ValueError(
                    "Amount must be greater than zero."
    )

        except (ValueError, InvalidOperation) as error:

            flash(str(error), "error")

            return redirect(redirect_url)

        # Validate reason.

        if not reason or len(reason) > 1000:

            flash(
                "Enter a valid reason within 1000 characters.",
                "error"
            )

            return redirect(redirect_url)

        if len(reference_number) > 200:

            flash(
                "Reference number is too long.",
                "error"
            )

            return redirect(redirect_url)

        # Deductions require supporting references.

        if (
            adjustment_type == "deduction"
            and not reference_number
        ):

            flash(
                "Authorized deductions require "
                "a supporting reference.",
                "error"
            )

            return redirect(redirect_url)

        with db_cursor() as cur:

            # Lock payroll run first.

            cur.execute("""
                SELECT

                    status,

                    is_locked

                FROM payroll_runs

                WHERE payroll_run_id = %s

                FOR UPDATE

            """, (
                payroll_run["payroll_run_id"],
            ))

            locked_run = cur.fetchone()

            if (

                not locked_run

                or locked_run[0]
                   not in PAYROLL_EDITABLE_STATUSES

                or locked_run[1]

            ):

                cur.connection.rollback()

                flash(
                    "This payroll is no longer editable.",
                    "error"
                )

                return redirect(redirect_url)

            # Lock the employee payroll record.

            cur.execute("""
                SELECT employee_id

                FROM payroll_records

                WHERE payroll_record_id = %s

                  AND payroll_run_id = %s

                FOR UPDATE

            """, (

                payroll_record_id,

                payroll_run["payroll_run_id"]

            ))

            locked_record = cur.fetchone()

            if not locked_record:

                cur.connection.rollback()

                flash(
                    "Payroll record not found.",
                    "error"
                )

                return redirect(redirect_url)

            # Create pending adjustment.

            cur.execute("""
                INSERT INTO payroll_adjustments (

                    payroll_record_id,

                    adjustment_type,

                    category,

                    amount,

                    reason,

                    reference_number,

                    status,

                    created_by

                )

                VALUES (

                    %s, %s, %s, %s,

                    %s, %s, 'pending', %s

                )

                RETURNING adjustment_id

            """, (

                payroll_record_id,

                adjustment_type,

                category,

                amount,

                reason,

                reference_number or None,

                user_id

            ))

            adjustment_id = cur.fetchone()[0]

            # Reset previous verification.

            cur.execute("""
                UPDATE payroll_records

                SET

                    requires_review = TRUE,

                    verified_by = NULL,

                    verified_at = NULL,

                    updated_at = CURRENT_TIMESTAMP

                WHERE payroll_record_id = %s

            """, (payroll_record_id,))

            # Record audit log.

            log_payroll_action(

                cur=cur,

                action="create_salary_adjustment",

                entity_type="payroll_adjustment",

                entity_id=adjustment_id,

                payroll_run_id=(
                    payroll_run["payroll_run_id"]
                ),

                payroll_record_id=payroll_record_id,

                employee_id=locked_record[0],

                new_values={

                    "adjustment_type": adjustment_type,

                    "category": category,

                    "amount": str(amount),

                    "reason": reason,

                    "reference_number": reference_number,

                    "status": "pending"

                }

            )

            commit()

        flash(
            "Salary adjustment submitted for approval.",
            "success"
        )

        return redirect(
            redirect_url,
            code=303
        )

    # Retrieve adjustment history.

    rows = fetchall("""
        SELECT to_jsonb(a)

        FROM payroll_adjustments a

        WHERE payroll_record_id = %s

        ORDER BY

            created_at DESC,

            adjustment_id DESC

    """, (payroll_record_id,))

    adjustments = [
        row[0] for row in rows
    ]

    return render_page(

        "payroll/adjustments.html",

        "payroll-dashboard",

        payroll_record=payroll_record,

        payroll_run=payroll_run,

        adjustments=adjustments,

        categories=PAYROLL_ADJUSTMENT_CATEGORIES,

        editable=editable,

        is_admin=(
            g.current_user["role"] == "admin"
        ),

        current_user_id=user_id

    )
@app.route(
    "/payroll/adjustments/<int:adjustment_id>/review",
    methods=["POST"]
)
@roles_required("admin")
def review_payroll_adjustment(adjustment_id):

    user_id = g.current_user["user_id"]

    action = request.form.get(
        "action", ""
    ).strip()

    remarks = request.form.get(
        "remarks", ""
    ).strip()

    # =====================================
    # 1. VALIDATE ACTION
    # =====================================

    if action not in ("approve", "reject"):

        flash(
            "Invalid review action.",
            "error"
        )

        return redirect(
            url_for("payroll_dashboard")
        )

    if len(remarks) > 1000:

        flash(
            "Review remarks cannot exceed 1000 characters.",
            "error"
        )

        return redirect(
            url_for("payroll_dashboard")
        )

    if action == "reject" and not remarks:

        flash(
            "Rejection reason is required.",
            "error"
        )

        return redirect(
            url_for("payroll_dashboard")
        )

    redirect_url = url_for("payroll_dashboard")

    try:

        with db_cursor() as cur:

            # =====================================
            # 2. IDENTIFY PAYROLL RECORD
            # =====================================

            cur.execute("""
                SELECT

                    a.payroll_record_id,

                    pr.payroll_run_id,

                    pr.employee_id

                FROM payroll_adjustments a

                JOIN payroll_records pr
                    ON pr.payroll_record_id =
                       a.payroll_record_id

                WHERE a.adjustment_id = %s

            """, (adjustment_id,))

            record = cur.fetchone()

            if not record:

                raise ValueError(
                    "Salary adjustment not found."
                )

            payroll_record_id = record[0]

            payroll_run_id = record[1]

            employee_id = record[2]

            redirect_url = url_for(

                "payroll_adjustments_page",

                payroll_record_id=payroll_record_id

            )

            # =====================================
            # 3. LOCK PAYROLL RUN
            # =====================================

            cur.execute("""
                SELECT

                    status,

                    is_locked

                FROM payroll_runs

                WHERE payroll_run_id = %s

                FOR UPDATE

            """, (payroll_run_id,))

            payroll_run = cur.fetchone()

            if (

                not payroll_run

                or payroll_run[1]

                or payroll_run[0]
                   not in PAYROLL_EDITABLE_STATUSES

            ):

                raise ValueError(
                    "This payroll is no longer editable."
                )

            # =====================================
            # 4. LOCK EMPLOYEE PAYROLL RECORD
            # =====================================

            cur.execute("""
                SELECT

                    payroll_record_id,

                    net_salary

                FROM payroll_records

                WHERE payroll_record_id = %s

                  AND payroll_run_id = %s

                FOR UPDATE

            """, (

                payroll_record_id,

                payroll_run_id

            ))

            payroll_record = cur.fetchone()

            if not payroll_record:

                raise ValueError(
                    "Employee payroll record not found."
                )

            previous_net_salary = payroll_record[1]

            # =====================================
            # 5. LOCK SALARY ADJUSTMENT
            # =====================================

            cur.execute("""
                SELECT to_jsonb(a)

                FROM payroll_adjustments a

                WHERE adjustment_id = %s

                  AND payroll_record_id = %s

                FOR UPDATE

            """, (

                adjustment_id,

                payroll_record_id

            ))

            adjustment_row = cur.fetchone()

            if not adjustment_row:

                raise ValueError(
                    "Salary adjustment not found."
                )

            adjustment = adjustment_row[0]

            # Prevent duplicate approval.

            if adjustment["status"] != "pending":

                raise ValueError(
                    "This adjustment has already been reviewed."
                )

            # Prevent self-approval.

            if adjustment["created_by"] == user_id:

                raise ValueError(
                    "You cannot review your own salary adjustment."
                )

            # =====================================
            # 6. UPDATE ADJUSTMENT STATUS
            # =====================================

            new_status = (

                "approved"

                if action == "approve"

                else "rejected"

            )

            cur.execute("""
                UPDATE payroll_adjustments

                SET

                    status = %s,

                    reviewed_by = %s,

                    reviewed_at = CURRENT_TIMESTAMP,

                    review_remarks = %s,

                    updated_at = CURRENT_TIMESTAMP

                WHERE adjustment_id = %s

            """, (

                new_status,

                user_id,

                remarks or None,

                adjustment_id

            ))

            # =====================================
            # 7. RECALCULATE PAYROLL
            # =====================================

            salary_result = sync_payroll_adjustments(

                cur,

                payroll_record_id

            )

            # =====================================
            # 8. RETRIEVE UPDATED ADJUSTMENT
            # =====================================

            cur.execute("""
                SELECT to_jsonb(a)

                FROM payroll_adjustments a

                WHERE adjustment_id = %s

            """, (adjustment_id,))

            updated_adjustment = cur.fetchone()[0]

            # =====================================
            # 9. RECORD AUDIT LOG
            # =====================================

            log_payroll_action(

                cur=cur,

                action=(

                    "approve_salary_adjustment"

                    if action == "approve"

                    else "reject_salary_adjustment"

                ),

                entity_type="payroll_adjustment",

                entity_id=adjustment_id,

                payroll_run_id=payroll_run_id,

                payroll_record_id=payroll_record_id,

                employee_id=employee_id,

                previous_values={

                    "adjustment": adjustment,

                    "net_salary": str(
                        previous_net_salary
                    )

                },

                new_values={

                    "adjustment": updated_adjustment,

                    "salary_calculation": salary_result

                },

                remarks=remarks

            )

            commit()

    except ValueError as error:

        flash(
            str(error),
            "error"
        )

        return redirect(
            redirect_url,
            code=303
        )

    flash(

        f"Salary adjustment {new_status} successfully.",

        "success"

    )

    return redirect(

        redirect_url,

        code=303

    )

@app.route(
    "/payroll/records/<int:payroll_record_id>/verify",
    methods=["POST"]
)
@roles_required("admin", "hr")
def verify_employee_payroll(payroll_record_id):

    user_id = g.current_user["user_id"]

    remarks = request.form.get(
        "remarks", ""
    ).strip()

    redirect_url = url_for("payroll_dashboard")

    try:

        with db_cursor() as cur:

            # Identify payroll run.

            cur.execute("""
                SELECT payroll_run_id

                FROM payroll_records

                WHERE payroll_record_id = %s
            """, (payroll_record_id,))

            record = cur.fetchone()

            if not record:
                raise ValueError("Payroll record not found.")

            payroll_run_id = record[0]

            # Lock payroll run.

            cur.execute("""
                SELECT
                    status,
                    is_locked,
                    payroll_month,
                    period_end,
                    policy_snapshot

                FROM payroll_runs

                WHERE payroll_run_id = %s

                FOR UPDATE
            """, (payroll_run_id,))

            run = cur.fetchone()

            if not run:
                raise ValueError("Payroll run not found.")

            redirect_url = url_for(
                "payroll_dashboard",
                month=run[2].strftime("%Y-%m")
            )

            if run[1] or run[0] not in PAYROLL_EDITABLE_STATUSES:
                raise ValueError("Payroll is no longer editable.")

            # Check whether payroll month is completed.

            cur.execute("""
                SELECT
                    (CURRENT_TIMESTAMP AT TIME ZONE timezone)::date

                FROM attendance_policy

                WHERE policy_id = 1
            """)

            today_record = cur.fetchone()

            if not today_record:
                raise ValueError("Attendance policy not configured.")

            if run[3] >= today_record[0]:
                raise ValueError(
                    "Payroll cannot be verified before "
                    "the payroll month ends."
                )

            # Lock employee payroll record.

            cur.execute("""
                SELECT
                    employee_id,
                    net_salary,
                    review_flags,
                    verified_at

                FROM payroll_records

                WHERE payroll_record_id = %s

                FOR UPDATE
            """, (payroll_record_id,))

            employee = cur.fetchone()

            if not employee:
                raise ValueError("Employee payroll not found.")

            if employee[3]:
                raise ValueError("Payroll is already verified.")

            if employee[1] < 0:
                raise ValueError("Net salary cannot be negative.")

            # Check pending adjustments.

            cur.execute("""
                SELECT COUNT(*)

                FROM payroll_adjustments

                WHERE payroll_record_id = %s

                  AND status = 'pending'
            """, (payroll_record_id,))

            if cur.fetchone()[0] > 0:
                raise ValueError(
                    "Resolve pending salary adjustments first."
                )

            # Check unresolved review flags.

            acknowledgeable_flags = {
                "Partial-month employment: verify salary proration and statutory deductions."
            }

            review_flags = employee[2] or []

            blocking_flags = [
                flag for flag in review_flags
                if flag not in acknowledgeable_flags
            ]

            if blocking_flags:
                raise ValueError(
                    "Resolve payroll review flags and "
                    "regenerate payroll before verification."
                )

            if review_flags and not remarks:
                raise ValueError(
                    "Enter verification remarks confirming "
                    "salary proration and statutory deductions."
                )

            # Recalculate using current source records.

            result = calculate_employee_payroll(
                cur,
                employee[0],
                run[2],
                run[4]
            )

            current_blocking_flags = [
                flag for flag in result["review_flags"]
                if flag not in acknowledgeable_flags
            ]

            if current_blocking_flags:
                raise ValueError(
                    "Current attendance or leave records "
                    "require review. Regenerate payroll."
                )

            # Compare saved payroll with current calculation.

            cur.execute("""
                SELECT to_jsonb(pr)

                FROM payroll_records pr

                WHERE payroll_record_id = %s
            """, (payroll_record_id,))

            saved = cur.fetchone()[0]

            for field in PAYROLL_RECORD_FIELDS:

                if field == "requires_review":
                    continue

                if field in PAYROLL_JSON_FIELDS:

                    current_value = json.loads(
                        json.dumps(result[field], default=str)
                    )

                    if saved[field] != current_value:
                        raise ValueError(
                            "Payroll information has changed. "
                            "Regenerate payroll."
                        )

                elif saved[field] != result[field]:

                    if isinstance(result[field], Decimal):

                        if Decimal(str(saved[field])) == result[field]:
                            continue

                    raise ValueError(
                        "Payroll information has changed. "
                        "Regenerate payroll."
                    )

            if len(remarks) > 1000:
                raise ValueError("Remarks are too long.")

            # Verify payroll.

            cur.execute("""
                UPDATE payroll_records

                SET
                    requires_review = FALSE,

                    verified_by = %s,

                    verified_at = CURRENT_TIMESTAMP,

                    remarks = %s,

                    updated_at = CURRENT_TIMESTAMP

                WHERE payroll_record_id = %s
            """, (
                user_id,
                remarks or None,
                payroll_record_id
            ))

            log_payroll_action(
                cur=cur,
                action="verify_employee_payroll",
                entity_type="payroll_record",
                entity_id=payroll_record_id,
                payroll_run_id=payroll_run_id,
                payroll_record_id=payroll_record_id,
                employee_id=employee[0],
               new_values={
    "verified_by": user_id,
    "requires_review": False,
    "acknowledged_review_flags": review_flags
},
                remarks=remarks
            )

            commit()

    except ValueError as error:

        flash(str(error), "error")

        return redirect(redirect_url, code=303)

    flash(
        "Employee payroll verified successfully.",
        "success"
    )

    return redirect(redirect_url, code=303)
def validate_payroll_submission(cur, payroll_run_id):

    # Check payroll period and generation exceptions.

    cur.execute("""
        SELECT period_end, remarks,
               payroll_month, policy_snapshot
        FROM payroll_runs
        WHERE payroll_run_id = %s
    """, (payroll_run_id,))

    run = cur.fetchone()

    if not run:
        raise ValueError("Payroll run not found.")

    cur.execute("""
        SELECT
            (CURRENT_TIMESTAMP AT TIME ZONE timezone)::date
        FROM attendance_policy
        WHERE policy_id = 1
    """)

    today = cur.fetchone()

    if not today:
        raise ValueError("Attendance policy not configured.")

    if run[0] >= today[0]:
        raise ValueError(
            "Payroll month has not ended."
        )

    # Check skipped employees.

    try:
        generation_details = json.loads(
            run[1] or "{}"
        )
    except (ValueError, TypeError):
        raise ValueError(
            "Invalid payroll generation details."
        )

    if generation_details.get("skipped_employees"):
        raise ValueError(
            "Resolve all payroll exceptions "
            "before submission."
        )

    # Check employee payroll records.

    cur.execute("""
        SELECT
            COUNT(*),

          COUNT(*) FILTER (
    WHERE requires_review = TRUE
       OR verified_at IS NULL
       OR verified_by IS NULL
       OR NOT (
           review_flags <@ '["Partial-month employment: verify salary proration and statutory deductions."]'::jsonb
       )
       OR (
           review_flags <> '[]'::jsonb
           AND COALESCE(TRIM(remarks), '') = ''
       )
),

            COUNT(*) FILTER (
                WHERE net_salary < 0
            )

        FROM payroll_records
        WHERE payroll_run_id = %s
    """, (payroll_run_id,))

    total, unverified, negative = cur.fetchone()

    if total == 0:
        raise ValueError(
            "Generate employee payroll first."
        )

    if unverified > 0:
        raise ValueError(
            f"{unverified} employee payroll record(s) "
            "require verification."
        )

    if negative > 0:
        raise ValueError(
            "Payroll contains negative salary amounts."
        )

    # Check pending adjustments.

    cur.execute("""
        SELECT COUNT(*)

        FROM payroll_adjustments a

        JOIN payroll_records pr
            ON pr.payroll_record_id = a.payroll_record_id

        WHERE pr.payroll_run_id = %s
          AND a.status = 'pending'

    """, (payroll_run_id,))

    if cur.fetchone()[0] > 0:
        raise ValueError(
            "Resolve pending salary adjustments."
        )

    # Check employee eligibility against the latest data.

    month_start, month_end = get_payroll_month_dates(run[2])

    cur.execute("""
        SELECT id
        FROM employee
        WHERE doj <= %s
          AND (exit_date IS NULL OR exit_date >= %s)
          AND employment_status IN ('active', 'offboarded')
        ORDER BY id
        FOR UPDATE
    """, (month_end, month_start))

    eligible_ids = {row[0] for row in cur.fetchall()}

    cur.execute("""
        SELECT to_jsonb(pr)
        FROM payroll_records pr
        WHERE payroll_run_id = %s
        ORDER BY employee_id
        FOR UPDATE
    """, (payroll_run_id,))

    records = [row[0] for row in cur.fetchall()]

    saved_ids = {
        record["employee_id"]
        for record in records
    }

    if eligible_ids != saved_ids:
        raise ValueError(
            "Employee eligibility has changed. "
            "Regenerate payroll."
        )

    # Revalidate each employee's salary calculation.

    for saved in records:

        result = calculate_employee_payroll(
            cur,
            saved["employee_id"],
            run[2],
            run[3]
        )

        acknowledgeable_flags = {
            "Partial-month employment: verify salary proration and statutory deductions."
        }

        current_flags = result["review_flags"] or []

        blocking_flags = [
            flag for flag in current_flags
            if flag not in acknowledgeable_flags
        ]

        if blocking_flags:
            raise ValueError(
                f"{saved['employee_name']} requires review."
            )

        if current_flags and (
            not saved.get("verified_at")
            or not saved.get("verified_by")
            or saved.get("requires_review")
            or not (saved.get("remarks") or "").strip()
        ):
            raise ValueError(
                f"{saved['employee_name']} requires "
                "verification of payroll warnings."
            )

        for field in PAYROLL_RECORD_FIELDS:

            if field == "requires_review":
                continue

            current = result[field]

            if field in PAYROLL_JSON_FIELDS:

                current = json.loads(
                    json.dumps(current, default=str)
                )

            elif isinstance(current, Decimal):

                if Decimal(str(saved[field])) == current:
                    continue

            if saved[field] != current:

                raise ValueError(
                    f"Payroll data changed for "
                    f"{saved['employee_name']}. "
                    "Regenerate and verify payroll."
                )

@app.route(
    "/payroll/runs/<int:payroll_run_id>/submit",
    methods=["POST"]
)
@roles_required("hr")
def submit_payroll_run(payroll_run_id):

    user_id = g.current_user["user_id"]

    redirect_url = url_for("payroll_dashboard")

    try:

        with db_cursor() as cur:

            cur.execute("""
                SELECT status, is_locked, payroll_month

                FROM payroll_runs

                WHERE payroll_run_id = %s

                FOR UPDATE
            """, (payroll_run_id,))

            run = cur.fetchone()

            if not run:
                raise ValueError("Payroll run not found.")

            redirect_url = url_for(
                "payroll_dashboard",
                month=run[2].strftime("%Y-%m")
            )

            if run[1] or run[0] not in PAYROLL_EDITABLE_STATUSES:

                raise ValueError(
                    "Payroll cannot be submitted."
                )

            validate_payroll_submission(
                cur,
                payroll_run_id
            )

            cur.execute("""
                UPDATE payroll_runs

                SET status = 'submitted',

                    submitted_by = %s,

                    submitted_at = CURRENT_TIMESTAMP,

                    updated_at = CURRENT_TIMESTAMP

                WHERE payroll_run_id = %s
            """, (
                user_id,
                payroll_run_id
            ))

            log_payroll_action(

                cur=cur,

                action="submit_payroll",

                entity_type="payroll_run",

                entity_id=payroll_run_id,

                payroll_run_id=payroll_run_id,

                previous_values={
                    "status": run[0]
                },

                new_values={
                    "status": "submitted",
                    "submitted_by": user_id
                }
            )

            commit()

    except ValueError as error:

        flash(str(error), "error")

        return redirect(redirect_url, code=303)

    flash(
        "Payroll submitted for Admin approval.",
        "success"
    )

    return redirect(redirect_url, code=303)

@app.route(
    "/payroll/runs/<int:payroll_run_id>/review",
    methods=["POST"]
)
@roles_required("admin")
def review_payroll_run(payroll_run_id):

    user_id = g.current_user["user_id"]

    action = request.form.get("action", "").strip()

    remarks = request.form.get("remarks", "").strip()

    redirect_url = url_for("payroll_dashboard")

    try:

        if action not in ("approve", "reject"):
            raise ValueError("Invalid action.")

        if len(remarks) > 1000:
            raise ValueError("Remarks are too long.")

        if action == "reject" and not remarks:
            raise ValueError("Rejection reason is required.")

        with db_cursor() as cur:

            # Lock payroll run.

            cur.execute("""
                SELECT
                    status,
                    is_locked,
                    payroll_month,
                    submitted_by
                FROM payroll_runs
                WHERE payroll_run_id = %s
                FOR UPDATE
            """, (payroll_run_id,))

            run = cur.fetchone()

            if not run:
                raise ValueError("Payroll run not found.")

            redirect_url = url_for(
                "payroll_dashboard",
                month=run[2].strftime("%Y-%m")
            )

            if run[0] != "submitted" or run[1]:
                raise ValueError(
                    "Only submitted payroll can be reviewed."
                )

            if run[3] == user_id:
                raise ValueError(
                    "You cannot approve or reject "
                    "payroll submitted by yourself."
                )

            if action == "approve":

                # Revalidate salary and employee records.

                validate_payroll_submission(
                    cur,
                    payroll_run_id
                )

                # Check approved adjustment totals.

                cur.execute("""
                    SELECT pr.employee_id

                    FROM payroll_records pr

                    LEFT JOIN LATERAL (

                        SELECT

                            COALESCE(SUM(amount) FILTER (
                                WHERE adjustment_type = 'earning'
                                  AND category = 'bonus'
                            ), 0) AS bonus,

                            COALESCE(SUM(amount) FILTER (
                                WHERE adjustment_type = 'earning'
                                  AND category = 'incentive'
                            ), 0) AS incentives,

                            COALESCE(SUM(amount) FILTER (
                                WHERE adjustment_type = 'earning'
                                  AND category = 'overtime'
                            ), 0) AS overtime_amount,

                            COALESCE(SUM(amount) FILTER (
                                WHERE adjustment_type = 'earning'
                                  AND category = 'reimbursement'
                            ), 0) AS reimbursements,

                            COALESCE(SUM(amount) FILTER (
                                WHERE adjustment_type = 'earning'
                                  AND category = 'other_earning'
                            ), 0) AS other_earnings,

                            COALESCE(SUM(amount) FILTER (
                                WHERE adjustment_type = 'deduction'
                            ), 0) AS manual_deductions

                        FROM payroll_adjustments

                        WHERE payroll_record_id =
                              pr.payroll_record_id

                          AND status = 'approved'

                    ) a ON TRUE

                    WHERE pr.payroll_run_id = %s

                      AND (
                          pr.bonus <> a.bonus
                          OR pr.incentives <> a.incentives
                          OR pr.overtime_amount <> a.overtime_amount
                          OR pr.reimbursements <> a.reimbursements
                          OR pr.other_earnings <> a.other_earnings
                          OR pr.manual_deductions <> a.manual_deductions
                      )

                    LIMIT 1

                """, (payroll_run_id,))

                if cur.fetchone():
                    raise ValueError(
                        "Adjustment totals do not match. "
                        "Reject and regenerate payroll."
                    )

                # Approve and lock payroll.

                cur.execute("""
                    UPDATE payroll_runs

                    SET
                        status = 'approved',
                        is_locked = TRUE,
                        approved_by = %s,
                        approved_at = CURRENT_TIMESTAMP,
                        rejected_by = NULL,
                        rejected_at = NULL,
                        rejection_reason = NULL,
                        updated_at = CURRENT_TIMESTAMP

                    WHERE payroll_run_id = %s

                """, (
                    user_id,
                    payroll_run_id
                ))

                new_status = "approved"

            else:

                # Return payroll for correction.

                cur.execute("""
                    UPDATE payroll_runs

                    SET
                        status = 'rejected',
                        is_locked = FALSE,
                        rejected_by = %s,
                        rejected_at = CURRENT_TIMESTAMP,
                        rejection_reason = %s,
                        updated_at = CURRENT_TIMESTAMP

                    WHERE payroll_run_id = %s

                """, (
                    user_id,
                    remarks,
                    payroll_run_id
                ))

                # Reset employee verification.

                cur.execute("""
                    UPDATE payroll_records

                    SET
                        requires_review = TRUE,
                        verified_by = NULL,
                        verified_at = NULL,
                        updated_at = CURRENT_TIMESTAMP

                    WHERE payroll_run_id = %s

                """, (payroll_run_id,))

                new_status = "rejected"

            # Save audit history.

            log_payroll_action(
                cur=cur,
                action=f"{new_status}_payroll",
                entity_type="payroll_run",
                entity_id=payroll_run_id,
                payroll_run_id=payroll_run_id,
                previous_values={
                    "status": run[0]
                },
                new_values={
                    "status": new_status,
                    "reviewed_by": user_id,
                    "is_locked": new_status == "approved"
                },
                remarks=remarks
            )

            commit()

    except ValueError as error:

        flash(str(error), "error")

        return redirect(redirect_url, code=303)

    flash(
        f"Payroll {new_status} successfully.",
        "success"
    )

    return redirect(redirect_url, code=303)
@app.route(
    "/payroll/runs/<int:payroll_run_id>/pay",
    methods=["POST"]
)
@roles_required("admin")
def mark_payroll_paid(payroll_run_id):

    user_id = g.current_user["user_id"]

    payment_reference = request.form.get(
        "payment_reference", ""
    ).strip()

    payment_date_value = request.form.get(
        "payment_date", ""
    ).strip()

    redirect_url = url_for("payroll_dashboard")

    try:

        if not payment_reference:
            raise ValueError("Payment reference is required.")

        if len(payment_reference) > 200:
            raise ValueError("Payment reference is too long.")

        payment_date = date.fromisoformat(
            payment_date_value
        )

        with db_cursor() as cur:

            # Lock payroll run.

            cur.execute("""
                SELECT
                    status,
                    is_locked,
                    payroll_month,
                    approved_at,
                    period_end

                FROM payroll_runs

                WHERE payroll_run_id = %s

                FOR UPDATE

            """, (payroll_run_id,))

            run = cur.fetchone()

            if not run:
                raise ValueError("Payroll run not found.")

            redirect_url = url_for(
                "payroll_dashboard",
                month=run[2].strftime("%Y-%m")
            )

            if run[0] != "approved" or not run[1]:
                raise ValueError(
                    "Only approved payroll can be marked as paid."
                )

            # Validate payment date.

            cur.execute("""
                SELECT
                    (CURRENT_TIMESTAMP AT TIME ZONE timezone)::date,
                    (%s::timestamptz AT TIME ZONE timezone)::date

                FROM attendance_policy

                WHERE policy_id = 1

            """, (run[3],))

            dates = cur.fetchone()

            if not dates or dates[1] is None:
                raise ValueError(
                    "Payment date cannot be validated."
                )

            if payment_date > dates[0]:
                raise ValueError(
                    "Payment date cannot be in the future."
                )

            if payment_date < dates[1]:
                raise ValueError(
                    "Payment date cannot precede payroll approval."
                )

            # Check employee payment records.

            cur.execute("""
                SELECT
                    COUNT(*),

                    COUNT(*) FILTER (
                        WHERE net_salary < 0
                           OR requires_review = TRUE
                           OR verified_at IS NULL
                           OR payment_status <> 'pending'
                    ),

                    COALESCE(SUM(net_salary), 0)

                FROM payroll_records

                WHERE payroll_run_id = %s

            """, (payroll_run_id,))

            total, invalid, total_amount = cur.fetchone()

            if total == 0:
                raise ValueError("No payroll records found.")

            if invalid > 0:
                raise ValueError(
                    "Some employee payment records require review."
                )

            # Record employee payments.

            cur.execute("""
                UPDATE payroll_records

                SET
                    payment_status = 'paid',
                    payment_date = %s,
                    payment_reference = %s,
                    updated_at = CURRENT_TIMESTAMP

                WHERE payroll_run_id = %s

            """, (
                payment_date,
                payment_reference,
                payroll_run_id
            ))

            # Mark monthly payroll as paid.

            cur.execute("""
                UPDATE payroll_runs

                SET
                    status = 'paid',
                    is_locked = TRUE,
                    paid_by = %s,
                    paid_at = CURRENT_TIMESTAMP,
                    payment_reference = %s,
                    updated_at = CURRENT_TIMESTAMP

                WHERE payroll_run_id = %s

            """, (
                user_id,
                payment_reference,
                payroll_run_id
            ))

            # Record audit history.

            log_payroll_action(
                cur=cur,
                action="mark_payroll_paid",
                entity_type="payment",
                entity_id=payroll_run_id,
                payroll_run_id=payroll_run_id,
                previous_values={
                    "status": "approved"
                },
                new_values={
                    "status": "paid",
                    "payment_date": str(payment_date),
                    "payment_reference": payment_reference,
                    "total_employees": total,
                    "total_amount": str(total_amount)
                }
            )

            commit()

    except ValueError as error:

        flash(str(error), "error")

        return redirect(redirect_url, code=303)

    flash(
        "Payroll payment recorded successfully.",
        "success"
    )

    return redirect(redirect_url, code=303)

@app.route(
    "/payroll/runs/<int:payroll_run_id>/publish",
    methods=["POST"]
)
@roles_required("admin")
def publish_payslips(payroll_run_id):

    redirect_url = url_for("payroll_dashboard")

    try:

        with db_cursor() as cur:

            cur.execute("""
                SELECT
                    status,
                    is_locked,
                    payroll_month

                FROM payroll_runs

                WHERE payroll_run_id = %s

                FOR UPDATE

            """, (payroll_run_id,))

            run = cur.fetchone()

            if not run:
                raise ValueError("Payroll run not found.")

            redirect_url = url_for(
                "payroll_dashboard",
                month=run[2].strftime("%Y-%m")
            )

            if run[0] != "paid" or not run[1]:
                raise ValueError(
                    "Only paid payroll can be published."
                )

            cur.execute("""
                UPDATE payroll_records

                SET
                    payslip_published = TRUE,
                    updated_at = CURRENT_TIMESTAMP

                WHERE payroll_run_id = %s

                  AND payment_status = 'paid'

                  AND requires_review = FALSE

                  AND verified_at IS NOT NULL

                  AND payslip_published = FALSE

            """, (payroll_run_id,))

            published_count = cur.rowcount

            if published_count == 0:
                raise ValueError(
                    "No new payslips available to publish."
                )

            log_payroll_action(
                cur=cur,
                action="publish_payslips",
                entity_type="payslip",
                entity_id=payroll_run_id,
                payroll_run_id=payroll_run_id,
                new_values={
                    "published_count": published_count
                }
            )

            commit()

    except ValueError as error:

        flash(str(error), "error")

        return redirect(redirect_url, code=303)

    flash(
        f"{published_count} payslip(s) published successfully.",
        "success"
    )

    return redirect(redirect_url, code=303)

@app.route("/my-payslips")
@roles_required("employee", "manager")
def my_payslips():

    employee_id = g.current_user.get("employee_id")

    if not employee_id:

        flash(
            "Employee profile not found.",
            "error"
        )

        return redirect("/")

    rows = fetchall("""
        SELECT

            pr.payroll_record_id,
            r.payroll_month,
            pr.gross_salary,
            pr.total_earnings,
            pr.total_deductions,
            pr.net_salary,
            pr.payment_date,
            pr.payment_status

        FROM payroll_records pr

        JOIN payroll_runs r
            ON r.payroll_run_id = pr.payroll_run_id

        WHERE pr.employee_id = %s

          AND pr.payslip_published = TRUE

          AND pr.payment_status = 'paid'

          AND r.status = 'paid'

          AND r.is_locked = TRUE

        ORDER BY r.payroll_month DESC

    """, (employee_id,))

    return render_page(

        "payroll/my_payslips.html",

        "my-payslips",

        payslips=rows

    )
@app.route("/my-payslips/<int:payroll_record_id>/download")
@roles_required("employee", "manager")
def download_payslip(payroll_record_id):

    employee_id = g.current_user.get("employee_id")

    record = fetchone("""
        SELECT
            to_jsonb(pr),
            r.payroll_month

        FROM payroll_records pr

        JOIN payroll_runs r
            ON r.payroll_run_id = pr.payroll_run_id

        WHERE pr.payroll_record_id = %s
          AND pr.employee_id = %s
          AND pr.payslip_published = TRUE
          AND pr.payment_status = 'paid'
          AND r.status = 'paid'
          AND r.is_locked = TRUE

    """, (
        payroll_record_id,
        employee_id
    ))

    if not record:

        flash(
            "Payslip not available.",
            "error"
        )

        return redirect(url_for("my_payslips"))

    salary = record[0]
    payroll_month = record[1]

    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=35,
        bottomMargin=35
    )

    styles = getSampleStyleSheet()

    elements = []

    def money(value):

        return "INR {:,.2f}".format(
            Decimal(str(value or 0))
        )

    # Header

    elements.append(
        Paragraph("EmpManage", styles["Title"])
    )

    elements.append(
        Paragraph(
            "Monthly Salary Payslip",
            styles["Heading2"]
        )
    )

    elements.append(
        Paragraph(
            payroll_month.strftime("%B %Y"),
            styles["Normal"]
        )
    )

    elements.append(Spacer(1, 20))

    # Employee information

    employee_data = [

        ["Employee ID", str(salary["employee_id"])],

        ["Employee Name", salary["employee_name"]],

        ["Department", salary["department_name"]],

        ["Designation", salary["designation_name"]],

        ["Payment Date", str(salary["payment_date"])],

        ["Payment Status", "Paid"]

    ]

    employee_table = Table(
        employee_data,
        colWidths=[140, 310]
    )

    employee_table.setStyle(TableStyle([

        ("BACKGROUND", (0, 0), (0, -1),
         colors.HexColor("#f1f5f9")),

        ("GRID", (0, 0), (-1, -1),
         0.5, colors.lightgrey),

        ("FONTNAME", (0, 0), (0, -1),
         "Helvetica-Bold"),

        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),

        ("TOPPADDING", (0, 0), (-1, -1), 8)

    ]))

    elements.append(employee_table)

    elements.append(Spacer(1, 18))

    # Earnings and deductions

    earnings = [

        ("Basic Salary", "basic_salary"),
        ("HRA", "hra"),
        ("DA", "da"),
        ("Conveyance", "conveyance_allowance"),
        ("Medical Allowance", "medical_allowance"),
        ("Special Allowance", "special_allowance"),
        ("Other Allowances", "other_allowances"),
        ("Bonus", "bonus"),
        ("Incentives", "incentives"),
        ("Overtime", "overtime_amount"),
        ("Reimbursements", "reimbursements"),
        ("Other Earnings", "other_earnings")

    ]

    deductions = [

        ("PF", "pf_deduction"),
        ("ESI", "esi_deduction"),
        ("Professional Tax", "professional_tax"),
        ("TDS", "tds_deduction"),
        ("Unpaid Leave", "unpaid_leave_deduction"),
        ("Absence", "absence_deduction"),
        ("Half-Day", "half_day_deduction"),
        ("Late Arrival", "late_arrival_deduction"),
        ("Joining / Exit", "joining_exit_proration"),
        ("Other Fixed", "other_fixed_deductions"),
        ("Manual Deductions", "manual_deductions")

    ]

    table_data = [

        ["Earnings", "Amount", "Deductions", "Amount"]

    ]

    for i in range(max(len(earnings), len(deductions))):

        earning = (
            earnings[i]
            if i < len(earnings)
            else None
        )

        deduction = (
            deductions[i]
            if i < len(deductions)
            else None
        )

        table_data.append([

            earning[0] if earning else "",

            money(salary[earning[1]]) if earning else "",

            deduction[0] if deduction else "",

            money(salary[deduction[1]]) if deduction else ""

        ])

    table_data.append([

        "Total Earnings",

        money(salary["total_earnings"]),

        "Total Deductions",

        money(salary["total_deductions"])

    ])

    salary_table = Table(
        table_data,
        colWidths=[120, 105, 120, 105]
    )

    salary_table.setStyle(TableStyle([

        ("BACKGROUND", (0, 0), (-1, 0),
         colors.HexColor("#334155")),

        ("TEXTCOLOR", (0, 0), (-1, 0),
         colors.white),

        ("FONTNAME", (0, 0), (-1, 0),
         "Helvetica-Bold"),

        ("FONTNAME", (0, -1), (-1, -1),
         "Helvetica-Bold"),

        ("BACKGROUND", (0, -1), (-1, -1),
         colors.HexColor("#e2e8f0")),

        ("GRID", (0, 0), (-1, -1),
         0.5, colors.lightgrey),

        ("FONTSIZE", (0, 0), (-1, -1), 9),

        ("ALIGN", (1, 1), (1, -1), "RIGHT"),

        ("ALIGN", (3, 1), (3, -1), "RIGHT"),

        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),

        ("TOPPADDING", (0, 0), (-1, -1), 8)

    ]))

    elements.append(salary_table)

    elements.append(Spacer(1, 18))

    # Net salary

    elements.append(
        Paragraph(
            "Net Salary: " + money(salary["net_salary"]),
            styles["Heading2"]
        )
    )

    elements.append(Spacer(1, 15))

    elements.append(
        Paragraph(
            "This is a system-generated payslip.",
            styles["Normal"]
        )
    )

    doc.build(elements)

    buffer.seek(0)

    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=(
            f"Payslip_{employee_id}_"
            f"{payroll_month:%Y_%m}.pdf"
        ),
        max_age=0
    )
@app.route("/payroll/runs/<int:payroll_run_id>/download")
@roles_required("admin", "hr")
def download_payroll_report(payroll_run_id):

    file_format = request.args.get(
        "format", "xlsx"
    ).lower()

    if file_format not in ("xlsx", "csv"):

        flash("Invalid file format.", "error")

        return redirect(url_for("payroll_dashboard"))

    run = fetchone("""
        SELECT payroll_month, status

        FROM payroll_runs

        WHERE payroll_run_id = %s
    """, (payroll_run_id,))

    if not run:

        flash("Payroll run not found.", "error")

        return redirect(url_for("payroll_dashboard"))

    payroll_month = run[0]

    rows = fetchall("""
        SELECT

            pr.employee_id,
            pr.employee_name,
            pr.department_name,
            pr.designation_name,

            pr.basic_salary,
            pr.hra,
            pr.da,
            pr.conveyance_allowance,
            pr.medical_allowance,
            pr.special_allowance,
            pr.other_allowances,

            pr.gross_salary,

            pr.bonus,
            pr.incentives,
            pr.overtime_amount,
            pr.reimbursements,
            pr.other_earnings,

            pr.total_earnings,

            pr.calendar_days,
            pr.working_days,
            pr.eligible_days,
            pr.present_days,
            pr.paid_leave_days,
            pr.unpaid_leave_days,
            pr.absent_days,
            pr.missing_attendance_days,
            pr.total_deduction_days,
            pr.payable_days,

            pr.unpaid_leave_deduction,
            pr.absence_deduction,
            pr.half_day_deduction,
            pr.late_arrival_deduction,
            pr.joining_exit_proration,

            pr.pf_deduction,
            pr.esi_deduction,
            pr.professional_tax,
            pr.tds_deduction,
            pr.other_fixed_deductions,
            pr.manual_deductions,

            pr.total_deductions,
            pr.net_salary,

            CASE
                WHEN pr.requires_review
                    THEN 'Requires Review'
                WHEN pr.verified_at IS NOT NULL
                    THEN 'Verified'
                ELSE 'Pending Verification'
            END,

            r.status,
            pr.payment_status,
            pr.payment_date,
            pr.payment_reference

        FROM payroll_records pr

        JOIN payroll_runs r
            ON r.payroll_run_id = pr.payroll_run_id

        WHERE pr.payroll_run_id = %s

        ORDER BY pr.employee_id

    """, (payroll_run_id,))

    if not rows:

        flash("No payroll records available.", "error")

        return redirect(url_for(
            "payroll_dashboard",
            month=payroll_month.strftime("%Y-%m")
        ))

    headers = [

        "Employee ID",
        "Employee Name",
        "Department",
        "Designation",

        "Basic Salary",
        "HRA",
        "DA",
        "Conveyance Allowance",
        "Medical Allowance",
        "Special Allowance",
        "Other Allowances",

        "Gross Salary",

        "Bonus",
        "Incentives",
        "Overtime",
        "Reimbursements",
        "Other Earnings",

        "Total Earnings",

        "Calendar Days",
        "Working Days",
        "Eligible Days",
        "Present Days",
        "Paid Leave",
        "Unpaid Leave",
        "Absent Days",
        "Missing Attendance",
        "Deduction Days",
        "Payable Days",

        "Unpaid Leave Deduction",
        "Absence Deduction",
        "Half-Day Deduction",
        "Late Arrival Deduction",
        "Joining / Exit Adjustment",

        "PF",
        "ESI",
        "Professional Tax",
        "TDS",
        "Other Fixed Deductions",
        "Manual Deductions",

        "Total Deductions",
        "Net Salary",

        "Verification Status",
        "Payroll Status",
        "Payment Status",
        "Payment Date",
        "Payment Reference"

    ]

    filename = (
        f"Payroll_{payroll_month:%Y_%m}_{run[1]}"
    )

    response = export_report(
        filename,
        "Payroll Report",
        headers,
        rows,
        file_format
    )

    response.headers["Cache-Control"] = "no-store"

    return response
@app.route("/payroll/generate", methods=["POST"])
@roles_required("admin", "hr")
def generate_monthly_payroll():

    user_id = g.current_user["user_id"]

    # =====================================
    # 1. VALIDATE PAYROLL MONTH
    # =====================================

    month_value = request.form.get(
        "payroll_month", ""
    ).strip()

    try:

        payroll_month = date.fromisoformat(
            month_value + "-01"
        )

        month_start, month_end = (
            get_payroll_month_dates(payroll_month)
        )

    except (ValueError, OverflowError):

        flash(
            "Select a valid payroll month.",
            "error"
        )

        return redirect(
            url_for("payroll_dashboard")
        )

    with db_cursor() as cur:

        # =====================================
        # 2. RETRIEVE ORGANIZATION DATE
        # =====================================

        cur.execute("""
            SELECT
                (
                    CURRENT_TIMESTAMP
                    AT TIME ZONE timezone
                )::date

            FROM attendance_policy

            WHERE policy_id = 1
        """)

        today_record = cur.fetchone()

        if not today_record:

            cur.connection.rollback()

            flash(
                "Configure attendance policy first.",
                "error"
            )

            return redirect(
                url_for("payroll_dashboard")
            )

        today = today_record[0]

        if month_start > today:

            cur.connection.rollback()

            flash(
                "Future payroll months cannot be generated.",
                "error"
            )

            return redirect(
                url_for("payroll_dashboard")
            )

        # =====================================
        # 3. RETRIEVE PAYROLL POLICY
        # =====================================

        cur.execute("""
            SELECT to_jsonb(p)

            FROM payroll_policy p

            WHERE policy_id = 1

            FOR SHARE
        """)

        policy_record = cur.fetchone()

        if not policy_record:

            cur.connection.rollback()

            flash(
                "Configure payroll policy first.",
                "error"
            )

            return redirect(
                url_for("payroll_dashboard")
            )

        policy = policy_record[0]

        # =====================================
        # 4. CREATE MONTHLY PAYROLL RUN
        # =====================================

        cur.execute("""
            INSERT INTO payroll_runs (

                payroll_month,
                period_start,
                period_end,
                status,
                policy_snapshot,
                generated_by

            )

            VALUES (

                %s, %s, %s,
                'draft',
                %s::jsonb,
                %s

            )

            ON CONFLICT (payroll_month)
            DO NOTHING

            RETURNING payroll_run_id

        """, (

            payroll_month,

            month_start,

            month_end,

            json.dumps(policy, default=str),

            user_id

        ))

        new_run = cur.fetchone()

        # Lock monthly payroll run.

        cur.execute("""
            SELECT
                payroll_run_id,
                status,
                is_locked

            FROM payroll_runs

            WHERE payroll_month = %s

            FOR UPDATE

        """, (payroll_month,))

        payroll_run = cur.fetchone()

        payroll_run_id = payroll_run[0]

        if (
            payroll_run[1] not in (
                "draft",
                "under_review",
                "rejected"
            )

            or payroll_run[2]

        ):

            cur.connection.rollback()

            flash(
                "This payroll cannot be regenerated "
                "because it has already been submitted "
                "or finalized.",
                "error"
            )

            return redirect(url_for(

                "payroll_dashboard",

                month=month_value

            ))

        # =====================================
        # 5. RETRIEVE ELIGIBLE EMPLOYEES
        # =====================================

        cur.execute("""
            SELECT
                id,
                name,
                doj,
                exit_date,
                employment_status

            FROM employee

            WHERE doj <= %s

              AND (
                    exit_date IS NULL
                    OR exit_date >= %s
              )

              AND employment_status IN (
                  'active',
                  'offboarded'
              )

            ORDER BY id

            FOR UPDATE

        """, (
            month_end,
            month_start
        ))

        employees = cur.fetchall()

        generated_count = 0

        skipped_employees = []

        generated_ids = []

        # =====================================
        # 6. CALCULATE EMPLOYEE PAYROLL
        # =====================================

        for employee in employees:

            employee_id = employee[0]

            employee_name = employee[1]

            try:

                result = calculate_employee_payroll(

                    cur,

                    employee_id,

                    payroll_month,

                    policy

                )

            except ValueError as error:

                skipped_employees.append({

                    "employee_id": employee_id,

                    "employee_name": employee_name,

                    "reason": str(error)

                })

                continue

            # Save calculated salary.

            payroll_record_id = (
                save_calculated_payroll(

                    cur,

                    payroll_run_id,

                    result

                )
            )
            sync_payroll_adjustments(

                cur,

                payroll_record_id

            )

            generated_ids.append(
                employee_id
            )

            generated_count += 1

        # =====================================
        # 7. IDENTIFY OUTDATED PAYROLL RECORDS
        # =====================================

        cur.execute("""
            UPDATE payroll_records

            SET requires_review = TRUE,

                verified_by = NULL,

                verified_at = NULL,

                review_flags = review_flags ||
                    '["Employee was not included in the latest successful calculation. Resolve before submission."]'::jsonb,

                updated_at = CURRENT_TIMESTAMP

            WHERE payroll_run_id = %s

              AND NOT (
                  employee_id = ANY(%s::integer[])
              )

        """, (

            payroll_run_id,

            generated_ids

        ))

        # =====================================
        # 8. UPDATE PAYROLL RUN
        # =====================================

        generation_details = {

            "generated_employees": generated_count,

            "skipped_employees": skipped_employees

        }

        cur.execute("""
            UPDATE payroll_runs

            SET status = 'draft',

                policy_snapshot = %s::jsonb,

                generated_by = %s,

                generated_at = CURRENT_TIMESTAMP,

                submitted_by = NULL,

                submitted_at = NULL,

                approved_by = NULL,

                approved_at = NULL,

                remarks = %s,

                updated_at = CURRENT_TIMESTAMP

            WHERE payroll_run_id = %s

        """, (

            json.dumps(policy, default=str),

            user_id,

            json.dumps(
                generation_details,
                default=str
            ),

            payroll_run_id

        ))

        # =====================================
        # 9. RECORD AUDIT LOG
        # =====================================

        log_payroll_action(

            cur=cur,

            action=(

                "generate_payroll"

                if new_run

                else "regenerate_payroll"

            ),

            entity_type="payroll_run",

            entity_id=payroll_run_id,

            payroll_run_id=payroll_run_id,

            new_values=generation_details,

            remarks=(
                f"Payroll generated for {month_value}."
            )

        )

        commit()

    # =====================================
    # 10. DISPLAY GENERATION RESULT
    # =====================================

    flash(

        f"Payroll generated for "
        f"{generated_count} employee(s).",

        "success" if generated_count else "error"

    )

    if skipped_employees:

        flash(

            f"{len(skipped_employees)} employee(s) "
            "require salary or employment configuration.",

            "warning"

        )

    return redirect(url_for(

        "payroll_dashboard",

        month=month_value

    ), code=303)
PAYROLL_RECORD_FIELDS = (

    "employee_id",
    "employee_name",
    "department_name",
    "designation_name",
    "salary_structure_id",

    *SALARY_COMPONENT_FIELDS,

    "gross_salary",

    "calendar_days",
    "working_days",
    "calculation_days",
    "eligible_days",

    "present_days",
    "paid_leave_days",
    "unpaid_leave_days",
    "absent_days",
    "half_days",
    "holiday_days",
    "weekend_days",
    "missing_attendance_days",
    "late_arrival_count",

    "total_deduction_days",
    "payable_days",
    "daily_salary_rate",

    "joining_exit_proration",
    "unpaid_leave_deduction",
    "absence_deduction",
    "half_day_deduction",
    "late_arrival_deduction",

    "requires_review",
    "review_flags",
    "calculation_details",
    "salary_snapshot"

)


PAYROLL_JSON_FIELDS = (

    "review_flags",
    "calculation_details",
    "salary_snapshot"

)
def save_employee_payroll(
    cur,
    payroll_run_id,
    result
):

    columns = (
        "payroll_run_id",
        *PAYROLL_RECORD_FIELDS
    )

    values = [payroll_run_id]

    placeholders = ["%s"]

    for field in PAYROLL_RECORD_FIELDS:

        value = result[field]

        if field in PAYROLL_JSON_FIELDS:

            value = json.dumps(
                value,
                default=str
            )

            placeholders.append("%s::jsonb")

        else:

            placeholders.append("%s")

        values.append(value)

    update_columns = [

        field + " = EXCLUDED." + field

        for field in PAYROLL_RECORD_FIELDS

        if field != "employee_id"

    ]

    update_columns.extend([

        "verified_by = NULL",

        "verified_at = NULL",

        "updated_at = CURRENT_TIMESTAMP"

    ])

    query = (

        "INSERT INTO payroll_records ("

        + ", ".join(columns)

        + ") VALUES ("

        + ", ".join(placeholders)

        + ") "

        + "ON CONFLICT "

        + "(payroll_run_id, employee_id) "

        + "DO UPDATE SET "

        + ", ".join(update_columns)

        + " RETURNING payroll_record_id"

    )

    cur.execute(
        query,
        tuple(values)
    )

    return cur.fetchone()[0]

@app.route("/payroll")
@roles_required("admin", "hr")
def payroll_dashboard():

    today = date.today()

    month_value = request.args.get(

        "month",

        today.strftime("%Y-%m")

    )

    try:

        selected_month = date.fromisoformat(
            month_value + "-01"
        )

    except (ValueError, OverflowError):

        selected_month = today.replace(day=1)

        month_value = selected_month.strftime(
            "%Y-%m"
        )

    # Retrieve selected monthly payroll run.

    record = fetchone("""
        SELECT to_jsonb(r)

        FROM payroll_runs r

        WHERE payroll_month = %s

    """, (selected_month,))

    payroll_run = record[0] if record else None

    employees = []

    skipped_employees = []

    stats = {

        "total_employees": 0,

        "gross_salary": Decimal("0.00"),

        "total_earnings": Decimal("0.00"),

        "total_deductions": Decimal("0.00"),

        "net_salary": Decimal("0.00"),

        "requires_review": 0,

        "verified_employees": 0,

        "paid_employees": 0

    }

    if payroll_run:

        payroll_run_id = payroll_run[
            "payroll_run_id"
        ]

        rows = fetchall("""
            SELECT to_jsonb(pr)

            FROM payroll_records pr

            WHERE pr.payroll_run_id = %s

            ORDER BY
                pr.employee_name,
                pr.employee_id

        """, (payroll_run_id,))

        employees = [

            row[0] for row in rows

        ]

        stats["total_employees"] = len(
            employees
        )

        for employee in employees:

            for field in (

                "gross_salary",
                "total_earnings",
                "total_deductions",
                "net_salary"

            ):

                stats[field] += Decimal(
                    str(employee[field])
                )

            if employee["requires_review"]:

                stats["requires_review"] += 1

            elif employee["verified_at"]:

                stats["verified_employees"] += 1

            if employee["payment_status"] == "paid":

                stats["paid_employees"] += 1

        # Retrieve skipped employees.

        try:

            generation_details = json.loads(

                payroll_run.get("remarks") or "{}"

            )

            skipped_employees = (
                generation_details.get(
                    "skipped_employees",
                    []
                )
            )

        except (
            ValueError,
            TypeError,
            AttributeError
        ):

            skipped_employees = []

    return render_page(

        "payroll/dashboard.html",

        "payroll-dashboard",

        payroll_run=payroll_run,

        employees=employees,

        skipped_employees=skipped_employees,

        stats=stats,

        selected_month=month_value,

        current_month=today.strftime("%Y-%m"),

        is_admin=(
            g.current_user["role"] == "admin"
        )

    )
@app.route("/payroll/salary-structures")
@roles_required("admin", "hr")
def salary_structures_page():

    search = request.args.get(
        "q", ""
    ).strip()[:100].replace("\x00", "")

    department_id = request.args.get(
        "department_id", type=int
    )

    structure_filter = request.args.get(
        "structure", "all"
    )

    if structure_filter not in (
        "all", "configured", "not_configured"
    ):

        structure_filter = "all"

    today = date.today()

    query = """
        SELECT
            e.id,
            e.name,

            COALESCE(
                dep.department_name,
                'Not assigned'
            ),

            COALESCE(
                d.designation_name,
                'Not assigned'
            ),

            e.salary,

            ss.salary_structure_id,

            ss.gross_salary,

            ss.total_fixed_deductions,

            ss.effective_from,

            e.employment_status

        FROM employee e

        LEFT JOIN designation d
            ON d.designation_id = e.designation_id

        LEFT JOIN department dep
            ON dep.department_id = d.department_id

        LEFT JOIN LATERAL (

            SELECT *

            FROM salary_structures s

            WHERE s.employee_id = e.id

              AND s.effective_from <= %s

              AND (
                    s.effective_until IS NULL
                    OR s.effective_until >= %s
              )

              AND s.is_active = TRUE

            ORDER BY s.effective_from DESC

            LIMIT 1

        ) ss ON TRUE

        WHERE e.employment_status = 'active'
    """

    params = [today, today]

    if search:

        query += """
            AND (
                e.name ILIKE %s
                OR CAST(e.id AS TEXT) ILIKE %s
            )
        """

        params.extend([
            like_pattern(search),
            like_pattern(search)
        ])

    if department_id is not None:

        query += """
            AND dep.department_id = %s
        """

        params.append(department_id)

    if structure_filter == "configured":

        query += """
            AND ss.salary_structure_id IS NOT NULL
        """

    elif structure_filter == "not_configured":

        query += """
            AND ss.salary_structure_id IS NULL
        """

    query += """
        ORDER BY e.name, e.id
    """

    rows = fetchall(query, tuple(params))

    departments = fetchall("""
        SELECT
            department_id,
            department_name

        FROM department

        ORDER BY department_name
    """)

    stats = {

        "total": len(rows),

        "configured": sum(
            1 for row in rows
            if row[5] is not None
        ),

        "not_configured": sum(
            1 for row in rows
            if row[5] is None
        ),

        "gross_salary": sum(
            row[6] or Decimal("0.00")
            for row in rows
        )

    }

    return render_page(
        "payroll/salary_structures.html",
        "salary-structures",
        employees=rows,
        departments=departments,
        stats=stats,
        search=search,
        selected_department=department_id,
        structure_filter=structure_filter,
        is_admin=g.current_user["role"] == "admin"
    )

@app.route("/payroll/policy", methods=["GET", "POST"])
@roles_required("admin", "hr")
def payroll_policy_page():

    is_admin = g.current_user["role"] == "admin"

    # =====================================
    # UPDATE PAYROLL POLICY
    # =====================================

    if request.method == "POST":

        if not is_admin:
            return "Access denied.", 403

        policy_name = request.form.get(
            "policy_name", ""
        ).strip()

        calculation_basis = request.form.get(
            "calculation_basis", ""
        )

        working_days_raw = request.form.getlist(
            "working_days"
        )

        errors = []

        # Validate policy name

        if (
            not policy_name
            or len(policy_name) > 100
            or "\x00" in policy_name
        ):

            errors.append("Enter a valid policy name.")

        # Validate calculation basis

        if calculation_basis not in (
            "calendar_days",
            "working_days",
            "fixed_days"
        ):

            errors.append(
                "Select a valid calculation basis."
            )

        # Validate working days

        try:

            working_days = sorted(set(
                int(day) for day in working_days_raw
            ))

            if (
                not working_days
                or any(
                    day not in range(1, 8)
                    for day in working_days
                )
            ):

                raise ValueError

        except (ValueError, TypeError):

            working_days = []

            errors.append(
                "Select valid scheduled working days."
            )

        # Validate numeric settings

        try:

            fixed_days = Decimal(
                request.form.get("fixed_days", "30")
            )

            if (
                not fixed_days.is_finite()
                or fixed_days <= 0
                or fixed_days > 31
            ):

                raise ValueError

            fixed_days = fixed_days.quantize(
                Decimal("0.01")
            )

            if fixed_days <= 0:
                raise ValueError

        except (InvalidOperation, ValueError):

            errors.append(
                "Fixed days must be between 0.01 and 31."
            )

        try:

            late_arrival_limit = int(
                request.form.get(
                    "late_arrival_limit", "3"
                )
            )

            if not 1 <= late_arrival_limit <= 31:
                raise ValueError

        except (ValueError, TypeError):

            errors.append(
                "Late arrival limit must be between 1 and 31."
            )

        try:

            late_deduction_days = Decimal(
                request.form.get(
                    "late_deduction_days", "0.50"
                )
            )

            if (
                not late_deduction_days.is_finite()
                or late_deduction_days < 0
                or late_deduction_days > 1
            ):

                raise ValueError

            late_deduction_days = (
                late_deduction_days.quantize(
                    Decimal("0.01")
                )
            )

        except (InvalidOperation, ValueError):

            errors.append(
                "Late deduction days must be between 0 and 1."
            )

        if errors:

            for error in errors:
                flash(error, "error")

            return redirect(
                url_for("payroll_policy_page")
            )

        # Read checkbox settings

        def checked(name):

            return request.form.get(name) == "on"

        deduct_unpaid_leave = checked(
            "deduct_unpaid_leave"
        )

        deduct_confirmed_absence = checked(
            "deduct_confirmed_absence"
        )

        deduct_half_day = checked(
            "deduct_half_day"
        )

        prorate_new_joiners = checked(
            "prorate_new_joiners"
        )

        # Keep sensitive automatic deductions disabled
        # until their rules are verified.

        deduct_late_arrival = checked(
            "deduct_late_arrival"
        )

        deduct_missing_attendance = checked(
            "deduct_missing_attendance"
        )

        require_attendance_verification = True
        require_leave_verification = True

        # Update policy and record audit history

        with db_cursor() as cur:

            cur.execute("""
                SELECT to_jsonb(p)
                FROM payroll_policy p
                WHERE policy_id = 1
                FOR UPDATE
            """)

            old_record = cur.fetchone()

            if not old_record:

                cur.connection.rollback()

                return "Payroll policy not initialized.", 400

            old_policy = old_record[0]

            cur.execute("""
                UPDATE payroll_policy

                SET policy_name = %s,
                    calculation_basis = %s,
                    fixed_days = %s,
                    working_days = %s::smallint[],

                    deduct_unpaid_leave = %s,
                    deduct_confirmed_absence = %s,
                    deduct_half_day = %s,
                    deduct_late_arrival = %s,
                    deduct_missing_attendance = %s,

                    late_arrival_limit = %s,
                    late_deduction_days = %s,

                    prorate_new_joiners = %s,

                    require_attendance_verification = %s,
                    require_leave_verification = %s,
                    require_admin_approval = TRUE,

                    updated_by = %s,
                    updated_at = CURRENT_TIMESTAMP

                WHERE policy_id = 1

            """, (

                policy_name,
                calculation_basis,
                fixed_days,
                working_days,

                deduct_unpaid_leave,
                deduct_confirmed_absence,
                deduct_half_day,
                deduct_late_arrival,
                deduct_missing_attendance,

                late_arrival_limit,
                late_deduction_days,

                prorate_new_joiners,

                require_attendance_verification,
                require_leave_verification,

                g.current_user["user_id"]

            ))

            cur.execute("""
                SELECT to_jsonb(p)
                FROM payroll_policy p
                WHERE policy_id = 1
            """)

            new_policy = cur.fetchone()[0]

            log_payroll_action(
                cur=cur,
                action="update_payroll_policy",
                entity_type="payroll_policy",
                entity_id=1,
                previous_values=old_policy,
                new_values=new_policy,
                remarks="Payroll policy updated."
            )

            commit()

        flash(
            "Payroll policy updated successfully.",
            "success"
        )

        return redirect(
            url_for("payroll_policy_page"),
            code=303
        )

    # =====================================
    # DISPLAY PAYROLL POLICY
    # =====================================

    record = fetchone("""
        SELECT to_jsonb(p)
        FROM payroll_policy p
        WHERE policy_id = 1
    """)

    if not record:

        return "Payroll policy not initialized.", 400

    policy = record[0]

    return render_page(
        "payroll/policy.html",
        "payroll-policy",
        policy=policy,
        is_admin=is_admin
    )

@app.route(
    "/payroll/salary-structures/<int:employee_id>",
    methods=["GET", "POST"]
)
@roles_required("admin", "hr")
def employee_salary_structure(employee_id):

    is_admin = g.current_user["role"] == "admin"

    today = date.today()

    employee = fetchone("""
        SELECT
            e.id,
            e.name,
            e.salary,
            e.doj,
            e.employment_status,

            COALESCE(
                dep.department_name,
                'Not assigned'
            ),

            COALESCE(
                d.designation_name,
                'Not assigned'
            )

        FROM employee e

        LEFT JOIN designation d
            ON d.designation_id = e.designation_id

        LEFT JOIN department dep
            ON dep.department_id = d.department_id

        WHERE e.id = %s

    """, (employee_id,))

    if not employee:

        return "Employee not found.", 404

    # =====================================
    # CREATE OR REVISE SALARY STRUCTURE
    # =====================================

    if request.method == "POST":

        if not is_admin:

            return "Access denied.", 403

        if employee[4] != "active":

            return "Employee is not active.", 400

        errors = []

        amounts = {}

        # Validate all salary components

        for field in SALARY_COMPONENT_FIELDS:

            amount, error = parse_payroll_amount(

                request.form.get(field),

                field.replace("_", " ").title()

            )

            if error:

                errors.append(error)

            else:

                amounts[field] = amount

        # Validate effective date

        effective_from, date_error = parse_date(

            request.form.get("effective_from"),

            "Effective date"

        )

        if date_error:

            errors.append(date_error)

        elif effective_from < employee[3]:

            errors.append(
                "Effective date cannot be before "
                "the employee's joining date."
            )

        revision_reason = request.form.get(
            "revision_reason", ""
        ).strip()

        if (
            not revision_reason
            or len(revision_reason) > 500
            or "\x00" in revision_reason
        ):

            errors.append(
                "Enter a valid revision reason."
            )

        if not errors:

            gross_salary = sum(
                amounts[field]
                for field in SALARY_EARNING_FIELDS
            )

            fixed_deductions = sum(
                amounts[field]
                for field in SALARY_DEDUCTION_FIELDS
            )

            if gross_salary <= 0:

                errors.append(
                    "Gross salary must be greater than zero."
                )

            if fixed_deductions > gross_salary:

                errors.append(
                    "Fixed deductions cannot exceed gross salary."
                )

        if errors:

            for error in errors:

                flash(error, "error")

            return redirect(url_for(
                "employee_salary_structure",
                employee_id=employee_id
            ))

        try:

            with db_cursor() as cur:

                # Serialize salary revisions and payroll operations
                # using the employee record.

                cur.execute("""
                    SELECT id, doj, employment_status
                    FROM employee
                    WHERE id = %s
                    FOR UPDATE
                """, (employee_id,))

                locked_employee = cur.fetchone()

                if (
                    not locked_employee
                    or locked_employee[2] != "active"
                    or effective_from < locked_employee[1]
                ):

                    cur.connection.rollback()

                    return "Employee details have changed.", 400

                # Prevent revisions affecting finalized payroll

                cur.execute("""
                    SELECT 1

                    FROM payroll_records pr

                    JOIN payroll_runs r
                        ON r.payroll_run_id = pr.payroll_run_id

                    WHERE pr.employee_id = %s

                      AND r.status IN ('approved', 'paid')

                      AND r.period_end >= %s

                    LIMIT 1

                """, (
                    employee_id,
                    effective_from
                ))

                if cur.fetchone():

                    cur.connection.rollback()

                    flash(
                        "This effective date affects finalized "
                        "payroll. Choose a later date.",
                        "error"
                    )

                    return redirect(url_for(
                        "employee_salary_structure",
                        employee_id=employee_id
                    ))

                # Retrieve latest salary revision

                cur.execute("""
                    SELECT
                        s.salary_structure_id,
                        s.effective_from,
                        s.effective_until,
                        to_jsonb(s)

                    FROM salary_structures s

                    WHERE s.employee_id = %s

                    ORDER BY s.effective_from DESC

                    LIMIT 1

                    FOR UPDATE OF s

                """, (employee_id,))

                previous = cur.fetchone()

                if previous:

                    if effective_from <= previous[1]:

                        cur.connection.rollback()

                        flash(
                            "New effective date must be after "
                            "the latest salary revision date.",
                            "error"
                        )

                        return redirect(url_for(
                            "employee_salary_structure",
                            employee_id=employee_id
                        ))

                    # Close previous salary period

                    if (
                        previous[2] is None
                        or previous[2] >= effective_from
                    ):

                        cur.execute("""
                            UPDATE salary_structures

                            SET effective_until = %s,
                                updated_by = %s,
                                updated_at = CURRENT_TIMESTAMP

                            WHERE salary_structure_id = %s

                        """, (

                            effective_from - timedelta(days=1),

                            g.current_user["user_id"],

                            previous[0]

                        ))

                # Insert new salary structure

                columns = (
                    "employee_id",
                    *SALARY_COMPONENT_FIELDS,
                    "effective_from",
                    "revision_reason",
                    "created_by",
                    "updated_by"
                )

                values = (

                    employee_id,

                    *[
                        amounts[field]
                        for field in SALARY_COMPONENT_FIELDS
                    ],

                    effective_from,

                    revision_reason,

                    g.current_user["user_id"],

                    g.current_user["user_id"]

                )

                placeholders = ", ".join(
                    ["%s"] * len(columns)
                )

                cur.execute(

                    "INSERT INTO salary_structures ("
                    + ", ".join(columns)
                    + ") VALUES ("
                    + placeholders
                    + ") RETURNING salary_structure_id",

                    values

                )

                structure_id = cur.fetchone()[0]

                # Retrieve salary snapshot

                cur.execute("""
                    SELECT to_jsonb(s)

                    FROM salary_structures s

                    WHERE salary_structure_id = %s

                """, (structure_id,))

                new_structure = cur.fetchone()[0]

                # Save audit history

                log_payroll_action(

                    cur=cur,

                    action=(
                        "revise_salary_structure"
                        if previous
                        else "create_salary_structure"
                    ),

                    entity_type="salary_structure",

                    entity_id=structure_id,

                    employee_id=employee_id,

                    previous_values=(
                        previous[3]
                        if previous else None
                    ),

                    new_values=new_structure,

                    remarks=revision_reason

                )

                commit()

            flash(
                "Salary structure saved successfully.",
                "success"
            )

        except IntegrityError:

            flash(
                "Salary revision conflicts with an "
                "existing salary period.",
                "error"
            )

        return redirect(url_for(

            "employee_salary_structure",

            employee_id=employee_id

        ), code=303)

    # =====================================
    # DISPLAY CURRENT SALARY AND HISTORY
    # =====================================

    history_rows = fetchall("""
        SELECT to_jsonb(s)

        FROM salary_structures s

        WHERE s.employee_id = %s

        ORDER BY s.effective_from DESC

    """, (employee_id,))

    salary_history = [
        row[0] for row in history_rows
    ]

    latest_structure = (
        salary_history[0]
        if salary_history else {}
    )

    current_row = fetchone("""
        SELECT to_jsonb(s)

        FROM salary_structures s

        WHERE s.employee_id = %s

          AND s.effective_from <= %s

          AND (
                s.effective_until IS NULL
                OR s.effective_until >= %s
          )

          AND s.is_active = TRUE

        LIMIT 1

    """, (
        employee_id,
        today,
        today
    ))

    current_structure = (
        current_row[0]
        if current_row else None
    )

    return render_page(

        "payroll/employee_salary.html",

        "salary-structures",

        employee=employee,

        salary_history=salary_history,

        latest_structure=latest_structure,

        current_structure=current_structure,

        earning_fields=SALARY_EARNING_FIELDS,

        deduction_fields=SALARY_DEDUCTION_FIELDS,

        current_date=today,

        is_admin=is_admin

    )
@app.route("/reports")
@roles_required("admin", "hr")
def reports_page():

    employees = fetchall("""
        SELECT
            e.id,
            e.name,
            d.department_id

        FROM employee e

        LEFT JOIN designation d
            ON e.designation_id = d.designation_id

        ORDER BY e.name, e.id
    """)

    departments = fetchall("""
        SELECT
            department_id,
            department_name

        FROM department

        ORDER BY department_name
    """)

    return render_page(
        "reports/index.html",
        "reports",
        employees=employees,
        departments=departments,
        current_date=date.today()
    )
@app.route("/reports/attendance/download")
@roles_required("admin", "hr")
def download_attendance_report():

    # Retrieve organization attendance policy

    policy = fetchone("""
        SELECT
            (CURRENT_TIMESTAMP AT TIME ZONE timezone)::date,
            timezone,
            work_start_time,
            grace_period_minutes

        FROM attendance_policy

        WHERE policy_id = 1
    """)

    if not policy:
        return "Attendance policy is not configured.", 400

    today, timezone, work_start_time, grace_minutes = policy

    # Retrieve report filters

    file_format = request.args.get("format", "xlsx")

    period = request.args.get("period", "monthly")

    employee_id = request.args.get("employee_id", type=int)

    department_id = request.args.get("department_id", type=int)

    attendance_status = request.args.get("status", "all")

    if file_format not in ("xlsx", "csv"):
        return "Invalid report format.", 400

    if period not in ("daily", "weekly", "monthly", "custom"):
        return "Invalid report period.", 400

    # Determine the date range

    try:

        selected_date = date.fromisoformat(
            request.args.get("from_date", today.isoformat())
        )

        if period == "daily":

            start_date = selected_date
            end_date = selected_date

        elif period == "weekly":

            start_date = selected_date - timedelta(
                days=selected_date.weekday()
            )

            end_date = start_date + timedelta(days=6)

        elif period == "monthly":

            start_date = selected_date.replace(day=1)

            last_day = calendar.monthrange(
                selected_date.year,
                selected_date.month
            )[1]

            end_date = selected_date.replace(day=last_day)

        else:

            start_date = selected_date

            end_date = date.fromisoformat(
                request.args.get("to_date", today.isoformat())
            )

    except (ValueError, OverflowError):

        return "Invalid report date.", 400

    end_date = min(end_date, today)

    if start_date > end_date:

        return "Invalid date range.", 400

    if (end_date - start_date).days > 365:

        return "Select a report period of up to 366 days.", 400

    # Attendance report query

    query = """
        SELECT
            e.id,
            e.name,

            COALESCE(dep.department_name, 'Not assigned'),

            COALESCE(d.designation_name, 'Not assigned'),

            COALESCE((
                SELECT STRING_AGG(
                    DISTINCT m.name, ', '
                    ORDER BY m.name
                )

                FROM manager_team mt

                JOIN employee m
                    ON m.id = mt.manager_employee_id

                WHERE mt.employee_id = e.id
                  AND m.employment_status = 'active'

            ), 'Not assigned'),

            a.attendance_date,

            TO_CHAR(
                a.check_in AT TIME ZONE %s,
                'HH24:MI'
            ),

            TO_CHAR(
                a.check_out AT TIME ZONE %s,
                'HH24:MI'
            ),

            CASE

                WHEN a.check_in IS NOT NULL
                 AND a.check_out IS NOT NULL

                THEN ROUND(
                    (
                        EXTRACT(
                            EPOCH FROM
                            (a.check_out - a.check_in)
                        ) / 3600
                    )::numeric,
                    2
                )

                WHEN a.status = 'absent' THEN 0

                ELSE NULL

            END,

            a.status,

            CASE

                WHEN a.check_in IS NOT NULL

                AND (
                    a.check_in AT TIME ZONE %s
                ) > (
                    a.attendance_date
                    + %s::time
                    + %s * INTERVAL '1 minute'
                )

                THEN 'Yes'

                ELSE 'No'

            END,

            CASE
                WHEN a.is_auto_checkout THEN 'Yes'
                ELSE 'No'
            END,

            CASE
                WHEN a.needs_regularization THEN 'Yes'
                ELSE 'No'
            END,

            CASE
                WHEN a.is_locked THEN 'Yes'
                ELSE 'No'
            END

        FROM attendance a

        JOIN employee e
            ON e.id = a.employee_id

        LEFT JOIN designation d
            ON d.designation_id = e.designation_id

        LEFT JOIN department dep
            ON dep.department_id = d.department_id

        WHERE a.attendance_date BETWEEN %s AND %s
    """

    params = [
        timezone,
        timezone,
        timezone,
        work_start_time,
        grace_minutes,
        start_date,
        end_date
    ]

    # Individual employee filter

    if employee_id is not None:

        query += " AND e.id = %s"

        params.append(employee_id)

    # Department filter

    if department_id is not None:

        query += " AND dep.department_id = %s"

        params.append(department_id)

    # Attendance status filter

    if attendance_status != "all":

        query += " AND a.status = %s"

        params.append(attendance_status)

    query += """
        ORDER BY a.attendance_date, e.name, e.id
    """

    rows = fetchall(query, tuple(params))

    # Excel / CSV column headers

    headers = [
        "Employee ID",
        "Employee Name",
        "Department",
        "Designation",
        "Reporting Manager",
        "Attendance Date",
        "Check In",
        "Check Out",
        "Working Hours",
        "Attendance Status",
        "Late Arrival",
        "Auto Checkout",
        "Needs Regularization",
        "Attendance Locked"
    ]

    filename = (
        f"Attendance_Report_"
        f"{start_date.isoformat()}_"
        f"{end_date.isoformat()}"
    )

    return export_report(
        filename=filename,
        sheet_name="Attendance",
        headers=headers,
        rows=rows,
        file_format=file_format
    )

@app.route("/reports/timesheet/download")
@roles_required("admin", "hr")
def download_timesheet_report():

    today = date.today()

    # Retrieve filters

    file_format = request.args.get("format", "xlsx")

    period = request.args.get("period", "weekly")

    employee_id = request.args.get(
        "employee_id", type=int
    )

    department_id = request.args.get(
        "department_id", type=int
    )

    approval_status = request.args.get("status", "all")

    approval_type = request.args.get(
        "approval_type",
        "daily" if period == "daily" else "weekly"
    )

    # Validate filters

    if file_format not in ("xlsx", "csv"):
        return "Invalid report format.", 400

    if period not in (
        "daily", "weekly", "monthly", "custom"
    ):
        return "Invalid report period.", 400

    if approval_type not in ("daily", "weekly"):
        return "Invalid approval type.", 400

    if approval_status not in (
        "all", "draft", "submitted",
        "approved", "rejected"
    ):
        return "Invalid approval status.", 400

    # Determine date range

    try:

        selected_date = date.fromisoformat(
            request.args.get(
                "from_date",
                today.isoformat()
            )
        )

        if period == "daily":

            start_date = selected_date
            end_date = selected_date

        elif period == "weekly":

            start_date = selected_date - timedelta(
                days=selected_date.weekday()
            )

            end_date = start_date + timedelta(days=6)

        elif period == "monthly":

            start_date = selected_date.replace(day=1)

            last_day = calendar.monthrange(
                selected_date.year,
                selected_date.month
            )[1]

            end_date = selected_date.replace(
                day=last_day
            )

        else:

            start_date = selected_date

            end_date = date.fromisoformat(
                request.args.get(
                    "to_date",
                    today.isoformat()
                )
            )

    except (ValueError, OverflowError):

        return "Invalid report date.", 400

    end_date = min(end_date, today)

    if start_date > end_date:

        return "Invalid date range.", 400

    if (end_date - start_date).days > 365:

        return "Select a period of up to 366 days.", 400

    # Daily approval status expression

    daily_status_sql = """
        COALESCE(dr.status, 'draft')
    """

    # Retrieve timesheet entries

    query = """
        SELECT

            e.id,
            e.name,

            COALESCE(
                dep.department_name,
                'Not assigned'
            ),

            COALESCE(
                d.designation_name,
                'Not assigned'
            ),

            COALESCE((

                SELECT STRING_AGG(
                    DISTINCT m.name, ', '
                    ORDER BY m.name
                )

                FROM manager_team mt

                JOIN employee m
                    ON m.id = mt.manager_employee_id

                WHERE mt.employee_id = e.id
                  AND m.employment_status = 'active'

            ), 'Not assigned'),

            t.week_start,

            te.work_date,

            te.activity_type,

            COALESCE(
                p.pname,
                'Internal Activity'
            ),

            te.task_description,

            te.work_minutes,

            ROUND(
                te.work_minutes::numeric / 60,
                2
            ),

            COALESCE(dr.status, 'draft'),

            COALESCE(du.username, ''),

            dr.reviewed_at,

            COALESCE(dr.review_remarks, ''),

            t.status,

            COALESCE(wu.username, ''),

            t.reviewed_at,

            COALESCE(t.review_remarks, '')

        FROM timesheet_entries te

        JOIN timesheets t
            ON t.timesheet_id = te.timesheet_id

        JOIN employee e
            ON e.id = t.employee_id

        LEFT JOIN designation d
            ON d.designation_id = e.designation_id

        LEFT JOIN department dep
            ON dep.department_id = d.department_id

        LEFT JOIN project p
            ON p.pid = te.project_id

        LEFT JOIN timesheet_daily_reviews dr
            ON dr.timesheet_id = t.timesheet_id
            AND dr.work_date = te.work_date

        LEFT JOIN users du
            ON du.user_id = dr.reviewed_by

        LEFT JOIN users wu
            ON wu.user_id = t.reviewed_by

        WHERE te.work_date BETWEEN %s AND %s
    """

    params = [start_date, end_date]

    # Employee filter

    if employee_id is not None:

        query += " AND e.id = %s"

        params.append(employee_id)

    # Department filter

    if department_id is not None:

        query += " AND dep.department_id = %s"

        params.append(department_id)

    # Approval status filter

    if approval_status != "all":

        if approval_type == "daily":

            query += (
                " AND " + daily_status_sql + " = %s"
            )

        else:

            query += " AND t.status = %s"

        params.append(approval_status)

    query += """
        ORDER BY
            e.name,
            te.work_date,
            te.entry_id
    """

    rows = fetchall(query, tuple(params))

    # Report columns

    headers = [

        "Employee ID",
        "Employee Name",
        "Department",
        "Designation",
        "Reporting Manager",

        "Week Starting",
        "Work Date",
        "Activity Type",
        "Project",
        "Task Description",

        "Logged Minutes",
        "Logged Hours",

        "Daily Approval Status",
        "Daily Reviewed By",
        "Daily Reviewed At",
        "Daily Reviewer Remarks",

        "Weekly Approval Status",
        "Weekly Reviewed By",
        "Weekly Reviewed At",
        "Weekly Reviewer Remarks"

    ]

    filename = (
        f"Timesheet_Report_"
        f"{start_date.isoformat()}_"
        f"{end_date.isoformat()}"
    )

    return export_report(
        filename=filename,
        sheet_name="Timesheets",
        headers=headers,
        rows=rows,
        file_format=file_format
    )

@app.route(
    "/attendance/confirm-absence/<int:employee_id>",
    methods=["POST"]
)
@roles_required("admin", "hr")
def confirm_missing_absence(employee_id):

    date_value = request.form.get("attendance_date", "")
    reason = request.form.get("reason", "").strip()

    redirect_url = url_for("hr_attendance", date=date_value)

    try:

        attendance_date = date.fromisoformat(date_value)

        if not reason or len(reason) > 500:
            raise ValueError("Enter a valid reason.")

        if employee_id == g.current_user["employee_id"]:
            raise ValueError("You cannot confirm your own absence.")

        with db_cursor() as cur:

            # Validate date and working schedule.

            cur.execute("""
                SELECT
                    (CURRENT_TIMESTAMP AT TIME ZONE a.timezone)::date,
                    p.working_days
                FROM attendance_policy a
                CROSS JOIN payroll_policy p
                WHERE a.policy_id = 1
                  AND p.policy_id = 1
            """)

            policy = cur.fetchone()

            if not policy:
                raise ValueError("Configure attendance and payroll policies.")

            if attendance_date >= policy[0]:
                raise ValueError(
                    "Only completed attendance days can be confirmed."
                )

            if attendance_date.isoweekday() not in policy[1]:
                raise ValueError("This is a non-working day.")

            # Validate employee.

            cur.execute("""
                SELECT id
                FROM employee
                WHERE id = %s
                  AND employment_status = 'active'
                  AND doj <= %s
                  AND (exit_date IS NULL OR exit_date >= %s)
                FOR UPDATE
            """, (employee_id, attendance_date, attendance_date))

            if not cur.fetchone():
                raise ValueError("Employee is not eligible.")

            # Check public holiday.

            cur.execute("""
                SELECT 1
                FROM public_holidays
                WHERE holiday_date = %s
                  AND is_active = TRUE
            """, (attendance_date,))

            if cur.fetchone():
                raise ValueError("Selected date is a public holiday.")

            # Check existing leave requests.

            cur.execute("""
                SELECT 1
                FROM leave_requests
                WHERE employee_id = %s
                  AND %s BETWEEN start_date AND end_date
                  AND status IN ('approved', 'pending')
            """, (employee_id, attendance_date))

            if cur.fetchone():
                raise ValueError("Resolve the overlapping leave request first.")

            # Create confirmed absence only if attendance is missing.

            cur.execute("""
                INSERT INTO attendance (
                    employee_id,
                    attendance_date,
                    status,
                    recorded_by,
                    is_locked,
                    absence_from_missing,
                    needs_regularization,
                    is_auto_checkout
                )
                SELECT %s, %s, 'absent', %s,
                       TRUE, TRUE, FALSE, FALSE
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM attendance
                    WHERE employee_id = %s
                      AND attendance_date = %s
                )
                ON CONFLICT DO NOTHING
                RETURNING attendance_id, to_jsonb(attendance)::text
            """, (
                employee_id,
                attendance_date,
                g.current_user["user_id"],
                employee_id,
                attendance_date
            ))

            record = cur.fetchone()

            if not record:
                raise ValueError("Attendance record already exists.")

            # Save correction history.

            cur.execute("""
                INSERT INTO attendance_correction_history (
                    attendance_id,
                    corrected_by,
                    previous_record,
                    new_record,
                    reason
                )
                VALUES (%s, %s, '{}'::jsonb, %s::jsonb, %s)
            """, (
                record[0],
                g.current_user["user_id"],
                record[1],
                reason
            ))

            commit()

        flash("Missing attendance confirmed as absence.", "success")

    except ValueError as error:

        flash(str(error), "error")

    return redirect(redirect_url, code=303)

@app.route(
    "/attendance/regularize/<int:employee_id>",
    methods=["POST"]
)
@roles_required("admin", "hr")
def regularize_attendance(employee_id):

    date_value = request.form.get("attendance_date", "")
    reason = request.form.get("reason", "").strip()

    redirect_url = url_for("hr_attendance", date=date_value)

    try:

        attendance_date = date.fromisoformat(date_value)

        check_in = datetime.strptime(
            request.form.get("check_in", ""), "%H:%M"
        ).time()

        check_out = datetime.strptime(
            request.form.get("check_out", ""), "%H:%M"
        ).time()

        if check_out <= check_in:
            raise ValueError("Checkout must be after check-in.")

        if not reason or len(reason) > 500:
            raise ValueError("Enter a valid correction reason.")

        if employee_id == g.current_user["employee_id"]:
            raise ValueError("You cannot correct your own attendance.")

        with db_cursor() as cur:

            cur.execute("""
                SELECT
                    (CURRENT_TIMESTAMP AT TIME ZONE timezone)::date,
                    timezone,
                    full_day_minutes,
                    half_day_minutes
                FROM attendance_policy
                WHERE policy_id = 1
            """)

            policy = cur.fetchone()

            if not policy:
                raise ValueError("Attendance policy not configured.")

            if attendance_date >= policy[0]:
                raise ValueError("Select a completed attendance date.")

            cur.execute("""
                SELECT id
                FROM employee
                WHERE id = %s
                  AND doj <= %s
                  AND (exit_date IS NULL OR exit_date >= %s)
                  AND employment_status = 'active'
                FOR UPDATE
            """, (employee_id, attendance_date, attendance_date))

            if not cur.fetchone():
                raise ValueError("Employee is not eligible.")

            cur.execute("""
                SELECT 1
                FROM leave_requests
                WHERE employee_id = %s
                  AND %s BETWEEN start_date AND end_date
                  AND status IN ('approved', 'pending')
            """, (employee_id, attendance_date))

            if cur.fetchone():
                raise ValueError("Resolve the overlapping leave first.")

            cur.execute("""
                SELECT
                    attendance_id,
                    is_locked,
                    to_jsonb(a)::text
                FROM attendance a
                WHERE employee_id = %s
                  AND attendance_date = %s
                FOR UPDATE
            """, (employee_id, attendance_date))

            existing = cur.fetchone()

            if existing and existing[1]:
                raise ValueError("Attendance is already locked.")

            start = datetime.combine(attendance_date, check_in)
            end = datetime.combine(attendance_date, check_out)

            minutes = (end - start).total_seconds() / 60

            if minutes >= policy[2]:
                status = "present"

            elif minutes >= policy[3]:
                status = "half_day"

            else:
                raise ValueError(
                    "Working duration is below half-day requirements."
                )

            cur.execute("""
                INSERT INTO attendance (
                    employee_id,
                    attendance_date,
                    check_in,
                    check_out,
                    status,
                    recorded_by,
                    is_locked,
                    needs_regularization,
                    is_auto_checkout,
                    absence_from_missing
                )
                VALUES (
                    %s, %s,
                    %s::timestamp AT TIME ZONE %s,
                    %s::timestamp AT TIME ZONE %s,
                    %s, %s,
                    TRUE, FALSE, FALSE, FALSE
                )
                ON CONFLICT (employee_id, attendance_date)
                DO UPDATE SET
                    check_in = EXCLUDED.check_in,
                    check_out = EXCLUDED.check_out,
                    status = EXCLUDED.status,
                    is_locked = TRUE,
                    needs_regularization = FALSE,
                    is_auto_checkout = FALSE,
                    absence_from_missing = FALSE,
                    updated_at = CURRENT_TIMESTAMP
                WHERE attendance.is_locked = FALSE
                RETURNING attendance_id,
                          to_jsonb(attendance)::text
            """, (
                employee_id,
                attendance_date,
                start,
                policy[1],
                end,
                policy[1],
                status,
                g.current_user["user_id"]
            ))

            updated = cur.fetchone()

            if not updated:
                raise ValueError("Attendance could not be corrected.")

            cur.execute("""
                INSERT INTO attendance_correction_history (
                    attendance_id,
                    corrected_by,
                    previous_record,
                    new_record,
                    reason
                )
                VALUES (%s, %s, %s::jsonb, %s::jsonb, %s)
            """, (
                updated[0],
                g.current_user["user_id"],
                existing[2] if existing else "{}",
                updated[1],
                reason
            ))

            commit()

        flash("Attendance regularized successfully.", "success")

    except ValueError as error:

        flash(str(error), "error")

    return redirect(redirect_url, code=303)
@app.route("/my-attendance-requests", methods=["GET", "POST"])
@roles_required("employee", "manager")
def my_attendance_requests():

    employee_id = g.current_user["employee_id"]

    if request.method == "POST":

        try:

            attendance_date = date.fromisoformat(
                request.form.get("attendance_date", "")
            )

            check_in = datetime.strptime(
                request.form.get("check_in", ""), "%H:%M"
            ).time()

            check_out = datetime.strptime(
                request.form.get("check_out", ""), "%H:%M"
            ).time()

            reason = request.form.get("reason", "").strip()

            if not reason or len(reason) > 500:
                raise ValueError("Enter a valid reason.")

            if check_out <= check_in:
                raise ValueError("Checkout must be after check-in.")

            with db_cursor() as cur:

                cur.execute("""
                    SELECT
                        (CURRENT_TIMESTAMP AT TIME ZONE timezone)::date
                    FROM attendance_policy
                    WHERE policy_id = 1
                """)

                policy = cur.fetchone()

                if not policy:
                    raise ValueError("Attendance policy not configured.")

                if attendance_date >= policy[0]:
                    raise ValueError("Select a previous attendance date.")

                cur.execute("""
                    SELECT id
                    FROM employee
                    WHERE id = %s
                      AND employment_status = 'active'
                      AND doj <= %s
                      AND (exit_date IS NULL OR exit_date >= %s)
                    FOR UPDATE
                """, (
                    employee_id,
                    attendance_date,
                    attendance_date
                ))

                if not cur.fetchone():
                    raise ValueError("Invalid employment date.")

                cur.execute("""
                    SELECT is_locked
                    FROM attendance
                    WHERE employee_id = %s
                      AND attendance_date = %s
                """, (employee_id, attendance_date))

                attendance = cur.fetchone()

                if attendance and attendance[0]:
                    raise ValueError(
                        "Attendance is locked. Contact HR."
                    )

                cur.execute("""
                    SELECT 1
                    FROM payroll_runs
                    WHERE %s BETWEEN period_start AND period_end
                      AND status IN ('submitted', 'approved', 'paid')
                """, (attendance_date,))

                if cur.fetchone():
                    raise ValueError(
                        "Payroll is already submitted or finalized."
                    )

                cur.execute("""
                    INSERT INTO attendance_regularization_requests (
                        employee_id,
                        attendance_date,
                        requested_check_in,
                        requested_check_out,
                        reason
                    )
                    VALUES (%s, %s, %s, %s, %s)
                """, (
                    employee_id,
                    attendance_date,
                    check_in,
                    check_out,
                    reason
                ))

                commit()

            flash(
                "Attendance regularization request submitted.",
                "success"
            )

        except ValueError as error:

            flash(str(error), "error")

        except IntegrityError:

            flash(
                "A pending request already exists for this date.",
                "error"
            )

        return redirect(
            url_for("my_attendance_requests"),
            code=303
        )

    requests = fetchall("""
        SELECT
            request_id,
            attendance_date,
            requested_check_in,
            requested_check_out,
            reason,
            status,
            review_remarks,
            created_at
        FROM attendance_regularization_requests
        WHERE employee_id = %s
        ORDER BY created_at DESC
    """, (employee_id,))

    return render_page(
        "employee/attendance_requests.html",
        "attendance-requests",
        requests=requests
    )
@app.route("/hr/attendance")
@roles_required("admin", "hr")
def hr_attendance():

    from datetime import date

    # Retrieve organization date and attendance policy
    policy = fetchone(
        """
        SELECT
            (CURRENT_TIMESTAMP AT TIME ZONE timezone)::date,
            timezone,
            work_start_time,
            grace_period_minutes
        FROM attendance_policy
        WHERE policy_id = 1
        """
    )

    if policy is None:

        flash("Configure attendance policy first.", "error")

        return redirect(url_for("attendance_policy"))

    current_date = policy[0]
    organization_timezone = policy[1]

    # Date filter
    selected_date = current_date

    date_value = request.args.get("date")

    if date_value:

        try:

            selected_date = date.fromisoformat(date_value)

        except ValueError:

            flash("Invalid attendance date.", "error")

            return redirect(url_for("hr_attendance"))

    if selected_date > current_date:

        flash("Attendance date cannot be in the future.", "error")

        return redirect(url_for("hr_attendance"))
    # Automatically close previous missed checkouts

    with db_cursor() as cur:

        cur.execute("""
            UPDATE attendance a

            SET check_out = GREATEST(
                    a.check_in,
                    (
                        a.attendance_date + p.work_end_time
                    ) AT TIME ZONE p.timezone
                ),

                is_auto_checkout = TRUE,
                needs_regularization = TRUE,
                updated_at = CURRENT_TIMESTAMP

            FROM attendance_policy p

            WHERE p.policy_id = 1

              AND a.attendance_date <
                  (CURRENT_TIMESTAMP AT TIME ZONE p.timezone)::date

              AND a.check_in IS NOT NULL

              AND a.check_out IS NULL

              AND a.is_locked = FALSE

              AND a.status IN ('present', 'half_day')

        """)

        commit()
    # Retrieve attendance records
    attendance_rows = fetchall(
        """
        SELECT
            e.id,
            e.name,
            COALESCE(dep.department_name, 'Not assigned'),

            TO_CHAR(
                a.check_in AT TIME ZONE %s,
                'HH24:MI'
            ),

            TO_CHAR(
                a.check_out AT TIME ZONE %s,
                'HH24:MI'
            ),

            COALESCE(a.status, 'not_recorded'),

            CASE
                WHEN a.check_in IS NOT NULL
                 AND a.check_out IS NOT NULL
                THEN FLOOR(
                    EXTRACT(
                        EPOCH FROM (a.check_out - a.check_in)
                    ) / 60
                )::INTEGER
                ELSE NULL
            END,

            CASE
                WHEN a.check_in IS NOT NULL
                THEN (
                    a.check_in AT TIME ZONE %s
                ) > (
                    a.attendance_date
                    + %s::time
                    + %s * INTERVAL '1 minute'
                )
                ELSE FALSE
            END,

        a.attendance_id,
COALESCE(a.is_locked, FALSE),
COALESCE(a.is_auto_checkout, FALSE),
COALESCE(a.needs_regularization, FALSE)

        FROM employee e

        LEFT JOIN designation d
            ON e.designation_id = d.designation_id

        LEFT JOIN department dep
            ON d.department_id = dep.department_id

        LEFT JOIN attendance a
            ON e.id = a.employee_id
            AND a.attendance_date = %s

        WHERE a.attendance_id IS NOT NULL

           OR (
                e.employment_status = 'active'
                AND e.doj <= %s
               
           )

        ORDER BY e.name, e.id
        """,
        (
            organization_timezone,
            organization_timezone,
            organization_timezone,
            policy[2],
            policy[3],
            selected_date,
selected_date
        )
    )

    # Attendance statistics
    attendance_stats = {
        "total": len(attendance_rows),

        "present": sum(
            1 for row in attendance_rows
            if row[5] == "present"
        ),

        "absent": sum(
            1 for row in attendance_rows
            if row[5] == "absent"
        ),

        "half_day": sum(
            1 for row in attendance_rows
            if row[5] == "half_day"
        ),

        "late": sum(
            1 for row in attendance_rows
            if row[7]
        ),

        "not_recorded": sum(
            1 for row in attendance_rows
            if row[5] == "not_recorded"
        )
    }

    return render_page(
        "hr/attendance.html",
        "attendance",
        attendance_rows=attendance_rows,
        attendance_stats=attendance_stats,
        selected_date=selected_date,
        current_date=current_date
    )

@app.route("/employee/change-password", methods=["GET", "POST"])
@roles_required("employee","manager")
@limiter.limit("5 per minute", methods=["POST"])
def employee_change_password():

    errors = []

    user_id = g.current_user["user_id"]

    if request.method == "POST":

        current_password = request.form.get(
            "current_password", ""
        )

        new_password = request.form.get(
            "new_password", ""
        )

        confirm_password = request.form.get(
            "confirm_password", ""
        )

        # Retrieve the authenticated employee's account

        user = fetchone(
            """
            SELECT u.password_hash
            FROM users u
            JOIN employee e ON u.employee_id = e.id
            WHERE u.user_id = %s
              AND u.role IN ('employee','manager')
              AND u.is_active = TRUE
              AND e.employment_status = 'active'
            """,
            (user_id,)
        )

        if not user:

            session.clear()

            return redirect(url_for("login"))

        # Validate current password

        if not check_password_hash(
            user[0], current_password
        ):

            errors.append("Current password is incorrect.")

        # Validate new password

        if len(new_password) < 8:

            errors.append(
                "Password must contain at least 8 characters."
            )

        if len(new_password) > 128:

            errors.append(
                "Password cannot exceed 128 characters."
            )

        if new_password != confirm_password:

            errors.append("Passwords do not match.")

        if new_password == current_password:

            errors.append(
                "New password must be different from the current password."
            )

        # Update password

        if not errors:

            new_password_hash = generate_password_hash(
                new_password
            )

            with db_cursor() as cur:

                cur.execute(
                    """
                    UPDATE users
                    SET password_hash = %s,
                        must_change_password = FALSE,session_version=session_version+1
                    WHERE user_id = %s
                      AND password_hash = %s
                      AND role IN ('employee','manager')
                      AND is_active = TRUE
                      AND EXISTS (
                          SELECT 1
                          FROM employee e
                          WHERE e.id = users.employee_id
                            AND e.employment_status = 'active'
                      )
                    """,
                    (
                        new_password_hash,
                        user_id,
                        user[0]
                    )
                )

                updated = cur.rowcount

                commit()

            session.clear()

            if updated == 1:

                flash(
                    "Password changed successfully. Please log in again.",
                    "success"
                )

            return redirect(url_for("login"))

    # Compulsory password change after activation or reset

    if g.current_user["must_change_password"]:

        return render_template(
            "employee/change_password.html",
            errors=errors
        )

    # Normal password change inside Employee workspace

    return render_page(
        "employee/password_settings.html",
        "change-password",
        errors=errors
    )
@app.route("/employee/dashboard")
@roles_required("employee")
def employee_dashboard():

    employee_id = g.current_user["employee_id"]

    employee = fetchone(
        """
        SELECT
            e.id,
            e.name,
            e.email,
            e.doj,
            COALESCE(dep.department_name, 'Not assigned'),
            COALESCE(d.designation_name, 'Not assigned')

        FROM employee e

        LEFT JOIN designation d
            ON e.designation_id = d.designation_id

        LEFT JOIN department dep
            ON d.department_id = dep.department_id

        WHERE e.id = %s
          AND e.employment_status = 'active'
        """,
        (employee_id,)
    )

    if not employee:

        session.clear()

        return redirect(url_for("login"))

    return render_page(
        "employee/dashboard.html",
        "dashboard",
        employee=employee
    )
@app.route("/admin/user-accounts")
@roles_required("admin")
def user_accounts():

    accounts = fetchall(
        """
        SELECT
            u.user_id,
            e.id,
            e.name,
            u.username,
            u.email,
            u.is_active,
            u.must_change_password,
            e.employment_status,u.role

        FROM users u

        JOIN employee e
            ON u.employee_id = e.id

        WHERE u.role IN ('employee', 'manager')

        ORDER BY e.name
        """
    )

    account_stats = {
        "total": len(accounts),

        "active": sum(
            1 for account in accounts
            if account[5]
        ),

        "disabled": sum(
            1 for account in accounts
            if not account[5]
        ),

        "pending_password": sum(
            1 for account in accounts
            if account[5] and account[6]
        )
    }

    return render_page(
        "admin/user_accounts.html",
        "user-accounts",
        accounts=accounts,
        account_stats=account_stats
    )


@app.route(
    "/admin/reset-password/<int:user_id>",
    methods=["GET", "POST"]
)
@roles_required("admin")
@limiter.limit("5 per minute", methods=["POST"])
def reset_employee_password(user_id):

    errors = []

    account = fetchone(
        """
        SELECT
            u.user_id,
            u.username,
            e.name,
            u.is_active,
            e.employment_status,
            u.session_version

        FROM users u

        JOIN employee e
            ON u.employee_id = e.id

        WHERE u.user_id = %s
           AND u.role IN ('employee', 'manager')
        """,
        (user_id,)
    )

    if not account:

        flash("Employee account not found.", "error")

        return redirect(url_for("user_accounts"))

    if not account[3] or account[4] != "active":

        flash(
            "Password reset is unavailable for inactive accounts.",
            "error"
        )

        return redirect(url_for("user_accounts"))

    if request.method == "POST":

        admin_password = request.form.get(
            "admin_password", ""
        )

        # Verify the administrator's identity

        admin = fetchone(
            """
            SELECT password_hash
            FROM users
            WHERE user_id = %s
              AND role = 'admin'
              AND is_active = TRUE
            """,
            (g.current_user["user_id"],)
        )

        if not admin or not check_password_hash(
            admin[0], admin_password
        ):

            errors.append(
                "Incorrect administrator password."
            )

        if not errors:

            # Generate a secure temporary password

            temporary_password = secrets.token_urlsafe(12)

            password_hash = generate_password_hash(
                temporary_password
            )

            with db_cursor() as cur:

                cur.execute(
                    """
                    UPDATE users

                    SET password_hash = %s,
                        must_change_password = TRUE,
                        session_version = session_version + 1

                    WHERE user_id = %s
                      AND role IN ('employee', 'manager')
                      AND is_active = TRUE
                      AND session_version = %s

                      AND EXISTS (
                          SELECT 1
                          FROM employee e
                          WHERE e.id = users.employee_id
                            AND e.employment_status = 'active'
                      )
                    """,
                    (
                        password_hash,
                        user_id,
                        account[5]
                    )
                )

                updated = cur.rowcount

                commit()

            if updated != 1:

                flash(
                    "Account changed. Please try again.",
                    "error"
                )

                return redirect(url_for("user_accounts"))

            return render_page(
                "admin/reset_password.html",
                "user-accounts",
                account=account,
                temporary_password=temporary_password,
                errors=[]
            )

    return render_page(
        "admin/reset_password.html",
        "user-accounts",
        account=account,
        temporary_password=None,
        errors=errors
    )

@app.route("/employee/my-profile")
@roles_required("employee")
def employee_my_profile():
    employee_id = g.current_user["employee_id"]
    employee = fetchone(
        """
        SELECT e.id, e.name, e.email, e.doj, e.employment_status,
               COALESCE(dep.department_name, 'Not assigned'),
               COALESCE(d.designation_name, 'Not assigned'),
               p.phone, p.date_of_birth, p.gender, p.address
        FROM employee e
        LEFT JOIN emp_personal p ON e.id = p.employee_id
        LEFT JOIN designation d ON e.designation_id = d.designation_id
        LEFT JOIN department dep ON d.department_id = dep.department_id
        WHERE e.id = %s AND e.employment_status = 'active'
        """,
        (employee_id,)
    )
    if not employee:
        session.clear()
        return redirect(url_for("login"))

    # Retrieve reporting manager details

    reporting_managers = fetchall(
        """
        SELECT DISTINCT
            m.id,
            m.name,
            m.email,
            COALESCE(dep.department_name, 'Not assigned'),
            COALESCE(d.designation_name, 'Not assigned')

        FROM manager_team mt

        JOIN employee m
            ON mt.manager_employee_id = m.id

        LEFT JOIN designation d
            ON m.designation_id = d.designation_id

        LEFT JOIN department dep
            ON d.department_id = dep.department_id

        WHERE mt.employee_id = %s
          AND m.employment_status = 'active'

          AND EXISTS (
              SELECT 1
              FROM users u
              WHERE u.employee_id = m.id
                AND u.role = 'manager'
                AND u.is_active = TRUE
          )

        ORDER BY m.name, m.id
        """,
        (employee_id,)
    )

    return render_page(
        "employee/my_profile.html",
        "my-profile",
        employee=employee,
        reporting_managers=reporting_managers
    )
@app.route("/employee/my-projects")
@roles_required("employee")
def employee_my_projects():

    employee_id = g.current_user["employee_id"]

    project_rows = fetchall(
        """
        SELECT
            p.pid,
            p.pname,
            p.start_date,
            p.end_date,
            ep.assigned_date,
            ep.role

        FROM emp_project ep

        JOIN project p
            ON ep.pid = p.pid

        JOIN employee e
            ON ep.employee_id = e.id

        WHERE ep.employee_id = %s
          AND e.employment_status = 'active'

        ORDER BY p.end_date, p.pname
        """,
        (employee_id,)
    )

    current_date = date.today()

    my_projects = []

    project_stats = {
        "total": len(project_rows),
        "ongoing": 0,
        "ended": 0,
        "upcoming": 0
    }

    for row in project_rows:

        start_date = row[2]
        end_date = row[3]

        # Determine timeline status

        if current_date < start_date:

            status = "upcoming"

            project_stats["upcoming"] += 1

        elif current_date > end_date:

            status = "ended"

            project_stats["ended"] += 1

        else:

            status = "ongoing"

            project_stats["ongoing"] += 1

        # Calculate timeline elapsed percentage

        total_days = max(
            (end_date - start_date).days + 1,
            1
        )

        elapsed_days = (
            current_date - start_date
        ).days + 1

        progress = round(
            elapsed_days / total_days * 100
        )

        progress = max(0, min(100, progress))

        my_projects.append({

            "id": row[0],
            "name": row[1],
            "start_date": row[2],
            "end_date": row[3],
            "assigned_date": row[4],
            "role": row[5],
            "status": status,
            "progress": progress

        })

    return render_page(
        "employee/my_projects.html",
        "my-projects",
        my_projects=my_projects,
        project_stats=project_stats
    )
def auto_close_previous_attendance(cur, employee_id):

    cur.execute("""
        UPDATE attendance a

        SET check_out = GREATEST(
                a.check_in,
                (
                    a.attendance_date + p.work_end_time
                ) AT TIME ZONE p.timezone
            ),

            is_auto_checkout = TRUE,
            needs_regularization = TRUE,
            updated_at = CURRENT_TIMESTAMP

        FROM attendance_policy p

        WHERE p.policy_id = 1
          AND a.employee_id = %s
          AND a.attendance_date <
              (CURRENT_TIMESTAMP AT TIME ZONE p.timezone)::date
          AND a.check_in IS NOT NULL
          AND a.check_out IS NULL
          AND a.is_locked = FALSE

    """, (employee_id,))

    return cur.rowcount
@app.route("/employee/attendance", methods=["GET", "POST"])
@roles_required("employee","manager")
def employee_attendance():

    employee_id = g.current_user["employee_id"]
    user_id = g.current_user["user_id"]

    # Handle check-in and check-out

    if request.method == "POST":

        action = request.form.get("action")

        if action not in ("check_in", "check_out"):

            flash("Invalid attendance action.", "error")

            return redirect(url_for("employee_attendance"))

        with db_cursor() as cur:

            # Lock employee record to prevent concurrent actions

            cur.execute(
                """
                SELECT doj, employment_status
                FROM employee
                WHERE id = %s
                FOR UPDATE
                """,
                (employee_id,)
            )

            employee = cur.fetchone()

            # Use organization timezone and database time

            cur.execute(
                """
                SELECT
                    clock_timestamp(),
                    (clock_timestamp() AT TIME ZONE timezone)::date
                FROM attendance_policy
                WHERE policy_id = 1
                """
            )

            policy_time = cur.fetchone()

            if not policy_time:

                flash("Attendance policy is unavailable.", "error")

                return redirect(url_for("employee_attendance"))

            now, attendance_date = policy_time

            if (
                not employee
                or employee[1] != "active"
                or employee[0] > attendance_date
            ):

                flash("You are not eligible to record attendance.", "error")

                return redirect(url_for("employee_attendance"))


            # CHECK IN

            if action == "check_in":
                                # Check approved full-day leave

                cur.execute("""
                    SELECT lt.leave_name
                    FROM leave_requests lr

                    JOIN leave_types lt
                        ON lt.leave_type_id = lr.leave_type_id

                    WHERE lr.employee_id = %s
                      AND lr.status = 'approved'
                      AND %s BETWEEN lr.start_date AND lr.end_date
                      AND lr.is_half_day = FALSE

                    LIMIT 1

                """, (employee_id, attendance_date))

                approved_leave = cur.fetchone()

                if approved_leave:

                    flash(
                        f"Check-in unavailable. You have approved "
                        f"{approved_leave[0]} for today.",
                        "error"
                    )

                    return redirect(
                        url_for("employee_attendance")
                    )
                # Automatically close previous missed check-outs

                closed_records = auto_close_previous_attendance(
                    cur,
                    employee_id
                )

                if closed_records > 0:

                    flash(
                        f"{closed_records} previous attendance "
                        "record(s) automatically closed.",
                        "warning"
                    )

                cur.execute(
                    """
                    INSERT INTO attendance (
                        employee_id,
                        attendance_date,
                        check_in,
                        status,
                        recorded_by
                    )
                    VALUES (%s, %s, %s, 'present', %s)

                    ON CONFLICT (employee_id, attendance_date)
                    DO NOTHING
                    """,
                    (
                        employee_id,
                        attendance_date,
                        now,
                        user_id
                    )
                )

                if cur.rowcount == 1:

                    flash("Checked in successfully.", "success")

                else:

                    flash(
                        "An attendance record already exists for today.",
                        "error"
                    )


            # CHECK OUT

            elif action == "check_out":

                cur.execute(
                    """
                    UPDATE attendance

                    SET check_out = %s,
                        updated_at = CURRENT_TIMESTAMP

                    WHERE employee_id = %s
                      AND attendance_date = %s
                      AND check_in IS NOT NULL
                      AND check_out IS NULL
                      AND check_in <= %s
                      AND status = 'present'
                      AND is_locked = FALSE
                    """,
                    (
                        now,
                        employee_id,
                        attendance_date,
                        now
                    )
                )

                if cur.rowcount == 1:

                    flash("Checked out successfully.", "success")

                else:

                    flash(
                        "No open check-in available for today.",
                        "error"
                    )

            commit()

        return redirect(url_for("employee_attendance"))


    # Retrieve attendance policy

    policy = fetchone(
        """
        SELECT
            work_start_time,
            work_end_time,
            grace_period_minutes,
            full_day_minutes,
            half_day_minutes,
            timezone,
            (CURRENT_TIMESTAMP AT TIME ZONE timezone)::date,
            TO_CHAR(
                CURRENT_TIMESTAMP AT TIME ZONE timezone,
                'HH12:MI AM'
            )
        FROM attendance_policy
        WHERE policy_id = 1
        """
    )

    if not policy:

        flash("Contact HR to configure attendance policy.", "error")

        return redirect(url_for("home"))

    current_date = policy[6]


    # Retrieve today's attendance

    attendance = fetchone(
        """
        SELECT

            TO_CHAR(
                check_in AT TIME ZONE %s,
                'HH12:MI AM'
            ),

            TO_CHAR(
                check_out AT TIME ZONE %s,
                'HH12:MI AM'
            ),

            status,

            CASE
                WHEN check_in IS NOT NULL
                THEN GREATEST(
                    0,
                    FLOOR(
                        EXTRACT(
                            EPOCH FROM (
                                COALESCE(
                                    check_out,
                                    CURRENT_TIMESTAMP
                                ) - check_in
                            )
                        ) / 60
                    )
                )::INTEGER
                ELSE 0
            END,

            CASE
                WHEN check_in IS NOT NULL
                THEN (
                    check_in AT TIME ZONE %s
                ) > (
                    attendance_date
                    + %s::time
                    + %s * INTERVAL '1 minute'
                )
                ELSE FALSE
            END

        FROM attendance

        WHERE employee_id = %s
          AND attendance_date = %s
        """,
        (
            policy[5],
            policy[5],
            policy[5],
            policy[0],
            policy[2],
            employee_id,
            current_date
        )
    )

        # Check today's approved full-day leave

    today_leave = fetchone("""
        SELECT lt.leave_name

        FROM leave_requests lr

        JOIN leave_types lt
            ON lt.leave_type_id = lr.leave_type_id

        WHERE lr.employee_id = %s
          AND lr.status = 'approved'
          AND lr.is_half_day = FALSE
          AND %s BETWEEN lr.start_date AND lr.end_date

          AND (
              NOT lt.exclude_weekends
              OR EXTRACT(ISODOW FROM %s::date) < 6
          )

          AND (
              NOT lt.exclude_public_holidays
              OR NOT EXISTS (
                  SELECT 1
                  FROM public_holidays h
                  WHERE h.holiday_date = %s
                    AND h.is_active = TRUE
              )
          )

        LIMIT 1

    """, (
        employee_id,
        current_date,
        current_date,
        current_date
    ))
    working_minutes = attendance[3] if attendance else 0

    working_duration = (
        f"{working_minutes // 60}h "
        f"{working_minutes % 60}m"
    )
    # MONTHLY ATTENDANCE CALENDAR

    selected_month = request.args.get(
        "month",
        current_date.strftime("%Y-%m")
    )

    try:

        month_start = date.fromisoformat(
            selected_month + "-01"
        )

    except ValueError:

        flash("Invalid calendar month.", "error")

        return redirect(url_for("employee_attendance"))

    if month_start > current_date.replace(day=1):

        return redirect(url_for("employee_attendance"))


    year = month_start.year
    month = month_start.month

    total_days = calendar.monthrange(year, month)[1]

    month_end = date(year, month, total_days)


    # Retrieve employee joining date

    joining_record = fetchone(
        """
        SELECT doj
        FROM employee
        WHERE id = %s
        """,
        (employee_id,)
    )

    joining_date = joining_record[0] if joining_record else None


    # Retrieve monthly attendance records

    monthly_records = fetchall(
        """
        SELECT
            attendance_date,
            status,
            TO_CHAR(
                check_in AT TIME ZONE %s,
                'HH12:MI AM'
            ),
            TO_CHAR(
                check_out AT TIME ZONE %s,
                'HH12:MI AM'
            )

        FROM attendance

        WHERE employee_id = %s
          AND attendance_date BETWEEN %s AND %s

        ORDER BY attendance_date
        """,
        (
            policy[5],
            policy[5],
            employee_id,
            month_start,
            month_end
        )
    )


    attendance_map = {

        row[0]: {
            "status": row[1],
            "check_in": row[2],
            "check_out": row[3]
        }

        for row in monthly_records

    }

        # Retrieve approved full-day leave records

    approved_leaves = fetchall("""
        SELECT
            lr.start_date,
            lr.end_date,
            lt.leave_name,
            lt.exclude_weekends,
            lt.exclude_public_holidays

        FROM leave_requests lr

        JOIN leave_types lt
            ON lr.leave_type_id = lt.leave_type_id

        WHERE lr.employee_id = %s
          AND lr.status = 'approved'
          AND lr.is_half_day = FALSE
          AND lr.start_date <= %s
          AND lr.end_date >= %s

    """, (employee_id, month_end, month_start))

    holiday_dates = {
        row[0]
        for row in fetchall("""
            SELECT holiday_date
            FROM public_holidays
            WHERE is_active = TRUE
              AND holiday_date BETWEEN %s AND %s
        """, (month_start, month_end))
    }

    # Add approved leaves to the attendance calendar

    for leave in approved_leaves:

        leave_start = max(leave[0], month_start)
        leave_end = min(leave[1], month_end)

        day = leave_start

        while day <= leave_end:

            if joining_date and day < joining_date:
                day += timedelta(days=1)
                continue

            if leave[3] and day.weekday() >= 5:
                day += timedelta(days=1)
                continue

            if leave[4] and day in holiday_dates:
                day += timedelta(days=1)
                continue

            existing = attendance_map.get(day)

            if not existing or (
                not existing["check_in"]
                and not existing["check_out"]
            ):

                attendance_map[day] = {
                    "status": "on_leave",
                    "check_in": None,
                    "check_out": None,
                    "leave_name": leave[2]
                }

            day += timedelta(days=1)
    # Monthly statistics

    monthly_stats = {
        "present": 0,
        "absent": 0,
        "half_day": 0,
        "on_leave": 0,
        "holiday": 0,
        "weekend": 0
    }

    for record_date, record in attendance_map.items():

        if record_date <= current_date:

            status = record["status"]

            if status in monthly_stats:

                monthly_stats[status] += 1


    # Generate calendar weeks

    month_calendar = calendar.Calendar(
        firstweekday=0
    )

    calendar_weeks = []

    for week in month_calendar.monthdayscalendar(year, month):

        week_data = []

        for day in week:

            if day == 0:

                week_data.append(None)

                continue

            day_date = date(year, month, day)

            record = attendance_map.get(day_date)

            if record and record["status"] == "on_leave":

                status = "on_leave"

            elif day_date > current_date:

                status = "future"

            elif record:

                status = record["status"]

            elif joining_date and day_date < joining_date:

                status = "not_joined"

            else:

                status = "not_recorded"

            week_data.append({

                "day": day,

                "date": day_date,

                "status": status,

                "is_today": day_date == current_date,

                "check_in": record["check_in"] if record else None,

                "check_out": record["check_out"] if record else None,

"leave_name": record.get("leave_name") if record else None

            })

        calendar_weeks.append(week_data)


    # Previous and next month navigation

    previous_month = None

    if month_start > date.min:

        previous_month = (
            month_start - timedelta(days=1)
        ).strftime("%Y-%m")

    next_month = (
        month_end + timedelta(days=1)
    ).strftime("%Y-%m")

    can_go_next = (
        month_start < current_date.replace(day=1)
    )
    return render_page(
        "employee/attendance.html",
        "my-attendance",
        policy=policy,
        attendance=attendance,
        today_leave=today_leave[0] if today_leave else None,
        current_date=current_date,
        working_duration=working_duration,

        calendar_weeks=calendar_weeks,
        month_title=month_start.strftime("%B %Y"),
        selected_month=selected_month,
        previous_month=previous_month,
        next_month=next_month,
        can_go_next=can_go_next,
        monthly_stats=monthly_stats
    )

@app.route("/admin/manage-roles", methods=["GET", "POST"])
@roles_required("admin")
@limiter.limit("5 per minute", methods=["POST"])
def manage_roles():

    errors = []

    if request.method == "POST":

        user_id, error = parse_positive_int(
            request.form.get("user_id"),
            "User account"
        )

        action = request.form.get("action", "")

        admin_password = request.form.get(
            "admin_password", ""
        )

        if error:
            errors.append(error)

        if action not in ("promote", "demote"):
            errors.append("Invalid role change.")

        password_error = admin_failure(admin_password)

        if password_error:
            errors.append(password_error)


        if not errors:

            with db_cursor() as cur:

                cur.execute(
                    """
                    SELECT employee_id
                    FROM users
                    WHERE user_id = %s
                      AND role IN ('employee', 'manager')
                    """,
                    (user_id,)
                )

                linked_account = cur.fetchone()

                if not linked_account or not linked_account[0]:

                    errors.append(
                        "Employee-linked account not found."
                    )

                else:

                    employee_id = linked_account[0]

                    # Lock employee before changing role

                    cur.execute(
                        """
                        SELECT employment_status
                        FROM employee
                        WHERE id = %s
                        FOR UPDATE
                        """,
                        (employee_id,)
                    )

                    employee = cur.fetchone()

                    # Lock user account

                    cur.execute(
                        """
                        SELECT
                            role,
                            is_active,
                            must_change_password
                        FROM users
                        WHERE user_id = %s
                          AND employee_id = %s
                        FOR UPDATE
                        """,
                        (user_id, employee_id)
                    )

                    account = cur.fetchone()


                    if not employee or not account:

                        errors.append("Account not found.")

                    elif action == "promote":

                        if account[0] != "employee":

                            errors.append(
                                "Only employees can be promoted."
                            )

                        elif not account[1] or employee[0] != "active":

                            errors.append(
                                "Only active employees can be promoted."
                            )

                        elif account[2]:

                            errors.append(
                                "Employee must complete the initial "
                                "password change before promotion."
                            )

                    elif action == "demote":

                        if account[0] != "manager":

                            errors.append(
                                "This account is not a manager."
                            )

                        else:

                            cur.execute(
                                """
                                SELECT EXISTS (
                                    SELECT 1
                                    FROM manager_team
                                    WHERE manager_employee_id = %s
                                )
                                OR EXISTS (
                                    SELECT 1
                                    FROM manager_projects
                                    WHERE manager_employee_id = %s
                                )
                                """,
                                (employee_id, employee_id)
                            )

                            if cur.fetchone()[0]:

                                errors.append(
                                    "Remove team and project permissions "
                                    "before changing this manager's role."
                                )


                    if not errors:

                        new_role = (
                            "manager"
                            if action == "promote"
                            else "employee"
                        )

                        cur.execute(
                            """
                            UPDATE users

                            SET role = %s,

                                session_version =
                                    session_version + 1

                            WHERE user_id = %s
                              AND employee_id = %s
                              AND role = %s
                            """,
                            (
                                new_role,
                                user_id,
                                employee_id,
                                account[0]
                            )
                        )

                        if cur.rowcount == 1:

                            commit()

                            flash(
                                "Account role updated successfully.",
                                "success"
                            )

                            return redirect(
                                url_for("manage_roles")
                            )

                        errors.append(
                            "Account changed. Please try again."
                        )


    # Employees eligible for promotion

    eligible_employees = fetchall(
        """
        SELECT
            u.user_id,
            e.id,
            e.name,
            u.username

        FROM users u

        JOIN employee e
            ON u.employee_id = e.id

        WHERE u.role = 'employee'
          AND u.is_active = TRUE
          AND u.must_change_password = FALSE
          AND e.employment_status = 'active'

        ORDER BY e.name
        """
    )


    # Existing managers

    managers = fetchall(
        """
        SELECT
            u.user_id,
            e.id,
            e.name,
            u.username,
            u.is_active,
            e.employment_status

        FROM users u

        JOIN employee e
            ON u.employee_id = e.id

        WHERE u.role = 'manager'

        ORDER BY e.name
        """
    )


    return render_page(
        "admin/manage_roles.html",
        "manage-roles",
        eligible_employees=eligible_employees,
        managers=managers,
        errors=errors
    )
@app.route("/admin/team-assignments", methods=["GET", "POST"])
@roles_required("admin")
def team_assignments():

    errors = []
    form_data = {}

    if request.method == "POST":

        action = request.form.get("action", "")

        manager_id, error = parse_positive_int(
            request.form.get("manager_id"),
            "Manager"
        )

        if error:
            errors.append(error)

        employee_id, error = parse_positive_int(
            request.form.get("employee_id"),
            "Employee"
        )

        if error:
            errors.append(error)

        if action not in ("assign", "remove"):
            errors.append("Invalid action.")

        if action == "assign":
            form_data = request.form

        if manager_id == employee_id:
            errors.append("A manager cannot manage themselves.")

        if not errors:

            with db_cursor() as cur:

                # Serialize changes to reporting relationships

                cur.execute("""
                    LOCK TABLE manager_team
                    IN SHARE ROW EXCLUSIVE MODE
                """)

                if action == "assign":

                    # Lock employee records before validating roles

                    cur.execute(
                        """
                        SELECT id
                        FROM employee
                        WHERE id IN (%s, %s)
                        ORDER BY id
                        FOR UPDATE
                        """,
                        (manager_id, employee_id)
                    )

                    cur.fetchall()


                    # Validate manager

                    cur.execute(
                        """
                        SELECT e.id
                        FROM employee e
                        JOIN users u
                            ON u.employee_id = e.id
                        WHERE e.id = %s
                          AND e.employment_status = 'active'
                          AND u.role = 'manager'
                          AND u.is_active = TRUE
                        FOR UPDATE OF u
                        """,
                        (manager_id,)
                    )

                    if not cur.fetchone():

                        errors.append(
                            "Select an active manager."
                        )


                    # Validate employee

                    cur.execute(
                        """
                        SELECT e.id
                        FROM employee e
                        JOIN users u
                            ON u.employee_id = e.id
                        WHERE e.id = %s
                          AND e.employment_status = 'active'
                          AND u.role = 'employee'
                          AND u.is_active = TRUE
                        FOR UPDATE OF u
                        """,
                        (employee_id,)
                    )

                    if not cur.fetchone():

                        errors.append(
                            "Select an active employee."
                        )


                    # Prevent circular reporting relationships

                    cur.execute(
                        """
                        WITH RECURSIVE reporting_chain(id) AS (

                            SELECT %s::INTEGER

                            UNION

                            SELECT mt.manager_employee_id
                            FROM manager_team mt
                            JOIN reporting_chain rc
                                ON mt.employee_id = rc.id

                        )

                        SELECT EXISTS (
                            SELECT 1
                            FROM reporting_chain
                            WHERE id = %s
                        )
                        """,
                        (manager_id, employee_id)
                    )

                    if cur.fetchone()[0]:

                        errors.append(
                            "Circular reporting relationships "
                            "are not allowed."
                        )


                    # Check existing reporting manager

                    cur.execute(
                        """
                        SELECT manager_employee_id
                        FROM manager_team
                        WHERE employee_id = %s
                        """,
                        (employee_id,)
                    )

                    existing = cur.fetchone()

                    if existing and existing[0] == manager_id:

                        errors.append(
                            "Employee is already assigned "
                            "to this manager."
                        )


                    # Save assignment or transfer

                    if not errors:

                        cur.execute(
                            """
                            INSERT INTO manager_team (
                                manager_employee_id,
                                employee_id,
                                assigned_by
                            )
                            VALUES (%s, %s, %s)

                            ON CONFLICT (employee_id)

                            DO UPDATE SET
                                manager_employee_id =
                                    EXCLUDED.manager_employee_id,

                                assigned_by =
                                    EXCLUDED.assigned_by,

                                assigned_at = CURRENT_TIMESTAMP
                            """,
                            (
                                manager_id,
                                employee_id,
                                g.current_user["user_id"]
                            )
                        )

                        commit()

                        flash(
                            "Employee transferred successfully."
                            if existing else
                            "Employee assigned successfully.",
                            "success"
                        )

                        return redirect(
                            url_for(
                                "team_assignments",
                                saved=1
                            )
                        )


                elif action == "remove":

                    cur.execute(
                        """
                        DELETE FROM manager_team
                        WHERE manager_employee_id = %s
                          AND employee_id = %s
                        """,
                        (manager_id, employee_id)
                    )

                    if cur.rowcount == 1:

                        commit()

                        flash(
                            "Team member removed successfully.",
                            "success"
                        )

                        return redirect(
                            url_for("team_assignments")
                        )

                    errors.append(
                        "Assignment no longer exists."
                    )


    # Retrieve active managers

    managers = fetchall(
        """
        SELECT e.id, e.name
        FROM employee e
        JOIN users u
            ON u.employee_id = e.id
        WHERE u.role = 'manager'
          AND u.is_active = TRUE
          AND e.employment_status = 'active'
        ORDER BY e.name
        """
    )


    # Retrieve eligible employees and current managers

    employees = fetchall(
        """
        SELECT
            e.id,
            e.name,
            mt.manager_employee_id,
            m.name

        FROM employee e

        JOIN users u
            ON u.employee_id = e.id

        LEFT JOIN manager_team mt
            ON mt.employee_id = e.id

        LEFT JOIN employee m
            ON m.id = mt.manager_employee_id

        WHERE u.role = 'employee'
          AND u.is_active = TRUE
          AND e.employment_status = 'active'

        ORDER BY e.name
        """
    )


    # Retrieve reporting relationships

    assignments = fetchall(
        """
        SELECT
            mt.manager_employee_id,
            m.name,
            mt.employee_id,
            e.name,
            mt.assigned_at

        FROM manager_team mt

        JOIN employee m
            ON mt.manager_employee_id = m.id

        JOIN employee e
            ON mt.employee_id = e.id

        ORDER BY m.name, e.name
        """
    )


    team_stats = {

        "managers": len(managers),

        "assigned": sum(
            1 for employee in employees
            if employee[2] is not None
        ),

        "unassigned": sum(
            1 for employee in employees
            if employee[2] is None
        )

    }


    return render_page(
        "admin/team_assignments.html",
        "team-assignments",
        managers=managers,
        employees=employees,
        assignments=assignments,
        team_stats=team_stats,
        form_data=form_data,
        errors=errors
    )
@app.route("/admin/manager-projects", methods=["GET", "POST"])
@roles_required("admin")
def manager_project_assignments():

    errors = []
    form_data = {}

    if request.method == "POST":

        action = request.form.get("action", "")

        manager_id, error = parse_positive_int(
            request.form.get("manager_id"),
            "Manager"
        )

        if error:
            errors.append(error)

        pid, error = parse_positive_int(
            request.form.get("pid"),
            "Project"
        )

        if error:
            errors.append(error)

        if action not in ("assign", "remove"):
            errors.append("Invalid action.")

        if action == "assign":
            form_data = request.form


        if not errors:

            with db_cursor() as cur:

                # Lock manager employee record

                cur.execute(
                    """
                    SELECT id
                    FROM employee
                    WHERE id = %s
                    FOR UPDATE
                    """,
                    (manager_id,)
                )

                if not cur.fetchone():

                    errors.append("Employee not found.")


                # ASSIGN PROJECT

                if action == "assign" and not errors:

                    # Validate manager account

                    cur.execute(
                        """
                        SELECT e.id

                        FROM employee e

                        JOIN users u
                            ON u.employee_id = e.id

                        WHERE e.id = %s
                          AND e.employment_status = 'active'
                          AND u.role = 'manager'
                          AND u.is_active = TRUE

                        FOR UPDATE OF u
                        """,
                        (manager_id,)
                    )

                    if not cur.fetchone():

                        errors.append(
                            "Select an active manager."
                        )


                    # Validate project

                    cur.execute(
                        """
                        SELECT pid
                        FROM project
                        WHERE pid = %s
                        FOR KEY SHARE
                        """,
                        (pid,)
                    )

                    if not cur.fetchone():

                        errors.append("Project not found.")


                    # Grant project permission

                    if not errors:

                        cur.execute(
                            """
                            INSERT INTO manager_projects (
                                manager_employee_id,
                                pid,
                                assigned_by
                            )

                            VALUES (%s, %s, %s)

                            ON CONFLICT (
                                manager_employee_id,
                                pid
                            )

                            DO NOTHING
                            """,
                            (
                                manager_id,
                                pid,
                                g.current_user["user_id"]
                            )
                        )

                        if cur.rowcount == 1:

                            commit()

                            flash(
                                "Project assigned to manager successfully.",
                                "success"
                            )

                            return redirect(
                                url_for(
                                    "manager_project_assignments",
                                    saved=1
                                )
                            )

                        errors.append(
                            "This manager already has access "
                            "to the selected project."
                        )


                # REVOKE PROJECT PERMISSION

                elif action == "remove" and not errors:

                    cur.execute(
                        """
                        DELETE FROM manager_projects

                        WHERE manager_employee_id = %s
                          AND pid = %s
                        """,
                        (manager_id, pid)
                    )

                    if cur.rowcount == 1:

                        commit()

                        flash(
                            "Manager project access revoked.",
                            "success"
                        )

                        return redirect(
                            url_for("manager_project_assignments")
                        )

                    errors.append(
                        "Project assignment no longer exists."
                    )

            # Release locks if validation failed

            get_db().rollback()


    # Retrieve active managers

    managers = fetchall(
        """
        SELECT e.id, e.name

        FROM employee e

        JOIN users u
            ON u.employee_id = e.id

        WHERE u.role = 'manager'
          AND u.is_active = TRUE
          AND e.employment_status = 'active'

        ORDER BY e.name
        """
    )


    # Retrieve projects

    project_list = fetchall(
        """
        SELECT pid, pname, start_date, end_date
        FROM project
        ORDER BY pname
        """
    )


    # Retrieve existing manager project permissions

    assignments = fetchall(
        """
        SELECT

            mp.manager_employee_id,
            e.name,
            mp.pid,
            p.pname,
            p.start_date,
            p.end_date,
            mp.assigned_at

        FROM manager_projects mp

        JOIN employee e
            ON mp.manager_employee_id = e.id

        JOIN project p
            ON mp.pid = p.pid

        ORDER BY e.name, p.pname
        """
    )


    managed_project_ids = {
        assignment[2]
        for assignment in assignments
    }


    project_stats = {

        "managers": len(managers),

        "managed": len(managed_project_ids),

        "unassigned": sum(
            1 for project in project_list
            if project[0] not in managed_project_ids
        )

    }


    return render_page(
        "admin/manager_projects.html",
        "manager-projects",
        managers=managers,
        project_list=project_list,
        assignments=assignments,
        project_stats=project_stats,
        form_data=form_data,
        errors=errors
    )

@app.route("/manager/dashboard")
@roles_required("manager")
def manager_dashboard():

    manager_id = g.current_user["employee_id"]


    # Retrieve manager details

    manager = fetchone(
        """
        SELECT
            e.id,
            e.name,
            COALESCE(
                dep.department_name,
                'Not assigned'
            ),
            COALESCE(
                d.designation_name,
                'Not assigned'
            )

        FROM employee e

        LEFT JOIN designation d
            ON e.designation_id = d.designation_id

        LEFT JOIN department dep
            ON d.department_id = dep.department_id

        WHERE e.id = %s
          AND e.employment_status = 'active'
        """,
        (manager_id,)
    )

    if not manager:

        session.clear()

        return redirect(url_for("login"))


    # Retrieve organization date

    policy = fetchone(
        """
        SELECT
            (CURRENT_TIMESTAMP AT TIME ZONE timezone)::date

        FROM attendance_policy

        WHERE policy_id = 1
        """
    )

    current_date = policy[0] if policy else None


    # Retrieve ONLY assigned team members

    team_members = fetchall(
        """
        SELECT

            e.id,
            e.name,

            COALESCE(
                dep.department_name,
                'Not assigned'
            ),

            CASE

                WHEN %s::date IS NULL
                    THEN 'policy_unavailable'

                WHEN e.doj IS NULL
                  OR e.doj > %s::date
                    THEN 'not_eligible'

                ELSE COALESCE(
                    a.status,
                    'not_recorded'
                )

            END,

            COALESCE(
                d.designation_name,
                'Not assigned'
            )

        FROM manager_team mt

        JOIN employee e
            ON mt.employee_id = e.id

        LEFT JOIN designation d
            ON e.designation_id = d.designation_id

        LEFT JOIN department dep
            ON d.department_id = dep.department_id

        LEFT JOIN attendance a
            ON a.employee_id = e.id
           AND a.attendance_date = %s

        WHERE mt.manager_employee_id = %s
          AND e.employment_status = 'active'

        ORDER BY e.name
        """,
        (
            current_date,
            current_date,
            current_date,
            manager_id
        )
    )


    # Retrieve ONLY authorized projects

    managed_projects = fetchall(
        """
        SELECT
            p.pid,
            p.pname,
            p.start_date,
            p.end_date

        FROM manager_projects mp

        JOIN project p
            ON mp.pid = p.pid

        WHERE mp.manager_employee_id = %s

        ORDER BY p.end_date, p.pname
        """,
        (manager_id,)
    )


    # Manager dashboard statistics

    manager_stats = {

        "team_members": len(team_members),

        "projects": len(managed_projects),

        "present": sum(
            1 for member in team_members
            if member[3] == "present"
        ),

        "not_recorded": sum(
            1 for member in team_members
            if member[3] == "not_recorded"
        )

    }


    return render_page(
        "manager/dashboard.html",
        "dashboard",
        manager=manager,
        manager_stats=manager_stats,
        team_members=team_members,
        managed_projects=managed_projects,
        current_date=current_date
    )

@app.route("/manager/my-team")
@roles_required("manager")
def manager_my_team():

    manager_id = g.current_user["employee_id"]


    # Retrieve organization date

    policy = fetchone(
        """
        SELECT
            (CURRENT_TIMESTAMP AT TIME ZONE timezone)::date

        FROM attendance_policy

        WHERE policy_id = 1
        """
    )

    current_date = policy[0] if policy else None


    # Retrieve assigned team members

    team_rows = fetchall(
        """
        SELECT

            e.id,
            e.name,
            e.doj,

            COALESCE(
                dep.department_name,
                'Not assigned'
            ),

            COALESCE(
                d.designation_name,
                'Not assigned'
            ),

            CASE

                WHEN %s::date IS NULL
                    THEN 'policy_unavailable'

                WHEN e.doj IS NULL
                  OR e.doj > %s::date
                    THEN 'not_eligible'

                ELSE COALESCE(
                    a.status,
                    'not_recorded'
                )

            END,

            mt.assigned_at

        FROM manager_team mt

        JOIN employee e
            ON mt.employee_id = e.id

        LEFT JOIN designation d
            ON e.designation_id = d.designation_id

        LEFT JOIN department dep
            ON d.department_id = dep.department_id

        LEFT JOIN attendance a
            ON a.employee_id = e.id
           AND a.attendance_date = %s

        WHERE mt.manager_employee_id = %s
          AND e.employment_status = 'active'

        ORDER BY e.name, e.id
        """,
        (
            current_date,
            current_date,
            current_date,
            manager_id
        )
    )


    # Prepare employee information

    team_members = []

    for row in team_rows:

        initials = "".join(
            part[0].upper()
            for part in row[1].split()[:2]
        )

        team_members.append({

            "id": row[0],
            "name": row[1],
            "doj": row[2],
            "department": row[3],
            "designation": row[4],
            "attendance": row[5],
            "assigned_at": row[6],
            "initials": initials

        })


    # Filter options

    departments = sorted({

        member["department"]

        for member in team_members

    })

    designations = sorted({

        member["designation"]

        for member in team_members

    })


    # Statistics

    team_stats = {

        "total": len(team_members),

        "departments": len([
            department for department in departments
            if department != "Not assigned"
        ]),

        "present": sum(
            1 for member in team_members
            if member["attendance"] == "present"
        )

    }


    return render_page(
        "manager/my_team.html",
        "my-team",
        team_members=team_members,
        departments=departments,
        designations=designations,
        team_stats=team_stats,
        current_date=current_date
    )
@app.route("/api/notifications", methods=["GET", "POST"])
@roles_required("admin", "hr", "manager", "employee")
def notification_feed():

    user_id = g.current_user["user_id"]


    # Mark all notifications as read

    if request.method == "POST":

        with db_cursor() as cur:

            cur.execute(
                """
                UPDATE notifications

                SET read_at = CURRENT_TIMESTAMP

                WHERE recipient_id = %s
                  AND read_at IS NULL
                """,
                (user_id,)
            )

            commit()


    # Retrieve unread notification count

    unread_count = fetchone(
        """
        SELECT COUNT(*)

        FROM notifications

        WHERE recipient_id = %s
          AND read_at IS NULL
        """,
        (user_id,)
    )[0]


    # Retrieve latest notifications

    notification_rows = fetchall(
        """
        SELECT

            notification_id,
            title,
            message,
            notification_type,
            created_at,
            read_at

        FROM notifications

        WHERE recipient_id = %s

        ORDER BY created_at DESC,
                 notification_id DESC

        LIMIT 10
        """,
        (user_id,)
    )


    notification_list = []

    for row in notification_rows:

        notification_list.append({

            "id": str(row[0]),

            "title": row[1],

            "message": row[2],

            "type": row[3],

            "created_at": row[4].isoformat(),

            "is_read": row[5] is not None

        })

    message_counts = get_unread_message_counts()

    message_counts = get_unread_message_counts()

    message_previews = get_message_previews()

    return jsonify({

    "unread_count": unread_count,

    "notifications": notification_list,

    "message_unread_count": sum(
        message_counts.values()
    ),

    "message_unread_by_contact": message_counts,

    "message_previews": message_previews

})
@app.route("/send-notification", methods=["GET", "POST"])
@roles_required("admin", "hr")
@limiter.limit("20 per minute", methods=["POST"])
def send_notification():

    sender_id = g.current_user["user_id"]

    errors = []
    form_data = {}

    allowed_types = {
        "welcome",
        "general",
        "orientation",
        "reminder",
        "announcement"
    }


    if request.method == "POST":

        form_data = request.form

        recipient_id, error = parse_positive_int(
            request.form.get("recipient_id"),
            "Recipient"
        )

        if error:
            errors.append(error)

        title = request.form.get("title", "").strip()

        message = request.form.get("message", "").strip()

        notification_type = request.form.get(
            "notification_type", ""
        )


        # VALIDATION

        if not title or len(title) > 150:

            errors.append(
                "Title must contain 1 to 150 characters."
            )

        if not message or len(message) > 3000:

            errors.append(
                "Message must contain 1 to 3000 characters."
            )

        if notification_type not in allowed_types:

            errors.append(
                "Select a valid notification category."
            )

        if recipient_id == sender_id:

            errors.append(
                "You cannot send a notification to yourself."
            )


        # SEND NOTIFICATION

        if not errors:

            with db_cursor() as cur:

                cur.execute(
                    """
                    INSERT INTO notifications (

                        recipient_id,
                        sender_id,
                        title,
                        message,
                        notification_type

                    )

                    SELECT
                        u.user_id,
                        %s,
                        %s,
                        %s,
                        %s

                    FROM users u

                    JOIN employee e
                        ON u.employee_id = e.id

                    WHERE u.user_id = %s
                      AND u.is_active = TRUE
                      AND u.role IN ('employee', 'manager')
                      AND e.employment_status = 'active'
                    """,
                    (
                        sender_id,
                        title,
                        message,
                        notification_type,
                        recipient_id
                    )
                )

                if cur.rowcount == 1:

                    commit()

                    flash(
                        "Notification sent successfully.",
                        "success"
                    )

                    return redirect(
                        url_for("send_notification")
                    )

                errors.append(
                    "The selected recipient is unavailable."
                )


    # RETRIEVE ELIGIBLE RECIPIENTS

    recipients = fetchall(
        """
        SELECT

            u.user_id,
            e.name,
            u.username,
            u.role

        FROM users u

        JOIN employee e
            ON u.employee_id = e.id

        WHERE u.is_active = TRUE
          AND u.role IN ('employee', 'manager')
          AND e.employment_status = 'active'

        ORDER BY e.name
        """
    )


    # RETRIEVE NOTIFICATIONS SENT BY CURRENT USER

    sent_notifications = fetchall(
        """
        SELECT

            n.notification_id,
            u.username,
            n.title,
            n.message,
            n.notification_type,
            n.created_at,
            n.read_at

        FROM notifications n

        JOIN users u
            ON n.recipient_id = u.user_id

        WHERE n.sender_id = %s
          AND n.notification_type IN (
              'welcome',
              'general',
              'orientation',
              'reminder',
              'announcement'
          )

        ORDER BY n.created_at DESC,
                 n.notification_id DESC

        LIMIT 50
        """,
        (sender_id,)
    )


    return render_page(
        "communication/send_notification.html",
        "send-notification",
        recipients=recipients,
        sent_notifications=sent_notifications,
        form_data=form_data,
        errors=errors
    )

# =====================================
# OPEN NOTIFICATION
# =====================================

@app.route("/notifications/open", methods=["POST"])
@roles_required("admin", "hr", "manager", "employee")
def open_notification():

    user_id = g.current_user["user_id"]

    notification_id = request.form.get(
        "notification_id",
        type=int
    )

    if (
        notification_id is None
        or not 1 <= notification_id <= 9223372036854775807
    ):

        return "Invalid notification.", 400


    # RETRIEVE AUTHORIZED NOTIFICATION

    notification = fetchone(
        """
        SELECT
            notification_type,
            reference_id,
            sender_id

        FROM notifications

        WHERE notification_id = %s
          AND recipient_id = %s
        """,
        (notification_id, user_id)
    )

    if not notification:

        return "Notification not found.", 404


    notification_type = notification[0]

    reference_id = notification[1]

    sender_id = notification[2]


    # DEFAULT DESTINATION

    destination = url_for("notification_center")


    # PERSONAL MESSAGE

    if notification_type == "message":

        allowed_ids = {
            contact[0]
            for contact in get_message_contacts()
        }

        if sender_id in allowed_ids:

            destination = url_for(
                "messages_page",
                contact_id=sender_id
            )


    # SHARED FILE

    elif notification_type == "file_shared":

        if reference_id:

            destination = url_for(
                "files_page",
                file_id=reference_id
            )

    # TIMESHEET SUBMISSION

    elif notification_type == "timesheet_submitted":

        if (
            reference_id
            and g.current_user["role"] in ("admin", "manager")
        ):

            destination = url_for(
                "review_timesheets",
                timesheet_id=reference_id
            )


    # TIMESHEET REVIEW RESULT

    elif notification_type in (
        "timesheet_approved",
        "timesheet_rejected"
    ):

        if (
            reference_id
            and g.current_user["role"] in ("employee", "manager")
        ):

            sheet = fetchone(
                """
                SELECT week_start
                FROM timesheets
                WHERE timesheet_id = %s
                  AND employee_id = %s
                """,
                (
                    reference_id,
                    g.current_user["employee_id"]
                )
            )

            if sheet:

                destination = url_for(
                    "my_timesheet",
                    week=sheet[0].isoformat()
                )
    # GROUP ACTIVITY

    elif notification_type in (
        "group_added",
        "group_removed",
        "group_message",
        "group_file"
    ):

        destination = url_for("messages_page")


    # MARK ONLY THIS NOTIFICATION AS READ

    with db_cursor() as cur:

        cur.execute(
            """
            UPDATE notifications

            SET read_at = CURRENT_TIMESTAMP

            WHERE notification_id = %s
              AND recipient_id = %s
              AND read_at IS NULL
            """,
            (notification_id, user_id)
        )

        commit()


    return redirect(destination, code=303)

@app.route("/notifications", methods=["GET", "POST"])
@roles_required("admin", "hr", "manager", "employee")
def notification_center():

    user_id = g.current_user["user_id"]

    status = request.args.get("status", "all")

    search = request.args.get("q", "").strip()[:150]

    page = max(1, request.args.get("page", 1, type=int))

    per_page = 10

    if status not in ("all", "unread", "read"):
        status = "all"


    # MARK NOTIFICATIONS AS READ

    if request.method == "POST":

        action = request.form.get("action")

        with db_cursor() as cur:

            if action == "mark_all":

                cur.execute(
                    """
                    UPDATE notifications
                    SET read_at = CURRENT_TIMESTAMP

                    WHERE recipient_id = %s
                      AND read_at IS NULL
                    """,
                    (user_id,)
                )

            elif action == "mark_one":

                notification_id = request.form.get(
                    "notification_id", type=int
                )

                if (
                    notification_id is None
                    or not 1 <= notification_id <= 9223372036854775807
                ):
                    return "Invalid notification ID.", 400

                cur.execute(
                    """
                    UPDATE notifications
                    SET read_at = CURRENT_TIMESTAMP

                    WHERE notification_id = %s
                      AND recipient_id = %s
                      AND read_at IS NULL
                    """,
                    (notification_id, user_id)
                )

            else:

                return "Invalid action.", 400

            commit()

        return redirect(
            url_for(
                "notification_center",
                status=status,
                q=search,
                page=page
            )
        )


    # NOTIFICATION STATISTICS

    stats = fetchone(
        """
        SELECT
            COUNT(*),

            COUNT(*) FILTER (
                WHERE read_at IS NULL
            ),

            COUNT(*) FILTER (
                WHERE read_at IS NOT NULL
            )

        FROM notifications
        WHERE recipient_id = %s
        """,
        (user_id,)
    )

    notification_stats = {
        "total": stats[0],
        "unread": stats[1],
        "read": stats[2]
    }


    # FILTER CONDITIONS

    conditions = ["n.recipient_id = %s"]

    params = [user_id]

    if status == "unread":

        conditions.append("n.read_at IS NULL")

    elif status == "read":

        conditions.append("n.read_at IS NOT NULL")


    if search:

        conditions.append(
            """
            (
                STRPOS(LOWER(n.title), LOWER(%s)) > 0

                OR

                STRPOS(LOWER(n.message), LOWER(%s)) > 0
            )
            """
        )

        params.extend([search, search])


    where_clause = " AND ".join(conditions)


    # COUNT FILTERED RESULTS

    total_results = fetchone(
        f"""
        SELECT COUNT(*)

        FROM notifications n

        WHERE {where_clause}
        """,
        tuple(params)
    )[0]


    # PAGINATION

    total_pages = max(
        1,
        (total_results + per_page - 1) // per_page
    )

    page = min(page, total_pages)

    offset = (page - 1) * per_page


    # RETRIEVE NOTIFICATIONS

    notification_rows = fetchall(
        f"""
        SELECT

            n.notification_id,
            n.title,
            n.message,
            n.notification_type,
            n.created_at,
            n.read_at,

            COALESCE(
                u.username,
                'System'
            ) AS sender_name

        FROM notifications n

        LEFT JOIN users u
            ON n.sender_id = u.user_id

        WHERE {where_clause}

        ORDER BY
            n.created_at DESC,
            n.notification_id DESC

        LIMIT %s OFFSET %s
        """,
        tuple(params + [per_page, offset])
    )


    return render_page(
        "communication/notification_center.html",
        "notifications",
        notification_rows=notification_rows,
        notification_stats=notification_stats,
        selected_status=status,
        search=search,
        page=page,
        total_pages=total_pages,
        total_results=total_results
    )

def get_message_contacts():

    user_id = g.current_user["user_id"]

    return fetchall(
        """
        SELECT
            u.user_id,
            COALESCE(e.name, u.username),
            u.username,
            u.role

        FROM users u

        LEFT JOIN employee e
            ON u.employee_id = e.id

        CROSS JOIN users me

        WHERE me.user_id = %s

          AND u.user_id <> me.user_id

          AND u.is_active = TRUE

          AND u.role IN (
              'admin', 'hr', 'manager', 'employee'
          )

          AND (
              u.role IN ('admin', 'hr')
              OR e.employment_status = 'active'
          )

          AND (

              me.role IN ('admin', 'hr')

              OR u.role IN ('admin', 'hr')

              OR (

                  me.role = 'manager'

                  AND u.role = 'employee'

                  AND EXISTS (
                      SELECT 1
                      FROM manager_team mt
                      WHERE mt.manager_employee_id = me.employee_id
                        AND mt.employee_id = u.employee_id
                  )

              )

              OR (

                  me.role = 'employee'

                  AND u.role = 'manager'

                  AND EXISTS (
                      SELECT 1
                      FROM manager_team mt
                      WHERE mt.manager_employee_id = u.employee_id
                        AND mt.employee_id = me.employee_id
                  )

              )

          )

        ORDER BY u.role, COALESCE(e.name, u.username)
        """,
        (user_id,)
    )

def get_unread_message_counts():

    user_id = g.current_user["user_id"]

    allowed_contacts = [
        contact[0]
        for contact in get_message_contacts()
    ]

    if not allowed_contacts:
        return {}

    rows = fetchall(
        """
        SELECT
            sender_id,
            COUNT(*)

        FROM messages

        WHERE recipient_id = %s
          AND read_at IS NULL
          AND sender_id = ANY(%s::integer[])

        GROUP BY sender_id
        """,
        (user_id, allowed_contacts)
    )

    return {
        str(row[0]): row[1]
        for row in rows
    }
def get_message_previews():

    user_id = g.current_user["user_id"]

    allowed_contacts = [
        contact[0]
        for contact in get_message_contacts()
    ]

    if not allowed_contacts:
        return {}

    rows = fetchall(
        """
        SELECT DISTINCT ON (contact_id)
            contact_id,
            message_text,
            mine,
            sent_at,
            message_id

        FROM (

            SELECT
                recipient_id AS contact_id,
                LEFT(message_text, 120) AS message_text,
                TRUE AS mine,
                sent_at,
                message_id

            FROM messages

            WHERE sender_id = %s
              AND recipient_id = ANY(%s::integer[])

            UNION ALL

            SELECT
                sender_id AS contact_id,
                LEFT(message_text, 120) AS message_text,
                FALSE AS mine,
                sent_at,
                message_id

            FROM messages

            WHERE recipient_id = %s
              AND sender_id = ANY(%s::integer[])

        ) AS conversation_messages

        ORDER BY
            contact_id,
            sent_at DESC,
            message_id DESC
        """,
        (
            user_id,
            allowed_contacts,
            user_id,
            allowed_contacts
        )
    )

    previews = {}

    for row in rows:

        previews[str(row[0])] = {

            "message": " ".join(row[1].split()),

            "mine": row[2],

            "sent_at": row[3].isoformat(),

            "sort_time": row[3].timestamp(),

            "time_label": row[3].strftime("%d %b, %H:%M")

        }

    return previews

# =====================================
# GROUP MESSAGING
# =====================================

def get_eligible_group_members():

    contacts = get_message_contacts()

    role = g.current_user["role"]

    if role == "manager":

        return [
            contact
            for contact in contacts
            if contact[3] == "employee"
        ]

    if role in ("admin", "hr"):

        return contacts

    return []


@app.route("/messages/groups/create", methods=["GET", "POST"])
@roles_required("admin", "hr", "manager")
@limiter.limit("10 per minute", methods=["POST"])
def create_chat_group():

    user_id = g.current_user["user_id"]

    eligible_members = get_eligible_group_members()

    allowed_ids = {
        str(member[0])
        for member in eligible_members
    }

    group_name = ""
    description = ""
    selected_ids = set()
    errors = []

    if request.method == "POST":

        group_name = request.form.get(
            "group_name", ""
        ).strip()

        description = request.form.get(
            "description", ""
        ).strip()

        selected_ids = set(
            request.form.getlist("member_ids")
        )

        # Validate group name

        if not group_name or len(group_name) > 100:

            errors.append(
                "Enter a group name between 1 and 100 characters."
            )

        # Validate description

        if len(description) > 500:

            errors.append(
                "Description cannot exceed 500 characters."
            )

        if "\x00" in group_name or "\x00" in description:

            errors.append("Invalid characters in group details.")

        # Validate member selection

        if not selected_ids:

            errors.append(
                "Select at least one group member."
            )

        if len(selected_ids) > 100:

            errors.append(
                "Select no more than 100 members."
            )

        # Prevent unauthorized member additions

        if not selected_ids.issubset(allowed_ids):

            errors.append(
                "One or more selected members are unauthorized."
            )

        if not errors:

            with db_cursor() as cur:

                # Create group

                cur.execute(
                    """
                    INSERT INTO chat_groups (
                        group_name,
                        description,
                        created_by
                    )
                    VALUES (%s, %s, %s)

                    RETURNING group_id
                    """,
                    (
                        group_name,
                        description,
                        user_id
                    )
                )

                group_id = cur.fetchone()[0]

                # Add creator as owner

                cur.execute(
                    """
                    INSERT INTO chat_group_members (
                        group_id,
                        user_id,
                        member_role
                    )
                    VALUES (%s, %s, 'owner')
                    """,
                    (group_id, user_id)
                )

                # Add selected members

                cur.executemany(
                    """
                    INSERT INTO chat_group_members (
                        group_id,
                        user_id,
                        member_role
                    )
                    VALUES (%s, %s, 'member')
                    """,
                    [
                        (group_id, int(member_id))
                        for member_id in selected_ids
                    ]
                )

                commit()

            flash(
                "Group created successfully.",
                "success"
            )

            return redirect(
                url_for("create_chat_group")
            )

    return render_page(
        "communication/create_group.html",
        "messages",
        eligible_members=eligible_members,
        group_name=group_name,
        description=description,
        selected_ids=selected_ids,
        errors=errors
    )
@app.route("/messages")
@roles_required("admin", "hr", "manager", "employee")
def messages_page():

    contacts = get_message_contacts()

    unread_counts = get_unread_message_counts()

    previews = get_message_previews()


    # Sort contacts by latest conversation

    contacts = sorted(
        contacts,

        key=lambda contact: previews.get(
            str(contact[0]), {}
        ).get("sort_time", 0),

        reverse=True
    )


    return render_page(
        "communication/messages.html",
        "messages",

        contacts=contacts,

        unread_counts=unread_counts,

        previews=previews
    )
@app.route(
    "/api/messages/<int:contact_id>",
    methods=["GET", "POST"]
)
@roles_required("admin", "hr", "manager", "employee")
def message_conversation(contact_id):

    user_id = g.current_user["user_id"]

    contacts = get_message_contacts()

    allowed_ids = {
        contact[0] for contact in contacts
    }


    # VERIFY CONTACT PERMISSION

    if contact_id not in allowed_ids:

        return jsonify({
            "error": "You cannot access this conversation."
        }), 403


    # POST ACTIONS

    if request.method == "POST":

        data = request.get_json(silent=True)

        if not isinstance(data, dict):

            return jsonify({
                "error": "Invalid request."
            }), 400

        action = data.get("action")


        # SEND MESSAGE

        if action == "send":

            text = data.get("message", "")

            if not isinstance(text, str):

                return jsonify({
                    "error": "Invalid message."
                }), 400

            text = text.strip()

            if not text or len(text) > 5000 or "\x00" in text:

                return jsonify({
                    "error": "Enter a valid message of 1 to 5000 characters."
                }), 400


            with db_cursor() as cur:

                cur.execute(
                    """
                    INSERT INTO messages (

                        sender_id,
                        recipient_id,
                        message_text

                    )

                    VALUES (%s, %s, %s)

                    RETURNING message_id
                    """,
                    (
                        user_id,
                        contact_id,
                        text
                    )
                )

                message_id = cur.fetchone()[0]


                # CREATE NOTIFICATION FOR RECIPIENT

                cur.execute(
                    """
                    INSERT INTO notifications (

                        recipient_id,
                        sender_id,
                        title,
                        message,
                        notification_type,
                        reference_id

                    )

                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        contact_id,
                        user_id,
                        "New message from " +
                            g.current_user["username"],
                        "You have received a new message. Open Messages to read it.",
                        "message",
                        message_id
                    )
                )

                commit()

            return jsonify({
                "success": True,
                "message_id": str(message_id)
            }), 201


        # MARK RECEIVED MESSAGES AS READ

        elif action == "read":

            raw_ids = data.get("message_ids", [])

            if (
                not isinstance(raw_ids, list)
                or len(raw_ids) > 100
            ):

                return jsonify({
                    "error": "Invalid message IDs."
                }), 400

            message_ids = []

            for value in raw_ids:

                if (
                    not isinstance(value, str)
                    or not value.isascii()
                    or not value.isdecimal()
                    or len(value) > 19
                    or not 1 <= int(value) <= 9223372036854775807
                ):

                    return jsonify({
                        "error": "Invalid message ID."
                    }), 400

                message_ids.append(int(value))

            if not message_ids:

                return jsonify({"success": True})


            with db_cursor() as cur:

                cur.execute(
                    """
                    UPDATE messages

                    SET read_at = CURRENT_TIMESTAMP

                    WHERE sender_id = %s
                      AND recipient_id = %s
                      AND message_id = ANY(%s::bigint[])
                      AND read_at IS NULL

                    RETURNING message_id
                    """,
                    (
                        contact_id,
                        user_id,
                        message_ids
                    )
                )

                updated_ids = [
                    row[0] for row in cur.fetchall()
                ]


                # MARK RELATED MESSAGE NOTIFICATIONS AS READ

                if updated_ids:

                    cur.execute(
                        """
                        UPDATE notifications

                        SET read_at = CURRENT_TIMESTAMP

                        WHERE recipient_id = %s
                          AND sender_id = %s
                          AND notification_type = 'message'
                          AND reference_id = ANY(%s::bigint[])
                          AND read_at IS NULL
                        """,
                        (
                            user_id,
                            contact_id,
                            updated_ids
                        )
                    )

                commit()

            return jsonify({"success": True})


        return jsonify({
            "error": "Invalid action."
        }), 400


    # GET CONVERSATION HISTORY

    before = request.args.get("before")
    cursor_filter = ""
    params = [user_id, contact_id, contact_id, user_id]

    if before is not None:
        if (not before.isascii() or not before.isdecimal()
                or len(before) > 19
                or not 1 <= int(before) <= 9223372036854775807):
            return jsonify({"error": "Invalid history cursor."}), 400

        anchor = fetchone(
            """
            SELECT sent_at, message_id
            FROM messages
            WHERE message_id = %s
              AND ((sender_id = %s AND recipient_id = %s)
                OR (sender_id = %s AND recipient_id = %s))
            """,
            (int(before), user_id, contact_id, contact_id, user_id)
        )
        if not anchor:
            return jsonify({"error": "History cursor not found."}), 404

        cursor_filter = "AND (m.sent_at, m.message_id) < (%s, %s)"
        params.extend(anchor)

    rows = fetchall(
        f"""
        SELECT
            m.message_id,
            m.sender_id,
            m.recipient_id,
            m.message_text,
            m.sent_at,
            m.read_at,
            a.file_name,
            a.file_size

        FROM messages m

        LEFT JOIN message_attachments a
            ON a.message_id = m.message_id

        WHERE ((
            m.sender_id = %s
            AND m.recipient_id = %s
        )

        OR (
            m.sender_id = %s
            AND m.recipient_id = %s
        ))
        {cursor_filter}

        ORDER BY m.sent_at DESC, m.message_id DESC

        LIMIT 101
        """,
        tuple(params)
    )

    has_more = len(rows) > 100
    rows = rows[:100]
    conversation = []

    for row in reversed(rows):

        attachment = None

        if row[6] is not None:

            file_prefix = "[File] " + row[6]

            caption = ""

            if row[3].startswith(file_prefix + "\n"):
                caption = row[3][len(file_prefix) + 1:]

            attachment = {

                "filename": row[6],

                "file_size": row[7],

                "caption": caption,

                "download_url": url_for(
                    "download_message_attachment",
                    message_id=row[0]
                ),

                "preview_url": url_for(
                    "message_image_preview",
                    message_id=row[0]
                ) if row[6].lower().endswith(
                    (".png", ".jpg", ".jpeg")
                ) else None

            }

        conversation.append({

            "id": str(row[0]),

            "mine": row[1] == user_id,

            "message": row[3],

            "sent_at": row[4].isoformat(),

            "is_read": row[5] is not None,

            "attachment": attachment

        })

    return jsonify({
        "messages": conversation,
        "has_more": has_more
    })

def valid_attachment_content(extension, content):

    extension = extension.lower().lstrip(".")

    # PDF validation
    if extension == "pdf":
        return content.startswith(b"%PDF-")

    # PNG and JPEG validation
    if extension in ("png", "jpg", "jpeg"):

        try:
            expected_format = (
                "PNG" if extension == "png" else "JPEG"
            )

            with Image.open(
                io.BytesIO(content),
                formats=[expected_format]
            ) as image:

                if image.width * image.height > 20000000:
                    return False

                image.verify()

            return True

        except (
            OSError,
            ValueError,
            Image.DecompressionBombError
        ):
            return False

    # Word and Excel validation
    if extension in ("docx", "xlsx"):

        try:

            with zipfile.ZipFile(io.BytesIO(content)) as archive:

                entries = archive.infolist()

                if len(entries) > 2000:
                    return False

                total_size = sum(
                    item.file_size for item in entries
                )

                if total_size > 50 * 1024 * 1024:
                    return False

                names = archive.namelist()

                if "[Content_Types].xml" not in names:
                    return False

                if any(
                    name.lower().endswith("vbaproject.bin")
                    for name in names
                ):
                    return False

                if extension == "docx":
                    return "word/document.xml" in names

                if extension == "xlsx":
                    return "xl/workbook.xml" in names

        except (zipfile.BadZipFile, OSError, ValueError):

            return False

    return False

@app.route(
    "/api/messages/<int:contact_id>/attachment",
    methods=["POST"]
)
@roles_required("admin", "hr", "manager", "employee")
@limiter.limit("10 per minute")
def upload_message_attachment(contact_id):
    print("ATTACHMENT UPLOAD STARTED", flush=True)

    user_id = g.current_user["user_id"]


    # VERIFY RECIPIENT PERMISSION

    allowed_ids = {
        contact[0]
        for contact in get_message_contacts()
    }

    if contact_id not in allowed_ids:

        return jsonify({
            "error": "You cannot send files to this user."
        }), 403


    # RETRIEVE FILE

    uploaded_file = request.files.get("file")

    if not uploaded_file or not uploaded_file.filename:

        return jsonify({
            "error": "Select a file."
        }), 400


    # SANITIZE FILE NAME

    filename = secure_filename(
        uploaded_file.filename
    )

    if not filename or "." not in filename:

        return jsonify({
            "error": "Invalid filename."
        }), 400

    if len(filename) > 180:

        return jsonify({
            "error": "Filename is too long."
        }), 400


    # VALIDATE EXTENSION

    extension = filename.rsplit(".", 1)[1].lower()

    if extension not in ALLOWED_ATTACHMENT_EXTENSIONS:

        return jsonify({
            "error": "This file type is not supported."
        }), 400


    # VALIDATE FILE SIZE

    file_content = uploaded_file.read(
        MAX_ATTACHMENT_SIZE + 1
    )

    file_size = len(file_content)

    if file_size == 0:

        return jsonify({
            "error": "Empty files are not allowed."
        }), 400

    if file_size > MAX_ATTACHMENT_SIZE:

        return jsonify({
            "error": "File size must not exceed 5 MB."
        }), 400


    # VALIDATE FILE CONTENT
    print("STEP 1: Validating file content", flush=True)
    if not valid_attachment_content(
        extension,
        file_content
    ):

        return jsonify({
            "error": "Invalid or unsupported file content."
        }), 400


    # SAVE MESSAGE AND ATTACHMENT

    print("STEP 2: Saving to database", flush=True)
    with db_cursor() as cur:

        cur.execute(
            """
            INSERT INTO messages (

                sender_id,
                recipient_id,
                message_text

            )

            VALUES (%s, %s, %s)

            RETURNING message_id
            """,
            (
                user_id,
                contact_id,
                "[File] " + filename
            )
        )

        message_id = cur.fetchone()[0]


        # SAVE ATTACHMENT

        cur.execute(
            """
            INSERT INTO message_attachments (

                message_id,
                file_name,
                file_size,
                file_data

            )

            VALUES (%s, %s, %s, %s)
            """,
            (
                message_id,
                filename,
                file_size,
                file_content
            )
        )


        # CREATE NOTIFICATION

        cur.execute(
            """
            INSERT INTO notifications (

                recipient_id,
                sender_id,
                title,
                message,
                notification_type,
                reference_id

            )

            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                contact_id,
                user_id,
                "New file from " +
                    g.current_user["username"],

                "You have received an attachment. "
                "Open Messages to view it.",

                "message",
                message_id
            )
        )

        print("STEP 3: Committing transaction", flush=True)
        commit()
        print("STEP 4: File saved successfully", flush=True)


    return jsonify({

        "success": True,

        "message_id": str(message_id),

        "filename": filename

    }), 201

@app.route("/message-files/<int:message_id>")
@roles_required("admin", "hr", "manager", "employee")
def download_message_attachment(message_id):

    user_id = g.current_user["user_id"]

    if not 1 <= message_id <= 9223372036854775807:

        return "Attachment not found.", 404


    allowed_ids = [
        contact[0]
        for contact in get_message_contacts()
    ]

    if not allowed_ids:

        return "Attachment not found.", 404


    # VERIFY CONVERSATION PARTICIPANT

    attachment = fetchone(
        """
        SELECT

            a.file_name,
            a.file_data

        FROM message_attachments a

        JOIN messages m
            ON a.message_id = m.message_id

        WHERE m.message_id = %s

          AND (

              (
                  m.sender_id = %s

                  AND m.recipient_id =
                      ANY(%s::integer[])
              )

              OR

              (
                  m.recipient_id = %s

                  AND m.sender_id =
                      ANY(%s::integer[])
              )

          )
        """,
        (
            message_id,
            user_id,
            allowed_ids,
            user_id,
            allowed_ids
        )
    )


    if not attachment:

        return "Attachment not found.", 404


    response = send_file(

        io.BytesIO(bytes(attachment[1])),

        download_name=attachment[0],

        as_attachment=True,

        mimetype="application/octet-stream",

        max_age=0

    )

    response.headers["X-Content-Type-Options"] = "nosniff"

    response.headers["Cache-Control"] = "no-store"

    return response

@app.route("/message-preview/<int:message_id>")
@roles_required("admin", "hr", "manager", "employee")
def message_image_preview(message_id):

    user_id = g.current_user["user_id"]

    if not 1 <= message_id <= 9223372036854775807:
        return "Image not found.", 404

    allowed_ids = [
        contact[0]
        for contact in get_message_contacts()
    ]

    attachment = fetchone(
        """
        SELECT
            a.file_name,
            a.file_data

        FROM message_attachments a

        JOIN messages m
            ON a.message_id = m.message_id

        WHERE m.message_id = %s

          AND (
              (
                  m.sender_id = %s
                  AND m.recipient_id = ANY(%s::integer[])
              )
              OR
              (
                  m.recipient_id = %s
                  AND m.sender_id = ANY(%s::integer[])
              )
          )
        """,
        (
            message_id,
            user_id,
            allowed_ids,
            user_id,
            allowed_ids
        )
    )

    if not attachment:
        return "Image not found.", 404

    filename = attachment[0].lower()

    if not filename.endswith((".png", ".jpg", ".jpeg")):
        return "Preview unavailable.", 404

    try:

        with Image.open(
            io.BytesIO(bytes(attachment[1])),
            formats=["PNG", "JPEG"]
        ) as image:

            # Limit excessively large images

            if image.width * image.height > 20000000:
                return "Image is too large to preview.", 400

            image = ImageOps.exif_transpose(image)

            image.thumbnail((640, 640))

            converted = image.convert("RGBA")

            # Create a clean image without original metadata

            thumbnail = Image.new("RGBA", converted.size)

            thumbnail.paste(converted)

            output = io.BytesIO()

            thumbnail.save(output, format="PNG")

            output.seek(0)

    except (
        OSError,
        ValueError,
        Image.DecompressionBombError
    ):

        return "Invalid image.", 400

    response = send_file(
        output,
        mimetype="image/png",
        max_age=0
    )

    response.headers["Cache-Control"] = "no-store"

    response.headers["X-Content-Type-Options"] = "nosniff"

    return response

# =====================================
# ORGANIZATIONAL FILE SHARING
# =====================================
# =====================================
# SHARE ORGANIZATIONAL FILE
# =====================================

@app.route("/files/share", methods=["GET", "POST"])
@roles_required("admin", "hr", "manager", "employee")
@limiter.limit("10 per minute", methods=["POST"])
def share_file():

    user_id = g.current_user["user_id"]

    role = g.current_user["role"]

    recipients = get_message_contacts()

    allowed_ids = {
        str(person[0])
        for person in recipients
    }

    description = ""
    selected_ids = set()
    scope = "selected"
    errors = []

    if request.method == "POST":

        scope = request.form.get(
            "share_scope", "selected"
        )

        description = request.form.get(
            "description", ""
        ).strip()

        selected_ids = set(
            request.form.getlist("recipient_ids")
        )

        target_ids = []


        # VALIDATE DESCRIPTION

        if len(description) > 1000:

            errors.append(
                "Description cannot exceed 1000 characters."
            )

        if "\x00" in description:

            errors.append(
                "Invalid characters in description."
            )


        # DETERMINE RECIPIENTS

        if scope == "selected":

            if not selected_ids:

                errors.append(
                    "Select at least one recipient."
                )

            elif not selected_ids.issubset(allowed_ids):

                errors.append(
                    "One or more recipients are unauthorized."
                )

            else:

                target_ids = [
                    int(person_id)
                    for person_id in selected_ids
                ]


        elif scope == "all":

            if role not in ("admin", "hr"):

                errors.append(
                    "You cannot share files organization-wide."
                )

            else:

                target_ids = [
                    person[0]
                    for person in recipients
                ]


        elif scope == "team":

            if role != "manager":

                errors.append(
                    "This option is restricted to managers."
                )

            else:

                target_ids = [
                    person[0]
                    for person in recipients
                    if person[3] == "employee"
                ]


        else:

            errors.append("Invalid sharing option.")


        if not target_ids and not errors:

            errors.append(
                "No eligible recipients available."
            )


        # RETRIEVE FILE

        uploaded_file = request.files.get("file")

        filename = ""
        file_content = b""
        file_size = 0

        if not uploaded_file or not uploaded_file.filename:

            errors.append("Select a file to share.")

        else:

            filename = secure_filename(
                uploaded_file.filename
            )

            if (
                not filename
                or "." not in filename
                or len(filename) > 180
            ):

                errors.append("Invalid filename.")

            else:

                extension = filename.rsplit(
                    ".", 1
                )[1].lower()

                if extension not in ALLOWED_ATTACHMENT_EXTENSIONS:

                    errors.append(
                        "This file type is not supported."
                    )

                else:

                    file_content = uploaded_file.read(
                        MAX_ATTACHMENT_SIZE + 1
                    )

                    file_size = len(file_content)

                    if file_size == 0:

                        errors.append(
                            "Empty files are not allowed."
                        )

                    elif file_size > MAX_ATTACHMENT_SIZE:

                        errors.append(
                            "File size must not exceed 5 MB."
                        )

                    elif not valid_attachment_content(
                        extension,
                        file_content
                    ):

                        errors.append(
                            "Invalid or unsupported file content."
                        )


        # SAVE FILE AND RECIPIENTS

        if not errors:

            with db_cursor() as cur:

                # Store file once

                cur.execute(
                    """
                    INSERT INTO shared_files (
                        uploaded_by,
                        file_name,
                        file_size,
                        file_data,
                        description
                    )
                    VALUES (%s, %s, %s, %s, %s)

                    RETURNING file_id
                    """,
                    (
                        user_id,
                        filename,
                        file_size,
                        file_content,
                        description
                    )
                )

                file_id = cur.fetchone()[0]


                # Grant recipient access

                cur.executemany(
                    """
                    INSERT INTO shared_file_recipients (
                        file_id,
                        recipient_id
                    )
                    VALUES (%s, %s)
                    """,
                    [
                        (file_id, recipient_id)
                        for recipient_id in target_ids
                    ]
                )


                # CREATE AUTOMATIC NOTIFICATIONS

                cur.executemany(
                    """
                    INSERT INTO notifications (
                        recipient_id,
                        sender_id,
                        title,
                        message,
                        notification_type,
                        reference_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    [
                        (
                            recipient_id,
                            user_id,
                            "New file shared",
                            f"{g.current_user['username']} "
                            "shared a document with you. "
                            "Open Files to view it.",
                            "file_shared",
                            file_id
                        )
                        for recipient_id in target_ids
                    ]
                )

                commit()


            flash(
                f"File shared successfully with "
                f"{len(target_ids)} recipient(s).",
                "success"
            )

            return redirect(
                url_for("files_page", status="sent")
            )


    return render_page(
        "communication/share_file.html",
        "files",
        recipients=recipients,
        description=description,
        selected_ids=selected_ids,
        scope=scope,
        errors=errors
    )
@app.route("/files")
@roles_required("admin", "hr", "manager", "employee")
def files_page():

    user_id = g.current_user["user_id"]

    status = request.args.get("status", "all")

    search = request.args.get("q", "").strip()[:180]
    file_id = request.args.get("file_id", type=int)

    if "file_id" in request.args:

        if (
            file_id is None
            or not 1 <= file_id <= 9223372036854775807
        ):

            return "Invalid file ID.", 400

    if status not in ("all", "received", "sent"):
        status = "all"


    # RETRIEVE FILE STATISTICS

    stats = fetchone(
        """
        SELECT

            COUNT(*),

            COUNT(*) FILTER (
                WHERE f.uploaded_by <> %s
            ),

            COUNT(*) FILTER (
                WHERE f.uploaded_by = %s
            )

        FROM shared_files f

        WHERE f.is_active = TRUE

          AND (
              f.uploaded_by = %s

              OR EXISTS (
                  SELECT 1
                  FROM shared_file_recipients r
                  WHERE r.file_id = f.file_id
                    AND r.recipient_id = %s
              )
          )
        """,
        (
            user_id,
            user_id,
            user_id,
            user_id
        )
    )


    # RETRIEVE AUTHORIZED FILES

    files = fetchall(
        """
        SELECT

            f.file_id,
            f.file_name,
            f.file_size,
            f.description,
            f.uploaded_at,
            u.username,
            f.uploaded_by = %s AS mine,

            CASE
                WHEN f.uploaded_by = %s THEN (
                    SELECT COUNT(*)
                    FROM shared_file_recipients r
                    WHERE r.file_id = f.file_id
                )
                ELSE NULL
            END AS recipient_count

        FROM shared_files f

        JOIN users u
            ON f.uploaded_by = u.user_id

        WHERE f.is_active = TRUE

          AND (
              f.uploaded_by = %s

              OR EXISTS (
                  SELECT 1
                  FROM shared_file_recipients r

                  WHERE r.file_id = f.file_id
                    AND r.recipient_id = %s
              )
          )

          AND (
              %s = 'all'

              OR (
                  %s = 'sent'
                  AND f.uploaded_by = %s
              )

              OR (
                  %s = 'received'
                  AND f.uploaded_by <> %s
              )
          )

          AND (
              STRPOS(
                  LOWER(f.file_name),
                  LOWER(%s)
              ) > 0

              OR STRPOS(
                  LOWER(COALESCE(f.description, '')),
                  LOWER(%s)
              ) > 0
          )
          AND (
    %s::bigint IS NULL
    OR f.file_id = %s
)
          

        ORDER BY f.uploaded_at DESC,
                 f.file_id DESC
                 

        LIMIT 100
        """,
        (
            user_id,
            user_id,
            user_id,
            user_id,
            status,
            status,
            user_id,
            status,
            user_id,
                       search,
            search,
            file_id,
            file_id
        )
    )

    return render_page(
        "communication/files.html",
        "files",
        files=files,
        stats=stats,
        status=status,
                search=search,
        selected_file_id=file_id
    )

# =====================================
# SECURE SHARED FILE DOWNLOAD
# =====================================

@app.route("/shared-files/<int:file_id>/download")
@roles_required("admin", "hr", "manager", "employee")
def download_shared_file(file_id):

    user_id = g.current_user["user_id"]

    if not 1 <= file_id <= 9223372036854775807:
        return "File not found.", 404


    # VERIFY FILE ACCESS

    file = fetchone(
        """
        SELECT

            f.file_name,
            f.file_data

        FROM shared_files f

        WHERE f.file_id = %s
          AND f.is_active = TRUE

          AND (
              f.uploaded_by = %s

              OR EXISTS (
                  SELECT 1
                  FROM shared_file_recipients r

                  WHERE r.file_id = f.file_id
                    AND r.recipient_id = %s
              )
          )
        """,
        (
            file_id,
            user_id,
            user_id
        )
    )


    if not file:

        return "File not found.", 404


    response = send_file(

        io.BytesIO(bytes(file[1])),

        download_name=file[0],

        as_attachment=True,

        mimetype="application/octet-stream",

        max_age=0

    )

    response.headers["Cache-Control"] = "no-store"

    response.headers[
        "X-Content-Type-Options"
    ] = "nosniff"

    return response

# =====================================
# EMPLOYEE TIMESHEET MANAGEMENT
# =====================================
def is_daily_timesheet_locked(cur, timesheet_id, work_date):

    cur.execute("""
        SELECT status
        FROM timesheet_daily_reviews
        WHERE timesheet_id = %s
          AND work_date = %s
    """, (timesheet_id, work_date))

    record = cur.fetchone()

    return (
        record is not None
        and record[0] in ("submitted", "approved")
    )
@app.route("/my-timesheet", methods=["GET", "POST"])
@roles_required("employee", "manager")
def my_timesheet():
    employee_id = g.current_user["employee_id"]
    today = date.today()
    current_week = today - timedelta(days=today.weekday())
    errors = []

    # Determine selected week.
    try:
        selected_date = date.fromisoformat(
            request.args.get("week", current_week.isoformat())
        )
    except ValueError:
        selected_date = current_week

    if selected_date < date.min + timedelta(days=14):
        selected_date = current_week
    selected_date = min(selected_date, today)
    week_start = selected_date - timedelta(days=selected_date.weekday())
    week_end = week_start + timedelta(days=6)
    previous_week = week_start - timedelta(days=7)
    next_week = week_start + timedelta(days=7)

    def return_to_week(message):
        flash(message, "success")
        return redirect(url_for("my_timesheet", week=week_start.isoformat()), code=303)

    # Retrieve projects assigned during the selected week.
    assigned_projects = fetchall(
        """
        SELECT DISTINCT p.pid, p.pname
        FROM emp_project ep
        JOIN project p ON ep.pid = p.pid
        WHERE ep.employee_id = %s
          AND ep.assigned_date <= %s
          AND p.start_date <= %s
          AND p.end_date >= %s
        ORDER BY p.pname
        """,
        (employee_id, week_end, week_end, week_start)
    )

    action = request.form.get("action", "").strip() if request.method == "POST" else ""
        # SUBMIT DAILY TIMESHEET

    if request.method == "POST" and action == "submit_daily":

        try:
            work_date = date.fromisoformat(
                request.form.get("work_date", "")
            )
        except ValueError:
            flash("Invalid work date.", "error")
            return redirect(url_for(
                "my_timesheet",
                week=week_start.isoformat()
            ))

        if not week_start <= work_date <= min(week_end, today):

            flash("Invalid daily timesheet date.", "error")

            return redirect(url_for(
                "my_timesheet",
                week=week_start.isoformat()
            ))

        with db_cursor() as cur:

            # Lock the parent weekly timesheet

            cur.execute("""
                SELECT timesheet_id, status
                FROM timesheets
                WHERE employee_id = %s
                  AND week_start = %s
                FOR UPDATE
            """, (employee_id, week_start))

            sheet = cur.fetchone()

            if not sheet or sheet[1] not in ("draft", "rejected"):

                flash(
                    "This timesheet cannot be submitted.",
                    "error"
                )

                return redirect(url_for(
                    "my_timesheet",
                    week=week_start.isoformat()
                ))

            timesheet_id = sheet[0]

            # Verify work entries for the selected day

            cur.execute("""
                SELECT COUNT(*)
                FROM timesheet_entries
                WHERE timesheet_id = %s
                  AND work_date = %s
            """, (timesheet_id, work_date))

            if cur.fetchone()[0] == 0:

                flash(
                    "Add work entries before submitting.",
                    "error"
                )

                return redirect(url_for(
                    "my_timesheet",
                    week=week_start.isoformat()
                ))

            # Create or resubmit daily review

            cur.execute("""
                INSERT INTO timesheet_daily_reviews (
                    timesheet_id,
                    work_date,
                    status,
                    submitted_at
                )

                VALUES (%s, %s, 'submitted', CURRENT_TIMESTAMP)

                ON CONFLICT (timesheet_id, work_date)

                DO UPDATE SET
                    status = 'submitted',
                    submitted_at = CURRENT_TIMESTAMP,
                    reviewed_by = NULL,
                    reviewed_at = NULL,
                    review_remarks = NULL,
                    updated_at = CURRENT_TIMESTAMP

                WHERE timesheet_daily_reviews.status
                    IN ('draft', 'rejected')

            """, (timesheet_id, work_date))

            if cur.rowcount != 1:

                flash(
                    "This day is already submitted or approved.",
                    "error"
                )

                return redirect(url_for(
                    "my_timesheet",
                    week=week_start.isoformat()
                ))

            commit()

        return return_to_week(
            "Daily timesheet submitted successfully."
        )

    # =====================================
    # SUBMIT TIMESHEET FOR APPROVAL
    # =====================================
    if request.method == "POST" and action == "submit_timesheet":
        sender_id = g.current_user["user_id"]
        role = g.current_user["role"]
        with db_cursor() as cur:
            cur.execute(
                """
                SELECT timesheet_id, status FROM timesheets
                WHERE employee_id = %s AND week_start = %s
                FOR UPDATE
                """, (employee_id, week_start)
            )
            sheet = cur.fetchone()
            if not sheet:
                errors.append("Add work entries before submitting.")
            elif sheet[1] not in ("draft", "rejected"):
                errors.append("This timesheet has already been submitted.")

            if not errors:
                timesheet_id = sheet[0]
                cur.execute(
                    """
                    SELECT COUNT(*), COALESCE(SUM(work_minutes), 0)
                    FROM timesheet_entries WHERE timesheet_id = %s
                    """, (timesheet_id,)
                )
                entry_count, total_minutes = cur.fetchone()
                if entry_count == 0 or total_minutes <= 0:
                    errors.append("An empty timesheet cannot be submitted.")

            reviewers = []
            if not errors:
                if role == "employee":
                    cur.execute(
                        """
                        SELECT DISTINCT u.user_id
                        FROM manager_team mt
                        JOIN employee e ON e.id = mt.manager_employee_id
                        JOIN users u ON u.employee_id = e.id
                        WHERE mt.employee_id = %s
                          AND u.role = 'manager'
                          AND u.is_active = TRUE
                          AND e.employment_status = 'active'
                          AND u.user_id <> %s
                        """, (employee_id, sender_id)
                    )
                    reviewers = [row[0] for row in cur.fetchall()]
                if role == "manager":
                    cur.execute(
                        """
                        SELECT user_id FROM users
                        WHERE role = 'admin' AND is_active = TRUE
                          AND user_id <> %s
                        """, (sender_id,)
                    )
                    reviewers = [row[0] for row in cur.fetchall()]

                if not reviewers:
                    if role == "employee":
                        errors.append(
                            "No active reporting manager is assigned to you. "
                            "Please contact your administrator."
                        )
                    else:
                        errors.append(
                            "No active administrator is available for approval."
                        )

                if not errors:
                    cur.execute(
                        """
                        UPDATE timesheets SET status = 'submitted',
                            submitted_at = CURRENT_TIMESTAMP,
                            reviewed_by = NULL, reviewed_at = NULL,
                            review_remarks = NULL, updated_at = CURRENT_TIMESTAMP
                        WHERE timesheet_id = %s
                        """, (timesheet_id,)
                    )
                    notification_message = (
                        f"{g.current_user['username']} submitted a timesheet for "
                        f"{week_start.strftime('%d %b %Y')} - "
                        f"{week_end.strftime('%d %b %Y')} for your approval."
                    )
                    cur.executemany(
                        """
                        INSERT INTO notifications (recipient_id, sender_id, title,
                            message, notification_type, reference_id)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        [(reviewer_id, sender_id, "Timesheet submitted",
                          notification_message, "timesheet_submitted", timesheet_id)
                         for reviewer_id in reviewers]
                    )
                    commit()
                else:
                    cur.connection.rollback()

        if not errors:
            return return_to_week("Timesheet submitted successfully for approval.")

    # =====================================
    # DELETE WORK ENTRY
    # =====================================
    elif request.method == "POST" and action == "delete":
        entry_id = request.form.get("entry_id", type=int)
        if entry_id is None or not 1 <= entry_id <= 9223372036854775807:
            return "Invalid entry.", 400

        with db_cursor() as cur:
            cur.execute(
                """
                SELECT timesheet_id, status FROM timesheets
                WHERE employee_id = %s AND week_start = %s
                FOR UPDATE
                """, (employee_id, week_start)
            )
            sheet = cur.fetchone()
            if not sheet:
                cur.connection.rollback()
                return "Timesheet not found.", 404
            if sheet[1] not in ("draft", "rejected"):
                cur.connection.rollback()
                return "Timesheet cannot be modified.", 403

            cur.execute("""
                SELECT work_date
                FROM timesheet_entries
                WHERE entry_id = %s
                  AND timesheet_id = %s
            """, (entry_id, sheet[0]))

            existing_entry = cur.fetchone()

            if not existing_entry:

                cur.connection.rollback()

                return "Work entry not found.", 404

            if is_daily_timesheet_locked(
                cur, sheet[0], existing_entry[0]
            ):

                cur.connection.rollback()

                flash(
                    "Submitted or approved daily entries cannot be deleted.",
                    "error"
                )

                return redirect(url_for(
                    "my_timesheet",
                    week=week_start.isoformat()
                ))
            cur.execute(
                """
                DELETE FROM timesheet_entries
                WHERE entry_id = %s AND timesheet_id = %s
                """, (entry_id, sheet[0])
            )
            if cur.rowcount != 1:
                cur.connection.rollback()
                return "Work entry not found.", 404

            cur.execute(
                "UPDATE timesheets SET updated_at = CURRENT_TIMESTAMP WHERE timesheet_id = %s",
                (sheet[0],)
            )
            commit()
        return return_to_week("Work entry deleted successfully.")

    # =====================================
    # ADD OR EDIT WORK ENTRY
    # =====================================
    elif request.method == "POST" and action in ("", "save", "add", "edit"):
        raw_entry_id = request.form.get("entry_id", "").strip()
        edit_entry_id = request.form.get("entry_id", type=int)
        if raw_entry_id and (edit_entry_id is None or not 1 <= edit_entry_id <= 9223372036854775807):
            errors.append("Invalid work entry.")
        if action == "edit" and not raw_entry_id:
            errors.append("Select a work entry to edit.")

        activity_type = request.form.get("activity_type", "")
        description = request.form.get("task_description", "").strip()
        project_id = request.form.get("project_id", type=int)
        hours = request.form.get("hours", type=int)
        minutes = request.form.get("minutes", type=int)
        work_date = None
        try:
            work_date = date.fromisoformat(request.form.get("work_date", ""))
        except ValueError:
            errors.append("Select a valid work date.")

        if work_date:
            if not week_start <= work_date <= week_end:
                errors.append("Work date must belong to the selected week.")
            elif work_date > today:
                errors.append("Future work entries are not allowed.")

        if activity_type not in ("project", "meeting", "training", "internal", "other"):
            errors.append("Select a valid activity.")
        if not description or len(description) > 1000 or "\x00" in description:
            errors.append("Enter a valid task description.")

        total_minutes = 0
        if hours is None or minutes is None or not 0 <= hours <= 24 or not 0 <= minutes <= 59:
            errors.append("Enter a valid working duration.")
        else:
            total_minutes = hours * 60 + minutes
            if not 1 <= total_minutes <= 1440:
                errors.append("Duration must be between 1 minute and 24 hours.")

        if activity_type == "project":
            if project_id not in {project[0] for project in assigned_projects}:
                errors.append("Select one of your assigned projects.")
        else:
            project_id = None

        if not errors:
            with db_cursor() as cur:
                cur.execute("SELECT doj FROM employee WHERE id = %s", (employee_id,))
                employee = cur.fetchone()
                if not employee or (employee[0] and work_date < employee[0]):
                    errors.append("Work date cannot precede your joining date.")

                if not errors and project_id is not None:
                    cur.execute(
                        """
                        SELECT 1 FROM emp_project ep
                        JOIN project p ON ep.pid = p.pid
                        WHERE ep.employee_id = %s AND ep.pid = %s
                          AND ep.assigned_date <= %s
                          AND %s BETWEEN p.start_date AND p.end_date
                        """, (employee_id, project_id, work_date, work_date)
                    )
                    if cur.fetchone() is None:
                        errors.append("Project was not assigned on this work date.")

                if not errors:
                    # Only create a new draft for a new entry.
                    if edit_entry_id is None:
                        cur.execute(
                            """
                            INSERT INTO timesheets (employee_id, week_start)
                            VALUES (%s, %s)
                            ON CONFLICT (employee_id, week_start) DO NOTHING
                            """, (employee_id, week_start)
                        )

                    cur.execute(
                        """
                        SELECT timesheet_id, status FROM timesheets
                        WHERE employee_id = %s AND week_start = %s
                        FOR UPDATE
                        """, (employee_id, week_start)
                    )
                    sheet = cur.fetchone()
                    if not sheet:
                        errors.append("Timesheet not found.")
                    elif sheet[1] not in ("draft", "rejected"):
                        errors.append("This timesheet cannot be modified.")
                    else:
                        timesheet_id = sheet[0]

                                # Check whether the destination date is locked

                if not errors:

                    if is_daily_timesheet_locked(
                        cur, timesheet_id, work_date
                    ):

                        errors.append(
                            "This daily timesheet is submitted "
                            "or approved and cannot be modified."
                        )

                # Check the original date when editing

                if not errors and edit_entry_id is not None:

                    cur.execute("""
                        SELECT work_date
                        FROM timesheet_entries
                        WHERE entry_id = %s
                          AND timesheet_id = %s
                    """, (edit_entry_id, timesheet_id))

                    existing_entry = cur.fetchone()

                    if existing_entry is None:

                        errors.append("Work entry not found.")

                    elif is_daily_timesheet_locked(
                        cur,
                        timesheet_id,
                        existing_entry[0]
                    ):

                        errors.append(
                            "Submitted or approved daily "
                            "entries cannot be edited."
                        )

                if not errors:
                    # Exclude the old entry when calculating edited duration.
                    cur.execute(
                        """
                        SELECT COALESCE(SUM(work_minutes), 0)
                        FROM timesheet_entries
                        WHERE timesheet_id = %s AND work_date = %s
                          AND (%s::bigint IS NULL OR entry_id <> %s)
                        """, (timesheet_id, work_date, edit_entry_id, edit_entry_id)
                    )
                    if cur.fetchone()[0] + total_minutes > 1440:
                        errors.append("Total daily working hours cannot exceed 24.")

                if not errors:
                    if edit_entry_id is None:
                        cur.execute(
                            """
                            INSERT INTO timesheet_entries (timesheet_id, week_start,
                                project_id, work_date, activity_type, task_description, work_minutes)
                            VALUES (%s, %s, %s, %s, %s, %s, %s)
                            """, (timesheet_id, week_start, project_id, work_date,
                                  activity_type, description, total_minutes)
                        )
                    else:
                        cur.execute(
                            """
                            UPDATE timesheet_entries
                            SET project_id = %s, work_date = %s, activity_type = %s,
                                task_description = %s, work_minutes = %s,
                                updated_at = CURRENT_TIMESTAMP
                            WHERE entry_id = %s AND timesheet_id = %s
                            """, (project_id, work_date, activity_type, description,
                                  total_minutes, edit_entry_id, timesheet_id)
                        )
                    cur.execute(
                        "UPDATE timesheets SET updated_at = CURRENT_TIMESTAMP WHERE timesheet_id = %s",
                        (timesheet_id,)
                    )
                    commit()
                else:
                    cur.connection.rollback()

            if not errors:
                message = ("Work entry updated successfully." if edit_entry_id is not None
                           else "Work entry saved successfully.")
                return return_to_week(message)

    elif request.method == "POST":
        return "Invalid timesheet action.", 400

    # =====================================
    # RETRIEVE WEEKLY TIMESHEET AND TOTALS
    # =====================================
    timesheet = fetchone(
        """
        SELECT timesheet_id, status, review_remarks FROM timesheets
        WHERE employee_id = %s AND week_start = %s
        """, (employee_id, week_start)
    )
    entries = []
    status = "draft"
    if timesheet:
        status = timesheet[1]
        entries = fetchall(
            """
            SELECT te.entry_id, te.work_date, te.activity_type,
                   COALESCE(p.pname, 'Internal Activity'),
                   te.task_description, te.work_minutes, te.project_id
            FROM timesheet_entries te
            LEFT JOIN project p ON te.project_id = p.pid
            WHERE te.timesheet_id = %s
            ORDER BY te.work_date, te.entry_id
            """, (timesheet[0],)
        )

    weekly_minutes = sum(entry[5] for entry in entries)
    daily_reviews = {}

    if timesheet:

        review_rows = fetchall("""
            SELECT
                work_date,
                status,
                review_remarks

            FROM timesheet_daily_reviews

            WHERE timesheet_id = %s

        """, (timesheet[0],))

        daily_reviews = {
            row[0]: {
                "status": row[1],
                "remarks": row[2]
            }
            for row in review_rows
        }
    daily_summary = []

    for day in range(7):

        work_day = week_start + timedelta(days=day)

        day_entries = [
            entry for entry in entries
            if entry[1] == work_day
        ]

        day_review = daily_reviews.get(work_day, {})

        day_status = day_review.get("status", "draft")

        if status == "approved" and day_entries:
            day_status = "approved"

        daily_summary.append({
            "date": work_day,
            "day": work_day.strftime("%a"),
            "minutes": sum(
                entry[5] for entry in day_entries
            ),
            "entries": day_entries,
            "status": day_status,
            "remarks": day_review.get("remarks"),
            "can_submit": (
                bool(day_entries)
                and work_day <= today
                and status in ("draft", "rejected")
                and day_status in ("draft", "rejected")
            )
        })
    return render_page(
        "timesheet/my_timesheet.html", "my-timesheet",
        week_start=week_start, week_end=week_end,
        previous_week=previous_week, next_week=next_week,
        current_week=current_week, max_work_date=min(today, week_end),
        assigned_projects=assigned_projects, entries=entries, status=status,
        weekly_minutes=weekly_minutes,
        daily_summary=daily_summary,
        review_remarks=timesheet[2] if timesheet else None,
        form_data=request.form if action not in ("delete", "submit_timesheet") else {},
        errors=errors
    )
# =====================================
# TIMESHEET REVIEW - ADMIN / MANAGER
# Paste above the if __name__ == "__main__": block in app.py.
# =====================================

# =====================================
# TIMESHEET REVIEW - ADMIN / MANAGER
# Paste above the if __name__ == "__main__": block in app.py.
# =====================================
@app.route("/timesheets/daily-review", methods=["GET", "POST"])
@roles_required("admin", "manager")
def review_daily_timesheets():

    user = g.current_user

    reviewer_id = user["user_id"]
    reviewer_employee_id = user["employee_id"]
    is_manager = user["role"] == "manager"

    today = date.today()

    try:
        selected_date = date.fromisoformat(
            request.args.get("date", today.isoformat())
        )
    except ValueError:
        selected_date = today

    selected_date = min(selected_date, today)

    # Restrict access to authorized employees

    scope = """
        t.employee_id IS DISTINCT FROM %s
        AND e.employment_status = 'active'
    """

    scope_params = (reviewer_employee_id,)

    if is_manager:

        scope += """
            AND EXISTS (
                SELECT 1
                FROM manager_team mt
                WHERE mt.manager_employee_id = %s
                  AND mt.employee_id = t.employee_id
            )

            AND EXISTS (
                SELECT 1 FROM users u
                WHERE u.employee_id = t.employee_id
                  AND u.role = 'employee'
                  AND u.is_active = TRUE
            )
        """

        scope_params += (reviewer_employee_id,)

    can_review_sql = "TRUE" if is_manager else """
        EXISTS (
            SELECT 1 FROM users u
            WHERE u.employee_id = t.employee_id
              AND u.role = 'manager'
              AND u.is_active = TRUE
        )
    """

    # APPROVE OR REJECT DAILY TIMESHEET

    if request.method == "POST":

        daily_review_id = request.form.get(
            "daily_review_id", type=int
        )

        decision = request.form.get("decision", "")
        remarks = request.form.get("remarks", "").strip()
        submitted_version = request.form.get(
            "submitted_version", ""
        )

        if not daily_review_id or decision not in (
            "approved", "rejected"
        ):
            return "Invalid review request.", 400

        if len(remarks) > 1000 or "\x00" in remarks:
            return "Invalid remarks.", 400

        if decision == "rejected" and not remarks:

            flash("Enter a reason for rejection.", "error")

            return redirect(url_for(
                "review_daily_timesheets",
                date=selected_date.isoformat()
            ))

        with db_cursor() as cur:

            # Lock the parent timesheet

            cur.execute("""
                SELECT
                    t.timesheet_id,
                    t.employee_id,
                    t.status

                FROM timesheet_daily_reviews dr

                JOIN timesheets t
                    ON t.timesheet_id = dr.timesheet_id

                JOIN employee e
                    ON e.id = t.employee_id

                WHERE dr.daily_review_id = %s
                  AND dr.work_date = %s
                  AND
            """ + scope + """
                  AND (
            """ + can_review_sql + """
                  )

                FOR UPDATE OF t

            """, (
                daily_review_id,
                selected_date
            ) + scope_params)

            sheet = cur.fetchone()

            if not sheet:

                cur.connection.rollback()

                return "Unauthorized daily review.", 403

            timesheet_id, employee_id, weekly_status = sheet

            if weekly_status == "approved":

                cur.connection.rollback()

                flash(
                    "This weekly timesheet is finalized.",
                    "error"
                )

                return redirect(url_for(
                    "review_daily_timesheets",
                    date=selected_date.isoformat()
                ))

            cur.execute("""
                SELECT status, submitted_at
                FROM timesheet_daily_reviews
                WHERE daily_review_id = %s
                FOR UPDATE
            """, (daily_review_id,))

            daily_record = cur.fetchone()

            if (
                not daily_record
                or daily_record[0] != "submitted"
                or not daily_record[1]
                or daily_record[1].isoformat()
                    != submitted_version
            ):

                cur.connection.rollback()

                flash(
                    "This submission has changed or "
                    "has already been reviewed.",
                    "error"
                )

                return redirect(url_for(
                    "review_daily_timesheets",
                    date=selected_date.isoformat()
                ))

            # Update daily approval status

            cur.execute("""
                UPDATE timesheet_daily_reviews

                SET status = %s,
                    reviewed_by = %s,
                    reviewed_at = CURRENT_TIMESTAMP,
                    review_remarks = %s,
                    updated_at = CURRENT_TIMESTAMP

                WHERE daily_review_id = %s

            """, (
                decision,
                reviewer_id,
                remarks or None,
                daily_review_id
            ))

            # Reopen submitted week if a day is rejected

            if (
                decision == "rejected"
                and weekly_status == "submitted"
            ):

                cur.execute("""
                    UPDATE timesheets
                    SET status = 'rejected',
                        reviewed_by = %s,
                        reviewed_at = CURRENT_TIMESTAMP,
                        review_remarks = %s,
                        updated_at = CURRENT_TIMESTAMP

                    WHERE timesheet_id = %s

                """, (
                    reviewer_id,
                    f"Daily timesheet rejected for "
                    f"{selected_date}: {remarks}",
                    timesheet_id
                ))

            # Notify employee

            cur.execute("""
                INSERT INTO notifications (
                    recipient_id,
                    sender_id,
                    title,
                    message,
                    notification_type,
                    reference_id
                )

                SELECT
                    u.user_id,
                    %s,
                    %s,
                    %s,
                    %s,
                    %s

                FROM users u

                WHERE u.employee_id = %s
                  AND u.is_active = TRUE
                  AND u.user_id <> %s

            """, (
                reviewer_id,
                f"Daily timesheet {decision}",
                f"Your timesheet for "
                f"{selected_date:%d %b %Y} "
                f"was {decision}.",
                "timesheet_" + decision,
                timesheet_id,
                employee_id,
                reviewer_id
            ))

            commit()

        flash(
            f"Daily timesheet {decision} successfully.",
            "success"
        )

        return redirect(url_for(
            "review_daily_timesheets",
            date=selected_date.isoformat()
        ), code=303)

    # RETRIEVE ONLY THE SELECTED DAY'S TIMESHEETS

    rows = fetchall("""
        SELECT
            dr.daily_review_id,
            e.name,
            dr.work_date,
            dr.status,

            COALESCE((
                SELECT SUM(te.work_minutes)

                FROM timesheet_entries te

                WHERE te.timesheet_id = t.timesheet_id
                  AND te.work_date = dr.work_date

            ), 0),

            dr.submitted_at,
            t.timesheet_id,
            dr.review_remarks,
            (""" + can_review_sql + """),
            t.status

        FROM timesheet_daily_reviews dr

        JOIN timesheets t
            ON t.timesheet_id = dr.timesheet_id

        JOIN employee e
            ON e.id = t.employee_id

        WHERE dr.work_date = %s

          AND dr.status IN (
              'submitted',
              'approved',
              'rejected'
          )

          AND
    """ + scope + """

        ORDER BY e.name

    """, (selected_date,) + scope_params)

    # Retrieve work entries for the authorized employees

    daily_timesheets = []

    for row in rows:

        entries = fetchall("""
            SELECT
                te.activity_type,
                COALESCE(p.pname, 'Internal Activity'),
                te.task_description,
                te.work_minutes

            FROM timesheet_entries te

            LEFT JOIN project p
                ON p.pid = te.project_id

            JOIN timesheets t
                ON t.timesheet_id = te.timesheet_id

            JOIN employee e
                ON e.id = t.employee_id

            WHERE te.timesheet_id = %s
              AND te.work_date = %s
              AND
        """ + scope + """
            ORDER BY te.entry_id
        """, (
            row[6],
            selected_date
        ) + scope_params)

        daily_timesheets.append({
            "id": row[0],
            "name": row[1],
            "date": row[2],
            "status": row[3],
            "minutes": row[4],
            "submitted_at": row[5],
            "remarks": row[7],
            "can_review": (
                row[8]
                and row[3] == "submitted"
                and row[9] != "approved"
            ),
            "entries": entries
        })

    return render_page(
        "timesheet/daily_review.html",
        "review-timesheets",
        daily_timesheets=daily_timesheets,
        selected_date=selected_date,
        current_date=today,
        is_manager=is_manager
    )
@app.route('/timesheets/review', methods=['GET', 'POST'])
@roles_required('admin', 'manager')
def review_timesheets():
    user = g.current_user
    reviewer_id = user['user_id']
    reviewer_employee_id = user['employee_id']
    is_manager = user['role'] == 'manager'

    # A manager can review only currently assigned, active employees.
    # Admin can view all submitted records, but decide only manager timesheets.
    scope = 't.employee_id IS DISTINCT FROM %s'
    scope_params = (reviewer_employee_id,)
    if is_manager:
        scope += """
            AND e.employment_status = 'active'
            AND EXISTS (
                SELECT 1 FROM manager_team mt
                WHERE mt.manager_employee_id = %s
                  AND mt.employee_id = t.employee_id
            )
            AND EXISTS (
                SELECT 1 FROM users u
                WHERE u.employee_id = t.employee_id
                  AND u.role = 'employee' AND u.is_active = TRUE
            )
        """
        scope_params += (reviewer_employee_id,)

    # Keep viewing and approval permissions separate. The manager's
    # existing scope already limits access to assigned active employees.
    can_review_sql = "TRUE" if is_manager else """
        EXISTS (
            SELECT 1 FROM users tu
            WHERE tu.employee_id = t.employee_id
              AND tu.role = 'manager'
        )
    """

    status_filter = request.args.get('status', 'submitted')
    if status_filter not in ('submitted', 'approved', 'rejected', 'all'):
        status_filter = 'submitted'
    search = request.args.get('q', '').strip()[:100].replace('\x00', '')
    selected_id = request.args.get('timesheet_id', type=int)
    errors = []
    form_remarks = ''

    if request.method == 'POST':
        selected_id = request.form.get('timesheet_id', type=int)
        decision = request.form.get('decision', '')
        form_remarks = request.form.get('remarks', '').strip()
        submitted_version = request.form.get('submitted_version', '')
        if selected_id is None or not 1 <= selected_id <= 9223372036854775807:
            return 'Invalid timesheet.', 400
        if decision not in ('approved', 'rejected'):
            errors.append('Select Approve or Reject.')
        if len(form_remarks) > 1000 or '\x00' in form_remarks:
            errors.append('Remarks must be no more than 1000 characters and contain no null characters.')
        if decision == 'rejected' and not form_remarks:
            errors.append('Enter a reason for rejection.')

        if not errors:
            with db_cursor() as cur:
                cur.execute(
                    """SELECT t.employee_id, t.week_start, t.status, t.submitted_at
                       FROM timesheets t JOIN employee e ON e.id = t.employee_id
                       WHERE t.timesheet_id = %s AND """ + scope +
                    ' AND (' + can_review_sql + ') FOR UPDATE OF t',
                    (selected_id,) + scope_params
                )
                sheet = cur.fetchone()
                if not sheet:
                    get_db().rollback()
                    return 'Timesheet not found or you are not its authorized approver.', 404
                if sheet[2] != 'submitted':
                    errors.append('This timesheet is no longer awaiting approval.')
                elif not sheet[3] or sheet[3].isoformat() != submitted_version:
                    errors.append('The timesheet has changed since you opened it. Review the latest entries before deciding.')
                else:
                    cur.execute(
                        """UPDATE timesheets SET status = %s, reviewed_by = %s,
                           reviewed_at = CURRENT_TIMESTAMP, review_remarks = %s,
                           updated_at = CURRENT_TIMESTAMP
                           WHERE timesheet_id = %s AND status = 'submitted'""",
                        (decision, reviewer_id, form_remarks or None, selected_id)
                    )
                    title = 'Timesheet approved' if decision == 'approved' else 'Timesheet rejected'
                    message = (
                        f'Your timesheet for the week starting {sheet[1]:%d %b %Y} '
                        f'was {decision}. Open My Timesheet to see the result.'
                    )
                    # Notification and review are committed together.
                    cur.execute(
                        """INSERT INTO notifications
                           (recipient_id, sender_id, title, message, notification_type, reference_id)
                           SELECT u.user_id, %s, %s, %s, %s, %s
                           FROM users u WHERE u.employee_id = %s
                           AND u.is_active = TRUE AND u.user_id <> %s""",
                        (reviewer_id, title, message, 'timesheet_' + decision,
                         selected_id, sheet[0], reviewer_id)
                    )
                    commit()
                if errors:
                    get_db().rollback()

            if not errors:
                flash('Timesheet ' + decision + ' successfully.', 'success')
                return redirect(url_for('review_timesheets', status=decision,
                                        timesheet_id=selected_id, q=search), code=303)

    if selected_id is not None and not 1 <= selected_id <= 9223372036854775807:
        return 'Invalid timesheet.', 400

    rows = fetchall(
        """SELECT t.timesheet_id, e.name, t.week_start, t.status,
                  COALESCE((SELECT SUM(te.work_minutes) FROM timesheet_entries te
                            WHERE te.timesheet_id = t.timesheet_id), 0), t.submitted_at,
                  (""" + can_review_sql + """)
           FROM timesheets t JOIN employee e ON e.id = t.employee_id
           WHERE t.status IN ('submitted', 'approved', 'rejected')
             AND (%s = 'all' OR t.status = %s)
             AND (%s = '' OR STRPOS(LOWER(e.name), LOWER(%s)) > 0)
             AND """ + scope + """
           ORDER BY t.week_start DESC, t.timesheet_id DESC LIMIT 100""",
        (status_filter, status_filter, search, search) + scope_params
    )

    selected = None
    entries = []
    if selected_id is not None:
        selected = fetchone(
            """SELECT t.timesheet_id, e.name, t.week_start, t.status,
                      t.submitted_at, t.reviewed_at, t.review_remarks,
                      (SELECT username FROM users WHERE user_id = t.reviewed_by),
                      (""" + can_review_sql + """)
               FROM timesheets t JOIN employee e ON e.id = t.employee_id
               WHERE t.timesheet_id = %s
                 AND t.status IN ('submitted', 'approved', 'rejected') AND """ + scope,
            (selected_id,) + scope_params
        )
        if not selected:
            return 'Timesheet not found or not accessible.', 404
        # Reapply scope when fetching entry details.
        entries = fetchall(
            """SELECT te.work_date, te.activity_type, COALESCE(p.pname, '—'),
                      te.task_description, te.work_minutes
               FROM timesheet_entries te JOIN timesheets t ON t.timesheet_id = te.timesheet_id
               JOIN employee e ON e.id = t.employee_id
               LEFT JOIN project p ON p.pid = te.project_id
               WHERE t.timesheet_id = %s
                 AND t.status IN ('submitted', 'approved', 'rejected') AND """ + scope +
            ' ORDER BY te.work_date, te.entry_id',
            (selected_id,) + scope_params
        )

    return render_page('timesheet/review_timesheets.html', 'review-timesheets',
                       rows=rows, selected=selected, entries=entries,
                       total_minutes=sum(row[4] for row in entries),
                       status_filter=status_filter, search=search,
                       errors=errors, form_remarks=form_remarks,
                       is_manager=is_manager)
# =====================================
# LEAVE TYPE MANAGEMENT
# =====================================

# Step 40.5.6: paste into app.py in place of the old leave_types_page route.
# Uses the application's existing Flask, date, Decimal, psycopg2 and DB helpers.

LEAVE_POLICY_COLUMNS = (
    'leave_type_id', 'leave_name', 'leave_code', 'description',
    'annual_allocation', 'is_paid', 'allow_half_day',
    'allow_carry_forward', 'max_carry_forward', 'requires_document',
    'minimum_notice_days', 'exclude_weekends', 'is_active',
    'entitlement_type', 'credit_frequency', 'prorate_on_joining',
    'maximum_balance', 'effective_from', 'effective_until',
    'carry_forward_expiry_days', 'minimum_leave_days',
    'maximum_consecutive_days', 'maximum_requests_per_year',
    'allow_past_dates', 'maximum_advance_days', 'exclude_public_holidays',
    'sandwich_rule', 'minimum_service_days', 'allow_hourly_leave',
    'department_scope', 'designation_scope'
)

LEAVE_POLICY_DEFAULTS = {
    'leave_name': '', 'leave_code': '', 'description': '',
    'annual_allocation': '0', 'is_paid': '1', 'allow_half_day': '',
    'allow_carry_forward': '', 'max_carry_forward': '0',
    'requires_document': '', 'minimum_notice_days': '0',
    'exclude_weekends': '1', 'entitlement_type': 'fixed',
    'credit_frequency': 'annual', 'prorate_on_joining': '',
    'maximum_balance': '', 'effective_from': '', 'effective_until': '',
    'carry_forward_expiry_days': '', 'minimum_leave_days': '0.5',
    'maximum_consecutive_days': '', 'maximum_requests_per_year': '',
    'allow_past_dates': '1', 'maximum_advance_days': '',
    'exclude_public_holidays': '1', 'sandwich_rule': '',
    'minimum_service_days': '0', 'allow_hourly_leave': '',
    'department_scope': 'all', 'designation_scope': 'all'
}


def validate_advanced_leave_policy(form):
    errors = []

    def flag(key):
        return form.get(key, '').lower() in ('1', 'on', 'true', 'yes')

    def choice(key, options, label):
        value = form.get(key, '')
        if value not in options:
            errors.append(f'Select a valid {label}.')
        return value

    def number(key, label, minimum=0, optional=False):
        raw = form.get(key, '').strip()
        if optional and not raw:
            return None
        try:
            value = Decimal(raw)
            if (not value.is_finite() or value < Decimal(str(minimum))
                    or value > Decimal('9999.99')
                    or value != value.quantize(Decimal('0.01'))):
                raise ValueError
            return value
        except (InvalidOperation, ValueError):
            errors.append(f'{label} must be between {minimum} and 9999.99, with at most two decimal places.')
            return None if optional else Decimal(str(minimum))

    def integer(key, label, minimum=0, maximum=36500, optional=False):
        raw = form.get(key, '').strip()
        if optional and not raw:
            return None
        try:
            value = int(raw)
            if not minimum <= value <= maximum:
                raise ValueError
            return value
        except ValueError:
            errors.append(f'{label} must be a whole number between {minimum} and {maximum}.')
            return None if optional else minimum

    def date_value(key, label):
        raw = form.get(key, '').strip()
        if not raw:
            return None
        try:
            return date.fromisoformat(raw)
        except ValueError:
            errors.append(f'Enter a valid {label}.')
            return None

    name = form.get('leave_name', '').strip()
    code = form.get('leave_code', '').strip().upper()
    description = form.get('description', '').strip()
    if not name or len(name) > 100:
        errors.append('Leave name is required and must not exceed 100 characters.')
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9_-]{0,19}', code):
        errors.append('Leave code must contain 1–20 letters, numbers, underscores or hyphens and start with a letter or number.')
    if len(description) > 500:
        errors.append('Description must not exceed 500 characters.')

    if form.get('is_paid', '').lower() not in ('1', '0', 'true', 'false', 'on', 'yes', 'no'):
        errors.append('Select paid or unpaid leave.')

    values = dict(
        leave_name=name, leave_code=code, description=description,
        is_paid=flag('is_paid'), allow_half_day=flag('allow_half_day'),
        allow_carry_forward=flag('allow_carry_forward'),
        requires_document=flag('requires_document'),
        exclude_weekends=flag('exclude_weekends'),
        entitlement_type=choice('entitlement_type', ('fixed', 'experience', 'attendance', 'grant'), 'entitlement type'),
        credit_frequency=choice('credit_frequency', ('annual', 'half_yearly', 'quarterly', 'monthly'), 'credit frequency'),
        prorate_on_joining=flag('prorate_on_joining'),
        allow_past_dates=flag('allow_past_dates'),
        exclude_public_holidays=flag('exclude_public_holidays'),
        sandwich_rule=flag('sandwich_rule'),
        allow_hourly_leave=flag('allow_hourly_leave'),
        department_scope=choice('department_scope', ('all', 'selected'), 'department scope'),
        designation_scope=choice('designation_scope', ('all', 'selected'), 'designation scope'),
    )
    # Disabled entitlement inputs are not submitted by the browser.
    finite_entitlement = values['is_paid'] and values['entitlement_type'] != 'grant'
    values['annual_allocation'] = number('annual_allocation', 'Annual allocation') if finite_entitlement else Decimal('0')
    values['maximum_balance'] = number('maximum_balance', 'Maximum balance', optional=True) if values['is_paid'] else None
    if not values['is_paid']:
        values.update(entitlement_type='fixed', credit_frequency='annual',
                      prorate_on_joining=False, allow_carry_forward=False)
    elif values['entitlement_type'] == 'grant':
        values.update(credit_frequency='annual', prorate_on_joining=False)
    values['max_carry_forward'] = number('max_carry_forward', 'Maximum carry forward') if values['allow_carry_forward'] else Decimal('0')
    values['carry_forward_expiry_days'] = integer('carry_forward_expiry_days', 'Carry-forward expiry', 1, optional=True) if values['allow_carry_forward'] else None
    values['minimum_notice_days'] = integer('minimum_notice_days', 'Minimum notice', maximum=3650)
    values['minimum_service_days'] = integer('minimum_service_days', 'Minimum service period')
    values['maximum_requests_per_year'] = integer('maximum_requests_per_year', 'Maximum requests', 1, optional=True)
    values['maximum_advance_days'] = integer('maximum_advance_days', 'Maximum advance days', optional=True)
    values['minimum_leave_days'] = number('minimum_leave_days', 'Minimum leave duration', '0.01')
    values['maximum_consecutive_days'] = number('maximum_consecutive_days', 'Maximum consecutive days', '0.01', optional=True)
    values['effective_from'] = date_value('effective_from', 'effective start date')
    values['effective_until'] = date_value('effective_until', 'effective end date')

    if (values['effective_from'] and values['effective_until']
            and values['effective_until'] < values['effective_from']):
        errors.append('Effective end date cannot be before the start date.')
    if (values['maximum_consecutive_days'] is not None
            and values['maximum_consecutive_days'] < values['minimum_leave_days']):
        errors.append('Maximum consecutive days cannot be less than minimum leave duration.')
    if values['allow_carry_forward'] and values['max_carry_forward'] <= 0:
        errors.append('Enter a positive carry-forward limit when carry forward is enabled.')

    def selected_ids(key, scope, label):
        if scope == 'all':
            return []
        result = []
        for raw in form.getlist(key):
            try:
                item = int(raw)
                if not 1 <= item <= 2147483647:
                    raise ValueError
                result.append(item)
            except ValueError:
                errors.append(f'Invalid {label} selection.')
        if not result:
            errors.append(f'Select at least one {label}.')
        return sorted(set(result))

    departments = selected_ids('department_ids', values['department_scope'], 'department')
    designations = selected_ids('designation_ids', values['designation_scope'], 'designation')
    ids = form.getlist('exception_employee_id')
    modes = form.getlist('exception_applicability')
    reasons = form.getlist('exception_reason')
    exceptions = []
    seen = set()
    if not len(ids) == len(modes) == len(reasons):
        errors.append('Employee exception fields are incomplete.')
    else:
        for raw_id, mode, reason in zip(ids, modes, reasons):
            reason = reason.strip()
            try:
                employee_id = int(raw_id)
                if not 1 <= employee_id <= 2147483647:
                    raise ValueError
            except ValueError:
                errors.append('Select a valid employee for each exception.')
                continue
            if employee_id in seen:
                errors.append('An employee can have only one exception per policy.')
                continue
            seen.add(employee_id)
            if mode not in ('include', 'exclude'):
                errors.append('Select include or exclude for each employee exception.')
            if not reason or len(reason) > 500:
                errors.append('Each employee exception requires a reason of up to 500 characters.')
            exceptions.append((employee_id, mode, reason))

    return values, departments, designations, exceptions, errors


@app.route('/leave-types', methods=['GET', 'POST'])
@roles_required('admin', 'hr')
def leave_types_page():
        # Only Admin can create or modify leave policies

    can_manage_policy = g.current_user["role"] == "admin"

    if request.method == "POST" and not can_manage_policy:
        return render_template("access_denied.html"), 403
    errors = []
    form_data = {}
    edit_id = request.args.get('edit', type=int)
    if edit_id is not None and not 1 <= edit_id <= 2147483647:
        edit_id = None
    submitted_departments = []
    submitted_designations = []
    submitted_exceptions = []
    saving = False

    if request.method == 'POST':
        action = request.form.get('action', '')
        raw_id = request.form.get('leave_type_id', '').strip()
        policy_id = None
        if raw_id:
            try:
                policy_id = int(raw_id)
                if not 1 <= policy_id <= 2147483647:
                    raise ValueError
            except ValueError:
                policy_id = None
                errors.append('Invalid leave policy ID.')
        if action == 'save':
            saving = True
            edit_id = policy_id
            form_data = request.form.to_dict()
            submitted_departments = request.form.getlist('department_ids')
            submitted_designations = request.form.getlist('designation_ids')
            ids = request.form.getlist('exception_employee_id')
            modes = request.form.getlist('exception_applicability')
            reasons = request.form.getlist('exception_reason')
            submitted_exceptions = [
                {'employee_id': ids[i] if i < len(ids) else '',
                 'applicability': modes[i] if i < len(modes) else '',
                 'reason': reasons[i] if i < len(reasons) else ''}
                for i in range(max(len(ids), len(modes), len(reasons)))
            ]
            if request.form.get('policy_version') != '2':
                errors.append('The advanced leave policy form is required. Complete the policy wizard upgrade before saving.')
            else:
                values, department_ids, designation_ids, exceptions, validation_errors = validate_advanced_leave_policy(request.form)
                errors.extend(validation_errors)

            if not errors:
                try:
                    with db_cursor() as cur:
                        # Serialize policy writes, including case-insensitive duplicate checks.
                        cur.execute('LOCK TABLE leave_types IN SHARE ROW EXCLUSIVE MODE')
                        if policy_id is not None:
                            cur.execute('SELECT is_paid FROM leave_types WHERE leave_type_id = %s FOR UPDATE', (policy_id,))
                            existing = cur.fetchone()
                            if not existing:
                                errors.append('Leave policy not found.')
                            elif existing[0] != values['is_paid']:
                                cur.execute('''SELECT EXISTS (SELECT 1 FROM leave_balances WHERE leave_type_id = %s)
                                    OR EXISTS (SELECT 1 FROM leave_requests WHERE leave_type_id = %s)''', (policy_id, policy_id))
                                if cur.fetchone()[0]:
                                    errors.append('Paid/unpaid status cannot be changed after balances or requests exist. Create a new policy instead.')

                        cur.execute('''SELECT 1 FROM leave_types
                            WHERE (LOWER(leave_name) = LOWER(%s) OR LOWER(leave_code) = LOWER(%s))
                            AND leave_type_id <> %s''', (values['leave_name'], values['leave_code'], policy_id or 0))
                        if cur.fetchone():
                            errors.append('Leave name or code already exists.')

                        # Verify that every selected department/designation exists and is active.
                        if department_ids:
                            cur.execute('SELECT department_id FROM department WHERE is_active = TRUE AND department_id = ANY(%s) FOR SHARE', (department_ids,))
                            if {row[0] for row in cur.fetchall()} != set(department_ids):
                                errors.append('Select only active departments.')
                        if designation_ids:
                            cur.execute('''SELECT d.designation_id, d.department_id FROM designation d
                                JOIN department dep ON dep.department_id = d.department_id
                                WHERE d.is_active = TRUE AND dep.is_active = TRUE
                                AND d.designation_id = ANY(%s) FOR SHARE OF d, dep''', (designation_ids,))
                            rows = cur.fetchall()
                            if {row[0] for row in rows} != set(designation_ids):
                                errors.append('Select only active designations in active departments.')
                            if department_ids and any(row[1] not in department_ids for row in rows):
                                errors.append('Selected designations must belong to the selected departments.')
                        if exceptions:
                            exception_ids = [item[0] for item in exceptions]
                            cur.execute('SELECT id, employment_status FROM employee WHERE id = ANY(%s) FOR SHARE', (exception_ids,))
                            statuses = dict(cur.fetchall())
                            if any(item[0] not in statuses for item in exceptions):
                                errors.append('One or more employee exceptions refer to an unknown employee.')
                            if any(mode == 'include' and statuses.get(eid) != 'active' for eid, mode, _ in exceptions):
                                errors.append('Only active employees can be explicitly included.')

                        if errors:
                            get_db().rollback()
                        else:
                            columns = list(values)  # Fixed keys from server-side validator; never user-provided SQL identifiers.
                            parameters = [values[key] for key in columns]
                            if policy_id is None:
                                cur.execute('INSERT INTO leave_types (' + ', '.join(columns) + ', created_by) VALUES (' + ', '.join(['%s'] * (len(columns) + 1)) + ') RETURNING leave_type_id', tuple(parameters + [g.current_user['user_id']]))
                                policy_id = cur.fetchone()[0]
                            else:
                                cur.execute('UPDATE leave_types SET ' + ', '.join(key + ' = %s' for key in columns) + ', updated_at = CURRENT_TIMESTAMP WHERE leave_type_id = %s', tuple(parameters + [policy_id]))

                            # Replace group mappings in the same transaction as the policy.
                            cur.execute('DELETE FROM leave_policy_departments WHERE leave_type_id = %s', (policy_id,))
                            if department_ids:
                                cur.executemany('INSERT INTO leave_policy_departments (leave_type_id, department_id) VALUES (%s, %s)', [(policy_id, item) for item in department_ids])
                            cur.execute('DELETE FROM leave_policy_designations WHERE leave_type_id = %s', (policy_id,))
                            if designation_ids:
                                cur.executemany('INSERT INTO leave_policy_designations (leave_type_id, designation_id) VALUES (%s, %s)', [(policy_id, item) for item in designation_ids])

                            # Preserve creation timestamps for existing employee exceptions.
                            exception_ids = [item[0] for item in exceptions]
                            if exception_ids:
                                cur.execute('DELETE FROM leave_policy_employees WHERE leave_type_id = %s AND NOT (employee_id = ANY(%s))', (policy_id, exception_ids))
                                cur.executemany('''INSERT INTO leave_policy_employees
                                    (leave_type_id, employee_id, applicability, reason, configured_by)
                                    VALUES (%s, %s, %s, %s, %s)
                                    ON CONFLICT (leave_type_id, employee_id) DO UPDATE SET
                                    applicability = EXCLUDED.applicability,
                                    reason = EXCLUDED.reason,
                                    configured_by = EXCLUDED.configured_by,
                                    updated_at = CURRENT_TIMESTAMP
                                    WHERE leave_policy_employees.applicability IS DISTINCT FROM EXCLUDED.applicability
                                    OR leave_policy_employees.reason IS DISTINCT FROM EXCLUDED.reason''',
                                    [(policy_id, eid, mode, reason, g.current_user['user_id']) for eid, mode, reason in exceptions])
                            else:
                                cur.execute('DELETE FROM leave_policy_employees WHERE leave_type_id = %s', (policy_id,))
                            commit()
                except IntegrityError:
                    get_db().rollback()
                    errors.append('Unable to save the policy because a database constraint was violated. Verify the policy and selections.')
                if not errors:
                    flash('Leave policy saved successfully.', 'success')
                    return redirect(url_for('leave_types_page'))

        elif action in ('activate', 'deactivate'):
            if policy_id is None:
                errors.append('Select a valid leave policy.')
            if not errors:
                with db_cursor() as cur:
                    cur.execute('UPDATE leave_types SET is_active = %s, updated_at = CURRENT_TIMESTAMP WHERE leave_type_id = %s', (action == 'activate', policy_id))
                    if cur.rowcount == 0:
                        get_db().rollback()
                        errors.append('Leave policy not found.')
                    else:
                        commit()
                if not errors:
                    flash('Leave policy status updated successfully.', 'success')
                    return redirect(url_for('leave_types_page'))
        else:
            errors.append('Invalid policy action.')

    # Read data for the existing list and upcoming four-step wizard.
    leave_types = fetchall('SELECT ' + ', '.join(LEAVE_POLICY_COLUMNS) + ' FROM leave_types ORDER BY leave_name')
    policy_records = [dict(zip(LEAVE_POLICY_COLUMNS, row)) for row in leave_types]
    edit_policy = next((row for row in policy_records if row['leave_type_id'] == edit_id), None)
    if edit_id is not None and edit_policy is None and not saving:
        errors.append('Leave policy not found.')
    # Active and inactive entries are supplied so saved selections remain visible.
    departments = fetchall('SELECT department_id, department_name, is_active FROM department ORDER BY department_name')
    designations = fetchall('''SELECT d.designation_id, d.designation_name, d.department_id,
        (d.is_active AND dep.is_active) AS is_active
        FROM designation d JOIN department dep ON dep.department_id = d.department_id
        ORDER BY d.designation_name''')
    employees = fetchall('SELECT id, name, employment_status FROM employee ORDER BY name, id')

    policy_values = LEAVE_POLICY_DEFAULTS.copy()
    if saving:
        for key in policy_values:
            policy_values[key] = request.form.get(key, '')
    elif edit_policy:
        for key in policy_values:
            value = edit_policy[key]
            policy_values[key] = ('1' if value else '') if isinstance(value, bool) else ('' if value is None else str(value))
        submitted_departments = [str(row[0]) for row in fetchall('SELECT department_id FROM leave_policy_departments WHERE leave_type_id = %s ORDER BY department_id', (edit_id,))]
        submitted_designations = [str(row[0]) for row in fetchall('SELECT designation_id FROM leave_policy_designations WHERE leave_type_id = %s ORDER BY designation_id', (edit_id,))]
        submitted_exceptions = [dict(employee_id=str(row[0]), applicability=row[1], reason=row[2]) for row in fetchall('SELECT employee_id, applicability, reason FROM leave_policy_employees WHERE leave_type_id = %s ORDER BY employee_id', (edit_id,))]

    active_types = sum(1 for row in leave_types if row[12])
    return render_page('leave/leave_types.html', 'leave-types',
        leave_types=leave_types, policy_records=policy_records,
        total_types=len(leave_types), active_types=active_types,
        inactive_types=len(leave_types) - active_types,
        errors=errors, form_data=form_data, policy_values=policy_values,
        edit_id=edit_id, edit_policy=edit_policy,
        departments=departments, designations=designations, employees=employees,
        selected_department_ids=submitted_departments,
        selected_designation_ids=submitted_designations,
       employee_exceptions=submitted_exceptions,
can_manage_policy=can_manage_policy)

# =========================================
# LEAVE BALANCE MANAGEMENT DASHBOARD
# =========================================

@app.route("/leave-balances", methods=["GET", "POST"])
@roles_required("admin", "hr")
def leave_balances_page():

    # Prevent old manual allocation requests.

    if request.method == "POST":

        flash(
            "Manual leave allocation is disabled. "
            "Audited balance adjustments will be "
            "available in a later update.",
            "error"
        )

        return redirect(
            url_for(
                "leave_balances_page",
                year=date.today().year
            )
        )


    # Retrieve dashboard context.

    context = build_leave_dashboard_context(
        request.args
    )


    # Render the redesigned dashboard.

    return render_page(

        "leave/leave_balances.html",

        "leave-balances",

        **context

    )
# =========================================
# LEAVE POLICY ELIGIBILITY ENGINE
# =========================================

def get_eligible_leave_policies(
    cur,
    as_of_date,
    employee_id=None
):

    cur.execute(
        """
        WITH params AS (

            SELECT
                %s::date AS as_of_date,
                %s::integer AS employee_id

        )

        SELECT

            e.id AS employee_id,

            e.name AS employee_name,

            e.doj AS joining_date,

            lt.leave_type_id,

            lt.leave_name,

            lt.leave_code,

            lt.is_paid,

            lt.entitlement_type,

            lt.annual_allocation,

            lt.credit_frequency,

            lt.prorate_on_joining,

            lt.maximum_balance,

            lt.allow_carry_forward,

            lt.max_carry_forward,

            lt.carry_forward_expiry_days,

            lt.effective_from,

            lt.effective_until,

            lt.minimum_service_days,

            GREATEST(
                e.doj + lt.minimum_service_days,
                COALESCE(lt.effective_from, e.doj)
            ) AS eligibility_start_date

        FROM employee e

        CROSS JOIN leave_types lt

        CROSS JOIN params p

        LEFT JOIN designation d
            ON d.designation_id = e.designation_id

        LEFT JOIN department dep
            ON dep.department_id = d.department_id

        LEFT JOIN leave_policy_employees lpe
            ON lpe.employee_id = e.id
            AND lpe.leave_type_id = lt.leave_type_id


        WHERE e.employment_status = 'active'

          AND e.doj <= p.as_of_date

          AND lt.is_active = TRUE


          -- OPTIONAL INDIVIDUAL EMPLOYEE FILTER

          AND (
                p.employee_id IS NULL
                OR e.id = p.employee_id
          )


          -- POLICY EFFECTIVE DATE

          AND (
                lt.effective_from IS NULL
                OR lt.effective_from <= p.as_of_date
          )


          -- POLICY EXPIRY DATE

          AND (
                lt.effective_until IS NULL
                OR lt.effective_until >= p.as_of_date
          )


          -- MINIMUM SERVICE PERIOD

          AND (
                p.as_of_date - e.doj
                >= lt.minimum_service_days
          )


          -- EMPLOYEE EXCLUSION

          AND lpe.applicability
              IS DISTINCT FROM 'exclude'


          -- DEPARTMENT AND DESIGNATION ELIGIBILITY

          AND (

                lpe.applicability = 'include'

                OR (

                    (

                        lt.department_scope = 'all'

                        OR (

                            lt.department_scope = 'selected'

                            AND dep.is_active = TRUE

                            AND EXISTS (

                                SELECT 1

                                FROM leave_policy_departments lpd

                                WHERE lpd.leave_type_id =
                                      lt.leave_type_id

                                  AND lpd.department_id =
                                      dep.department_id

                            )

                        )

                    )

                    AND

                    (

                        lt.designation_scope = 'all'

                        OR (

                            lt.designation_scope = 'selected'

                            AND d.is_active = TRUE

                            AND dep.is_active = TRUE

                            AND EXISTS (

                                SELECT 1

                                FROM leave_policy_designations lpd

                                WHERE lpd.leave_type_id =
                                      lt.leave_type_id

                                  AND lpd.designation_id =
                                      e.designation_id

                            )

                        )

                    )

                )

          )


        ORDER BY e.id, lt.leave_name
        """,

        (as_of_date, employee_id)

    )


    # Convert PostgreSQL rows into dictionaries

    columns = [

        column[0]

        for column in cur.description

    ]


    return [

        dict(zip(columns, row))

        for row in cur.fetchall()

    ]
# =========================================
# LEAVE ENTITLEMENT CALCULATION ENGINE
# =========================================

LEAVE_CREDIT_MONTHS = {

    "annual": 12,

    "half_yearly": 6,

    "quarterly": 3,

    "monthly": 1

}


def calculate_leave_credits(policy, as_of_date):

    # Only paid fixed-entitlement policies
    # are supported by this automatic engine.

    if (
        not policy["is_paid"]
        or policy["entitlement_type"] != "fixed"
    ):

        return []


    frequency = policy["credit_frequency"]

    interval = LEAVE_CREDIT_MONTHS[frequency]

    annual_days = Decimal(
        str(policy["annual_allocation"])
    )


    year = as_of_date.year

    year_start = date(year, 1, 1)

    year_end = date(year, 12, 31)


    eligibility = policy["eligibility_start_date"]

    policy_start = (
        policy["effective_from"] or year_start
    )

    policy_end = (
        policy["effective_until"] or year_end
    )


    credits = []

    cumulative = Decimal("0")

    rounded_previous = Decimal("0.00")


    # =====================================
    # PROCESS EACH CREDIT PERIOD
    # =====================================

    for month in range(1, 13, interval):

        period_start = date(
            year,
            month,
            1
        )

        end_month = month + interval - 1

        period_end = date(
            year,
            end_month,
            monthrange(year, end_month)[1]
        )


        # Determine when the employee becomes
        # eligible to receive this credit.

        due_date = max(
            period_start,
            eligibility,
            policy_start
        )


        valid_end = min(
            period_end,
            policy_end
        )


        # Skip future or ineligible periods.

        if (
            due_date > as_of_date
            or due_date > valid_end
        ):

            continue


        # =====================================
        # PRORATING CALCULATION
        # =====================================

        start = max(
            period_start,
            policy_start
        )


        if policy["prorate_on_joining"]:

            start = max(
                start,
                eligibility
            )


        units = Decimal("0")


        # Calculate eligible month fractions.

        for m in range(month, end_month + 1):

            days = monthrange(year, m)[1]


            first = max(
                date(year, m, 1),
                start
            )


            last = min(
                date(year, m, days),
                valid_end
            )


            if first <= last:

                eligible_days = (
                    last - first
                ).days + 1


                units += (

                    Decimal(eligible_days)

                    /

                    Decimal(days)

                )


        # =====================================
        # CALCULATE LEAVE ENTITLEMENT
        # =====================================

        cumulative += (

            annual_days * units

            /

            Decimal(12)

        )


        # Round cumulative entitlement rather
        # than rounding every period separately.

        rounded = cumulative.quantize(

            Decimal("0.01"),

            rounding=ROUND_HALF_UP

        )


        scheduled = rounded - rounded_previous

        rounded_previous = rounded


        # =====================================
        # PREPARE CREDIT TRANSACTION
        # =====================================

        credits.append({

            "period_start": period_start,

            "period_end": period_end,

            "credit_frequency": frequency,

            "due_date": due_date,

            "scheduled_days": scheduled

        })


    return credits
# =========================================
# MAXIMUM LEAVE BALANCE VALIDATION
# =========================================

def calculate_credit_with_limit(

    scheduled_days,

    allocated_days,

    available_days,

    pending_days,

    maximum_balance

):

    scheduled = Decimal(str(scheduled_days))

    allocated = Decimal(str(allocated_days))

    available = Decimal(str(available_days))

    pending = Decimal(str(pending_days))


    # PostgreSQL NUMERIC(6,2) maximum value

    limit = Decimal("9999.99")


    # Pending leave is reserved, not yet used.

    unused = available + pending


    # Prevent database numeric overflow.

    capacity = min(

        limit - allocated,

        limit - available

    )


    # Apply the configured maximum balance.

    if maximum_balance is not None:

        capacity = min(

            capacity,

            Decimal(str(maximum_balance)) - unused

        )


    # Never credit a negative value.

    return max(

        Decimal("0.00"),

        min(scheduled, capacity)

    )

# =========================================
# AUTOMATIC LEAVE CREDIT ENGINE
# =========================================

def apply_automatic_leave_credits(
    cur,
    as_of_date=None,
    employee_id=None
):

    today = date.today()

    if as_of_date is None:

        as_of_date = today


    # Live allocation is restricted to today.

    if as_of_date != today:

        raise ValueError(
            "Automatic allocation must use "
            "the current date."
        )


    leave_year = as_of_date.year

    result = {

        "eligible_policies": 0,

        "balances_created": 0,

        "transactions_created": 0,

        "total_days_credited": Decimal("0.00"),

        "duplicate_periods_skipped": 0,

        "manual_balances_skipped": 0,

        "frequency_conflicts_skipped": 0,

        "zero_credit_periods": 0

    }


    # =====================================
    # RETRIEVE ELIGIBLE POLICIES
    # =====================================

    policies = get_eligible_leave_policies(

        cur,

        as_of_date,

        employee_id

    )


    # Process balances in a consistent order.

    policies.sort(

        key=lambda p: (

            p["employee_id"],

            p["leave_type_id"]

        )

    )


    for policy in policies:


        # Only paid fixed-entitlement policies
        # receive automatic credits.

        if (

            not policy["is_paid"]

            or policy["entitlement_type"] != "fixed"

        ):

            continue


        result["eligible_policies"] += 1


        emp_id = policy["employee_id"]

        leave_type_id = policy["leave_type_id"]


        credits = calculate_leave_credits(

            policy,

            as_of_date

        )


        if not credits:

            continue


        # =====================================
        # DETERMINE ACCRUAL START DATE
        # =====================================

        accrual_start = max(

            date(leave_year, 1, 1),

            policy["eligibility_start_date"]

        )


        # =====================================
        # CREATE BALANCE IF NOT EXISTS
        # =====================================

        cur.execute(
            """
            INSERT INTO leave_balances (

                employee_id,

                leave_type_id,

                leave_year,

                allocated_days,

                accrual_start_date

            )

            VALUES (%s, %s, %s, 0, %s)

            ON CONFLICT (

                employee_id,

                leave_type_id,

                leave_year

            )

            DO NOTHING

            RETURNING balance_id
            """,
            (
                emp_id,

                leave_type_id,

                leave_year,

                accrual_start
            )
        )


        if cur.fetchone():

            result["balances_created"] += 1


        # =====================================
        # RETRIEVE AND LOCK LEAVE BALANCE
        # =====================================

        cur.execute(
            """
            SELECT

                balance_id,

                allocated_days,

                available_days,

                pending_days,

                accrual_start_date

            FROM leave_balances

            WHERE employee_id = %s

              AND leave_type_id = %s

              AND leave_year = %s

            FOR UPDATE
            """,
            (
                emp_id,

                leave_type_id,

                leave_year
            )
        )


        balance = cur.fetchone()


        if balance is None:

            raise RuntimeError(
                "Unable to retrieve leave balance."
            )


        (
            balance_id,

            allocated_days,

            available_days,

            pending_days,

            existing_accrual_start

        ) = balance


        # =====================================
        # PROTECT EXISTING MANUAL BALANCES
        # =====================================

        if existing_accrual_start is None:

            result["manual_balances_skipped"] += 1

            continue


        # =====================================
        # PROTECT AGAINST FREQUENCY CHANGES
        # =====================================

        cur.execute(
            """
            SELECT 1

            FROM leave_accrual_transactions

            WHERE balance_id = %s

              AND credit_frequency <> %s

            LIMIT 1
            """,
            (
                balance_id,

                policy["credit_frequency"]
            )
        )


        if cur.fetchone():

            result["frequency_conflicts_skipped"] += 1

            continue


        # =====================================
        # PROCESS EACH DUE CREDIT PERIOD
        # =====================================

        for credit in credits:


            period_start = credit["period_start"]

            period_end = credit["period_end"]

            frequency = credit["credit_frequency"]

            scheduled_days = credit["scheduled_days"]


            if credit["due_date"] > as_of_date:

                continue


            if (
                credit["due_date"]
                < existing_accrual_start
            ):

                continue


            # =====================================
                       # CHECK EXISTING CREDIT TRANSACTIONS

            cur.execute("""
                SELECT
                    accrual_id,
                    scheduled_days,
                    credited_days,
                    period_start,
                    period_end
                FROM leave_accrual_transactions
                WHERE balance_id = %s
                  AND period_start <= %s
                  AND period_end >= %s
                LIMIT 1
            """, (
                balance_id,
                period_end,
                period_start
            ))

            existing_credit = cur.fetchone()

            if existing_credit:

                accrual_id = existing_credit[0]
                old_scheduled = existing_credit[1]
                old_credited = existing_credit[2]

                # Reconcile previously scheduled zero-day credits
                if (
                    old_scheduled == 0
                    and old_credited == 0
                    and scheduled_days > 0
                    and existing_credit[3] == period_start
                    and existing_credit[4] == period_end
                ):

                    additional_credit = calculate_credit_with_limit(
                        scheduled_days,
                        allocated_days,
                        available_days,
                        pending_days,
                        policy["maximum_balance"]
                    )

                    if additional_credit > 0:

                        cur.execute("""
                            UPDATE leave_accrual_transactions
                            SET scheduled_days = %s,
                                credited_days = %s,
                                description = CONCAT(
                                    description,
                                    %s
                                )
                            WHERE accrual_id = %s
                        """, (
                            scheduled_days,
                            additional_credit,
                            (
                                f" | Policy reconciliation: "
                                f"previous scheduled and credited "
                                f"days were 0.00. "
                                f"Additional credit: "
                                f"{additional_credit} days."
                            ),
                            accrual_id
                        ))

                        cur.execute("""
                            UPDATE leave_balances
                            SET allocated_days =
                                allocated_days + %s,
                                updated_at = CURRENT_TIMESTAMP
                            WHERE balance_id = %s
                        """, (
                            additional_credit,
                            balance_id
                        ))

                        allocated_days += additional_credit
                        available_days += additional_credit

                        result["total_days_credited"] += (
                            additional_credit
                        )

                    continue

                result["duplicate_periods_skipped"] += 1

                continue
            # =====================================
            # APPLY MAXIMUM BALANCE LIMIT
            # =====================================

            credited_days = calculate_credit_with_limit(

                scheduled_days,

                allocated_days,

                available_days,

                pending_days,

                policy["maximum_balance"]

            )


            # =====================================
            # PREPARE TRANSACTION DESCRIPTION
            # =====================================

            description = (

                f"Automatic {frequency} leave credit. "

                f"Scheduled: {scheduled_days} days. "

                f"Credited: {credited_days} days."

            )


            # =====================================
            # INSERT ACCRUAL TRANSACTION
            # =====================================

            cur.execute(
                """
                INSERT INTO leave_accrual_transactions (

                    balance_id,

                    period_start,

                    period_end,

                    credit_frequency,

                    scheduled_days,

                    credited_days,

                    description

                )

                VALUES (

                    %s, %s, %s, %s, %s, %s, %s

                )

                ON CONFLICT (

                    balance_id,

                    period_start

                )

                DO NOTHING

                RETURNING accrual_id
                """,
                (
                    balance_id,

                    period_start,

                    period_end,

                    frequency,

                    scheduled_days,

                    credited_days,

                    description
                )
            )


            transaction = cur.fetchone()


            # Additional duplicate protection.

            if transaction is None:

                result[
                    "duplicate_periods_skipped"
                ] += 1

                continue


            # =====================================
            # UPDATE EMPLOYEE LEAVE BALANCE
            # =====================================

            if credited_days > 0:

                cur.execute(
                    """
                    UPDATE leave_balances

                    SET allocated_days =

                        allocated_days + %s,

                        updated_at = CURRENT_TIMESTAMP

                    WHERE balance_id = %s
                    """,
                    (
                        credited_days,

                        balance_id
                    )
                )


                if cur.rowcount != 1:

                    raise RuntimeError(
                        "Leave balance update failed."
                    )


                # Update local values before
                # processing the next credit period.

                allocated_days += credited_days

                available_days += credited_days


            else:

                result["zero_credit_periods"] += 1


            # =====================================
            # UPDATE PROCESSING STATISTICS
            # =====================================

            result["transactions_created"] += 1

            result["total_days_credited"] += credited_days


    return result

# =========================================
# LEAVE BALANCE MIGRATION SUMMARY
# =========================================

def get_leave_migration_summary(cur, leave_year):

    cur.execute(
        """
        SELECT

            migration_status,

            COUNT(*) AS total_balances,

            COALESCE(
                SUM(allocated_days),
                0
            ) AS allocated_days,

            COALESCE(
                SUM(available_days),
                0
            ) AS available_days

        FROM leave_balance_migration_status

        WHERE leave_year = %s

        GROUP BY migration_status
        """,
        (leave_year,)
    )

    summary = {

        "automatic": 0,

        "empty_manual": 0,

        "protected_manual": 0,

        "total_balances": 0,

        "total_allocated_days": Decimal("0.00"),

        "total_available_days": Decimal("0.00")

    }

    for row in cur.fetchall():

        status = row[0]

        count = row[1]

        allocated = row[2]

        available = row[3]

        summary[status] = count

        summary["total_balances"] += count

        summary["total_allocated_days"] += allocated

        summary["total_available_days"] += available

    return summary

# =========================================
# NEW EMPLOYEE AUTOMATIC LEAVE ALLOCATION
# =========================================
# =========================================
# LEAVE BALANCE DASHBOARD STATISTICS
# =========================================

def get_leave_dashboard_statistics(cur, leave_year):

    cur.execute(
        """
        SELECT

            COUNT(DISTINCT employee_id),

            COUNT(*),

            COUNT(*) FILTER (
                WHERE accrual_start_date IS NOT NULL
            ),

            COUNT(*) FILTER (
                WHERE accrual_start_date IS NULL
            ),

            COALESCE(SUM(allocated_days), 0),

            COALESCE(SUM(carried_forward_days), 0),

            COALESCE(SUM(used_days), 0),

            COALESCE(SUM(pending_days), 0),

            COALESCE(SUM(available_days), 0)

        FROM leave_balances

        WHERE leave_year = %s
        """,
        (leave_year,)
    )

    row = cur.fetchone()

    return {

        "total_employees": row[0],

        "total_balances": row[1],

        "automatic_balances": row[2],

        "manual_balances": row[3],

        "total_allocated": row[4],

        "total_carried_forward": row[5],

        "total_used": row[6],

        "total_pending": row[7],

        "total_available": row[8]

    }


# =========================================
# EMPLOYEE LEAVE BALANCE RETRIEVAL
# =========================================

def get_employee_leave_balances(

    cur,

    leave_year,

    search="",

    department_id=None,

    leave_type_id=None,

    allocation_mode="all"

):

    query = """
        SELECT

            lb.balance_id,

            e.id AS employee_id,

            e.name AS employee_name,

            COALESCE(
                dep.department_name,
                'Not Assigned'
            ) AS department_name,

            COALESCE(
                d.designation_name,
                'Not Assigned'
            ) AS designation_name,

            lt.leave_type_id,

            lt.leave_name,

            lt.leave_code,

            lb.leave_year,

            lb.allocated_days,

            lb.carried_forward_days,

            lb.used_days,

            lb.pending_days,

            lb.available_days,

            lb.accrual_start_date,

            e.employment_status,

            lt.is_active AS policy_active,

            lt.credit_frequency,

            CASE

                WHEN lb.accrual_start_date IS NULL

                    THEN 'manual'

                ELSE 'automatic'

            END AS allocation_mode

        FROM leave_balances lb

        JOIN employee e

            ON e.id = lb.employee_id

        JOIN leave_types lt

            ON lt.leave_type_id = lb.leave_type_id

        LEFT JOIN designation d

            ON d.designation_id = e.designation_id

        LEFT JOIN department dep

            ON dep.department_id = d.department_id

        WHERE lb.leave_year = %s

    """

    params = [leave_year]


    # =====================================
    # EMPLOYEE SEARCH
    # =====================================

    search = str(search or "").strip()

    if search:

        query += """
            AND (

                e.name ILIKE %s

                OR CAST(e.id AS TEXT) ILIKE %s

            )
        """

        pattern = f"%{search}%"

        params.extend([pattern, pattern])


    # =====================================
    # DEPARTMENT FILTER
    # =====================================

    if department_id is not None:

        query += """
            AND dep.department_id = %s
        """

        params.append(department_id)


    # =====================================
    # LEAVE TYPE FILTER
    # =====================================

    if leave_type_id is not None:

        query += """
            AND lt.leave_type_id = %s
        """

        params.append(leave_type_id)


    # =====================================
    # ALLOCATION MODE FILTER
    # =====================================

    if allocation_mode == "automatic":

        query += """
            AND lb.accrual_start_date IS NOT NULL
        """

    elif allocation_mode == "manual":

        query += """
            AND lb.accrual_start_date IS NULL
        """


    # =====================================
    # SORT EMPLOYEE BALANCES
    # =====================================

    query += """
        ORDER BY

            e.name,

            e.id,

            lt.leave_name
    """


    cur.execute(query, tuple(params))


    columns = [

        column[0]

        for column in cur.description

    ]


    return [

        dict(zip(columns, row))

        for row in cur.fetchall()

    ]
# =========================================
# LEAVE DASHBOARD FILTER OPTIONS
# =========================================

def get_leave_dashboard_filters(cur):

    cur.execute(
        """
        SELECT
            department_id,
            department_name
        FROM department
        ORDER BY department_name
        """
    )

    departments = cur.fetchall()

    cur.execute(
        """
        SELECT
            leave_type_id,
            leave_name,
            leave_code
        FROM leave_types
        ORDER BY leave_name
        """
    )

    leave_types = cur.fetchall()

    return {
        "departments": departments,
        "leave_types": leave_types
    }
# =========================================
# LEAVE CREDIT TRANSACTION HISTORY
# =========================================

def get_leave_credit_history(
    cur,
    leave_year,
    search="",
    department_id=None,
    leave_type_id=None
):

    query = """
        SELECT
            lat.accrual_id,
            e.id AS employee_id,
            e.name AS employee_name,
            lt.leave_name,
            lt.leave_code,
            lat.period_start,
            lat.period_end,
            lat.credit_frequency,
            lat.scheduled_days,
            lat.credited_days,
            lat.description,
            lat.created_at,

            CASE
                WHEN lat.scheduled_days = 0
                    THEN 'No entitlement'

                WHEN lat.credited_days = 0
                    THEN 'Not credited'

                WHEN lat.credited_days < lat.scheduled_days
                    THEN 'Partial'

                ELSE 'Credited'

            END AS credit_status

        FROM leave_accrual_transactions lat

        JOIN leave_balances lb
            ON lb.balance_id = lat.balance_id

        JOIN employee e
            ON e.id = lb.employee_id

        JOIN leave_types lt
            ON lt.leave_type_id = lb.leave_type_id

        LEFT JOIN designation d
            ON d.designation_id = e.designation_id

        WHERE lb.leave_year = %s
    """

    params = [leave_year]

    # Employee search

    if search:

        query += """
            AND (
                e.name ILIKE %s
                OR CAST(e.id AS TEXT) ILIKE %s
            )
        """

        pattern = f"%{search}%"

        params.extend([pattern, pattern])

    # Department filter

    if department_id is not None:

        query += """
            AND d.department_id = %s
        """

        params.append(department_id)

    # Leave type filter

    if leave_type_id is not None:

        query += """
            AND lt.leave_type_id = %s
        """

        params.append(leave_type_id)

    # Sort latest transactions first

    query += """
        ORDER BY lat.created_at DESC,
                 lat.accrual_id DESC

        LIMIT 101
    """

    cur.execute(query, tuple(params))

    columns = [
        column[0]
        for column in cur.description
    ]

    records = [
        dict(zip(columns, row))
        for row in cur.fetchall()
    ]

    return records[:100], len(records) > 100
def build_leave_dashboard_context(args):

    current_year = date.today().year


    # =====================================
    # YEAR SELECTION
    # =====================================

    selected_year = args.get(
        "year",
        current_year,
        type=int
    )

    if not 2000 <= selected_year <= current_year + 1:

        selected_year = current_year


    # =====================================
    # SEARCH AND FILTERS
    # =====================================

    search = args.get("search", "").strip()[:100]

    department_id = args.get(
        "department_id",
        type=int
    )

    leave_type_id = args.get(
        "leave_type_id",
        type=int
    )

    allocation_mode = "all"


    # Validate filter values

    if department_id is not None:

        if not 1 <= department_id <= 2147483647:

            department_id = None


    if leave_type_id is not None:

        if not 1 <= leave_type_id <= 2147483647:

            leave_type_id = None


    if allocation_mode not in (

        "all",

        "automatic",

        "manual"

    ):

        allocation_mode = "all"


    # =====================================
    # RETRIEVE DASHBOARD DATA
    # =====================================

    with db_cursor() as cur:


        dashboard_stats = get_leave_dashboard_statistics(

            cur,

            selected_year

        )


        dashboard_balances = get_employee_leave_balances(

            cur,

            selected_year,

            search=search,

            department_id=department_id,

            leave_type_id=leave_type_id,

            allocation_mode=allocation_mode

        )


        filter_options = get_leave_dashboard_filters(
            cur
        )


        migration_summary = get_leave_migration_summary(

            cur,

            selected_year

        )
        credit_history, credit_history_has_more = (
    get_leave_credit_history(
        cur,
        selected_year,
        search=search,
        department_id=department_id,
        leave_type_id=leave_type_id
    )
)


        # =================================
        # AVAILABLE LEAVE YEARS
        # =================================

        cur.execute(
            """
            SELECT DISTINCT leave_year

            FROM leave_balances

            WHERE leave_year BETWEEN %s AND %s

            ORDER BY leave_year DESC
            """,
            (2000, current_year + 1)
        )

        available_years = {

            row[0]

            for row in cur.fetchall()

        }


    available_years.update({

        current_year - 1,

        current_year,

        current_year + 1,

        selected_year

    })


    # =====================================
    # RETURN DASHBOARD CONTEXT
    # =====================================

    return {

        "current_year": current_year,

        "selected_year": selected_year,

        "available_years": sorted(
            available_years,
            reverse=True
        ),

        "search": search,

        "selected_department": department_id,

        "selected_leave_type": leave_type_id,

        "allocation_mode": allocation_mode,

        "dashboard_stats": dashboard_stats,

        "dashboard_balances": dashboard_balances,

        "departments": filter_options["departments"],

        "leave_types": filter_options["leave_types"],

        "migration_summary": migration_summary,

        "filtered_count": len(dashboard_balances),"credit_history": credit_history,

"credit_history_has_more": credit_history_has_more

    }
def initialize_employee_leave(employee_id):

    with db_cursor() as cur:

        result = apply_automatic_leave_credits(
            cur,
            as_of_date=date.today(),
            employee_id=employee_id
        )

        commit()

    return result

# =========================================
# MY LEAVES - EMPLOYEE SELF SERVICE
# =========================================

@app.route("/my-leaves", methods=["GET"])
@roles_required("admin", "hr", "manager", "employee")
def my_leaves_page():

    employee_id = g.current_user["employee_id"]

    # Personal leave requires an employee account.

    if employee_id is None:

        return render_template(
            "access_denied.html"
        ), 403

    leave_year = date.today().year

    with db_cursor() as cur:

        # Retrieve logged-in employee

        cur.execute("""
            SELECT name
            FROM employee
            WHERE id = %s
            AND employment_status = 'active'
        """, (employee_id,))

        employee = cur.fetchone()

        if not employee:

            return render_template(
                "access_denied.html"
            ), 403

                # Synchronize eligible leave credits

        if g.current_user["role"] in ("employee", "manager"):

            apply_automatic_leave_credits(
                cur,
                as_of_date=date.today(),
                employee_id=employee_id
            )

            commit()

        # Retrieve personal leave balances

        cur.execute("""
            SELECT
                lt.leave_type_id,
                lt.leave_name,
               lt.leave_code,
lt.is_active,lt.allow_half_day,
lt.requires_document,
lb.allocated_days,
                lb.carried_forward_days,
                lb.used_days,
                lb.pending_days,
                lb.available_days

            FROM leave_balances lb

            JOIN leave_types lt
                ON lt.leave_type_id = lb.leave_type_id

            WHERE lb.employee_id = %s
              AND lb.leave_year = %s
              AND lt.is_paid = TRUE

            ORDER BY lt.leave_name

        """, (employee_id, leave_year))

        columns = [
            col[0] for col in cur.description
        ]

        balances = [
            dict(zip(columns, row))
            for row in cur.fetchall()
        ]

        # Calculate balance percentages

        for b in balances:

            total = (
                b["allocated_days"]
                + b["carried_forward_days"]
            )

            b["available_percent"] = (
                max(
                    0,
                    min(
                        100,
                        round(
                            b["available_days"]
                            / total * 100
                        )
                    )
                )
                if total > 0 else 0
            )

        # Personal leave summary

        totals = {

            "allocated": sum(
                b["allocated_days"]
                for b in balances
            ),

            "available": sum(
                b["available_days"]
                for b in balances
            ),

            "used": sum(
                b["used_days"]
                for b in balances
            ),

            "pending": sum(
                b["pending_days"]
                for b in balances
            )

        }

               # Recent personal leave requests

        cur.execute("""
            SELECT
    lt.leave_name,
    lr.start_date,
    lr.end_date,
    lr.total_days,
    lr.status,
    lr.review_remarks,
    lr.reviewed_at,
    lr.leave_request_id,
    lr.is_half_day,
    lr.half_day_session

            FROM leave_requests lr

            JOIN leave_types lt
                ON lt.leave_type_id = lr.leave_type_id

            WHERE lr.employee_id = %s
              AND lr.start_date >= %s
              AND lr.start_date < %s

            ORDER BY lr.created_at DESC,
                     lr.leave_request_id DESC

            LIMIT 10

        """, (
            employee_id,
            date(leave_year, 1, 1),
            date(leave_year + 1, 1, 1)
        ))

        recent_requests = cur.fetchall()

        # Retrieve active unpaid leave types
        cur.execute("""
            SELECT
                leave_type_id,
                leave_name,
                allow_half_day,
                requires_document
            FROM leave_types
            WHERE is_active = TRUE
              AND is_paid = FALSE
            ORDER BY leave_name
        """)

        unpaid_columns = [col[0] for col in cur.description]
        unpaid_leave_types = [
            dict(zip(unpaid_columns, row))
            for row in cur.fetchall()
        ]

    return render_page(
        "leave/my_leaves.html",
        "my-leaves",
        employee_id=employee_id,
        employee_name=employee[0],
        leave_year=leave_year,
        balances=balances,
        totals=totals,
        recent_requests=recent_requests,
        unpaid_leave_types=unpaid_leave_types
    )
# Paste at module level in app.py, before app.run().
# Uses existing app, roles_required, db_cursor, commit, render_page,
# g, request, flash, redirect, url_for, render_template.
from datetime import date, timedelta
from decimal import Decimal


def employee_leave_policy_options(cur, employee_id):
    cur.execute('''
        SELECT lt.*, e.doj AS joining_date
        FROM leave_types lt
        JOIN employee e ON e.id = %s AND e.employment_status = 'active'
        LEFT JOIN designation d ON d.designation_id = e.designation_id
        LEFT JOIN leave_policy_employees ex ON ex.leave_type_id = lt.leave_type_id
            AND ex.employee_id = e.id
        WHERE lt.is_active = TRUE
          AND ex.applicability IS DISTINCT FROM 'exclude'
          AND (ex.applicability = 'include' OR (
            (lt.department_scope = 'all' OR EXISTS (
                SELECT 1 FROM leave_policy_departments pd
                WHERE pd.leave_type_id = lt.leave_type_id AND pd.department_id = d.department_id))
            AND (lt.designation_scope = 'all' OR EXISTS (
                SELECT 1 FROM leave_policy_designations ps
                WHERE ps.leave_type_id = lt.leave_type_id AND ps.designation_id = e.designation_id))
          ))
        ORDER BY lt.leave_name
    ''', (employee_id,))
    columns = [c[0] for c in cur.description]
    return [dict(zip(columns, r)) for r in cur.fetchall()]


def employee_leave_manager(cur, employee_id):
    cur.execute('''
        SELECT m.id, m.name, u.user_id
        FROM manager_team mt
        JOIN employee m ON m.id = mt.manager_employee_id
        JOIN users u ON u.employee_id = m.id
        WHERE mt.employee_id = %s AND m.id <> %s
          AND m.employment_status = 'active'
          AND u.is_active = TRUE AND u.role = 'manager'
        ORDER BY u.user_id
    ''', (employee_id, employee_id))
    rows = cur.fetchall()
    return rows[0] if len(rows) == 1 else None


def employee_leave_policy_block(p):
    # Fail closed: do not bypass configured rules that have no implementation yet.
    if p['requires_document']:
        return 'Supporting document upload is not enabled yet.'
    if p['sandwich_rule']:
        return 'Sandwich leave calculation is not enabled yet.'
    if p['exclude_public_holidays']:
        return 'A verified public holiday calendar is required.'
    if p['is_paid'] and p['entitlement_type'] != 'fixed':
        return 'This entitlement requires the advanced entitlement workflow.'
    return ''


def employee_leave_validate_dates(p, start, end, today):
    if end < start:
        return None, 'End date cannot be earlier than start date.'
    if start.year != end.year or start.year != today.year:
        return None, 'Apply separately for leave within the current leave year.'
    if p['effective_from'] and start < p['effective_from']:
        return None, 'Leave starts before the policy becomes effective.'
    if p['effective_until'] and end > p['effective_until']:
        return None, 'Leave ends after the policy expires.'
    if not p['joining_date'] or (start - p['joining_date']).days < p['minimum_service_days']:
        return None, 'Minimum service period has not been completed.'
    notice = (start - today).days
    if notice < 0 and not p['allow_past_dates']:
        return None, 'Past dates are not allowed for this leave type.'
    if p['minimum_notice_days'] > 0 and notice < p['minimum_notice_days']:
        return None, 'The minimum advance notice is not satisfied.'
    if p['maximum_advance_days'] is not None and notice > p['maximum_advance_days']:
        return None, 'The request exceeds the maximum advance booking period.'
    # Initial calendar convention: Saturday and Sunday are weekends.
    days = Decimal(sum(1 for i in range((end - start).days + 1)
                       if not p['exclude_weekends'] or (start + timedelta(days=i)).weekday() < 5))
    if days <= 0 or days < p['minimum_leave_days']:
        return None, 'The request does not meet the minimum leave duration.'
    if p['maximum_consecutive_days'] is not None and days > p['maximum_consecutive_days']:
        return None, 'The request exceeds the maximum consecutive leave duration.'
    return days, ''


@app.route('/apply-leave', methods=['GET', 'POST'])
@roles_required('employee')
def apply_leave_page():
    eid = g.current_user['employee_id']
    uid = g.current_user['user_id']
    errors = []
    values = request.form if request.method == 'POST' else {}
    with db_cursor() as cur:
        # Use the same lock order as the reporting assignment / policy writers.
        if request.method == 'POST':
            cur.execute('LOCK TABLE manager_team IN SHARE MODE')
            cur.execute('LOCK TABLE leave_types IN SHARE MODE')
            cur.execute("SELECT id FROM employee WHERE id = %s AND employment_status = 'active' FOR UPDATE", (eid,))
        else:
            cur.execute("SELECT id FROM employee WHERE id = %s AND employment_status = 'active'", (eid,))
        if not cur.fetchone():
            return render_template('access_denied.html'), 403
        cur.execute('SELECT (CURRENT_TIMESTAMP AT TIME ZONE timezone)::date FROM attendance_policy WHERE policy_id = 1')
        row = cur.fetchone()
        if not row:
            flash('Contact Admin to configure the organization timezone.', 'error')
            return redirect(url_for('my_leaves_page'))
        today = row[0]
        manager = employee_leave_manager(cur, eid)
        policies = employee_leave_policy_options(cur, eid)
        if request.method == 'POST':
            try:
                type_id = int(values.get('leave_type_id', ''))
                start = date.fromisoformat(values.get('start_date', ''))
                end = date.fromisoformat(values.get('end_date', ''))
            except (ValueError, TypeError):
                errors.append('Select a leave type and enter valid dates.')
                type_id = start = end = None
            reason = values.get('reason', '').strip()
            if not 10 <= len(reason) <= 500:
                errors.append('Provide a reason between 10 and 500 characters.')
            if not manager:
                errors.append('No active reporting manager is assigned. Contact Admin.')
            p = next((p for p in policies if p['leave_type_id'] == type_id), None)
            if not p:
                errors.append('Select an eligible leave policy.')
            elif employee_leave_policy_block(p):
                errors.append(employee_leave_policy_block(p))
            if not errors:
                days, error = employee_leave_validate_dates(p, start, end, today)
                if error:
                    errors.append(error)
            if not errors:
                # Employee row lock serializes requests by this employee.
                cur.execute('''SELECT 1 FROM leave_requests WHERE employee_id = %s
                    AND status IN ('pending', 'approved') AND start_date <= %s AND end_date >= %s LIMIT 1''', (eid, end, start))
                if cur.fetchone():
                    errors.append('A pending or approved leave request overlaps these dates.')
                if p['maximum_requests_per_year'] is not None:
                    cur.execute('''SELECT COUNT(*) FROM leave_requests WHERE employee_id = %s
                        AND leave_type_id = %s AND leave_year = %s AND status IN ('pending','approved')''', (eid, type_id, start.year))
                    if cur.fetchone()[0] >= p['maximum_requests_per_year']:
                        errors.append('Annual request limit reached.')
            if not errors and p['is_paid']:
                # Reserve pending days, never directly consume used days.
                cur.execute('''UPDATE leave_balances SET pending_days = pending_days + %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE employee_id = %s AND leave_type_id = %s AND leave_year = %s
                      AND available_days >= %s RETURNING balance_id''', (days, eid, type_id, start.year, days))
                if not cur.fetchone():
                    errors.append('Insufficient available leave or no balance allocated.')
            if not errors:
                # Assumes the existing leave_requests schema; run the supplied preflight first.
                cur.execute('''INSERT INTO leave_requests
                    (employee_id, leave_type_id, leave_year, start_date, end_date,
                     total_days, reason, status, submitted_by)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,'pending',%s)''',
                    (eid, type_id, start.year, start, end, days, reason, uid))
                commit()
                flash('Leave request submitted to your reporting manager.', 'success')
                return redirect(url_for('my_leaves_page'), code=303)
            cur.connection.rollback()
        cur.execute('''SELECT leave_type_id, available_days FROM leave_balances
                       WHERE employee_id = %s AND leave_year = %s''', (eid, today.year))
        balances = dict(cur.fetchall())
        for p in policies:
            p['blocked'] = employee_leave_policy_block(p)
            p['available'] = balances.get(p['leave_type_id'], Decimal(0)) if p['is_paid'] else None
    return render_page('leave/apply_leave.html', 'my-leaves', policies=policies,
                       manager=manager, errors=errors, values=values, org_today=today)

class LeaveValidationError(Exception):
    pass

@app.route("/my-leaves/apply", methods=["POST"])
@roles_required("manager", "employee")
def apply_leave_request():
    print("LEAVE APPLICATION ROUTE STARTED", flush=True)

    employee_id = g.current_user["employee_id"]
    user_id = g.current_user["user_id"]

    if employee_id is None:
        return render_template("access_denied.html"), 403

    try:

        # 1. Retrieve form data

        leave_type_id = request.form.get(
            "leave_type_id", type=int
        )

        start_date = date.fromisoformat(
            request.form.get("start_date", "")
        )

        end_date = date.fromisoformat(
            request.form.get("end_date", "")
        )

        reason = request.form.get("reason", "").strip()
        leave_duration = request.form.get(
            "leave_duration", "full_day"
        )

        if leave_duration not in ("full_day", "half_day"):
            raise LeaveValidationError(
                "Invalid leave duration."
            )

        is_half_day = leave_duration == "half_day"

        half_day_session = None

        if is_half_day:
            half_day_session = request.form.get(
                "half_day_session"
            )

            if half_day_session not in (
                "first_half",
                "second_half"
            ):
                raise LeaveValidationError(
                    "Please select a half-day session."
                )

            if start_date != end_date:
                raise LeaveValidationError(
                    "Half-day leave must be for a single date."
                )

        today = date.today()
        leave_year = start_date.year

        # 2. Basic validation

        if not leave_type_id:
            raise LeaveValidationError(
                "Please select a leave type."
            )

        if not reason:
            raise LeaveValidationError(
                "Please enter a reason for leave."
            )

        if len(reason) > 500:
            raise LeaveValidationError(
                "Reason must not exceed 500 characters."
            )

        if end_date < start_date:
            raise LeaveValidationError(
                "End date cannot be before start date."
            )

        if start_date.year != end_date.year:
            raise LeaveValidationError(
                "Please submit separate requests for different years."
            )

        if leave_year != today.year:
            raise LeaveValidationError(
                "Only current-year leave requests are supported."
            )

        with db_cursor() as cur:

                      # 3. Verify and lock employee record

            cur.execute("""
                SELECT id, doj
                FROM employee
                WHERE id = %s
                  AND employment_status = 'active'
                FOR UPDATE
            """, (employee_id,))

            employee = cur.fetchone()

            if not employee:
                raise LeaveValidationError(
                    "Employee account is not active."
                )

            joining_date = employee[1]

            # 4. Retrieve leave policy

            cur.execute("""
                SELECT *
                FROM leave_types
                WHERE leave_type_id = %s
                  AND is_active = TRUE
            """, (leave_type_id,))

            policy_row = cur.fetchone()

            if not policy_row:
                raise LeaveValidationError(
                    "Selected leave type is not available."
                )

            columns = [
                col[0] for col in cur.description
            ]

            policy = dict(zip(columns, policy_row))
            if is_half_day and not policy.get("allow_half_day"):
                raise LeaveValidationError(
        "Half-day leave is not allowed "
        "for the selected leave type."
    )

            is_paid = policy["is_paid"]
            # 5. Validate leave dates against policy

            if not policy["allow_past_dates"]:

                if start_date < today:
                    raise LeaveValidationError(
                        "Past-date leave applications are not allowed."
                    )

            notice_days = (start_date - today).days

            minimum_notice = (
                policy.get("minimum_notice_days") or 0
            )

            if minimum_notice > 0:

                if notice_days < minimum_notice:
                    raise LeaveValidationError(
                        f"Apply at least {minimum_notice} "
                        "days in advance."
                    )

            maximum_advance = policy.get(
                "maximum_advance_days"
            )

            if maximum_advance is not None:

                if notice_days > maximum_advance:
                    raise LeaveValidationError(
                        f"Leave cannot be requested more than "
                        f"{maximum_advance} days in advance."
                    )

            # 6. Check policy effective dates

            effective_from = policy.get("effective_from")
            effective_until = policy.get("effective_until")

            if effective_from and start_date < effective_from:
                raise LeaveValidationError(
                    "Leave policy is not effective for these dates."
                )

            if effective_until and end_date > effective_until:
                raise LeaveValidationError(
                    "Selected dates exceed the policy validity period."
                )

                      # Minimum service validation

            minimum_service = (
                policy.get("minimum_service_days") or 0
            )

            if not joining_date:
                raise LeaveValidationError(
                    "Employee joining date is unavailable. "
                    "Please contact HR."
                )

            service_days = (
                start_date - joining_date
            ).days

            if service_days < minimum_service:
                raise LeaveValidationError(
                    f"This leave type requires a minimum "
                    f"of {minimum_service} service days. "
                    f"You will have completed "
                    f"{service_days} days on the "
                    f"requested leave date."
                )

            # Supporting document validation

           
                            # Supporting document validation

            uploaded_file = request.files.get(
                "supporting_document"
            )

            document_data = None
            document_name = None
            document_mime = None

            if policy.get("requires_document"):

                if not uploaded_file or not uploaded_file.filename:

                    raise LeaveValidationError(
                        "Please upload the required "
                        "supporting document."
                    )

            if uploaded_file and uploaded_file.filename:

                document_name = secure_filename(
                    uploaded_file.filename
                )[:255]

                if not document_name:

                    raise LeaveValidationError(
                        "Invalid document filename."
                    )

                document_data = uploaded_file.read(
                    5 * 1024 * 1024 + 1
                )

                if not document_data:

                    raise LeaveValidationError(
                        "The uploaded document is empty."
                    )

                if len(document_data) > 5 * 1024 * 1024:

                    raise LeaveValidationError(
                        "Document size must not exceed 5 MB."
                    )

                detected_type = filetype.guess(
                    document_data
                )

                allowed_types = {
                    "application/pdf": (".pdf",),
                    "image/jpeg": (".jpg", ".jpeg"),
                    "image/png": (".png",)
                }

                if (
                    not detected_type
                    or detected_type.mime not in allowed_types
                ):

                    raise LeaveValidationError(
                        "Only PDF, JPG and PNG documents "
                        "are supported."
                    )

                document_mime = detected_type.mime

                if not document_name.lower().endswith(
                    allowed_types[document_mime]
                ):

                    raise LeaveValidationError(
                        "Document extension does not "
                        "match its file content."
                    )

            # Sandwich rule validation

            if policy.get("sandwich_rule"):
                raise LeaveValidationError(
                    "This leave type follows the sandwich "
                    "leave rule. Sandwich leave calculation "
                    "is not enabled yet."
                )

            # Applicability validation

            for scope_field in (
                "department_scope",
                "designation_scope"
            ):

                if policy.get(scope_field) != "all":
                    raise LeaveValidationError(
                        "This leave type requires applicability "
                        "validation."
                    )

            # 7. Retrieve public holidays

            holiday_dates = set()

            if policy.get("exclude_public_holidays"):

                cur.execute("""
                    SELECT holiday_date
                    FROM public_holidays
                    WHERE holiday_date BETWEEN %s AND %s
                      AND is_active = TRUE
                """, (start_date, end_date))

                holiday_dates = {
                    row[0] for row in cur.fetchall()
                }

            # Calculate applicable leave days

            total_days = Decimal("0")
            current_date = start_date

            while current_date <= end_date:

                is_weekend = current_date.weekday() >= 5

                is_holiday = current_date in holiday_dates

                if not (
                    (
                        policy.get("exclude_weekends")
                        and is_weekend
                    )
                    or is_holiday
                ):
                    total_days += Decimal("1")

                current_date += timedelta(days=1)

            if total_days <= 0:
                raise LeaveValidationError(
                    "No applicable leave days in selected dates."
                )
            if is_half_day:
                total_days = Decimal("0.50")

            # 8. Minimum and maximum leave duration

            minimum_days = policy.get(
                "minimum_leave_days"
            )

            maximum_days = policy[
                "maximum_consecutive_days"
            ]

            if minimum_days is not None:

                if total_days < minimum_days:
                    raise LeaveValidationError(
                        f"Minimum leave duration is "
                        f"{minimum_days} days."
                    )

            if maximum_days is not None:

                if total_days > maximum_days:
                    raise LeaveValidationError(
                        f"Maximum leave duration is "
                        f"{maximum_days} days."
                    )

            # 9. Check overlapping leave requests

            cur.execute("""
                SELECT
                    lt.leave_name,
                    lr.start_date,
                    lr.end_date,
                    lr.status,
                                   lr.is_half_day,
                lr.half_day_session,

                COALESCE((
                    SELECT STRING_AGG(
                        DISTINCT m.name, ', ' ORDER BY m.name
                    )
                    FROM manager_team mt
                    JOIN employee m
                        ON m.id = mt.manager_employee_id
                    WHERE mt.employee_id = lr.employee_id
                ), 'Not assigned') AS reporting_manager
                FROM leave_requests lr
                JOIN leave_types lt
                    ON lt.leave_type_id = lr.leave_type_id
                WHERE lr.employee_id = %s
                  AND lr.status IN ('pending', 'approved')
                  AND lr.start_date <= %s
                  AND lr.end_date >= %s
                  AND (
                      %s = FALSE
                      OR lr.is_half_day = FALSE
                      OR lr.half_day_session = %s
                  )
                ORDER BY lr.start_date
                LIMIT 1
            """, (
                employee_id,
                end_date,
                start_date,
                is_half_day,
                half_day_session
            ))

            existing_leave = cur.fetchone()

            if existing_leave:

                existing_name = existing_leave[0]
                existing_start = existing_leave[1]
                existing_end = existing_leave[2]
                existing_status = existing_leave[3]

                session_text = "Full Day"

                if existing_leave[4]:
                    session_text = (
                        "First Half"
                        if existing_leave[5] == "first_half"
                        else "Second Half"
                    )

                raise LeaveValidationError(
                    f"You already have a {existing_name} request "
                    f"from {existing_start.strftime('%d %b %Y')} "
                    f"to {existing_end.strftime('%d %b %Y')} "
                    f"({session_text}). "
                    f"Status: {existing_status.title()}. "
                    f"Please select another date or session."
                )
            # 10. Check annual request limit

            maximum_requests = policy[
                "maximum_requests_per_year"
            ]

            if maximum_requests is not None:

                cur.execute("""
                    SELECT COUNT(*)
                    FROM leave_requests
                    WHERE employee_id = %s
                      AND leave_type_id = %s
                      AND leave_year = %s
                      AND status IN ('pending', 'approved')
                """, (
                    employee_id,
                    leave_type_id,
                    leave_year
                ))

                request_count = cur.fetchone()[0]

                if request_count >= maximum_requests:
                    raise LeaveValidationError(
                        "Annual leave request limit reached."
                    )

            # 11. Verify reporting manager

            cur.execute("""
                SELECT 1
                FROM manager_team
                WHERE employee_id = %s
                  AND manager_employee_id <> %s
                LIMIT 1
            """, (employee_id, employee_id))

            if not cur.fetchone():
                raise LeaveValidationError(
                    "No reporting manager has been assigned. "
                    "Please contact HR."
                )

                       # 12. Check and lock paid leave balance

            if is_paid:

                cur.execute("""
                    SELECT available_days
                    FROM leave_balances
                    WHERE employee_id = %s
                      AND leave_type_id = %s
                      AND leave_year = %s
                    FOR UPDATE

                """, (
                    employee_id,
                    leave_type_id,
                    leave_year
                ))

                balance = cur.fetchone()

                if not balance:
                    raise LeaveValidationError(
                        "No leave balance has been allocated "
                        "for this leave type."
                    )

                available_days = balance[0]

                if total_days > available_days:
                    raise LeaveValidationError(
                        f"Insufficient leave balance. "
                        f"Available: {available_days} days."
                    )

            # 13. Insert leave request

            cur.execute("""
                INSERT INTO leave_requests (
                    employee_id,
                    leave_type_id,
                    start_date,
                    end_date,
                    leave_year,
                    total_days,
                    reason,
                    is_half_day,
                    half_day_session,
                    status,
                    submitted_by
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    'pending', %s
                )
                RETURNING leave_request_id
            """, (
                employee_id,
                leave_type_id,
                start_date,
                end_date,
                leave_year,
                total_days,
                reason,
                is_half_day,
                half_day_session,
                user_id
            ))

            leave_request_id = cur.fetchone()[0]
            # Save supporting document

            if document_data is not None:

                cur.execute("""
                    INSERT INTO leave_request_documents (

                        leave_request_id,
                        file_name,
                        mime_type,
                        file_size,
                        file_data,
                        uploaded_by

                    )

                    VALUES (%s, %s, %s, %s, %s, %s)

                """, (
                    leave_request_id,
                    document_name,
                    document_mime,
                    len(document_data),
                    document_data,
                    user_id
                ))
                     # 14. Update pending paid leave balance

            if is_paid:

                cur.execute("""
                    UPDATE leave_balances

                    SET pending_days = pending_days + %s,
                        updated_at = CURRENT_TIMESTAMP

                    WHERE employee_id = %s
                      AND leave_type_id = %s
                      AND leave_year = %s

                """, (
                    total_days,
                    employee_id,
                    leave_type_id,
                    leave_year
                ))

                       # 15. Commit database transaction

            cur.connection.commit()

        # Database transaction completed

        flash(
            f"Leave request #{leave_request_id} "
            "submitted successfully.",
            "success"
        )

    except LeaveValidationError as e:

        flash(str(e), "error")

    except ValueError:

        flash(
            "Please enter valid leave dates.",
            "error"
        )

    except Exception:

        app.logger.exception(
            "Leave request submission failed"
        )

        flash(
            "Unable to submit leave request. Please try again.",
            "error"
        )

    return redirect(url_for("my_leaves_page"))



@app.route("/manager/leave-requests", methods=["GET"])
@roles_required("manager","admin")
def manager_leave_requests_page():

    manager_id = g.current_user["employee_id"]
    is_admin = g.current_user["role"] == "admin"

    with db_cursor() as cur:

        cur.execute("""
            SELECT
                e.id,
                e.name,
                lt.leave_name,
                lr.start_date,
                lr.end_date,
                lr.total_days,
                lr.reason,
                lr.status,
                lr.created_at,
                lr.leave_request_id,
                lr.review_remarks,

                EXISTS (
                    SELECT 1
                    FROM leave_request_documents doc
                    WHERE doc.leave_request_id = lr.leave_request_id
                ) AS has_document,

                               lr.is_half_day,
                lr.half_day_session,

                COALESCE((
                    SELECT STRING_AGG(
                        DISTINCT m.name, ', ' ORDER BY m.name
                    )
                    FROM manager_team mt

                    JOIN employee m
                        ON m.id = mt.manager_employee_id

                    WHERE mt.employee_id = lr.employee_id

                ), 'Not assigned') AS reporting_manager

            FROM leave_requests lr

            JOIN employee e
                ON e.id = lr.employee_id

            JOIN leave_types lt
                ON lt.leave_type_id = lr.leave_type_id

           WHERE (
    %s = TRUE

    OR (
        lr.employee_id <> %s

        AND EXISTS (
            SELECT 1
            FROM manager_team mt
            WHERE mt.employee_id = lr.employee_id
              AND mt.manager_employee_id = %s
        )
    )
)

            ORDER BY
                CASE
                    WHEN lr.status = 'pending' THEN 0
                    ELSE 1
                END,
                lr.created_at DESC

            LIMIT 100

                """, (is_admin, manager_id, manager_id))

        rows = cur.fetchall()
        if rows:
            print("Column count:", len(rows[0]))
            print("Reporting Manager:", 
                  rows[0][14] if len(rows[0]) > 14 else "Missing column")

    return render_page(
        "leave/manager_leave_requests.html",
        "manager-leave-requests",
        rows=rows
    )

@app.route(
    "/manager/leave-requests/<int:request_id>/review",
    methods=["POST"]
)
@roles_required("manager", "admin")
def review_leave_request(request_id):

    manager_id = g.current_user["employee_id"]
    user_id = g.current_user["user_id"]
    is_admin = g.current_user["role"] == "admin"

    action = request.form.get("action")
    remarks = request.form.get("remarks", "").strip()

    if manager_id is None and not is_admin:
        return render_template("access_denied.html"), 403

    if action not in ("approve", "reject"):

        flash("Invalid review action.", "error")

        return redirect(
            url_for("manager_leave_requests_page")
        )

    if (is_admin or action == "reject") and not remarks:
        if is_admin:
            flash(
                "Please provide a reason for administrative review.",
                "error"
            )
        else:
            flash(
                "Please provide a reason for rejection.",
                "error"
            )

        return redirect(
            url_for("manager_leave_requests_page")
        )

    if len(remarks) > 500:

        flash(
            "Remarks must not exceed 500 characters.",
            "error"
        )

        return redirect(
            url_for("manager_leave_requests_page")
        )

    try:

        with db_cursor() as cur:

            # 1. Retrieve and lock the leave request

            cur.execute("""
                SELECT
                    lr.employee_id,
                    lr.leave_type_id,
                    lr.leave_year,
                    lr.total_days,
                    lr.status,
                    lt.is_paid

                FROM leave_requests lr

                JOIN leave_types lt
                    ON lt.leave_type_id = lr.leave_type_id

             WHERE lr.leave_request_id = %s

  AND lr.submitted_by IS DISTINCT FROM %s

  AND lr.employee_id IS DISTINCT FROM %s

  AND (
      %s = TRUE

      OR EXISTS (
          SELECT 1
          FROM manager_team mt
          WHERE mt.employee_id = lr.employee_id
            AND mt.manager_employee_id = %s
      )
  )

                FOR UPDATE OF lr

                      """, (
                request_id,
                user_id,
                manager_id,
                is_admin,
                manager_id
            ))

            leave = cur.fetchone()

            if not leave:

                raise LeaveValidationError(
                    "Leave request not found or access denied."
                )

            (
                employee_id,
                leave_type_id,
                leave_year,
                total_days,
                status,
                is_paid
            ) = leave

            # 2. Prevent duplicate reviews

            if status != "pending":

                raise LeaveValidationError(
                    "This leave request has already been processed."
                )

            # 3. Update paid leave balance

            if is_paid:

                cur.execute("""
                    SELECT pending_days
                    FROM leave_balances
                    WHERE employee_id = %s
                      AND leave_type_id = %s
                      AND leave_year = %s
                    FOR UPDATE

                """, (
                    employee_id,
                    leave_type_id,
                    leave_year
                ))

                balance = cur.fetchone()

                if not balance:

                    raise LeaveValidationError(
                        "Employee leave balance not found."
                    )

                if balance[0] < total_days:

                    raise LeaveValidationError(
                        "Pending leave balance is inconsistent."
                    )

                # APPROVAL

                if action == "approve":

                    cur.execute("""
                        UPDATE leave_balances

                        SET pending_days = pending_days - %s,
                            used_days = used_days + %s,
                            updated_at = CURRENT_TIMESTAMP

                        WHERE employee_id = %s
                          AND leave_type_id = %s
                          AND leave_year = %s

                    """, (
                        total_days,
                        total_days,
                        employee_id,
                        leave_type_id,
                        leave_year
                    ))

                # REJECTION

                else:

                    cur.execute("""
                        UPDATE leave_balances

                        SET pending_days = pending_days - %s,
                            updated_at = CURRENT_TIMESTAMP

                        WHERE employee_id = %s
                          AND leave_type_id = %s
                          AND leave_year = %s

                    """, (
                        total_days,
                        employee_id,
                        leave_type_id,
                        leave_year
                    ))

            # 4. Determine final request status

            new_status = (
                "approved"
                if action == "approve"
                else "rejected"
            )

            # 5. Update leave request

            cur.execute("""
                UPDATE leave_requests

                SET status = %s,
                    reviewed_by = %s,
                    reviewed_at = CURRENT_TIMESTAMP,
                    review_remarks = %s,
                    updated_at = CURRENT_TIMESTAMP

                WHERE leave_request_id = %s
                  AND status = 'pending'

            """, (
                new_status,
                user_id,
                remarks or None,
                request_id
            ))

            if cur.rowcount != 1:

                raise LeaveValidationError(
                    "Unable to update leave request."
                )

            # 6. Commit transaction

            commit()

        flash(
            f"Leave request {new_status} successfully.",
            "success"
        )

    except LeaveValidationError as e:

        flash(str(e), "error")

    except Exception:

        app.logger.exception(
            "Leave request review failed"
        )

        flash(
            "Unable to review leave request. Please try again.",
            "error"
        )

    return redirect(
        url_for("manager_leave_requests_page")
    )
@app.route(
    "/my-leaves/<int:request_id>/cancel",
    methods=["POST"]
)
@roles_required("employee", "manager")
def cancel_leave_request(request_id):

    employee_id = g.current_user["employee_id"]

    if employee_id is None:
        return render_template("access_denied.html"), 403

    try:

        with db_cursor() as cur:

            # 1. Retrieve and lock the leave request

            cur.execute("""
                SELECT
                    lr.leave_type_id,
                    lr.leave_year,
                    lr.total_days,
                    lr.status,
                    lt.is_paid

                FROM leave_requests lr

                JOIN leave_types lt
                    ON lt.leave_type_id = lr.leave_type_id

                WHERE lr.leave_request_id = %s
                  AND lr.employee_id = %s

                FOR UPDATE OF lr

            """, (
                request_id,
                employee_id
            ))

            leave = cur.fetchone()

            if not leave:

                raise LeaveValidationError(
                    "Leave request not found."
                )

            (
                leave_type_id,
                leave_year,
                total_days,
                status,
                is_paid
            ) = leave

            # 2. Only pending requests can be cancelled

            if status != "pending":

                raise LeaveValidationError(
                    "Only pending leave requests "
                    "can be cancelled directly."
                )

            # 3. Restore reserved leave balance

            if is_paid:

                cur.execute("""
                    UPDATE leave_balances

                    SET pending_days =
                            pending_days - %s,

                        updated_at = CURRENT_TIMESTAMP

                    WHERE employee_id = %s
                      AND leave_type_id = %s
                      AND leave_year = %s
                      AND pending_days >= %s

                """, (
                    total_days,
                    employee_id,
                    leave_type_id,
                    leave_year,
                    total_days
                ))

                if cur.rowcount != 1:

                    raise LeaveValidationError(
                        "Unable to restore leave balance."
                    )

            # 4. Update leave request status

            cur.execute("""
                UPDATE leave_requests

                SET status = 'cancelled',
                    cancelled_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP

                WHERE leave_request_id = %s
                  AND employee_id = %s
                  AND status = 'pending'

            """, (
                request_id,
                employee_id
            ))

            if cur.rowcount != 1:

                raise LeaveValidationError(
                    "Unable to cancel leave request."
                )

            # 5. Commit transaction

            commit()

        flash(
            "Leave request cancelled successfully.",
            "success"
        )

    except LeaveValidationError as e:

        flash(str(e), "error")

    except Exception:

        app.logger.exception(
            "Leave cancellation failed"
        )

        flash(
            "Unable to cancel leave request. "
            "Please try again.",
            "error"
        )

    return redirect(
        url_for("my_leaves_page")
    )
# =========================================
# DOWNLOAD LEAVE SUPPORTING DOCUMENT
# =========================================

@app.route("/leave-documents/<int:request_id>")
@roles_required("admin", "hr", "manager", "employee")
def download_leave_document(request_id):

    employee_id = g.current_user["employee_id"]
    role = g.current_user["role"]

    document = fetchone("""
        SELECT
            doc.file_name,
            doc.mime_type,
            doc.file_data

        FROM leave_request_documents doc

        JOIN leave_requests lr
            ON lr.leave_request_id = doc.leave_request_id

        WHERE doc.leave_request_id = %s

          AND (
              %s IN ('admin', 'hr')

              OR lr.employee_id = %s

              OR (
                  %s = 'manager'

                  AND EXISTS (
                      SELECT 1
                      FROM manager_team mt

                      WHERE mt.employee_id = lr.employee_id

                        AND mt.manager_employee_id = %s
                  )
              )
          )

    """, (
        request_id,
        role,
        employee_id,
        role,
        employee_id
    ))

    if not document:

        return "Document not found or access denied.", 404

    response = send_file(

        io.BytesIO(bytes(document[2])),

        mimetype=document[1],

        download_name=document[0],

        as_attachment=True,

        max_age=0

    )

    response.headers["Cache-Control"] = "private, no-store"

    response.headers["X-Content-Type-Options"] = "nosniff"

    return response
@app.route("/account/my-leaves")
@roles_required("admin", "hr")
def account_my_leaves_page():

    user_id = g.current_user["user_id"]
    username = g.current_user["username"]
    leave_year = date.today().year

    with db_cursor() as cur:

        cur.execute("""
            SELECT
                lt.leave_type_id,
                lt.leave_name,
                lt.leave_code,
                lt.is_active,
                lb.allocated_days,
                lb.carried_forward_days,
                lb.used_days,
                lb.pending_days,
                lb.available_days

            FROM account_leave_balances lb

            JOIN leave_types lt
                ON lt.leave_type_id = lb.leave_type_id

            WHERE lb.user_id = %s
              AND lb.leave_year = %s
              AND lt.is_paid = TRUE

            ORDER BY lt.leave_name

        """, (user_id, leave_year))

        columns = [
            col[0] for col in cur.description
        ]

        balances = [
            dict(zip(columns, row))
            for row in cur.fetchall()
        ]

    for b in balances:

        total = (
            b["allocated_days"]
            + b["carried_forward_days"]
        )

        b["available_percent"] = (
            round(b["available_days"] / total * 100)
            if total > 0 else 0
        )

    totals = {
        "allocated": sum(
            b["allocated_days"] for b in balances
        ),
        "available": sum(
            b["available_days"] for b in balances
        ),
        "used": sum(
            b["used_days"] for b in balances
        ),
        "pending": sum(
            b["pending_days"] for b in balances
        )
    }

    return render_page(
        "leave/my_leaves.html",
        "my-leaves",

        employee_name=username,
        employee_id=None,
        account_based=True,
        user_id=user_id,

        leave_year=leave_year,
        balances=balances,
        totals=totals,
        recent_requests=[]
    )
@app.route("/reporting-hierarchy")
@roles_required("admin", "hr")
def reporting_hierarchy():

    rows = fetchall("""
        SELECT DISTINCT
            m.id,
            m.name,
            dep.department_name,
            e.id,
            e.name,
            ed.designation_name

        FROM employee m

        JOIN users u
            ON u.employee_id = m.id
            AND u.role = 'manager'
            AND u.is_active = TRUE

        LEFT JOIN designation d
            ON d.designation_id = m.designation_id

        LEFT JOIN department dep
            ON dep.department_id = d.department_id

        LEFT JOIN manager_team mt
            ON mt.manager_employee_id = m.id

        LEFT JOIN employee e
            ON e.id = mt.employee_id
            AND e.employment_status = 'active'

        LEFT JOIN designation ed
            ON ed.designation_id = e.designation_id

        WHERE m.employment_status = 'active'

        ORDER BY m.name, m.id, e.name, e.id
    """)

    managers = {}

    for row in rows:

        manager_id = row[0]

        if manager_id not in managers:

            managers[manager_id] = {
                "id": manager_id,
                "name": row[1],
                "department": row[2] or "Not assigned",
                "employees": []
            }

        if row[3] is not None:

            managers[manager_id]["employees"].append({
                "id": row[3],
                "name": row[4],
                "designation": row[5] or "Not assigned"
            })

    return render_page(
        "reporting_hierarchy.html",
        "reporting-hierarchy",
        managers=list(managers.values())
    )
@app.route("/my-profile-photo")
@roles_required("admin", "hr", "manager", "employee")
def my_profile_photo():

    user = g.current_user

    return render_page(
        "my_profile_photo.html",
        "my-profile-photo",
        profile_username=user["username"],
        profile_role=user["role"]
    )
@app.route("/profile-photo/upload", methods=["POST"])
@roles_required("admin", "hr", "manager", "employee")
def upload_profile_photo():

    photo = request.files.get("profile_photo")

    if not photo or not photo.filename:

        flash("Please select a photo.", "error")

        return redirect(url_for("home"))

    photo_bytes = photo.read(2 * 1024 * 1024 + 1)

    if len(photo_bytes) > 2 * 1024 * 1024:

        flash("Photo must be less than 2 MB.", "error")

        return redirect(url_for("home"))
    try:

        with Image.open(io.BytesIO(photo_bytes)) as image:

            if image.format not in ("JPEG", "PNG"):

                raise ValueError("Unsupported image format")

            if image.width * image.height > 25000000:

                raise ValueError("Image dimensions too large")

            image = ImageOps.exif_transpose(image)

            image = image.convert("RGB")

            image = ImageOps.fit(
                image,
                (400, 400),
                method=Image.Resampling.LANCZOS
            )

            output = io.BytesIO()

            image.save(
                output,
                format="JPEG",
                quality=90
            )

            processed_photo = output.getvalue()

    except Exception:

        flash(
            "Invalid image. Upload a valid JPG or PNG photo.",
            "error"
        )

        return redirect(url_for("home"))

    user = g.current_user

    with db_cursor() as cur:

        if user["employee_id"] is not None:

            cur.execute("""
                UPDATE employee
                SET profile_photo = %s
                WHERE id = %s
            """, (
                psycopg2.Binary(processed_photo),
                user["employee_id"]
            ))

        else:

            cur.execute("""
                UPDATE users
                SET profile_photo = %s
                WHERE user_id = %s
            """, (
                psycopg2.Binary(processed_photo),
                user["user_id"]
            ))

        commit()

    flash(
        "Profile photo updated successfully.",
        "success"
    )

    return redirect(url_for("home"))

@app.route("/profile-photo/me")
@roles_required("admin", "hr", "manager", "employee")
def my_profile_photo_image():

    user = g.current_user

    if user["employee_id"] is not None:

        photo = fetchone("""
            SELECT profile_photo
            FROM employee
            WHERE id = %s
        """, (user["employee_id"],))

    else:

        photo = fetchone("""
            SELECT profile_photo
            FROM users
            WHERE user_id = %s
        """, (user["user_id"],))

    if not photo or photo[0] is None:

        return "", 404

    return send_file(
        io.BytesIO(bytes(photo[0])),
        mimetype="image/jpeg",
        max_age=0
    )

@app.route("/profile-photo/remove", methods=["POST"])
@roles_required("admin", "hr", "manager", "employee")
def remove_profile_photo():

    user = g.current_user

    with db_cursor() as cur:

        if user["employee_id"] is not None:

            cur.execute("""
                UPDATE employee
                SET profile_photo = NULL
                WHERE id = %s
            """, (user["employee_id"],))

        else:

            cur.execute("""
                UPDATE users
                SET profile_photo = NULL
                WHERE user_id = %s
            """, (user["user_id"],))

        commit()

    flash(
        "Profile photo removed successfully.",
        "success"
    )

    return redirect(url_for("home"))
if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG","0")=="1")
