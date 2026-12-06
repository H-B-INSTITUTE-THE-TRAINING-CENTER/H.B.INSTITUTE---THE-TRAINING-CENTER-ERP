from odoo import api, fields, models
from odoo.exceptions import ValidationError

class Attendance(models.Model):
    _name = "attendance"
    _description = "Student Attendance"
    _rec_name = "student_id"
    _order = "attendance_date desc, id desc"

    student_id = fields.Many2one(
        "student",
        string="Student",
        required=True,
        ondelete="restrict",
        index=True,
    )

    class_schedule_id = fields.Many2one(
        "class.schedule",
        string="Class Session",
        ondelete="restrict",
        index=True,
    )

    batch_id = fields.Many2one(
        "batch",
        string="Batch",
        required=True,
        ondelete="restrict",
        index=True,
    )

    attendance_date = fields.Date(
        string="Attendance Date",
        required=True,
        default=fields.Date.context_today,
        index=True,
    )

    status = fields.Selection(
        [
            ("present", "Present"),
            ("absent", "Absent"),
            ("late", "Late"),
            ("cancelled", "Cancelled"),
            ("unmarked", "Not Marked"),
        ],
        string="Attendance Status",
        required=True,
        default="unmarked",
    )

    attendance_count = fields.Integer(
        string="Attendance Count",
        compute="_compute_attendance_count",
        store=True,
        aggregator="sum",
    )

    remarks = fields.Text(string="Remarks")
    _unique_student_class_schedule = models.Constraint(
        "UNIQUE(student_id, class_schedule_id)",
        "Attendance for this student and class session already exists.",
    )

    def init(self):
        # Earlier versions allowed only one attendance row per student, batch,
        # and day. Session-based attendance must allow multiple classes per day.
        self.env.cr.execute(
            "ALTER TABLE attendance "
            "DROP CONSTRAINT IF EXISTS attendance_unique_student_batch_date"
        )

    @api.depends()
    def _compute_attendance_count(self):
        for record in self:
            record.attendance_count = 1
    

    @api.onchange("student_id")
    def _onchange_student_id(self):
        for record in self:
            if record.student_id:
                if record.class_schedule_id:
                    record.batch_id = record.class_schedule_id.batch_id
                    record.attendance_date = record.class_schedule_id.schedule_date
                    return {
                        "domain": {
                            "student_id": [
                                ("batch_id", "=", record.class_schedule_id.batch_id.id),
                                ("active", "=", True),
                            ]
                        }
                    }
                if record.student_id.batch_id:
                    record.batch_id = record.student_id.batch_id
                    return {
                        "domain": {
                            "batch_id": [
                                ("id", "=", record.student_id.batch_id.id)
                            ]
                        }
                    }
                record.batch_id = False
                return {
                    "warning": {
                        "title": "Batch Not Assigned",
                        "message": (
                            "This student has no assigned batch. "
                            "Assign a batch to the student before "
                            "recording attendance."
                        ),
                    }
                }

    @api.onchange("class_schedule_id")
    def _onchange_class_schedule_id(self):
        for record in self:
            if record.class_schedule_id:
                record.batch_id = record.class_schedule_id.batch_id
                record.attendance_date = record.class_schedule_id.schedule_date
                return {
                    "domain": {
                        "student_id": [
                            ("batch_id", "=", record.class_schedule_id.batch_id.id),
                            ("active", "=", True),
                        ]
                    }
                }

    @api.constrains("student_id", "batch_id", "class_schedule_id", "attendance_date")
    def _check_student_batch(self):
        for record in self:
            if not record.student_id or not record.batch_id:
                continue

            if not record.class_schedule_id and not record.student_id.batch_id:
                raise ValidationError(
                    "The selected student has no assigned batch. "
                    "Assign a batch to the student first."
                )

            if (
                not record.class_schedule_id
                and record.student_id.batch_id != record.batch_id
            ):
                raise ValidationError(
                    "The selected batch does not match the student's "
                    "currently assigned batch."
                )

            if record.class_schedule_id:
                if record.class_schedule_id.batch_id != record.batch_id:
                    raise ValidationError(
                        "The class session must belong to the selected batch."
                    )
                if record.class_schedule_id.schedule_date != record.attendance_date:
                    raise ValidationError(
                        "The attendance date must match the selected class session."
                    )

    @api.constrains("attendance_date", "status", "class_schedule_id")
    def _check_attendance_date(self):
        for record in self:
            if not record.attendance_date:
                raise ValidationError(
                    "Attendance date is required."
                )

            future_unmarked_session = (
                record.class_schedule_id
                and record.status == "unmarked"
            )
            future_cancelled_session = (
                record.class_schedule_id
                and record.class_schedule_id.status == "cancelled"
                and record.status == "cancelled"
            )
            if (
                record.attendance_date > fields.Date.context_today(record)
                and not future_unmarked_session
                and not future_cancelled_session
            ):
                raise ValidationError(
                    "Attendance date cannot be in the future."
                )

    @api.constrains("student_id", "batch_id", "attendance_date", "class_schedule_id")
    def _check_duplicate_attendance(self):
        for record in self:
            if not (record.student_id and record.batch_id and record.attendance_date):
                continue
            duplicate_domain = [
                ("student_id","=",record.student_id),
                ("id","!=",record.id)
            ]
            if record.class_schedule_id:
                duplicate_domain.append(
                    ("class_schedule_id", "=", record.class_schedule_id.id)
                )
            else:
                duplicate_domain += [
                    ("class_schedule_id", "=", False),
                    ("batch_id", "=", record.batch_id.id),
                    ("attendance_date", "=", record.attendance_date),
                ]
            duplicate = self.search_count(duplicate_domain)

            if duplicate:
                raise ValidationError("Attendance already exists for this student, batch and date")
