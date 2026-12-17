--
-- PostgreSQL database dump
--

\restrict IBph3N4Es2kTldnt5ll4P9QCMhB0FSDAzicS945QzbqjG3dfu86IUcNbQUARnnC

-- Dumped from database version 18.6
-- Dumped by pg_dump version 18.6

-- Started on 2026-12-17 16:57:13

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- TOC entry 2 (class 3079 OID 25741)
-- Name: btree_gist; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;


--
-- TOC entry 6093 (class 0 OID 0)
-- Dependencies: 2
-- Name: EXTENSION btree_gist; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION btree_gist IS 'support for indexing common datatypes in GiST';


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- TOC entry 269 (class 1259 OID 25447)
-- Name: account_leave_balances; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.account_leave_balances (
    balance_id bigint NOT NULL,
    user_id integer NOT NULL,
    leave_type_id integer NOT NULL,
    leave_year integer NOT NULL,
    allocated_days numeric(6,2) DEFAULT 0 NOT NULL,
    carried_forward_days numeric(6,2) DEFAULT 0 NOT NULL,
    used_days numeric(6,2) DEFAULT 0 NOT NULL,
    pending_days numeric(6,2) DEFAULT 0 NOT NULL,
    available_days numeric(6,2) GENERATED ALWAYS AS ((((allocated_days + carried_forward_days) - used_days) - pending_days)) STORED,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT account_leave_balances_allocated_days_check CHECK ((allocated_days >= (0)::numeric)),
    CONSTRAINT account_leave_balances_carried_forward_days_check CHECK ((carried_forward_days >= (0)::numeric)),
    CONSTRAINT account_leave_balances_check CHECK (((used_days + pending_days) <= (allocated_days + carried_forward_days))),
    CONSTRAINT account_leave_balances_leave_year_check CHECK ((leave_year >= 2000)),
    CONSTRAINT account_leave_balances_pending_days_check CHECK ((pending_days >= (0)::numeric)),
    CONSTRAINT account_leave_balances_used_days_check CHECK ((used_days >= (0)::numeric))
);



--
-- TOC entry 268 (class 1259 OID 25446)
-- Name: account_leave_balances_balance_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.account_leave_balances_balance_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6094 (class 0 OID 0)
-- Dependencies: 268
-- Name: account_leave_balances_balance_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.account_leave_balances_balance_id_seq OWNED BY public.account_leave_balances.balance_id;


--
-- TOC entry 232 (class 1259 OID 24714)
-- Name: attendance; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.attendance (
    attendance_id integer NOT NULL,
    employee_id integer NOT NULL,
    attendance_date date NOT NULL,
    check_in timestamp with time zone,
    check_out timestamp with time zone,
    status character varying(20) DEFAULT 'present'::character varying NOT NULL,
    remarks text,
    recorded_by integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    is_auto_checkout boolean DEFAULT false NOT NULL,
    needs_regularization boolean DEFAULT false NOT NULL,
    is_locked boolean DEFAULT false NOT NULL,
    absence_from_missing boolean DEFAULT false NOT NULL,
    CONSTRAINT valid_attendance_status CHECK (((status)::text = ANY ((ARRAY['present'::character varying, 'absent'::character varying, 'half_day'::character varying, 'on_leave'::character varying, 'holiday'::character varying, 'weekend'::character varying])::text[]))),
    CONSTRAINT valid_attendance_time CHECK (((check_out IS NULL) OR ((check_in IS NOT NULL) AND (check_out >= check_in))))
);



--
-- TOC entry 231 (class 1259 OID 24713)
-- Name: attendance_attendance_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.attendance_attendance_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6095 (class 0 OID 0)
-- Dependencies: 231
-- Name: attendance_attendance_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.attendance_attendance_id_seq OWNED BY public.attendance.attendance_id;


--
-- TOC entry 275 (class 1259 OID 25547)
-- Name: attendance_correction_history; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.attendance_correction_history (
    correction_id bigint NOT NULL,
    attendance_id bigint NOT NULL,
    corrected_by integer NOT NULL,
    previous_record jsonb NOT NULL,
    new_record jsonb NOT NULL,
    reason text NOT NULL,
    corrected_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);



--
-- TOC entry 274 (class 1259 OID 25546)
-- Name: attendance_correction_history_correction_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.attendance_correction_history_correction_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6096 (class 0 OID 0)
-- Dependencies: 274
-- Name: attendance_correction_history_correction_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.attendance_correction_history_correction_id_seq OWNED BY public.attendance_correction_history.correction_id;


--
-- TOC entry 233 (class 1259 OID 24747)
-- Name: attendance_policy; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.attendance_policy (
    policy_id integer DEFAULT 1 NOT NULL,
    work_start_time time without time zone DEFAULT '09:00:00'::time without time zone NOT NULL,
    work_end_time time without time zone DEFAULT '18:00:00'::time without time zone NOT NULL,
    grace_period_minutes integer DEFAULT 15 NOT NULL,
    full_day_minutes integer DEFAULT 480 NOT NULL,
    half_day_minutes integer DEFAULT 240 NOT NULL,
    timezone character varying(100) DEFAULT 'Asia/Kolkata'::character varying NOT NULL,
    updated_by integer,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT single_attendance_policy CHECK ((policy_id = 1)),
    CONSTRAINT valid_grace_period CHECK (((grace_period_minutes >= 0) AND (grace_period_minutes <= 120))),
    CONSTRAINT valid_work_duration CHECK (((half_day_minutes > 0) AND (full_day_minutes > half_day_minutes) AND (full_day_minutes <= 1440))),
    CONSTRAINT valid_work_timings CHECK ((work_end_time > work_start_time))
);



--
-- TOC entry 290 (class 1259 OID 26760)
-- Name: attendance_regularization_requests; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.attendance_regularization_requests (
    request_id bigint NOT NULL,
    employee_id integer NOT NULL,
    attendance_date date NOT NULL,
    requested_check_in time without time zone NOT NULL,
    requested_check_out time without time zone NOT NULL,
    reason character varying(500) NOT NULL,
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    reviewed_by integer,
    reviewed_at timestamp with time zone,
    review_remarks character varying(500),
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT attendance_regularization_requests_check CHECK ((requested_check_out > requested_check_in)),
    CONSTRAINT attendance_regularization_requests_check1 CHECK ((((status)::text = 'pending'::text) OR ((reviewed_by IS NOT NULL) AND (reviewed_at IS NOT NULL)))),
    CONSTRAINT attendance_regularization_requests_reason_check CHECK ((length(TRIM(BOTH FROM reason)) > 0)),
    CONSTRAINT attendance_regularization_requests_status_check CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'approved'::character varying, 'rejected'::character varying])::text[])))
);



--
-- TOC entry 289 (class 1259 OID 26759)
-- Name: attendance_regularization_requests_request_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.attendance_regularization_requests_request_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6097 (class 0 OID 0)
-- Dependencies: 289
-- Name: attendance_regularization_requests_request_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.attendance_regularization_requests_request_id_seq OWNED BY public.attendance_regularization_requests.request_id;


--
-- TOC entry 245 (class 1259 OID 24941)
-- Name: chat_group_members; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.chat_group_members (
    membership_id bigint NOT NULL,
    group_id integer NOT NULL,
    user_id integer NOT NULL,
    member_role character varying(20) DEFAULT 'member'::character varying NOT NULL,
    joined_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    left_at timestamp with time zone,
    CONSTRAINT valid_group_member_role CHECK (((member_role)::text = ANY ((ARRAY['owner'::character varying, 'member'::character varying])::text[]))),
    CONSTRAINT valid_membership_period CHECK (((left_at IS NULL) OR (left_at >= joined_at)))
);



--
-- TOC entry 244 (class 1259 OID 24940)
-- Name: chat_group_members_membership_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.chat_group_members_membership_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6098 (class 0 OID 0)
-- Dependencies: 244
-- Name: chat_group_members_membership_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.chat_group_members_membership_id_seq OWNED BY public.chat_group_members.membership_id;


--
-- TOC entry 247 (class 1259 OID 24970)
-- Name: chat_group_messages; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.chat_group_messages (
    group_message_id bigint NOT NULL,
    group_id integer NOT NULL,
    sender_membership_id bigint NOT NULL,
    message_text text NOT NULL,
    sent_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT valid_group_message CHECK (((char_length(TRIM(BOTH FROM message_text)) >= 1) AND (char_length(TRIM(BOTH FROM message_text)) <= 5000)))
);



--
-- TOC entry 246 (class 1259 OID 24969)
-- Name: chat_group_messages_group_message_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.chat_group_messages_group_message_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6099 (class 0 OID 0)
-- Dependencies: 246
-- Name: chat_group_messages_group_message_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.chat_group_messages_group_message_id_seq OWNED BY public.chat_group_messages.group_message_id;


--
-- TOC entry 248 (class 1259 OID 24997)
-- Name: chat_group_receipts; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.chat_group_receipts (
    group_id integer NOT NULL,
    group_message_id bigint NOT NULL,
    membership_id bigint NOT NULL,
    delivered_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    read_at timestamp with time zone
);



--
-- TOC entry 243 (class 1259 OID 24919)
-- Name: chat_groups; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.chat_groups (
    group_id integer NOT NULL,
    group_name character varying(100) NOT NULL,
    description character varying(500),
    created_by integer NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    CONSTRAINT valid_group_name CHECK (((char_length(TRIM(BOTH FROM group_name)) >= 1) AND (char_length(TRIM(BOTH FROM group_name)) <= 100)))
);



--
-- TOC entry 242 (class 1259 OID 24918)
-- Name: chat_groups_group_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.chat_groups_group_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6100 (class 0 OID 0)
-- Dependencies: 242
-- Name: chat_groups_group_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.chat_groups_group_id_seq OWNED BY public.chat_groups.group_id;


--
-- TOC entry 228 (class 1259 OID 24671)
-- Name: department; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.department (
    department_id integer NOT NULL,
    department_name character varying(100) NOT NULL,
    description text,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);



--
-- TOC entry 227 (class 1259 OID 24670)
-- Name: department_department_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.department_department_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6101 (class 0 OID 0)
-- Dependencies: 227
-- Name: department_department_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.department_department_id_seq OWNED BY public.department.department_id;


--
-- TOC entry 230 (class 1259 OID 24687)
-- Name: designation; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.designation (
    designation_id integer NOT NULL,
    department_id integer NOT NULL,
    designation_name character varying(100) NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);



--
-- TOC entry 229 (class 1259 OID 24686)
-- Name: designation_designation_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.designation_designation_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6102 (class 0 OID 0)
-- Dependencies: 229
-- Name: designation_designation_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.designation_designation_id_seq OWNED BY public.designation.designation_id;


--
-- TOC entry 222 (class 1259 OID 24594)
-- Name: emp_personal; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.emp_personal (
    employee_id integer NOT NULL,
    phone character varying(15),
    date_of_birth date,
    gender character varying(20),
    address text
);



--
-- TOC entry 224 (class 1259 OID 24613)
-- Name: emp_project; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.emp_project (
    employee_id integer NOT NULL,
    pid integer NOT NULL,
    assigned_date date,
    role character varying(100)
);



--
-- TOC entry 221 (class 1259 OID 24578)
-- Name: employee; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.employee (
    id integer NOT NULL,
    name character varying(100) NOT NULL,
    email character varying(100) NOT NULL,
    salary numeric(10,2),
    doj date NOT NULL,
    onboarding_status character varying(30) DEFAULT 'pending'::character varying NOT NULL,
    employment_status character varying(20) DEFAULT 'active'::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    designation_id integer,
    profile_photo bytea,
    exit_date date,
    CONSTRAINT employee_employment_status_check CHECK (((employment_status)::text = ANY ((ARRAY['active'::character varying, 'inactive'::character varying, 'offboarded'::character varying])::text[]))),
    CONSTRAINT employee_onboarding_status_check CHECK (((onboarding_status)::text = ANY ((ARRAY['pending'::character varying, 'in_progress'::character varying, 'ready_for_activation'::character varying, 'completed'::character varying])::text[]))),
    CONSTRAINT valid_employee_exit_date CHECK (((exit_date IS NULL) OR (exit_date >= doj)))
);



--
-- TOC entry 220 (class 1259 OID 24577)
-- Name: employee_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.employee_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6103 (class 0 OID 0)
-- Dependencies: 220
-- Name: employee_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.employee_id_seq OWNED BY public.employee.id;


--
-- TOC entry 266 (class 1259 OID 25406)
-- Name: leave_accrual_transactions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.leave_accrual_transactions (
    accrual_id bigint NOT NULL,
    balance_id bigint NOT NULL,
    period_start date NOT NULL,
    period_end date NOT NULL,
    credit_frequency character varying(20) NOT NULL,
    scheduled_days numeric(6,2) NOT NULL,
    credited_days numeric(6,2) NOT NULL,
    description character varying(500) NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT leave_accrual_transactions_credit_frequency_check CHECK (((credit_frequency)::text = ANY ((ARRAY['annual'::character varying, 'half_yearly'::character varying, 'quarterly'::character varying, 'monthly'::character varying])::text[]))),
    CONSTRAINT leave_accrual_transactions_credited_days_check CHECK ((credited_days >= (0)::numeric)),
    CONSTRAINT leave_accrual_transactions_description_check CHECK ((length(TRIM(BOTH FROM description)) > 0)),
    CONSTRAINT leave_accrual_transactions_scheduled_days_check CHECK ((scheduled_days >= (0)::numeric)),
    CONSTRAINT valid_accrual_period CHECK (((period_end >= period_start) AND (EXTRACT(year FROM period_start) = EXTRACT(year FROM period_end)))),
    CONSTRAINT valid_credited_days CHECK ((credited_days <= scheduled_days))
);



--
-- TOC entry 265 (class 1259 OID 25405)
-- Name: leave_accrual_transactions_accrual_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.leave_accrual_transactions_accrual_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6104 (class 0 OID 0)
-- Dependencies: 265
-- Name: leave_accrual_transactions_accrual_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.leave_accrual_transactions_accrual_id_seq OWNED BY public.leave_accrual_transactions.accrual_id;


--
-- TOC entry 259 (class 1259 OID 25192)
-- Name: leave_balances; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.leave_balances (
    balance_id bigint NOT NULL,
    employee_id integer NOT NULL,
    leave_type_id integer NOT NULL,
    leave_year integer NOT NULL,
    allocated_days numeric(6,2) DEFAULT 0 NOT NULL,
    carried_forward_days numeric(6,2) DEFAULT 0 NOT NULL,
    used_days numeric(6,2) DEFAULT 0 NOT NULL,
    pending_days numeric(6,2) DEFAULT 0 NOT NULL,
    available_days numeric(6,2) GENERATED ALWAYS AS ((((allocated_days + carried_forward_days) - used_days) - pending_days)) STORED,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    accrual_start_date date,
    CONSTRAINT leave_balances_allocated_days_check CHECK ((allocated_days >= (0)::numeric)),
    CONSTRAINT leave_balances_carried_forward_days_check CHECK ((carried_forward_days >= (0)::numeric)),
    CONSTRAINT leave_balances_check CHECK (((accrual_start_date IS NULL) OR (EXTRACT(year FROM accrual_start_date) = (leave_year)::numeric))),
    CONSTRAINT leave_balances_leave_year_check CHECK ((leave_year >= 2000)),
    CONSTRAINT leave_balances_pending_days_check CHECK ((pending_days >= (0)::numeric)),
    CONSTRAINT leave_balances_used_days_check CHECK ((used_days >= (0)::numeric)),
    CONSTRAINT valid_leave_balance CHECK (((used_days + pending_days) <= (allocated_days + carried_forward_days)))
);



--
-- TOC entry 261 (class 1259 OID 25236)
-- Name: leave_requests; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.leave_requests (
    leave_request_id bigint NOT NULL,
    employee_id integer NOT NULL,
    leave_type_id integer NOT NULL,
    start_date date NOT NULL,
    end_date date NOT NULL,
    leave_year integer NOT NULL,
    total_days numeric(6,2) NOT NULL,
    reason character varying(1000) NOT NULL,
    is_half_day boolean DEFAULT false NOT NULL,
    half_day_session character varying(20),
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    submitted_by integer NOT NULL,
    reviewed_by integer,
    reviewed_at timestamp with time zone,
    review_remarks character varying(1000),
    cancelled_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT leave_requests_half_day_session_check CHECK (((half_day_session)::text = ANY ((ARRAY['first_half'::character varying, 'second_half'::character varying])::text[]))),
    CONSTRAINT leave_requests_leave_year_check CHECK ((leave_year >= 2000)),
    CONSTRAINT leave_requests_reason_check CHECK ((length(TRIM(BOTH FROM reason)) > 0)),
    CONSTRAINT leave_requests_status_check CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'approved'::character varying, 'rejected'::character varying, 'cancelled'::character varying])::text[]))),
    CONSTRAINT leave_requests_total_days_check CHECK ((total_days > (0)::numeric)),
    CONSTRAINT prevent_self_approval CHECK ((reviewed_by <> submitted_by)),
    CONSTRAINT valid_half_day CHECK ((((is_half_day = false) AND (half_day_session IS NULL)) OR ((is_half_day = true) AND (start_date = end_date) AND (total_days = 0.5) AND (half_day_session IS NOT NULL)))),
    CONSTRAINT valid_leave_dates CHECK ((end_date >= start_date)),
    CONSTRAINT valid_leave_year CHECK (((EXTRACT(year FROM start_date) = (leave_year)::numeric) AND (EXTRACT(year FROM end_date) = (leave_year)::numeric))),
    CONSTRAINT valid_rejection CHECK ((((status)::text <> 'rejected'::text) OR ((review_remarks IS NOT NULL) AND (length(TRIM(BOTH FROM review_remarks)) > 0)))),
    CONSTRAINT valid_review CHECK ((((status)::text <> ALL ((ARRAY['approved'::character varying, 'rejected'::character varying])::text[])) OR ((reviewed_by IS NOT NULL) AND (reviewed_at IS NOT NULL))))
);



--
-- TOC entry 257 (class 1259 OID 25148)
-- Name: leave_types; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.leave_types (
    leave_type_id integer NOT NULL,
    leave_name character varying(100) NOT NULL,
    leave_code character varying(20) NOT NULL,
    description character varying(500),
    annual_allocation numeric(6,2) DEFAULT 0 NOT NULL,
    is_paid boolean DEFAULT true NOT NULL,
    allow_half_day boolean DEFAULT false NOT NULL,
    allow_carry_forward boolean DEFAULT false NOT NULL,
    max_carry_forward numeric(6,2) DEFAULT 0 NOT NULL,
    requires_document boolean DEFAULT false NOT NULL,
    minimum_notice_days integer DEFAULT 0 NOT NULL,
    exclude_weekends boolean DEFAULT true NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_by integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    entitlement_type character varying(30) DEFAULT 'fixed'::character varying NOT NULL,
    credit_frequency character varying(20) DEFAULT 'annual'::character varying NOT NULL,
    prorate_on_joining boolean DEFAULT false NOT NULL,
    maximum_balance numeric(6,2),
    effective_from date,
    effective_until date,
    carry_forward_expiry_days integer,
    minimum_leave_days numeric(6,2) DEFAULT 0.5 NOT NULL,
    maximum_consecutive_days numeric(6,2),
    maximum_requests_per_year integer,
    allow_past_dates boolean DEFAULT true NOT NULL,
    maximum_advance_days integer,
    exclude_public_holidays boolean DEFAULT true NOT NULL,
    sandwich_rule boolean DEFAULT false NOT NULL,
    minimum_service_days integer DEFAULT 0 NOT NULL,
    allow_hourly_leave boolean DEFAULT false NOT NULL,
    department_scope character varying(20) DEFAULT 'all'::character varying NOT NULL,
    designation_scope character varying(20) DEFAULT 'all'::character varying NOT NULL,
    CONSTRAINT leave_types_annual_allocation_check CHECK ((annual_allocation >= (0)::numeric)),
    CONSTRAINT leave_types_carry_forward_expiry_days_check CHECK ((carry_forward_expiry_days > 0)),
    CONSTRAINT leave_types_credit_frequency_check CHECK (((credit_frequency)::text = ANY ((ARRAY['annual'::character varying, 'half_yearly'::character varying, 'quarterly'::character varying, 'monthly'::character varying])::text[]))),
    CONSTRAINT leave_types_department_scope_check CHECK (((department_scope)::text = ANY ((ARRAY['all'::character varying, 'selected'::character varying])::text[]))),
    CONSTRAINT leave_types_designation_scope_check CHECK (((designation_scope)::text = ANY ((ARRAY['all'::character varying, 'selected'::character varying])::text[]))),
    CONSTRAINT leave_types_entitlement_type_check CHECK (((entitlement_type)::text = ANY ((ARRAY['fixed'::character varying, 'experience'::character varying, 'attendance'::character varying, 'grant'::character varying])::text[]))),
    CONSTRAINT leave_types_max_carry_forward_check CHECK ((max_carry_forward >= (0)::numeric)),
    CONSTRAINT leave_types_maximum_advance_days_check CHECK ((maximum_advance_days >= 0)),
    CONSTRAINT leave_types_maximum_balance_check CHECK ((maximum_balance >= (0)::numeric)),
    CONSTRAINT leave_types_maximum_consecutive_days_check CHECK ((maximum_consecutive_days > (0)::numeric)),
    CONSTRAINT leave_types_maximum_requests_per_year_check CHECK ((maximum_requests_per_year > 0)),
    CONSTRAINT leave_types_minimum_leave_days_check CHECK ((minimum_leave_days > (0)::numeric)),
    CONSTRAINT leave_types_minimum_notice_days_check CHECK ((minimum_notice_days >= 0)),
    CONSTRAINT leave_types_minimum_service_days_check CHECK ((minimum_service_days >= 0)),
    CONSTRAINT valid_leave_duration_limits CHECK (((maximum_consecutive_days IS NULL) OR (maximum_consecutive_days >= minimum_leave_days))),
    CONSTRAINT valid_leave_policy_period CHECK (((effective_from IS NULL) OR (effective_until IS NULL) OR (effective_until >= effective_from)))
);



--
-- TOC entry 267 (class 1259 OID 25441)
-- Name: leave_balance_migration_status; Type: VIEW; Schema: public; Owner: postgres
--

CREATE VIEW public.leave_balance_migration_status AS
 SELECT lb.balance_id,
    lb.employee_id,
    e.name AS employee_name,
    lb.leave_type_id,
    lt.leave_name,
    lt.leave_code,
    lb.leave_year,
    lb.allocated_days,
    lb.carried_forward_days,
    lb.used_days,
    lb.pending_days,
    lb.available_days,
    lb.accrual_start_date,
        CASE
            WHEN (lb.accrual_start_date IS NOT NULL) THEN 'automatic'::text
            WHEN ((lb.allocated_days = (0)::numeric) AND (lb.carried_forward_days = (0)::numeric) AND (lb.used_days = (0)::numeric) AND (lb.pending_days = (0)::numeric) AND (NOT (EXISTS ( SELECT 1
               FROM public.leave_requests lr
              WHERE ((lr.employee_id = lb.employee_id) AND (lr.leave_type_id = lb.leave_type_id) AND (lr.leave_year = lb.leave_year))))) AND (NOT (EXISTS ( SELECT 1
               FROM public.leave_accrual_transactions lat
              WHERE (lat.balance_id = lb.balance_id))))) THEN 'empty_manual'::text
            ELSE 'protected_manual'::text
        END AS migration_status
   FROM ((public.leave_balances lb
     JOIN public.employee e ON ((e.id = lb.employee_id)))
     JOIN public.leave_types lt ON ((lt.leave_type_id = lb.leave_type_id)));



--
-- TOC entry 258 (class 1259 OID 25191)
-- Name: leave_balances_balance_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.leave_balances_balance_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6105 (class 0 OID 0)
-- Dependencies: 258
-- Name: leave_balances_balance_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.leave_balances_balance_id_seq OWNED BY public.leave_balances.balance_id;


--
-- TOC entry 262 (class 1259 OID 25331)
-- Name: leave_policy_departments; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.leave_policy_departments (
    leave_type_id integer NOT NULL,
    department_id integer NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);



--
-- TOC entry 263 (class 1259 OID 25350)
-- Name: leave_policy_designations; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.leave_policy_designations (
    leave_type_id integer NOT NULL,
    designation_id integer NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);



--
-- TOC entry 264 (class 1259 OID 25369)
-- Name: leave_policy_employees; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.leave_policy_employees (
    leave_type_id integer NOT NULL,
    employee_id integer NOT NULL,
    applicability character varying(10) NOT NULL,
    reason character varying(500) NOT NULL,
    configured_by integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT leave_policy_employees_applicability_check CHECK (((applicability)::text = ANY ((ARRAY['include'::character varying, 'exclude'::character varying])::text[]))),
    CONSTRAINT leave_policy_employees_reason_check CHECK ((length(TRIM(BOTH FROM reason)) > 0))
);



--
-- TOC entry 273 (class 1259 OID 25502)
-- Name: leave_request_documents; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.leave_request_documents (
    document_id bigint NOT NULL,
    leave_request_id integer NOT NULL,
    file_name character varying(255) NOT NULL,
    mime_type character varying(100) NOT NULL,
    file_size integer NOT NULL,
    file_data bytea NOT NULL,
    uploaded_by integer NOT NULL,
    uploaded_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT leave_request_documents_check CHECK ((octet_length(file_data) = file_size)),
    CONSTRAINT leave_request_documents_file_size_check CHECK (((file_size >= 1) AND (file_size <= 5242880)))
);



--
-- TOC entry 272 (class 1259 OID 25501)
-- Name: leave_request_documents_document_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.leave_request_documents_document_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6106 (class 0 OID 0)
-- Dependencies: 272
-- Name: leave_request_documents_document_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.leave_request_documents_document_id_seq OWNED BY public.leave_request_documents.document_id;


--
-- TOC entry 260 (class 1259 OID 25235)
-- Name: leave_requests_leave_request_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.leave_requests_leave_request_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6107 (class 0 OID 0)
-- Dependencies: 260
-- Name: leave_requests_leave_request_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.leave_requests_leave_request_id_seq OWNED BY public.leave_requests.leave_request_id;


--
-- TOC entry 256 (class 1259 OID 25147)
-- Name: leave_types_leave_type_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.leave_types_leave_type_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6108 (class 0 OID 0)
-- Dependencies: 256
-- Name: leave_types_leave_type_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.leave_types_leave_type_id_seq OWNED BY public.leave_types.leave_type_id;


--
-- TOC entry 235 (class 1259 OID 24807)
-- Name: manager_projects; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.manager_projects (
    manager_employee_id integer NOT NULL,
    pid integer NOT NULL,
    assigned_by integer NOT NULL,
    assigned_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);



--
-- TOC entry 234 (class 1259 OID 24779)
-- Name: manager_team; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.manager_team (
    manager_employee_id integer NOT NULL,
    employee_id integer NOT NULL,
    assigned_by integer NOT NULL,
    assigned_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT prevent_self_management CHECK ((manager_employee_id <> employee_id))
);



--
-- TOC entry 241 (class 1259 OID 24893)
-- Name: message_attachments; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.message_attachments (
    attachment_id bigint NOT NULL,
    message_id bigint NOT NULL,
    file_name character varying(180) NOT NULL,
    file_size integer NOT NULL,
    file_data bytea NOT NULL,
    uploaded_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT valid_attachment_data CHECK ((octet_length(file_data) = file_size)),
    CONSTRAINT valid_attachment_size CHECK (((file_size >= 1) AND (file_size <= 5242880)))
);



--
-- TOC entry 240 (class 1259 OID 24892)
-- Name: message_attachments_attachment_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.message_attachments_attachment_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6109 (class 0 OID 0)
-- Dependencies: 240
-- Name: message_attachments_attachment_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.message_attachments_attachment_id_seq OWNED BY public.message_attachments.attachment_id;


--
-- TOC entry 237 (class 1259 OID 24834)
-- Name: messages; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.messages (
    message_id bigint NOT NULL,
    sender_id integer NOT NULL,
    recipient_id integer NOT NULL,
    message_text text NOT NULL,
    sent_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    read_at timestamp with time zone,
    CONSTRAINT prevent_self_message CHECK ((sender_id <> recipient_id)),
    CONSTRAINT valid_message_text CHECK (((char_length(TRIM(BOTH FROM message_text)) >= 1) AND (char_length(TRIM(BOTH FROM message_text)) <= 5000)))
);



--
-- TOC entry 236 (class 1259 OID 24833)
-- Name: messages_message_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.messages_message_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6110 (class 0 OID 0)
-- Dependencies: 236
-- Name: messages_message_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.messages_message_id_seq OWNED BY public.messages.message_id;


--
-- TOC entry 239 (class 1259 OID 24861)
-- Name: notifications; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.notifications (
    notification_id bigint NOT NULL,
    recipient_id integer NOT NULL,
    sender_id integer,
    title character varying(150) NOT NULL,
    message text NOT NULL,
    notification_type character varying(50) DEFAULT 'general'::character varying NOT NULL,
    reference_id bigint,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    read_at timestamp with time zone
);



--
-- TOC entry 238 (class 1259 OID 24860)
-- Name: notifications_notification_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.notifications_notification_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6111 (class 0 OID 0)
-- Dependencies: 238
-- Name: notifications_notification_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.notifications_notification_id_seq OWNED BY public.notifications.notification_id;


--
-- TOC entry 286 (class 1259 OID 26671)
-- Name: payroll_adjustments; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.payroll_adjustments (
    adjustment_id bigint NOT NULL,
    payroll_record_id bigint NOT NULL,
    adjustment_type character varying(20) NOT NULL,
    category character varying(50) NOT NULL,
    amount numeric(14,2) NOT NULL,
    reason character varying(1000) NOT NULL,
    reference_number character varying(200),
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    created_by integer NOT NULL,
    reviewed_by integer,
    reviewed_at timestamp with time zone,
    review_remarks text,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT adjustment_rejection_reason CHECK ((((status)::text <> 'rejected'::text) OR ((review_remarks IS NOT NULL) AND (length(TRIM(BOTH FROM review_remarks)) > 0)))),
    CONSTRAINT valid_adjustment_amount CHECK ((amount > (0)::numeric)),
    CONSTRAINT valid_adjustment_category CHECK (((((adjustment_type)::text = 'earning'::text) AND ((category)::text = ANY ((ARRAY['bonus'::character varying, 'incentive'::character varying, 'overtime'::character varying, 'reimbursement'::character varying, 'other_earning'::character varying])::text[]))) OR (((adjustment_type)::text = 'deduction'::text) AND ((category)::text = ANY ((ARRAY['manual_deduction'::character varying, 'salary_advance_recovery'::character varying, 'other_deduction'::character varying])::text[]))))),
    CONSTRAINT valid_adjustment_reason CHECK ((length(TRIM(BOTH FROM reason)) > 0)),
    CONSTRAINT valid_adjustment_review CHECK ((((status)::text <> ALL ((ARRAY['approved'::character varying, 'rejected'::character varying])::text[])) OR ((reviewed_by IS NOT NULL) AND (reviewed_at IS NOT NULL)))),
    CONSTRAINT valid_adjustment_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'approved'::character varying, 'rejected'::character varying, 'cancelled'::character varying])::text[]))),
    CONSTRAINT valid_adjustment_type CHECK (((adjustment_type)::text = ANY ((ARRAY['earning'::character varying, 'deduction'::character varying])::text[])))
);



--
-- TOC entry 285 (class 1259 OID 26670)
-- Name: payroll_adjustments_adjustment_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.payroll_adjustments_adjustment_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6112 (class 0 OID 0)
-- Dependencies: 285
-- Name: payroll_adjustments_adjustment_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.payroll_adjustments_adjustment_id_seq OWNED BY public.payroll_adjustments.adjustment_id;


--
-- TOC entry 288 (class 1259 OID 26716)
-- Name: payroll_audit_logs; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.payroll_audit_logs (
    audit_id bigint NOT NULL,
    payroll_run_id bigint,
    payroll_record_id bigint,
    employee_id integer,
    performed_by integer NOT NULL,
    action character varying(100) NOT NULL,
    entity_type character varying(50) NOT NULL,
    entity_id bigint,
    previous_values jsonb,
    new_values jsonb,
    remarks text,
    performed_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT valid_payroll_audit_entity CHECK (((entity_type)::text = ANY ((ARRAY['payroll_policy'::character varying, 'salary_structure'::character varying, 'payroll_run'::character varying, 'payroll_record'::character varying, 'payroll_adjustment'::character varying, 'payment'::character varying, 'payslip'::character varying])::text[])))
);



--
-- TOC entry 287 (class 1259 OID 26715)
-- Name: payroll_audit_logs_audit_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.payroll_audit_logs_audit_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6113 (class 0 OID 0)
-- Dependencies: 287
-- Name: payroll_audit_logs_audit_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.payroll_audit_logs_audit_id_seq OWNED BY public.payroll_audit_logs.audit_id;


--
-- TOC entry 278 (class 1259 OID 25605)
-- Name: payroll_policy; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.payroll_policy (
    policy_id integer DEFAULT 1 NOT NULL,
    policy_name character varying(100) DEFAULT 'Default Payroll Policy'::character varying NOT NULL,
    currency character varying(3) DEFAULT 'INR'::character varying NOT NULL,
    calculation_basis character varying(30) DEFAULT 'calendar_days'::character varying NOT NULL,
    fixed_days numeric(5,2) DEFAULT 30 NOT NULL,
    payroll_cycle character varying(20) DEFAULT 'monthly'::character varying NOT NULL,
    working_days smallint[] DEFAULT ARRAY[(1)::smallint, (2)::smallint, (3)::smallint, (4)::smallint, (5)::smallint] NOT NULL,
    deduct_unpaid_leave boolean DEFAULT true NOT NULL,
    deduct_confirmed_absence boolean DEFAULT true NOT NULL,
    deduct_half_day boolean DEFAULT true NOT NULL,
    deduct_late_arrival boolean DEFAULT false NOT NULL,
    deduct_missing_attendance boolean DEFAULT false NOT NULL,
    late_arrival_limit integer DEFAULT 3 NOT NULL,
    late_deduction_days numeric(5,2) DEFAULT 0.50 NOT NULL,
    prorate_new_joiners boolean DEFAULT true NOT NULL,
    require_attendance_verification boolean DEFAULT true NOT NULL,
    require_leave_verification boolean DEFAULT true NOT NULL,
    require_admin_approval boolean DEFAULT true NOT NULL,
    updated_by integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT single_payroll_policy CHECK ((policy_id = 1)),
    CONSTRAINT valid_calculation_basis CHECK (((calculation_basis)::text = ANY ((ARRAY['calendar_days'::character varying, 'working_days'::character varying, 'fixed_days'::character varying])::text[]))),
    CONSTRAINT valid_fixed_days CHECK (((fixed_days > (0)::numeric) AND (fixed_days <= (31)::numeric))),
    CONSTRAINT valid_late_arrival_limit CHECK ((late_arrival_limit > 0)),
    CONSTRAINT valid_late_deduction CHECK (((late_deduction_days >= (0)::numeric) AND (late_deduction_days <= (1)::numeric))),
    CONSTRAINT valid_payroll_cycle CHECK (((payroll_cycle)::text = 'monthly'::text)),
    CONSTRAINT valid_working_days CHECK ((((cardinality(working_days) >= 1) AND (cardinality(working_days) <= 7)) AND (working_days <@ ARRAY[(1)::smallint, (2)::smallint, (3)::smallint, (4)::smallint, (5)::smallint, (6)::smallint, (7)::smallint]) AND (array_position(working_days, NULL::smallint) IS NULL)))
);



--
-- TOC entry 284 (class 1259 OID 26527)
-- Name: payroll_records; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.payroll_records (
    payroll_record_id bigint NOT NULL,
    payroll_run_id bigint NOT NULL,
    employee_id integer NOT NULL,
    salary_structure_id bigint,
    employee_name character varying(200) NOT NULL,
    department_name character varying(150),
    designation_name character varying(150),
    basic_salary numeric(14,2) DEFAULT 0 NOT NULL,
    hra numeric(14,2) DEFAULT 0 NOT NULL,
    da numeric(14,2) DEFAULT 0 NOT NULL,
    conveyance_allowance numeric(14,2) DEFAULT 0 NOT NULL,
    medical_allowance numeric(14,2) DEFAULT 0 NOT NULL,
    special_allowance numeric(14,2) DEFAULT 0 NOT NULL,
    other_allowances numeric(14,2) DEFAULT 0 NOT NULL,
    gross_salary numeric(14,2) DEFAULT 0 NOT NULL,
    calendar_days integer DEFAULT 0 NOT NULL,
    working_days numeric(5,2) DEFAULT 0 NOT NULL,
    calculation_days numeric(5,2) NOT NULL,
    eligible_days numeric(5,2) DEFAULT 0 NOT NULL,
    present_days numeric(5,2) DEFAULT 0 NOT NULL,
    paid_leave_days numeric(5,2) DEFAULT 0 NOT NULL,
    unpaid_leave_days numeric(5,2) DEFAULT 0 NOT NULL,
    absent_days numeric(5,2) DEFAULT 0 NOT NULL,
    half_days numeric(5,2) DEFAULT 0 NOT NULL,
    holiday_days numeric(5,2) DEFAULT 0 NOT NULL,
    weekend_days numeric(5,2) DEFAULT 0 NOT NULL,
    missing_attendance_days numeric(5,2) DEFAULT 0 NOT NULL,
    late_arrival_count integer DEFAULT 0 NOT NULL,
    total_deduction_days numeric(5,2) DEFAULT 0 NOT NULL,
    payable_days numeric(5,2) DEFAULT 0 NOT NULL,
    daily_salary_rate numeric(16,6) DEFAULT 0 NOT NULL,
    joining_exit_proration numeric(14,2) DEFAULT 0 NOT NULL,
    unpaid_leave_deduction numeric(14,2) DEFAULT 0 NOT NULL,
    absence_deduction numeric(14,2) DEFAULT 0 NOT NULL,
    half_day_deduction numeric(14,2) DEFAULT 0 NOT NULL,
    late_arrival_deduction numeric(14,2) DEFAULT 0 NOT NULL,
    pf_deduction numeric(14,2) DEFAULT 0 NOT NULL,
    esi_deduction numeric(14,2) DEFAULT 0 NOT NULL,
    professional_tax numeric(14,2) DEFAULT 0 NOT NULL,
    tds_deduction numeric(14,2) DEFAULT 0 NOT NULL,
    other_fixed_deductions numeric(14,2) DEFAULT 0 NOT NULL,
    manual_deductions numeric(14,2) DEFAULT 0 NOT NULL,
    bonus numeric(14,2) DEFAULT 0 NOT NULL,
    incentives numeric(14,2) DEFAULT 0 NOT NULL,
    overtime_amount numeric(14,2) DEFAULT 0 NOT NULL,
    reimbursements numeric(14,2) DEFAULT 0 NOT NULL,
    other_earnings numeric(14,2) DEFAULT 0 NOT NULL,
    total_earnings numeric(14,2) GENERATED ALWAYS AS ((((((gross_salary + bonus) + incentives) + overtime_amount) + reimbursements) + other_earnings)) STORED,
    total_deductions numeric(14,2) GENERATED ALWAYS AS (((((((((((joining_exit_proration + unpaid_leave_deduction) + absence_deduction) + half_day_deduction) + late_arrival_deduction) + pf_deduction) + esi_deduction) + professional_tax) + tds_deduction) + other_fixed_deductions) + manual_deductions)) STORED,
    net_salary numeric(14,2) GENERATED ALWAYS AS (((((((((((((((((gross_salary + bonus) + incentives) + overtime_amount) + reimbursements) + other_earnings) - joining_exit_proration) - unpaid_leave_deduction) - absence_deduction) - half_day_deduction) - late_arrival_deduction) - pf_deduction) - esi_deduction) - professional_tax) - tds_deduction) - other_fixed_deductions) - manual_deductions)) STORED,
    requires_review boolean DEFAULT true NOT NULL,
    review_flags jsonb DEFAULT '[]'::jsonb NOT NULL,
    calculation_details jsonb DEFAULT '{}'::jsonb NOT NULL,
    salary_snapshot jsonb DEFAULT '{}'::jsonb NOT NULL,
    verified_by integer,
    verified_at timestamp with time zone,
    remarks text,
    payment_status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    payment_date date,
    payment_reference character varying(200),
    payslip_published boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT nonnegative_payroll_amounts CHECK ((LEAST(basic_salary, hra, da, conveyance_allowance, medical_allowance, special_allowance, other_allowances, gross_salary, joining_exit_proration, unpaid_leave_deduction, absence_deduction, half_day_deduction, late_arrival_deduction, pf_deduction, esi_deduction, professional_tax, tds_deduction, other_fixed_deductions, manual_deductions, bonus, incentives, overtime_amount, reimbursements, other_earnings) >= (0)::numeric)),
    CONSTRAINT valid_calculation_days CHECK ((calculation_days > (0)::numeric)),
    CONSTRAINT valid_deduction_days CHECK (((total_deduction_days >= (0)::numeric) AND (total_deduction_days <= calculation_days))),
    CONSTRAINT valid_payable_days CHECK (((payable_days >= (0)::numeric) AND (payable_days <= calculation_days))),
    CONSTRAINT valid_payment_date CHECK ((((payment_status)::text <> 'paid'::text) OR (payment_date IS NOT NULL))),
    CONSTRAINT valid_payment_status CHECK (((payment_status)::text = ANY ((ARRAY['pending'::character varying, 'paid'::character varying, 'failed'::character varying, 'on_hold'::character varying])::text[]))),
    CONSTRAINT valid_payslip_publication CHECK (((payslip_published = false) OR ((payment_status)::text = 'paid'::text)))
);



--
-- TOC entry 283 (class 1259 OID 26526)
-- Name: payroll_records_payroll_record_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.payroll_records_payroll_record_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6114 (class 0 OID 0)
-- Dependencies: 283
-- Name: payroll_records_payroll_record_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.payroll_records_payroll_record_id_seq OWNED BY public.payroll_records.payroll_record_id;


--
-- TOC entry 282 (class 1259 OID 26472)
-- Name: payroll_runs; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.payroll_runs (
    payroll_run_id bigint NOT NULL,
    payroll_month date NOT NULL,
    period_start date NOT NULL,
    period_end date NOT NULL,
    status character varying(20) DEFAULT 'draft'::character varying NOT NULL,
    policy_snapshot jsonb DEFAULT '{}'::jsonb NOT NULL,
    generated_by integer,
    generated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    submitted_by integer,
    submitted_at timestamp with time zone,
    approved_by integer,
    approved_at timestamp with time zone,
    rejected_by integer,
    rejected_at timestamp with time zone,
    rejection_reason text,
    paid_by integer,
    paid_at timestamp with time zone,
    payment_reference character varying(200),
    remarks text,
    is_locked boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    generation_summary jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT valid_payroll_lock CHECK (((((status)::text = ANY ((ARRAY['approved'::character varying, 'paid'::character varying])::text[])) AND (is_locked = true)) OR (((status)::text <> ALL ((ARRAY['approved'::character varying, 'paid'::character varying])::text[])) AND (is_locked = false)))),
    CONSTRAINT valid_payroll_month CHECK ((EXTRACT(day FROM payroll_month) = (1)::numeric)),
    CONSTRAINT valid_payroll_period CHECK (((period_start = payroll_month) AND (period_end = (((payroll_month + '1 mon'::interval) - '1 day'::interval))::date))),
    CONSTRAINT valid_payroll_status CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'under_review'::character varying, 'submitted'::character varying, 'approved'::character varying, 'rejected'::character varying, 'paid'::character varying])::text[])))
);



--
-- TOC entry 281 (class 1259 OID 26471)
-- Name: payroll_runs_payroll_run_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.payroll_runs_payroll_run_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6115 (class 0 OID 0)
-- Dependencies: 281
-- Name: payroll_runs_payroll_run_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.payroll_runs_payroll_run_id_seq OWNED BY public.payroll_runs.payroll_run_id;


--
-- TOC entry 223 (class 1259 OID 24607)
-- Name: project; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.project (
    pid integer NOT NULL,
    pname character varying(150),
    start_date date,
    end_date date
);



--
-- TOC entry 271 (class 1259 OID 25487)
-- Name: public_holidays; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.public_holidays (
    holiday_id integer NOT NULL,
    holiday_name character varying(150) NOT NULL,
    holiday_date date NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP
);



--
-- TOC entry 270 (class 1259 OID 25486)
-- Name: public_holidays_holiday_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.public_holidays_holiday_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6116 (class 0 OID 0)
-- Dependencies: 270
-- Name: public_holidays_holiday_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.public_holidays_holiday_id_seq OWNED BY public.public_holidays.holiday_id;


--
-- TOC entry 280 (class 1259 OID 25666)
-- Name: salary_structures; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.salary_structures (
    salary_structure_id bigint NOT NULL,
    employee_id integer NOT NULL,
    basic_salary numeric(12,2) DEFAULT 0 NOT NULL,
    hra numeric(12,2) DEFAULT 0 NOT NULL,
    da numeric(12,2) DEFAULT 0 NOT NULL,
    conveyance_allowance numeric(12,2) DEFAULT 0 NOT NULL,
    medical_allowance numeric(12,2) DEFAULT 0 NOT NULL,
    special_allowance numeric(12,2) DEFAULT 0 NOT NULL,
    other_allowances numeric(12,2) DEFAULT 0 NOT NULL,
    gross_salary numeric(14,2) GENERATED ALWAYS AS (((((((basic_salary + hra) + da) + conveyance_allowance) + medical_allowance) + special_allowance) + other_allowances)) STORED,
    pf_deduction numeric(12,2) DEFAULT 0 NOT NULL,
    esi_deduction numeric(12,2) DEFAULT 0 NOT NULL,
    professional_tax numeric(12,2) DEFAULT 0 NOT NULL,
    tds_deduction numeric(12,2) DEFAULT 0 NOT NULL,
    other_fixed_deductions numeric(12,2) DEFAULT 0 NOT NULL,
    total_fixed_deductions numeric(14,2) GENERATED ALWAYS AS (((((pf_deduction + esi_deduction) + professional_tax) + tds_deduction) + other_fixed_deductions)) STORED,
    effective_from date NOT NULL,
    effective_until date,
    is_active boolean DEFAULT true NOT NULL,
    revision_reason character varying(500),
    created_by integer,
    updated_by integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT positive_gross_salary CHECK ((gross_salary > (0)::numeric)),
    CONSTRAINT salary_structures_basic_salary_check CHECK ((basic_salary >= (0)::numeric)),
    CONSTRAINT salary_structures_conveyance_allowance_check CHECK ((conveyance_allowance >= (0)::numeric)),
    CONSTRAINT salary_structures_da_check CHECK ((da >= (0)::numeric)),
    CONSTRAINT salary_structures_esi_deduction_check CHECK ((esi_deduction >= (0)::numeric)),
    CONSTRAINT salary_structures_hra_check CHECK ((hra >= (0)::numeric)),
    CONSTRAINT salary_structures_medical_allowance_check CHECK ((medical_allowance >= (0)::numeric)),
    CONSTRAINT salary_structures_other_allowances_check CHECK ((other_allowances >= (0)::numeric)),
    CONSTRAINT salary_structures_other_fixed_deductions_check CHECK ((other_fixed_deductions >= (0)::numeric)),
    CONSTRAINT salary_structures_pf_deduction_check CHECK ((pf_deduction >= (0)::numeric)),
    CONSTRAINT salary_structures_professional_tax_check CHECK ((professional_tax >= (0)::numeric)),
    CONSTRAINT salary_structures_special_allowance_check CHECK ((special_allowance >= (0)::numeric)),
    CONSTRAINT salary_structures_tds_deduction_check CHECK ((tds_deduction >= (0)::numeric)),
    CONSTRAINT valid_fixed_deductions CHECK ((total_fixed_deductions <= gross_salary)),
    CONSTRAINT valid_salary_period CHECK (((effective_until IS NULL) OR (effective_until >= effective_from)))
);



--
-- TOC entry 279 (class 1259 OID 25665)
-- Name: salary_structures_salary_structure_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.salary_structures_salary_structure_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6117 (class 0 OID 0)
-- Dependencies: 279
-- Name: salary_structures_salary_structure_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.salary_structures_salary_structure_id_seq OWNED BY public.salary_structures.salary_structure_id;


--
-- TOC entry 251 (class 1259 OID 25046)
-- Name: shared_file_recipients; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.shared_file_recipients (
    file_id bigint NOT NULL,
    recipient_id integer NOT NULL,
    shared_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    viewed_at timestamp with time zone
);



--
-- TOC entry 250 (class 1259 OID 25022)
-- Name: shared_files; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.shared_files (
    file_id bigint NOT NULL,
    uploaded_by integer NOT NULL,
    file_name character varying(180) NOT NULL,
    file_size integer NOT NULL,
    file_data bytea NOT NULL,
    description character varying(1000),
    uploaded_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    CONSTRAINT valid_shared_file_content CHECK ((octet_length(file_data) = file_size)),
    CONSTRAINT valid_shared_file_size CHECK (((file_size >= 1) AND (file_size <= 5242880)))
);



--
-- TOC entry 249 (class 1259 OID 25021)
-- Name: shared_files_file_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.shared_files_file_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6118 (class 0 OID 0)
-- Dependencies: 249
-- Name: shared_files_file_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.shared_files_file_id_seq OWNED BY public.shared_files.file_id;


--
-- TOC entry 277 (class 1259 OID 25574)
-- Name: timesheet_daily_reviews; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.timesheet_daily_reviews (
    daily_review_id bigint NOT NULL,
    timesheet_id bigint NOT NULL,
    work_date date NOT NULL,
    status character varying(20) DEFAULT 'draft'::character varying NOT NULL,
    submitted_at timestamp with time zone,
    reviewed_by integer,
    reviewed_at timestamp with time zone,
    review_remarks text,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT valid_daily_status CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'submitted'::character varying, 'approved'::character varying, 'rejected'::character varying])::text[])))
);



--
-- TOC entry 276 (class 1259 OID 25573)
-- Name: timesheet_daily_reviews_daily_review_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.timesheet_daily_reviews_daily_review_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6119 (class 0 OID 0)
-- Dependencies: 276
-- Name: timesheet_daily_reviews_daily_review_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.timesheet_daily_reviews_daily_review_id_seq OWNED BY public.timesheet_daily_reviews.daily_review_id;


--
-- TOC entry 255 (class 1259 OID 25108)
-- Name: timesheet_entries; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.timesheet_entries (
    entry_id bigint NOT NULL,
    timesheet_id bigint NOT NULL,
    week_start date NOT NULL,
    project_id integer,
    work_date date NOT NULL,
    activity_type character varying(30) DEFAULT 'project'::character varying NOT NULL,
    task_description character varying(1000) NOT NULL,
    work_minutes integer NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT valid_activity_type CHECK (((activity_type)::text = ANY ((ARRAY['project'::character varying, 'meeting'::character varying, 'training'::character varying, 'internal'::character varying, 'other'::character varying])::text[]))),
    CONSTRAINT valid_project_activity CHECK ((((activity_type)::text <> 'project'::text) OR (project_id IS NOT NULL))),
    CONSTRAINT valid_task_description CHECK (((char_length(TRIM(BOTH FROM task_description)) >= 1) AND (char_length(TRIM(BOTH FROM task_description)) <= 1000))),
    CONSTRAINT valid_work_date CHECK (((work_date >= week_start) AND (work_date <= (week_start + 6)))),
    CONSTRAINT valid_work_minutes CHECK (((work_minutes >= 1) AND (work_minutes <= 1440)))
);



--
-- TOC entry 254 (class 1259 OID 25107)
-- Name: timesheet_entries_entry_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.timesheet_entries_entry_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6120 (class 0 OID 0)
-- Dependencies: 254
-- Name: timesheet_entries_entry_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.timesheet_entries_entry_id_seq OWNED BY public.timesheet_entries.entry_id;


--
-- TOC entry 253 (class 1259 OID 25074)
-- Name: timesheets; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.timesheets (
    timesheet_id bigint NOT NULL,
    employee_id integer NOT NULL,
    week_start date NOT NULL,
    status character varying(20) DEFAULT 'draft'::character varying NOT NULL,
    submitted_at timestamp with time zone,
    reviewed_by integer,
    reviewed_at timestamp with time zone,
    review_remarks character varying(1000),
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT valid_timesheet_status CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'submitted'::character varying, 'approved'::character varying, 'rejected'::character varying])::text[]))),
    CONSTRAINT valid_timesheet_week CHECK ((EXTRACT(isodow FROM week_start) = (1)::numeric))
);



--
-- TOC entry 252 (class 1259 OID 25073)
-- Name: timesheets_timesheet_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.timesheets_timesheet_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6121 (class 0 OID 0)
-- Dependencies: 252
-- Name: timesheets_timesheet_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.timesheets_timesheet_id_seq OWNED BY public.timesheets.timesheet_id;


--
-- TOC entry 226 (class 1259 OID 24631)
-- Name: users; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.users (
    user_id integer NOT NULL,
    username character varying(100) NOT NULL,
    email character varying(255) NOT NULL,
    password_hash text NOT NULL,
    role character varying(20) DEFAULT 'employee'::character varying NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    employee_id integer,
    must_change_password boolean DEFAULT false NOT NULL,
    session_version integer DEFAULT 0 NOT NULL,
    profile_photo bytea,
    CONSTRAINT users_role_check CHECK (((role)::text = ANY ((ARRAY['admin'::character varying, 'hr'::character varying, 'manager'::character varying, 'employee'::character varying])::text[])))
);



--
-- TOC entry 225 (class 1259 OID 24630)
-- Name: users_user_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.users_user_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;



--
-- TOC entry 6122 (class 0 OID 0)
-- Dependencies: 225
-- Name: users_user_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.users_user_id_seq OWNED BY public.users.user_id;


--
-- TOC entry 5442 (class 2604 OID 25450)
-- Name: account_leave_balances balance_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.account_leave_balances ALTER COLUMN balance_id SET DEFAULT nextval('public.account_leave_balances_balance_id_seq'::regclass);


--
-- TOC entry 5354 (class 2604 OID 24717)
-- Name: attendance attendance_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance ALTER COLUMN attendance_id SET DEFAULT nextval('public.attendance_attendance_id_seq'::regclass);


--
-- TOC entry 5455 (class 2604 OID 25550)
-- Name: attendance_correction_history correction_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance_correction_history ALTER COLUMN correction_id SET DEFAULT nextval('public.attendance_correction_history_correction_id_seq'::regclass);


--
-- TOC entry 5564 (class 2604 OID 26763)
-- Name: attendance_regularization_requests request_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance_regularization_requests ALTER COLUMN request_id SET DEFAULT nextval('public.attendance_regularization_requests_request_id_seq'::regclass);


--
-- TOC entry 5382 (class 2604 OID 24944)
-- Name: chat_group_members membership_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_group_members ALTER COLUMN membership_id SET DEFAULT nextval('public.chat_group_members_membership_id_seq'::regclass);


--
-- TOC entry 5385 (class 2604 OID 24973)
-- Name: chat_group_messages group_message_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_group_messages ALTER COLUMN group_message_id SET DEFAULT nextval('public.chat_group_messages_group_message_id_seq'::regclass);


--
-- TOC entry 5379 (class 2604 OID 24922)
-- Name: chat_groups group_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_groups ALTER COLUMN group_id SET DEFAULT nextval('public.chat_groups_group_id_seq'::regclass);


--
-- TOC entry 5348 (class 2604 OID 24674)
-- Name: department department_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.department ALTER COLUMN department_id SET DEFAULT nextval('public.department_department_id_seq'::regclass);


--
-- TOC entry 5351 (class 2604 OID 24690)
-- Name: designation designation_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.designation ALTER COLUMN designation_id SET DEFAULT nextval('public.designation_designation_id_seq'::regclass);


--
-- TOC entry 5337 (class 2604 OID 24590)
-- Name: employee id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.employee ALTER COLUMN id SET DEFAULT nextval('public.employee_id_seq'::regclass);


--
-- TOC entry 5440 (class 2604 OID 25409)
-- Name: leave_accrual_transactions accrual_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_accrual_transactions ALTER COLUMN accrual_id SET DEFAULT nextval('public.leave_accrual_transactions_accrual_id_seq'::regclass);


--
-- TOC entry 5423 (class 2604 OID 25195)
-- Name: leave_balances balance_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_balances ALTER COLUMN balance_id SET DEFAULT nextval('public.leave_balances_balance_id_seq'::regclass);


--
-- TOC entry 5453 (class 2604 OID 25505)
-- Name: leave_request_documents document_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_request_documents ALTER COLUMN document_id SET DEFAULT nextval('public.leave_request_documents_document_id_seq'::regclass);


--
-- TOC entry 5431 (class 2604 OID 25239)
-- Name: leave_requests leave_request_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_requests ALTER COLUMN leave_request_id SET DEFAULT nextval('public.leave_requests_leave_request_id_seq'::regclass);


--
-- TOC entry 5400 (class 2604 OID 25151)
-- Name: leave_types leave_type_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_types ALTER COLUMN leave_type_id SET DEFAULT nextval('public.leave_types_leave_type_id_seq'::regclass);


--
-- TOC entry 5377 (class 2604 OID 24896)
-- Name: message_attachments attachment_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.message_attachments ALTER COLUMN attachment_id SET DEFAULT nextval('public.message_attachments_attachment_id_seq'::regclass);


--
-- TOC entry 5372 (class 2604 OID 24837)
-- Name: messages message_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.messages ALTER COLUMN message_id SET DEFAULT nextval('public.messages_message_id_seq'::regclass);


--
-- TOC entry 5374 (class 2604 OID 24864)
-- Name: notifications notification_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.notifications ALTER COLUMN notification_id SET DEFAULT nextval('public.notifications_notification_id_seq'::regclass);


--
-- TOC entry 5558 (class 2604 OID 26674)
-- Name: payroll_adjustments adjustment_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_adjustments ALTER COLUMN adjustment_id SET DEFAULT nextval('public.payroll_adjustments_adjustment_id_seq'::regclass);


--
-- TOC entry 5562 (class 2604 OID 26719)
-- Name: payroll_audit_logs audit_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_audit_logs ALTER COLUMN audit_id SET DEFAULT nextval('public.payroll_audit_logs_audit_id_seq'::regclass);


--
-- TOC entry 5507 (class 2604 OID 26530)
-- Name: payroll_records payroll_record_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_records ALTER COLUMN payroll_record_id SET DEFAULT nextval('public.payroll_records_payroll_record_id_seq'::regclass);


--
-- TOC entry 5499 (class 2604 OID 26475)
-- Name: payroll_runs payroll_run_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_runs ALTER COLUMN payroll_run_id SET DEFAULT nextval('public.payroll_runs_payroll_run_id_seq'::regclass);


--
-- TOC entry 5450 (class 2604 OID 25490)
-- Name: public_holidays holiday_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.public_holidays ALTER COLUMN holiday_id SET DEFAULT nextval('public.public_holidays_holiday_id_seq'::regclass);


--
-- TOC entry 5481 (class 2604 OID 25669)
-- Name: salary_structures salary_structure_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.salary_structures ALTER COLUMN salary_structure_id SET DEFAULT nextval('public.salary_structures_salary_structure_id_seq'::regclass);


--
-- TOC entry 5388 (class 2604 OID 25025)
-- Name: shared_files file_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.shared_files ALTER COLUMN file_id SET DEFAULT nextval('public.shared_files_file_id_seq'::regclass);


--
-- TOC entry 5457 (class 2604 OID 25577)
-- Name: timesheet_daily_reviews daily_review_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheet_daily_reviews ALTER COLUMN daily_review_id SET DEFAULT nextval('public.timesheet_daily_reviews_daily_review_id_seq'::regclass);


--
-- TOC entry 5396 (class 2604 OID 25111)
-- Name: timesheet_entries entry_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheet_entries ALTER COLUMN entry_id SET DEFAULT nextval('public.timesheet_entries_entry_id_seq'::regclass);


--
-- TOC entry 5392 (class 2604 OID 25077)
-- Name: timesheets timesheet_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheets ALTER COLUMN timesheet_id SET DEFAULT nextval('public.timesheets_timesheet_id_seq'::regclass);


--
-- TOC entry 5342 (class 2604 OID 24634)
-- Name: users user_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users ALTER COLUMN user_id SET DEFAULT nextval('public.users_user_id_seq'::regclass);


--
-- TOC entry 5813 (class 2606 OID 25473)
-- Name: account_leave_balances account_leave_balances_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.account_leave_balances
    ADD CONSTRAINT account_leave_balances_pkey PRIMARY KEY (balance_id);


--
-- TOC entry 5815 (class 2606 OID 25475)
-- Name: account_leave_balances account_leave_balances_user_id_leave_type_id_leave_year_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.account_leave_balances
    ADD CONSTRAINT account_leave_balances_user_id_leave_type_id_leave_year_key UNIQUE (user_id, leave_type_id, leave_year);


--
-- TOC entry 5825 (class 2606 OID 25562)
-- Name: attendance_correction_history attendance_correction_history_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance_correction_history
    ADD CONSTRAINT attendance_correction_history_pkey PRIMARY KEY (correction_id);


--
-- TOC entry 5720 (class 2606 OID 24732)
-- Name: attendance attendance_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT attendance_pkey PRIMARY KEY (attendance_id);


--
-- TOC entry 5726 (class 2606 OID 24771)
-- Name: attendance_policy attendance_policy_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance_policy
    ADD CONSTRAINT attendance_policy_pkey PRIMARY KEY (policy_id);


--
-- TOC entry 5859 (class 2606 OID 26780)
-- Name: attendance_regularization_requests attendance_regularization_requests_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance_regularization_requests
    ADD CONSTRAINT attendance_regularization_requests_pkey PRIMARY KEY (request_id);


--
-- TOC entry 5749 (class 2606 OID 24957)
-- Name: chat_group_members chat_group_members_group_id_membership_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_group_members
    ADD CONSTRAINT chat_group_members_group_id_membership_id_key UNIQUE (group_id, membership_id);


--
-- TOC entry 5751 (class 2606 OID 24955)
-- Name: chat_group_members chat_group_members_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_group_members
    ADD CONSTRAINT chat_group_members_pkey PRIMARY KEY (membership_id);


--
-- TOC entry 5755 (class 2606 OID 24986)
-- Name: chat_group_messages chat_group_messages_group_id_group_message_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_group_messages
    ADD CONSTRAINT chat_group_messages_group_id_group_message_id_key UNIQUE (group_id, group_message_id);


--
-- TOC entry 5757 (class 2606 OID 24984)
-- Name: chat_group_messages chat_group_messages_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_group_messages
    ADD CONSTRAINT chat_group_messages_pkey PRIMARY KEY (group_message_id);


--
-- TOC entry 5760 (class 2606 OID 25006)
-- Name: chat_group_receipts chat_group_receipts_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_group_receipts
    ADD CONSTRAINT chat_group_receipts_pkey PRIMARY KEY (group_message_id, membership_id);


--
-- TOC entry 5747 (class 2606 OID 24934)
-- Name: chat_groups chat_groups_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_groups
    ADD CONSTRAINT chat_groups_pkey PRIMARY KEY (group_id);


--
-- TOC entry 5710 (class 2606 OID 24685)
-- Name: department department_department_name_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.department
    ADD CONSTRAINT department_department_name_key UNIQUE (department_name);


--
-- TOC entry 5712 (class 2606 OID 24683)
-- Name: department department_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.department
    ADD CONSTRAINT department_pkey PRIMARY KEY (department_id);


--
-- TOC entry 5715 (class 2606 OID 24700)
-- Name: designation designation_department_id_designation_name_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.designation
    ADD CONSTRAINT designation_department_id_designation_name_key UNIQUE (department_id, designation_name);


--
-- TOC entry 5717 (class 2606 OID 24698)
-- Name: designation designation_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.designation
    ADD CONSTRAINT designation_pkey PRIMARY KEY (designation_id);


--
-- TOC entry 5696 (class 2606 OID 24601)
-- Name: emp_personal emp_personal_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.emp_personal
    ADD CONSTRAINT emp_personal_pkey PRIMARY KEY (employee_id);


--
-- TOC entry 5700 (class 2606 OID 24619)
-- Name: emp_project emp_project_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.emp_project
    ADD CONSTRAINT emp_project_pkey PRIMARY KEY (employee_id, pid);


--
-- TOC entry 5692 (class 2606 OID 24589)
-- Name: employee employee_email_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.employee
    ADD CONSTRAINT employee_email_key UNIQUE (email);


--
-- TOC entry 5694 (class 2606 OID 24592)
-- Name: employee employee_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.employee
    ADD CONSTRAINT employee_pkey PRIMARY KEY (id);


--
-- TOC entry 5809 (class 2606 OID 25429)
-- Name: leave_accrual_transactions leave_accrual_transactions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_accrual_transactions
    ADD CONSTRAINT leave_accrual_transactions_pkey PRIMARY KEY (accrual_id);


--
-- TOC entry 5788 (class 2606 OID 25220)
-- Name: leave_balances leave_balances_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_balances
    ADD CONSTRAINT leave_balances_pkey PRIMARY KEY (balance_id);


--
-- TOC entry 5799 (class 2606 OID 25339)
-- Name: leave_policy_departments leave_policy_departments_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_policy_departments
    ADD CONSTRAINT leave_policy_departments_pkey PRIMARY KEY (leave_type_id, department_id);


--
-- TOC entry 5802 (class 2606 OID 25358)
-- Name: leave_policy_designations leave_policy_designations_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_policy_designations
    ADD CONSTRAINT leave_policy_designations_pkey PRIMARY KEY (leave_type_id, designation_id);


--
-- TOC entry 5805 (class 2606 OID 25385)
-- Name: leave_policy_employees leave_policy_employees_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_policy_employees
    ADD CONSTRAINT leave_policy_employees_pkey PRIMARY KEY (leave_type_id, employee_id);


--
-- TOC entry 5821 (class 2606 OID 25522)
-- Name: leave_request_documents leave_request_documents_leave_request_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_request_documents
    ADD CONSTRAINT leave_request_documents_leave_request_id_key UNIQUE (leave_request_id);


--
-- TOC entry 5823 (class 2606 OID 25520)
-- Name: leave_request_documents leave_request_documents_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_request_documents
    ADD CONSTRAINT leave_request_documents_pkey PRIMARY KEY (document_id);


--
-- TOC entry 5796 (class 2606 OID 25271)
-- Name: leave_requests leave_requests_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_requests
    ADD CONSTRAINT leave_requests_pkey PRIMARY KEY (leave_request_id);


--
-- TOC entry 5781 (class 2606 OID 25185)
-- Name: leave_types leave_types_leave_code_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_types
    ADD CONSTRAINT leave_types_leave_code_key UNIQUE (leave_code);


--
-- TOC entry 5783 (class 2606 OID 25183)
-- Name: leave_types leave_types_leave_name_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_types
    ADD CONSTRAINT leave_types_leave_name_key UNIQUE (leave_name);


--
-- TOC entry 5785 (class 2606 OID 25181)
-- Name: leave_types leave_types_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_types
    ADD CONSTRAINT leave_types_pkey PRIMARY KEY (leave_type_id);


--
-- TOC entry 5733 (class 2606 OID 24816)
-- Name: manager_projects manager_projects_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.manager_projects
    ADD CONSTRAINT manager_projects_pkey PRIMARY KEY (manager_employee_id, pid);


--
-- TOC entry 5728 (class 2606 OID 24789)
-- Name: manager_team manager_team_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.manager_team
    ADD CONSTRAINT manager_team_pkey PRIMARY KEY (manager_employee_id, employee_id);


--
-- TOC entry 5743 (class 2606 OID 24911)
-- Name: message_attachments message_attachments_message_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.message_attachments
    ADD CONSTRAINT message_attachments_message_id_key UNIQUE (message_id);


--
-- TOC entry 5745 (class 2606 OID 24909)
-- Name: message_attachments message_attachments_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.message_attachments
    ADD CONSTRAINT message_attachments_pkey PRIMARY KEY (attachment_id);


--
-- TOC entry 5737 (class 2606 OID 24849)
-- Name: messages messages_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.messages
    ADD CONSTRAINT messages_pkey PRIMARY KEY (message_id);


--
-- TOC entry 5741 (class 2606 OID 24876)
-- Name: notifications notifications_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_pkey PRIMARY KEY (notification_id);


--
-- TOC entry 5853 (class 2606 OID 26698)
-- Name: payroll_adjustments payroll_adjustments_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_adjustments
    ADD CONSTRAINT payroll_adjustments_pkey PRIMARY KEY (adjustment_id);


--
-- TOC entry 5857 (class 2606 OID 26730)
-- Name: payroll_audit_logs payroll_audit_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_audit_logs
    ADD CONSTRAINT payroll_audit_logs_pkey PRIMARY KEY (audit_id);


--
-- TOC entry 5832 (class 2606 OID 25658)
-- Name: payroll_policy payroll_policy_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_policy
    ADD CONSTRAINT payroll_policy_pkey PRIMARY KEY (policy_id);


--
-- TOC entry 5848 (class 2606 OID 26643)
-- Name: payroll_records payroll_records_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_records
    ADD CONSTRAINT payroll_records_pkey PRIMARY KEY (payroll_record_id);


--
-- TOC entry 5842 (class 2606 OID 26500)
-- Name: payroll_runs payroll_runs_payroll_month_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_runs
    ADD CONSTRAINT payroll_runs_payroll_month_key UNIQUE (payroll_month);


--
-- TOC entry 5844 (class 2606 OID 26498)
-- Name: payroll_runs payroll_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_runs
    ADD CONSTRAINT payroll_runs_pkey PRIMARY KEY (payroll_run_id);


--
-- TOC entry 5835 (class 2606 OID 26469)
-- Name: salary_structures prevent_salary_period_overlap; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.salary_structures
    ADD CONSTRAINT prevent_salary_period_overlap EXCLUDE USING gist (employee_id WITH =, daterange(effective_from, effective_until, '[]'::text) WITH &&);


--
-- TOC entry 5698 (class 2606 OID 24612)
-- Name: project project_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.project
    ADD CONSTRAINT project_pkey PRIMARY KEY (pid);


--
-- TOC entry 5817 (class 2606 OID 25500)
-- Name: public_holidays public_holidays_holiday_date_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.public_holidays
    ADD CONSTRAINT public_holidays_holiday_date_key UNIQUE (holiday_date);


--
-- TOC entry 5819 (class 2606 OID 25498)
-- Name: public_holidays public_holidays_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.public_holidays
    ADD CONSTRAINT public_holidays_pkey PRIMARY KEY (holiday_id);


--
-- TOC entry 5837 (class 2606 OID 25723)
-- Name: salary_structures salary_structures_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.salary_structures
    ADD CONSTRAINT salary_structures_pkey PRIMARY KEY (salary_structure_id);


--
-- TOC entry 5767 (class 2606 OID 25054)
-- Name: shared_file_recipients shared_file_recipients_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.shared_file_recipients
    ADD CONSTRAINT shared_file_recipients_pkey PRIMARY KEY (file_id, recipient_id);


--
-- TOC entry 5764 (class 2606 OID 25040)
-- Name: shared_files shared_files_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.shared_files
    ADD CONSTRAINT shared_files_pkey PRIMARY KEY (file_id);


--
-- TOC entry 5828 (class 2606 OID 25591)
-- Name: timesheet_daily_reviews timesheet_daily_reviews_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheet_daily_reviews
    ADD CONSTRAINT timesheet_daily_reviews_pkey PRIMARY KEY (daily_review_id);


--
-- TOC entry 5779 (class 2606 OID 25132)
-- Name: timesheet_entries timesheet_entries_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheet_entries
    ADD CONSTRAINT timesheet_entries_pkey PRIMARY KEY (entry_id);


--
-- TOC entry 5771 (class 2606 OID 25094)
-- Name: timesheets timesheets_employee_id_week_start_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheets
    ADD CONSTRAINT timesheets_employee_id_week_start_key UNIQUE (employee_id, week_start);


--
-- TOC entry 5773 (class 2606 OID 25092)
-- Name: timesheets timesheets_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheets
    ADD CONSTRAINT timesheets_pkey PRIMARY KEY (timesheet_id);


--
-- TOC entry 5775 (class 2606 OID 25096)
-- Name: timesheets timesheets_timesheet_id_week_start_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheets
    ADD CONSTRAINT timesheets_timesheet_id_week_start_key UNIQUE (timesheet_id, week_start);


--
-- TOC entry 5724 (class 2606 OID 24734)
-- Name: attendance unique_daily_attendance; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT unique_daily_attendance UNIQUE (employee_id, attendance_date);


--
-- TOC entry 5830 (class 2606 OID 25593)
-- Name: timesheet_daily_reviews unique_daily_timesheet; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheet_daily_reviews
    ADD CONSTRAINT unique_daily_timesheet UNIQUE (timesheet_id, work_date);


--
-- TOC entry 5790 (class 2606 OID 25222)
-- Name: leave_balances unique_employee_leave_balance; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_balances
    ADD CONSTRAINT unique_employee_leave_balance UNIQUE (employee_id, leave_type_id, leave_year);


--
-- TOC entry 5850 (class 2606 OID 26645)
-- Name: payroll_records unique_employee_payroll; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_records
    ADD CONSTRAINT unique_employee_payroll UNIQUE (payroll_run_id, employee_id);


--
-- TOC entry 5811 (class 2606 OID 25431)
-- Name: leave_accrual_transactions unique_leave_accrual_period; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_accrual_transactions
    ADD CONSTRAINT unique_leave_accrual_period UNIQUE (balance_id, period_start);


--
-- TOC entry 5730 (class 2606 OID 24791)
-- Name: manager_team unique_reporting_manager; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.manager_team
    ADD CONSTRAINT unique_reporting_manager UNIQUE (employee_id);


--
-- TOC entry 5839 (class 2606 OID 25725)
-- Name: salary_structures unique_salary_revision; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.salary_structures
    ADD CONSTRAINT unique_salary_revision UNIQUE (employee_id, effective_from);


--
-- TOC entry 5702 (class 2606 OID 24652)
-- Name: users users_email_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_email_key UNIQUE (email);


--
-- TOC entry 5704 (class 2606 OID 24654)
-- Name: users users_employee_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_employee_id_key UNIQUE (employee_id);


--
-- TOC entry 5706 (class 2606 OID 24648)
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (user_id);


--
-- TOC entry 5708 (class 2606 OID 24650)
-- Name: users users_username_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_username_key UNIQUE (username);


--
-- TOC entry 5721 (class 1259 OID 24745)
-- Name: idx_attendance_date; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_attendance_date ON public.attendance USING btree (attendance_date);


--
-- TOC entry 5722 (class 1259 OID 24746)
-- Name: idx_attendance_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_attendance_status ON public.attendance USING btree (status);


--
-- TOC entry 5826 (class 1259 OID 25604)
-- Name: idx_daily_review_date_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_daily_review_date_status ON public.timesheet_daily_reviews USING btree (work_date, status);


--
-- TOC entry 5752 (class 1259 OID 25017)
-- Name: idx_group_members_user; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_group_members_user ON public.chat_group_members USING btree (user_id, group_id) WHERE (left_at IS NULL);


--
-- TOC entry 5758 (class 1259 OID 25018)
-- Name: idx_group_messages_history; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_group_messages_history ON public.chat_group_messages USING btree (group_id, sent_at DESC, group_message_id DESC);


--
-- TOC entry 5761 (class 1259 OID 25019)
-- Name: idx_group_unread_messages; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_group_unread_messages ON public.chat_group_receipts USING btree (membership_id, group_id) WHERE (read_at IS NULL);


--
-- TOC entry 5806 (class 1259 OID 25438)
-- Name: idx_leave_accrual_created; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_leave_accrual_created ON public.leave_accrual_transactions USING btree (created_at);


--
-- TOC entry 5807 (class 1259 OID 25437)
-- Name: idx_leave_accrual_period; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_leave_accrual_period ON public.leave_accrual_transactions USING btree (period_start);


--
-- TOC entry 5786 (class 1259 OID 25439)
-- Name: idx_leave_balance_accrual_start; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_leave_balance_accrual_start ON public.leave_balances USING btree (accrual_start_date);


--
-- TOC entry 5797 (class 1259 OID 25401)
-- Name: idx_leave_policy_department; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_leave_policy_department ON public.leave_policy_departments USING btree (department_id);


--
-- TOC entry 5800 (class 1259 OID 25402)
-- Name: idx_leave_policy_designation; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_leave_policy_designation ON public.leave_policy_designations USING btree (designation_id);


--
-- TOC entry 5803 (class 1259 OID 25403)
-- Name: idx_leave_policy_employee; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_leave_policy_employee ON public.leave_policy_employees USING btree (employee_id);


--
-- TOC entry 5791 (class 1259 OID 25294)
-- Name: idx_leave_requests_dates; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_leave_requests_dates ON public.leave_requests USING btree (start_date, end_date);


--
-- TOC entry 5792 (class 1259 OID 25292)
-- Name: idx_leave_requests_employee; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_leave_requests_employee ON public.leave_requests USING btree (employee_id);


--
-- TOC entry 5793 (class 1259 OID 25293)
-- Name: idx_leave_requests_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_leave_requests_status ON public.leave_requests USING btree (status);


--
-- TOC entry 5794 (class 1259 OID 25295)
-- Name: idx_leave_requests_type_year; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_leave_requests_type_year ON public.leave_requests USING btree (leave_type_id, leave_year);


--
-- TOC entry 5731 (class 1259 OID 24832)
-- Name: idx_manager_projects_pid; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_manager_projects_pid ON public.manager_projects USING btree (pid);


--
-- TOC entry 5734 (class 1259 OID 24888)
-- Name: idx_messages_conversation; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_messages_conversation ON public.messages USING btree (sender_id, recipient_id, sent_at DESC);


--
-- TOC entry 5735 (class 1259 OID 24889)
-- Name: idx_messages_unread; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_messages_unread ON public.messages USING btree (recipient_id) WHERE (read_at IS NULL);


--
-- TOC entry 5738 (class 1259 OID 24890)
-- Name: idx_notifications_recipient; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_notifications_recipient ON public.notifications USING btree (recipient_id, created_at DESC);


--
-- TOC entry 5739 (class 1259 OID 24891)
-- Name: idx_notifications_unread; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_notifications_unread ON public.notifications USING btree (recipient_id) WHERE (read_at IS NULL);


--
-- TOC entry 5851 (class 1259 OID 26714)
-- Name: idx_payroll_adjustments_record; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_payroll_adjustments_record ON public.payroll_adjustments USING btree (payroll_record_id, status);


--
-- TOC entry 5854 (class 1259 OID 26752)
-- Name: idx_payroll_audit_employee; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_payroll_audit_employee ON public.payroll_audit_logs USING btree (employee_id, performed_at DESC);


--
-- TOC entry 5855 (class 1259 OID 26751)
-- Name: idx_payroll_audit_run; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_payroll_audit_run ON public.payroll_audit_logs USING btree (payroll_run_id, performed_at DESC);


--
-- TOC entry 5845 (class 1259 OID 26666)
-- Name: idx_payroll_records_employee; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_payroll_records_employee ON public.payroll_records USING btree (employee_id, payroll_run_id);


--
-- TOC entry 5846 (class 1259 OID 26668)
-- Name: idx_payroll_records_review; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_payroll_records_review ON public.payroll_records USING btree (payroll_run_id, requires_review);


--
-- TOC entry 5840 (class 1259 OID 26667)
-- Name: idx_payroll_runs_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_payroll_runs_status ON public.payroll_runs USING btree (status, payroll_month DESC);


--
-- TOC entry 5833 (class 1259 OID 26470)
-- Name: idx_salary_structure_employee; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_salary_structure_employee ON public.salary_structures USING btree (employee_id, effective_from DESC);


--
-- TOC entry 5762 (class 1259 OID 25065)
-- Name: idx_shared_files_owner; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_shared_files_owner ON public.shared_files USING btree (uploaded_by, uploaded_at DESC);


--
-- TOC entry 5765 (class 1259 OID 25066)
-- Name: idx_shared_files_recipient; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_shared_files_recipient ON public.shared_file_recipients USING btree (recipient_id, shared_at DESC);


--
-- TOC entry 5776 (class 1259 OID 25145)
-- Name: idx_timesheet_entries_date; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_timesheet_entries_date ON public.timesheet_entries USING btree (timesheet_id, work_date);


--
-- TOC entry 5777 (class 1259 OID 25146)
-- Name: idx_timesheet_entries_project; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_timesheet_entries_project ON public.timesheet_entries USING btree (project_id, work_date);


--
-- TOC entry 5768 (class 1259 OID 25143)
-- Name: idx_timesheets_employee; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_timesheets_employee ON public.timesheets USING btree (employee_id, week_start DESC);


--
-- TOC entry 5769 (class 1259 OID 25144)
-- Name: idx_timesheets_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_timesheets_status ON public.timesheets USING btree (status, week_start DESC);


--
-- TOC entry 5753 (class 1259 OID 24968)
-- Name: idx_unique_active_group_member; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX idx_unique_active_group_member ON public.chat_group_members USING btree (group_id, user_id) WHERE (left_at IS NULL);


--
-- TOC entry 5713 (class 1259 OID 24711)
-- Name: unique_department_name; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX unique_department_name ON public.department USING btree (lower((department_name)::text));


--
-- TOC entry 5718 (class 1259 OID 24712)
-- Name: unique_designation_name; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX unique_designation_name ON public.designation USING btree (department_id, lower((designation_name)::text));


--
-- TOC entry 5860 (class 1259 OID 26791)
-- Name: unique_pending_regularization; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX unique_pending_regularization ON public.attendance_regularization_requests USING btree (employee_id, attendance_date) WHERE ((status)::text = 'pending'::text);


--
-- TOC entry 5910 (class 2606 OID 25481)
-- Name: account_leave_balances account_leave_balances_leave_type_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.account_leave_balances
    ADD CONSTRAINT account_leave_balances_leave_type_id_fkey FOREIGN KEY (leave_type_id) REFERENCES public.leave_types(leave_type_id);


--
-- TOC entry 5911 (class 2606 OID 25476)
-- Name: account_leave_balances account_leave_balances_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.account_leave_balances
    ADD CONSTRAINT account_leave_balances_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id);


--
-- TOC entry 5914 (class 2606 OID 25563)
-- Name: attendance_correction_history attendance_correction_history_attendance_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance_correction_history
    ADD CONSTRAINT attendance_correction_history_attendance_id_fkey FOREIGN KEY (attendance_id) REFERENCES public.attendance(attendance_id);


--
-- TOC entry 5915 (class 2606 OID 25568)
-- Name: attendance_correction_history attendance_correction_history_corrected_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance_correction_history
    ADD CONSTRAINT attendance_correction_history_corrected_by_fkey FOREIGN KEY (corrected_by) REFERENCES public.users(user_id);


--
-- TOC entry 5867 (class 2606 OID 24735)
-- Name: attendance attendance_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT attendance_employee_id_fkey FOREIGN KEY (employee_id) REFERENCES public.employee(id) ON DELETE RESTRICT;


--
-- TOC entry 5869 (class 2606 OID 24772)
-- Name: attendance_policy attendance_policy_updated_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance_policy
    ADD CONSTRAINT attendance_policy_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES public.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5868 (class 2606 OID 24740)
-- Name: attendance attendance_recorded_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT attendance_recorded_by_fkey FOREIGN KEY (recorded_by) REFERENCES public.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5938 (class 2606 OID 26781)
-- Name: attendance_regularization_requests attendance_regularization_requests_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance_regularization_requests
    ADD CONSTRAINT attendance_regularization_requests_employee_id_fkey FOREIGN KEY (employee_id) REFERENCES public.employee(id);


--
-- TOC entry 5939 (class 2606 OID 26786)
-- Name: attendance_regularization_requests attendance_regularization_requests_reviewed_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.attendance_regularization_requests
    ADD CONSTRAINT attendance_regularization_requests_reviewed_by_fkey FOREIGN KEY (reviewed_by) REFERENCES public.users(user_id);


--
-- TOC entry 5882 (class 2606 OID 24958)
-- Name: chat_group_members chat_group_members_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_group_members
    ADD CONSTRAINT chat_group_members_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.chat_groups(group_id) ON DELETE RESTRICT;


--
-- TOC entry 5883 (class 2606 OID 24963)
-- Name: chat_group_members chat_group_members_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_group_members
    ADD CONSTRAINT chat_group_members_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5884 (class 2606 OID 24987)
-- Name: chat_group_messages chat_group_messages_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_group_messages
    ADD CONSTRAINT chat_group_messages_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.chat_groups(group_id) ON DELETE RESTRICT;


--
-- TOC entry 5885 (class 2606 OID 24992)
-- Name: chat_group_messages chat_group_messages_group_id_sender_membership_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_group_messages
    ADD CONSTRAINT chat_group_messages_group_id_sender_membership_id_fkey FOREIGN KEY (group_id, sender_membership_id) REFERENCES public.chat_group_members(group_id, membership_id) ON DELETE RESTRICT;


--
-- TOC entry 5886 (class 2606 OID 25007)
-- Name: chat_group_receipts chat_group_receipts_group_id_group_message_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_group_receipts
    ADD CONSTRAINT chat_group_receipts_group_id_group_message_id_fkey FOREIGN KEY (group_id, group_message_id) REFERENCES public.chat_group_messages(group_id, group_message_id) ON DELETE CASCADE;


--
-- TOC entry 5887 (class 2606 OID 25012)
-- Name: chat_group_receipts chat_group_receipts_group_id_membership_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_group_receipts
    ADD CONSTRAINT chat_group_receipts_group_id_membership_id_fkey FOREIGN KEY (group_id, membership_id) REFERENCES public.chat_group_members(group_id, membership_id) ON DELETE RESTRICT;


--
-- TOC entry 5881 (class 2606 OID 24935)
-- Name: chat_groups chat_groups_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.chat_groups
    ADD CONSTRAINT chat_groups_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5866 (class 2606 OID 24701)
-- Name: designation designation_department_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.designation
    ADD CONSTRAINT designation_department_id_fkey FOREIGN KEY (department_id) REFERENCES public.department(department_id) ON DELETE RESTRICT;


--
-- TOC entry 5862 (class 2606 OID 24602)
-- Name: emp_personal emp_personal_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.emp_personal
    ADD CONSTRAINT emp_personal_employee_id_fkey FOREIGN KEY (employee_id) REFERENCES public.employee(id);


--
-- TOC entry 5863 (class 2606 OID 24620)
-- Name: emp_project emp_project_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.emp_project
    ADD CONSTRAINT emp_project_employee_id_fkey FOREIGN KEY (employee_id) REFERENCES public.employee(id);


--
-- TOC entry 5864 (class 2606 OID 24625)
-- Name: emp_project emp_project_pid_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.emp_project
    ADD CONSTRAINT emp_project_pid_fkey FOREIGN KEY (pid) REFERENCES public.project(pid);


--
-- TOC entry 5861 (class 2606 OID 24706)
-- Name: employee employee_designation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.employee
    ADD CONSTRAINT employee_designation_id_fkey FOREIGN KEY (designation_id) REFERENCES public.designation(designation_id) ON DELETE RESTRICT;


--
-- TOC entry 5865 (class 2606 OID 24655)
-- Name: users fk_user_employee; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT fk_user_employee FOREIGN KEY (employee_id) REFERENCES public.employee(id) ON DELETE RESTRICT;


--
-- TOC entry 5909 (class 2606 OID 25432)
-- Name: leave_accrual_transactions leave_accrual_transactions_balance_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_accrual_transactions
    ADD CONSTRAINT leave_accrual_transactions_balance_id_fkey FOREIGN KEY (balance_id) REFERENCES public.leave_balances(balance_id) ON DELETE RESTRICT;


--
-- TOC entry 5896 (class 2606 OID 25223)
-- Name: leave_balances leave_balances_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_balances
    ADD CONSTRAINT leave_balances_employee_id_fkey FOREIGN KEY (employee_id) REFERENCES public.employee(id) ON DELETE RESTRICT;


--
-- TOC entry 5897 (class 2606 OID 25228)
-- Name: leave_balances leave_balances_leave_type_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_balances
    ADD CONSTRAINT leave_balances_leave_type_id_fkey FOREIGN KEY (leave_type_id) REFERENCES public.leave_types(leave_type_id) ON DELETE RESTRICT;


--
-- TOC entry 5902 (class 2606 OID 25345)
-- Name: leave_policy_departments leave_policy_departments_department_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_policy_departments
    ADD CONSTRAINT leave_policy_departments_department_id_fkey FOREIGN KEY (department_id) REFERENCES public.department(department_id) ON DELETE RESTRICT;


--
-- TOC entry 5903 (class 2606 OID 25340)
-- Name: leave_policy_departments leave_policy_departments_leave_type_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_policy_departments
    ADD CONSTRAINT leave_policy_departments_leave_type_id_fkey FOREIGN KEY (leave_type_id) REFERENCES public.leave_types(leave_type_id) ON DELETE CASCADE;


--
-- TOC entry 5904 (class 2606 OID 25364)
-- Name: leave_policy_designations leave_policy_designations_designation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_policy_designations
    ADD CONSTRAINT leave_policy_designations_designation_id_fkey FOREIGN KEY (designation_id) REFERENCES public.designation(designation_id) ON DELETE RESTRICT;


--
-- TOC entry 5905 (class 2606 OID 25359)
-- Name: leave_policy_designations leave_policy_designations_leave_type_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_policy_designations
    ADD CONSTRAINT leave_policy_designations_leave_type_id_fkey FOREIGN KEY (leave_type_id) REFERENCES public.leave_types(leave_type_id) ON DELETE CASCADE;


--
-- TOC entry 5906 (class 2606 OID 25396)
-- Name: leave_policy_employees leave_policy_employees_configured_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_policy_employees
    ADD CONSTRAINT leave_policy_employees_configured_by_fkey FOREIGN KEY (configured_by) REFERENCES public.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5907 (class 2606 OID 25391)
-- Name: leave_policy_employees leave_policy_employees_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_policy_employees
    ADD CONSTRAINT leave_policy_employees_employee_id_fkey FOREIGN KEY (employee_id) REFERENCES public.employee(id) ON DELETE RESTRICT;


--
-- TOC entry 5908 (class 2606 OID 25386)
-- Name: leave_policy_employees leave_policy_employees_leave_type_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_policy_employees
    ADD CONSTRAINT leave_policy_employees_leave_type_id_fkey FOREIGN KEY (leave_type_id) REFERENCES public.leave_types(leave_type_id) ON DELETE CASCADE;


--
-- TOC entry 5912 (class 2606 OID 25523)
-- Name: leave_request_documents leave_request_documents_leave_request_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_request_documents
    ADD CONSTRAINT leave_request_documents_leave_request_id_fkey FOREIGN KEY (leave_request_id) REFERENCES public.leave_requests(leave_request_id) ON DELETE RESTRICT;


--
-- TOC entry 5913 (class 2606 OID 25528)
-- Name: leave_request_documents leave_request_documents_uploaded_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_request_documents
    ADD CONSTRAINT leave_request_documents_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES public.users(user_id);


--
-- TOC entry 5898 (class 2606 OID 25272)
-- Name: leave_requests leave_requests_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_requests
    ADD CONSTRAINT leave_requests_employee_id_fkey FOREIGN KEY (employee_id) REFERENCES public.employee(id) ON DELETE RESTRICT;


--
-- TOC entry 5899 (class 2606 OID 25277)
-- Name: leave_requests leave_requests_leave_type_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_requests
    ADD CONSTRAINT leave_requests_leave_type_id_fkey FOREIGN KEY (leave_type_id) REFERENCES public.leave_types(leave_type_id) ON DELETE RESTRICT;


--
-- TOC entry 5900 (class 2606 OID 25287)
-- Name: leave_requests leave_requests_reviewed_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_requests
    ADD CONSTRAINT leave_requests_reviewed_by_fkey FOREIGN KEY (reviewed_by) REFERENCES public.users(user_id);


--
-- TOC entry 5901 (class 2606 OID 25282)
-- Name: leave_requests leave_requests_submitted_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_requests
    ADD CONSTRAINT leave_requests_submitted_by_fkey FOREIGN KEY (submitted_by) REFERENCES public.users(user_id);


--
-- TOC entry 5895 (class 2606 OID 25186)
-- Name: leave_types leave_types_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.leave_types
    ADD CONSTRAINT leave_types_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(user_id);


--
-- TOC entry 5873 (class 2606 OID 24827)
-- Name: manager_projects manager_projects_assigned_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.manager_projects
    ADD CONSTRAINT manager_projects_assigned_by_fkey FOREIGN KEY (assigned_by) REFERENCES public.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5874 (class 2606 OID 24817)
-- Name: manager_projects manager_projects_manager_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.manager_projects
    ADD CONSTRAINT manager_projects_manager_employee_id_fkey FOREIGN KEY (manager_employee_id) REFERENCES public.employee(id) ON DELETE RESTRICT;


--
-- TOC entry 5875 (class 2606 OID 24822)
-- Name: manager_projects manager_projects_pid_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.manager_projects
    ADD CONSTRAINT manager_projects_pid_fkey FOREIGN KEY (pid) REFERENCES public.project(pid) ON DELETE RESTRICT;


--
-- TOC entry 5870 (class 2606 OID 24802)
-- Name: manager_team manager_team_assigned_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.manager_team
    ADD CONSTRAINT manager_team_assigned_by_fkey FOREIGN KEY (assigned_by) REFERENCES public.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5871 (class 2606 OID 24797)
-- Name: manager_team manager_team_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.manager_team
    ADD CONSTRAINT manager_team_employee_id_fkey FOREIGN KEY (employee_id) REFERENCES public.employee(id) ON DELETE RESTRICT;


--
-- TOC entry 5872 (class 2606 OID 24792)
-- Name: manager_team manager_team_manager_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.manager_team
    ADD CONSTRAINT manager_team_manager_employee_id_fkey FOREIGN KEY (manager_employee_id) REFERENCES public.employee(id) ON DELETE RESTRICT;


--
-- TOC entry 5880 (class 2606 OID 24912)
-- Name: message_attachments message_attachments_message_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.message_attachments
    ADD CONSTRAINT message_attachments_message_id_fkey FOREIGN KEY (message_id) REFERENCES public.messages(message_id) ON DELETE CASCADE;


--
-- TOC entry 5876 (class 2606 OID 24855)
-- Name: messages messages_recipient_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.messages
    ADD CONSTRAINT messages_recipient_id_fkey FOREIGN KEY (recipient_id) REFERENCES public.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5877 (class 2606 OID 24850)
-- Name: messages messages_sender_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.messages
    ADD CONSTRAINT messages_sender_id_fkey FOREIGN KEY (sender_id) REFERENCES public.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5878 (class 2606 OID 24877)
-- Name: notifications notifications_recipient_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_recipient_id_fkey FOREIGN KEY (recipient_id) REFERENCES public.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5879 (class 2606 OID 24882)
-- Name: notifications notifications_sender_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_sender_id_fkey FOREIGN KEY (sender_id) REFERENCES public.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5931 (class 2606 OID 26704)
-- Name: payroll_adjustments payroll_adjustments_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_adjustments
    ADD CONSTRAINT payroll_adjustments_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(user_id);


--
-- TOC entry 5932 (class 2606 OID 26699)
-- Name: payroll_adjustments payroll_adjustments_payroll_record_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_adjustments
    ADD CONSTRAINT payroll_adjustments_payroll_record_id_fkey FOREIGN KEY (payroll_record_id) REFERENCES public.payroll_records(payroll_record_id);


--
-- TOC entry 5933 (class 2606 OID 26709)
-- Name: payroll_adjustments payroll_adjustments_reviewed_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_adjustments
    ADD CONSTRAINT payroll_adjustments_reviewed_by_fkey FOREIGN KEY (reviewed_by) REFERENCES public.users(user_id);


--
-- TOC entry 5934 (class 2606 OID 26741)
-- Name: payroll_audit_logs payroll_audit_logs_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_audit_logs
    ADD CONSTRAINT payroll_audit_logs_employee_id_fkey FOREIGN KEY (employee_id) REFERENCES public.employee(id);


--
-- TOC entry 5935 (class 2606 OID 26736)
-- Name: payroll_audit_logs payroll_audit_logs_payroll_record_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_audit_logs
    ADD CONSTRAINT payroll_audit_logs_payroll_record_id_fkey FOREIGN KEY (payroll_record_id) REFERENCES public.payroll_records(payroll_record_id);


--
-- TOC entry 5936 (class 2606 OID 26731)
-- Name: payroll_audit_logs payroll_audit_logs_payroll_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_audit_logs
    ADD CONSTRAINT payroll_audit_logs_payroll_run_id_fkey FOREIGN KEY (payroll_run_id) REFERENCES public.payroll_runs(payroll_run_id);


--
-- TOC entry 5937 (class 2606 OID 26746)
-- Name: payroll_audit_logs payroll_audit_logs_performed_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_audit_logs
    ADD CONSTRAINT payroll_audit_logs_performed_by_fkey FOREIGN KEY (performed_by) REFERENCES public.users(user_id);


--
-- TOC entry 5918 (class 2606 OID 25659)
-- Name: payroll_policy payroll_policy_updated_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_policy
    ADD CONSTRAINT payroll_policy_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES public.users(user_id);


--
-- TOC entry 5927 (class 2606 OID 26651)
-- Name: payroll_records payroll_records_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_records
    ADD CONSTRAINT payroll_records_employee_id_fkey FOREIGN KEY (employee_id) REFERENCES public.employee(id);


--
-- TOC entry 5928 (class 2606 OID 26646)
-- Name: payroll_records payroll_records_payroll_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_records
    ADD CONSTRAINT payroll_records_payroll_run_id_fkey FOREIGN KEY (payroll_run_id) REFERENCES public.payroll_runs(payroll_run_id);


--
-- TOC entry 5929 (class 2606 OID 26656)
-- Name: payroll_records payroll_records_salary_structure_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_records
    ADD CONSTRAINT payroll_records_salary_structure_id_fkey FOREIGN KEY (salary_structure_id) REFERENCES public.salary_structures(salary_structure_id);


--
-- TOC entry 5930 (class 2606 OID 26661)
-- Name: payroll_records payroll_records_verified_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_records
    ADD CONSTRAINT payroll_records_verified_by_fkey FOREIGN KEY (verified_by) REFERENCES public.users(user_id);


--
-- TOC entry 5922 (class 2606 OID 26511)
-- Name: payroll_runs payroll_runs_approved_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_runs
    ADD CONSTRAINT payroll_runs_approved_by_fkey FOREIGN KEY (approved_by) REFERENCES public.users(user_id);


--
-- TOC entry 5923 (class 2606 OID 26501)
-- Name: payroll_runs payroll_runs_generated_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_runs
    ADD CONSTRAINT payroll_runs_generated_by_fkey FOREIGN KEY (generated_by) REFERENCES public.users(user_id);


--
-- TOC entry 5924 (class 2606 OID 26521)
-- Name: payroll_runs payroll_runs_paid_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_runs
    ADD CONSTRAINT payroll_runs_paid_by_fkey FOREIGN KEY (paid_by) REFERENCES public.users(user_id);


--
-- TOC entry 5925 (class 2606 OID 26516)
-- Name: payroll_runs payroll_runs_rejected_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_runs
    ADD CONSTRAINT payroll_runs_rejected_by_fkey FOREIGN KEY (rejected_by) REFERENCES public.users(user_id);


--
-- TOC entry 5926 (class 2606 OID 26506)
-- Name: payroll_runs payroll_runs_submitted_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.payroll_runs
    ADD CONSTRAINT payroll_runs_submitted_by_fkey FOREIGN KEY (submitted_by) REFERENCES public.users(user_id);


--
-- TOC entry 5919 (class 2606 OID 25731)
-- Name: salary_structures salary_structures_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.salary_structures
    ADD CONSTRAINT salary_structures_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(user_id);


--
-- TOC entry 5920 (class 2606 OID 25726)
-- Name: salary_structures salary_structures_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.salary_structures
    ADD CONSTRAINT salary_structures_employee_id_fkey FOREIGN KEY (employee_id) REFERENCES public.employee(id);


--
-- TOC entry 5921 (class 2606 OID 25736)
-- Name: salary_structures salary_structures_updated_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.salary_structures
    ADD CONSTRAINT salary_structures_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES public.users(user_id);


--
-- TOC entry 5889 (class 2606 OID 25055)
-- Name: shared_file_recipients shared_file_recipients_file_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.shared_file_recipients
    ADD CONSTRAINT shared_file_recipients_file_id_fkey FOREIGN KEY (file_id) REFERENCES public.shared_files(file_id) ON DELETE CASCADE;


--
-- TOC entry 5890 (class 2606 OID 25060)
-- Name: shared_file_recipients shared_file_recipients_recipient_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.shared_file_recipients
    ADD CONSTRAINT shared_file_recipients_recipient_id_fkey FOREIGN KEY (recipient_id) REFERENCES public.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5888 (class 2606 OID 25041)
-- Name: shared_files shared_files_uploaded_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.shared_files
    ADD CONSTRAINT shared_files_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES public.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5916 (class 2606 OID 25599)
-- Name: timesheet_daily_reviews timesheet_daily_reviews_reviewed_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheet_daily_reviews
    ADD CONSTRAINT timesheet_daily_reviews_reviewed_by_fkey FOREIGN KEY (reviewed_by) REFERENCES public.users(user_id);


--
-- TOC entry 5917 (class 2606 OID 25594)
-- Name: timesheet_daily_reviews timesheet_daily_reviews_timesheet_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheet_daily_reviews
    ADD CONSTRAINT timesheet_daily_reviews_timesheet_id_fkey FOREIGN KEY (timesheet_id) REFERENCES public.timesheets(timesheet_id);


--
-- TOC entry 5893 (class 2606 OID 25133)
-- Name: timesheet_entries timesheet_entries_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheet_entries
    ADD CONSTRAINT timesheet_entries_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.project(pid) ON DELETE RESTRICT;


--
-- TOC entry 5894 (class 2606 OID 25138)
-- Name: timesheet_entries timesheet_entries_timesheet_id_week_start_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheet_entries
    ADD CONSTRAINT timesheet_entries_timesheet_id_week_start_fkey FOREIGN KEY (timesheet_id, week_start) REFERENCES public.timesheets(timesheet_id, week_start) ON DELETE CASCADE;


--
-- TOC entry 5891 (class 2606 OID 25097)
-- Name: timesheets timesheets_employee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheets
    ADD CONSTRAINT timesheets_employee_id_fkey FOREIGN KEY (employee_id) REFERENCES public.employee(id) ON DELETE RESTRICT;


--
-- TOC entry 5892 (class 2606 OID 25102)
-- Name: timesheets timesheets_reviewed_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.timesheets
    ADD CONSTRAINT timesheets_reviewed_by_fkey FOREIGN KEY (reviewed_by) REFERENCES public.users(user_id) ON DELETE RESTRICT;


-- Completed on 2026-12-17 16:57:14

--
-- PostgreSQL database dump complete
--

\unrestrict IBph3N4Es2kTldnt5ll4P9QCMhB0FSDAzicS945QzbqjG3dfu86IUcNbQUARnnC

