
from odoo import models, fields, api
from odoo.exceptions import ValidationError


class ExaminationResult(models.Model):
    _name = "examination.result"
    _description = "Student Examination Result"
    _order = "examination_id, student_id, attempt_datetime desc"

    examination_id = fields.Many2one(
        "examination",
        string="Examination",
        required=True,
        ondelete="restrict",
        index=True,
    )

    student_id = fields.Many2one(
        "student",
        string="Student",
        required=True,
        ondelete="restrict",
        index=True,
    )

    attempt_datetime = fields.Datetime(
        string="Attempt Date & Time",
        required=True,
        default=fields.Datetime.now,
    )

    course_id = fields.Many2one(
        "course",
        related="examination_id.course_id",
        string="Course",
        store=True,
        readonly=True,
    )

    batch_id = fields.Many2one(
        "batch",
        related="examination_id.batch_id",
        string="Batch",
        store=True,
        readonly=True,
    )

    marks_obtained = fields.Float(
        string="Marks Obtained",
        required=True,
        default=0.0,
    )

    maximum_marks = fields.Float(
        string="Maximum Marks",
        required=True,
        default=100.0,
    )

    passing_marks = fields.Float(
        string="Passing Marks",
        required=True,
        default=40.0,
    )

    percentage = fields.Float(
        string="Percentage",
        compute="_compute_result",
        store=True,
        digits=(5, 2),
    )

    result_status = fields.Selection(
        [
            ("pass", "Pass"),
            ("fail", "Fail"),
        ],
        string="Result",
        compute="_compute_result",
        store=True,
    )

    remarks = fields.Text(string="Remarks")

    @api.depends(
        "marks_obtained",
        "maximum_marks",
        "passing_marks",
    )
    def _compute_result(self):
        for record in self:
            if record.maximum_marks > 0:
                record.percentage = (
                    record.marks_obtained
                    / record.maximum_marks
                ) * 100.0
            else:
                record.percentage = 0.0

            record.result_status = (
                "pass"
                if record.marks_obtained >= record.passing_marks
                else "fail"
            )

    @api.constrains(
        "examination_id",
        "student_id",
        "marks_obtained",
        "maximum_marks",
        "passing_marks",
    )
    def _check_result_values(self):
        for record in self:
            if record.maximum_marks <= 0:
                raise ValidationError(
                    "Maximum marks must be greater than zero."
                )

            if record.passing_marks < 0:
                raise ValidationError(
                    "Passing marks cannot be negative."
                )

            if record.passing_marks > record.maximum_marks:
                raise ValidationError(
                    "Passing marks cannot exceed maximum marks."
                )

            if record.marks_obtained < 0:
                raise ValidationError(
                    "Marks obtained cannot be negative."
                )

            if record.marks_obtained > record.maximum_marks:
                raise ValidationError(
                    "Marks obtained cannot exceed maximum marks."
                )

            if (
                record.examination_id
                and record.examination_id.status != "completed"
            ):
                raise ValidationError(
                    "Results can only be entered for completed examinations."
                )

            if record.examination_id and record.student_id:
                valid_enrollment = self.env["enrollment"].search_count([
                    ("student_id", "=", record.student_id.id),
                    (
                        "course_id",
                        "=",
                        record.examination_id.course_id.id,
                    ),
                    (
                        "batch_id",
                        "=",
                        record.examination_id.batch_id.id,
                    ),
                    ("status", "in", ["confirmed", "completed"]),
                ])

                if not valid_enrollment:
                    raise ValidationError(
                        "The student must have a confirmed or completed "
                        "enrollment in this examination's course and batch."
                    )
