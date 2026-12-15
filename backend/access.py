# ============================================================
#  backend/access.py — Central authorization rules
#
#  I keep every "who may see / change what" decision in one
#  place so routes, templates and the upload server cannot
#  drift apart.
#
#  Rules
#  -----
#  admin    : everything.
#  patient  : only themselves and their own scans.
#  doctor   : READ  — patients assigned to them, plus unassigned
#                     patients (the intake pool they triage from).
#             WRITE — notes only on patients assigned to them.
#             CLAIM — only unassigned patients; unassign only their own.
#             A patient assigned to another doctor is invisible.
# ============================================================

from __future__ import annotations

from backend.models.scan import Scan
from backend.models.user import User


def is_clinician(user) -> bool:
    """True for doctor or admin accounts."""
    return getattr(user, "role", None) in ("doctor", "admin")


def can_view_patient(user, patient: User) -> bool:
    """May `user` read `patient`'s profile and scans?"""
    if user is None or not user.is_authenticated or patient is None:
        return False
    if user.role == "admin":
        return True
    if user.role == "patient":
        return user.id == patient.id
    if user.role == "doctor":
        return patient.role == "patient" and patient.assigned_doctor_id in (None, user.id)
    return False


def can_edit_patient_records(user, patient: User) -> bool:
    """May `user` write clinical notes for `patient`?"""
    if user is None or not user.is_authenticated or patient is None:
        return False
    if user.role == "admin":
        return True
    if user.role == "doctor":
        return patient.role == "patient" and patient.assigned_doctor_id == user.id
    return False


def can_view_scan(user, scan: Scan) -> bool:
    """May `user` read this scan (result page, image)?"""
    return can_view_patient(user, scan.patient)


def can_annotate_scan(user, scan: Scan) -> bool:
    """May `user` write doctor notes on this scan?"""
    return can_edit_patient_records(user, scan.patient)


def can_claim_patient(user, patient: User) -> bool:
    """May `user` assign `patient` to themselves?"""
    if not is_clinician(user) or patient is None or patient.role != "patient":
        return False
    if user.role == "admin":
        return True
    return patient.assigned_doctor_id is None


def can_unassign_patient(user, patient: User) -> bool:
    """May `user` release `patient` back to the intake pool?"""
    if not is_clinician(user) or patient is None or patient.role != "patient":
        return False
    if user.role == "admin":
        return True
    return patient.assigned_doctor_id == user.id
