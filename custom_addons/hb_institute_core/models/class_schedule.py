
from datetime import datetime, time as datetime_time, timedelta, timezone as datetime_timezone
from zoneinfo import ZoneInfo

from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError


def _time_selection(include_end_of_day=False):
    choices = []
    for total_minutes in range(0, 24 * 60, 15):
        hour, minute = divmod(total_minutes, 60)
        value = f"{hour:02d}:{minute:02d}"
        label = datetime.strptime(value, "%H:%M").strftime("%I:%M %p")
        choices.append((value, label))
    if include_end_of_day:
        choices.append(("24:00", "12:00 AM (next day)"))
    return choices


START_TIME_OPTIONS = _time_selection()
END_TIME_OPTIONS = _time_selection(include_end_of_day=True)


class ClassSchedule(models.Model):
    _name = "class.schedule"
    _description = "Class Schedule"
    _order = "schedule_date, start_time"

    # Basic Information

    name = fields.Char(
        string="Class Name",
        required=True
    )

    # Batch & Course

    batch_id = fields.Many2one(
        "batch",
        string="Batch",
        required=True,
        ondelete="restrict"
    )

    attendance_ids = fields.One2many(
        "attendance", "class_schedule_id", string="Attendance Records"
    )
    attendance_total = fields.Integer(
        string="Students", compute="_compute_attendance_progress"
    )
    attendance_marked = fields.Integer(
        string="Marked", compute="_compute_attendance_progress"
    )
    attendance_progress = fields.Char(
        string="Attendance Progress", compute="_compute_attendance_progress"
    )

    course_id = fields.Many2one(
        "course",
        string="Course",
        related="batch_id.course_id",
        store=True,
        readonly=True
    )

    # Schedule Information

    schedule_date = fields.Date(
        string="Class Date",
        required=True,
        default=fields.Date.today
    )

    schedule_timezone = fields.Char(
        string="Schedule Timezone",
        default=lambda self: self.env.user.tz or "Asia/Kolkata",
        readonly=True,
    )

    start_time = fields.Float(
        string="Start Time Value",
        default=9.0,
        required=True
    )

    end_time = fields.Float(
        string="End Time Value",
        default=10.0,
        required=True
    )

    start_time_option = fields.Selection(
        selection=START_TIME_OPTIONS,
        string="Start Time",
        compute="_compute_start_time_option",
        inverse="_inverse_start_time_option",
    )
    end_time_option = fields.Selection(
        selection=END_TIME_OPTIONS,
        string="End Time",
        compute="_compute_end_time_option",
        inverse="_inverse_end_time_option",
    )

    start_datetime = fields.Datetime(
        string="Class Starts",
        compute="_compute_schedule_datetimes",
        inverse="_inverse_start_datetime",
        store=True,
        index=True,
    )

    end_datetime = fields.Datetime(
        string="Class Ends",
        compute="_compute_schedule_datetimes",
        inverse="_inverse_end_datetime",
        store=True,
        index=True,
    )

    # Trainer & Classroom

    trainer = fields.Char(string="Legacy Trainer Name", copy=False)
    trainer_id = fields.Many2one("institute.trainer", string="Trainer", ondelete="restrict")

    classroom = fields.Char(
        string="Classroom"
    )

    # Status

    status = fields.Selection(
        [
            ("scheduled", "Scheduled"),
            ("completed", "Completed"),
            ("cancelled", "Cancelled")
        ],
        string="Status",
        default="scheduled",
        required=True
    )

    active = fields.Boolean(
        string="Active",
        default=True
    )

    notes = fields.Text(
        string="Notes"
    )

    def init(self):
        self.env.cr.execute(
            "UPDATE class_schedule "
            "SET schedule_timezone = 'Asia/Kolkata' "
            "WHERE schedule_timezone IS NULL OR schedule_timezone = ''"
        )

    @api.depends("attendance_ids.status")
    def _compute_attendance_progress(self):
        for record in self:
            record.attendance_total = len(record.attendance_ids)
            record.attendance_marked = len(
                record.attendance_ids.filtered(lambda item: item.status != "unmarked")
            )
            record.attendance_progress = (
                f"{record.attendance_marked}/{record.attendance_total} marked"
                if record.attendance_total
                else "Not prepared"
            )

    @api.depends("start_time")
    def _compute_start_time_option(self):
        for record in self:
            record.start_time_option = record._float_to_time_option(record.start_time)

    @api.depends("end_time")
    def _compute_end_time_option(self):
        for record in self:
            record.end_time_option = record._float_to_time_option(
                record.end_time, allow_end_of_day=True
            )

    @staticmethod
    def _float_to_time_option(value, allow_end_of_day=False):
        total_minutes = round(value * 60)
        if allow_end_of_day and total_minutes == 24 * 60:
            return "24:00"
        total_minutes = max(0, min(total_minutes, 24 * 60 - 15))
        total_minutes = round(total_minutes / 15) * 15
        hour, minute = divmod(total_minutes, 60)
        if hour == 24:
            return "23:45"
        return f"{hour:02d}:{minute:02d}"

    @staticmethod
    def _time_option_to_float(value, label):
        if not value:
            raise ValidationError(f"Select {label}.")
        hour, minute = (int(part) for part in value.split(":"))
        return hour + minute / 60.0

    def _inverse_start_time_option(self):
        for record in self:
            record.start_time = self._time_option_to_float(
                record.start_time_option, "a start time"
            )

    def _inverse_end_time_option(self):
        for record in self:
            record.end_time = self._time_option_to_float(
                record.end_time_option, "an end time"
            )

    @api.onchange("batch_id")
    def _onchange_batch_id(self):
        for record in self:
            if record.batch_id and not record.name:
                record.name = record.batch_id.name

    def _datetime_to_schedule_timezone(self, value):
        value = fields.Datetime.to_datetime(value)
        if not value:
            return False
        if value.tzinfo is None:
            value = value.replace(tzinfo=datetime_timezone.utc)
        return value.astimezone(ZoneInfo(self.schedule_timezone or "Asia/Kolkata"))

    def _inverse_start_datetime(self):
        for record in self:
            local_start = record._datetime_to_schedule_timezone(record.start_datetime)
            if local_start:
                record.schedule_date = local_start.date()
                record.start_time = local_start.hour + local_start.minute / 60.0

    def _inverse_end_datetime(self):
        for record in self:
            local_end = record._datetime_to_schedule_timezone(record.end_datetime)
            if not local_end:
                continue
            if (
                record.schedule_date
                and local_end.date() > record.schedule_date
                and local_end.time() == datetime_time.min
                and (local_end.date() - record.schedule_date).days == 1
            ):
                record.end_time = 24.0
            elif not record.schedule_date or local_end.date() == record.schedule_date:
                record.end_time = local_end.hour + local_end.minute / 60.0
            else:
                raise ValidationError(
                    "A class must start and end on the same local day."
                )

    @api.depends("schedule_date", "start_time", "end_time", "schedule_timezone")
    def _compute_schedule_datetimes(self):
        for record in self:
            if not record.schedule_date:
                record.start_datetime = False
                record.end_datetime = False
                continue
            day = fields.Date.to_date(record.schedule_date)
            start_minutes = round(record.start_time * 60)
            end_minutes = round(record.end_time * 60)
            local_start = (
                datetime.combine(day, datetime_time.min)
                + timedelta(minutes=start_minutes)
            ).replace(tzinfo=ZoneInfo(record.schedule_timezone or "Asia/Kolkata"))
            local_end = (
                datetime.combine(day, datetime_time.min)
                + timedelta(minutes=end_minutes)
            ).replace(tzinfo=ZoneInfo(record.schedule_timezone or "Asia/Kolkata"))
            record.start_datetime = local_start.astimezone(
                datetime_timezone.utc
            ).replace(tzinfo=None)
            record.end_datetime = local_end.astimezone(
                datetime_timezone.utc
            ).replace(tzinfo=None)

    # Time Validation

    @api.constrains("start_time", "end_time", "schedule_date", "batch_id")
    def _check_class_time(self):
        for record in self:
            if not (0 <= record.start_time < 24 and 0 <= record.end_time <= 24):
                raise ValidationError("Class times must be between 00:00 and 24:00.")
            if record.end_time <= record.start_time:
                raise ValidationError(
                    "Class end time must be later than start time."
                )
            if any(
                round(value * 60) % 15
                for value in (record.start_time, record.end_time)
            ):
                raise ValidationError("Class times must use 15-minute intervals.")
            if record.batch_id and record.batch_id.status in ("completed", "cancelled"):
                raise ValidationError("Classes cannot be scheduled for a completed or cancelled batch.")
            if record.batch_id.start_date and record.schedule_date < record.batch_id.start_date:
                raise ValidationError("Class date cannot be before the batch start date.")
            if record.batch_id.end_date and record.schedule_date > record.batch_id.end_date:
                raise ValidationError("Class date cannot be after the batch end date.")
    
    @api.constrains("batch_id","schedule_date","start_time","end_time","trainer_id", "classroom", "status", "active")
    def _check_schedule_conflicts(self):
        for record in self:

            # Ignore cancelled or inactive schedules
            if record.status == "cancelled" or not record.active:
                continue

            # Common conditions for overlapping schedules
            domain = [
                ("id", "!=", record.id),
                ("schedule_date", "=", record.schedule_date),
                ("status", "!=", "cancelled"),
                ("active", "=", True),
                ("start_time", "<", record.end_time),
                ("end_time", ">", record.start_time),
            ]

            # 1. Check batch conflict
            batch_conflict = self.search(
                domain + [("batch_id", "=", record.batch_id.id)],
                limit=1
            )

            if batch_conflict:
                raise ValidationError(
                    "This batch already has another class scheduled "
                    "during the selected time."
                )

            if record.trainer_id and record.trainer_id not in record.batch_id.trainer_ids:
                raise ValidationError("The selected trainer must be allocated to this batch.")
            if record.trainer_id and record.course_id not in record.trainer_id.course_ids:
                raise ValidationError("The selected trainer must be qualified for this course.")
            if record.trainer_id:
                unavailable = self.env["trainer.availability"].search_count([
                    ("trainer_id", "=", record.trainer_id.id),
                    ("availability_date", "=", record.schedule_date),
                    ("status", "=", "unavailable"),
                    ("start_time", "<", record.end_time),
                    ("end_time", ">", record.start_time),
                ])
                if unavailable:
                    raise ValidationError("The selected trainer is marked unavailable during this class.")

            # 2. Check trainer conflict
            if record.trainer_id:
                trainer_conflict = self.search(
                    domain + [("trainer_id", "=", record.trainer_id.id)],
                    limit=1
                )

                if trainer_conflict:
                    raise ValidationError(
                        "This trainer is already assigned to another "
                        "class during the selected time."
                    )

            # 3. Check classroom conflict
            if record.classroom:
                classroom_conflict = self.search(
                    domain + [("classroom", "=", record.classroom)],
                    limit=1
                )

                if classroom_conflict:
                    raise ValidationError(
                        "This classroom is already booked during "
                        "the selected time."
                    )

    def action_mark_completed(self):
        for record in self:
            if record.status != "scheduled":
                raise ValidationError("Only scheduled classes can be marked completed.")
            if not record.attendance_ids:
                raise UserError(
                    "Prepare and mark attendance before completing this class."
                )
            if record.attendance_ids.filtered(
                lambda attendance: attendance.status == "unmarked"
            ):
                raise UserError(
                    "Mark every student's attendance before completing this class."
                )
            record.status = "completed"

    def action_cancel(self):
        for record in self:
            if record.status != "scheduled":
                raise ValidationError("Only scheduled classes can be cancelled.")
            record.status = "cancelled"

    def write(self, vals):
        result = super().write(vals)
        if {"batch_id", "schedule_date", "status", "start_datetime"} & vals.keys():
            for record in self:
                updates = {}
                if "batch_id" in vals:
                    updates["batch_id"] = record.batch_id.id
                if {"schedule_date", "start_datetime"} & vals.keys():
                    updates["attendance_date"] = record.schedule_date
                if updates and record.attendance_ids:
                    record.attendance_ids.write(updates)
                if record.status == "cancelled":
                    record.attendance_ids.filtered(
                        lambda attendance: attendance.status == "unmarked"
                    ).write({"status": "cancelled"})
        return result

    def action_open_attendance(self):
        self.ensure_one()
        students = self.batch_id.student_ids.filtered(
            lambda student: student.active and student.status == "active"
        )
        if not students:
            raise UserError(
                "This batch has no active students. Add or activate students "
                "in the batch before taking attendance."
            )

        Attendance = self.env["attendance"]
        existing = Attendance.search([
            ("class_schedule_id", "=", self.id),
            ("student_id", "in", students.ids),
        ])
        existing_student_ids = set(existing.student_id.ids)
        Attendance.create([
            {
                "student_id": student.id,
                "batch_id": self.batch_id.id,
                "class_schedule_id": self.id,
                "attendance_date": self.schedule_date,
                "status": "unmarked",
            }
            for student in students
            if student.id not in existing_student_ids
        ])

        return {
            "type": "ir.actions.act_window",
            "name": f"Attendance — {self.name}",
            "res_model": "attendance",
            "view_mode": "list,form",
            "views": [
                (self.env.ref("hb_institute_core.view_attendance_list").id, "list"),
                (self.env.ref("hb_institute_core.view_attendance_form").id, "form"),
            ],
            "domain": [("class_schedule_id", "=", self.id)],
            "context": {
                **self.env.context,
                "default_class_schedule_id": self.id,
                "default_batch_id": self.batch_id.id,
                "default_attendance_date": self.schedule_date,
            },
            "target": "current",
        }
