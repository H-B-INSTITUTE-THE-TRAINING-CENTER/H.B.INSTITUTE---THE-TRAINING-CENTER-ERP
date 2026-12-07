from odoo import api, fields, models
from odoo.exceptions import ValidationError


class Trainer(models.Model):
    _name = "institute.trainer"
    _description = "Trainer Profile"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "name"

    name = fields.Char(required=True, tracking=True)
    employee_code = fields.Char(required=True, copy=False, index=True)
    email = fields.Char()
    phone = fields.Char()
    user_id = fields.Many2one("res.users", string="Login", ondelete="set null")
    staff_id = fields.Many2one("institute.staff", string="Staff Record", ondelete="set null")
    specialization = fields.Char()
    qualification = fields.Char()
    course_ids = fields.Many2many("course", string="Qualified Courses")
    batch_ids = fields.Many2many("batch", string="Allocated Batches", relation="trainer_batch_rel", column1="trainer_id", column2="batch_id")
    availability_ids = fields.One2many("trainer.availability", "trainer_id", string="Availability")
    attendance_ids = fields.One2many("trainer.attendance", "trainer_id", string="Attendance")
    active = fields.Boolean(default=True)
    notes = fields.Text()

    _employee_code_unique = models.Constraint("UNIQUE(employee_code)", "Trainer code must be unique.")


class Staff(models.Model):
    _name = "institute.staff"
    _description = "Institute Staff"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "name"

    name = fields.Char(required=True, tracking=True)
    employee_code = fields.Char(required=True, copy=False, index=True)
    department = fields.Char()
    job_title = fields.Char()
    email = fields.Char()
    phone = fields.Char()
    joining_date = fields.Date()
    user_id = fields.Many2one("res.users", string="Login", ondelete="set null")
    access_level = fields.Selection([("user", "Institute User"), ("manager", "Institute Manager")], default="user", required=True)
    active = fields.Boolean(default=True)
    notes = fields.Text()

    _employee_code_unique = models.Constraint("UNIQUE(employee_code)", "Staff code must be unique.")

    @api.constrains("user_id")
    def _check_unique_user(self):
        for rec in self:
            if rec.user_id and self.search_count([("user_id", "=", rec.user_id.id), ("id", "!=", rec.id)]):
                raise ValidationError("A login can be linked to only one staff record.")


class TrainerAvailability(models.Model):
    _name = "trainer.availability"
    _description = "Trainer Availability"
    _order = "availability_date, start_time"

    trainer_id = fields.Many2one("institute.trainer", required=True, ondelete="cascade", index=True)
    availability_date = fields.Date(required=True, default=fields.Date.context_today)
    start_time = fields.Float(required=True, default=9.0)
    end_time = fields.Float(required=True, default=17.0)
    status = fields.Selection([("available", "Available"), ("unavailable", "Unavailable")], default="available", required=True)
    notes = fields.Char()

    @api.constrains("start_time", "end_time")
    def _check_times(self):
        for rec in self:
            if not 0 <= rec.start_time < rec.end_time <= 24:
                raise ValidationError("Availability must have a valid start and end time.")


class TrainerAttendance(models.Model):
    _name = "trainer.attendance"
    _description = "Trainer Attendance"
    _order = "attendance_date desc, id desc"

    trainer_id = fields.Many2one("institute.trainer", required=True, ondelete="restrict", index=True)
    class_schedule_id = fields.Many2one("class.schedule", string="Class Session", ondelete="set null")
    attendance_date = fields.Date(required=True, default=fields.Date.context_today, index=True)
    check_in = fields.Float()
    check_out = fields.Float()
    status = fields.Selection([("present", "Present"), ("absent", "Absent"), ("late", "Late"), ("leave", "Leave")], required=True, default="present")
    remarks = fields.Text()

    _session_unique = models.Constraint("UNIQUE(trainer_id, class_schedule_id)", "Trainer attendance already exists for this class.")

    @api.constrains("check_in", "check_out")
    def _check_times(self):
        for rec in self:
            if rec.check_in and not 0 <= rec.check_in < 24:
                raise ValidationError("Check-in must be between 00:00 and 24:00.")
            if rec.check_out and not 0 <= rec.check_out <= 24:
                raise ValidationError("Check-out must be between 00:00 and 24:00.")
            if rec.check_in and rec.check_out and rec.check_out <= rec.check_in:
                raise ValidationError("Check-out must be later than check-in.")
