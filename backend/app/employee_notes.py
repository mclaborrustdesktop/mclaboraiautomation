"""frmEmployeeNotesEdit / frmEmployeeNotes - the notes history opened from a Notes column (EmployeeNotesHistory) on This
Week's grid and the Job App Problems / T Sheets HL grid.

  Form_Load / SetRecordSource   the employee's tblEmployeeNotes, newest first; Show Completed Reviews No hides completed
  fraFilterNoteTypeID           1..7 = one note type (1000 = all)
  frmEmployeeNotes.Valid        Note Type required; types 1 / 2 need Notes; type 7 needs a request, schedule or complete
                                date, and a requested review needs a Review Type
  Form_BeforeUpdate             EmployeeID, EmployeeNoteTimestamp = Now, EmployeeNoteUserName = initials
  GetCustomerAndWeekEnding      a new note from This Week takes its customer and week; elsewhere this week's latest customer
  cboEmployeeNoteTypeID         changing away from Review clears the review fields (after 'Continue?')
  cmdRequest / Schedule / CompleteAReview, cmdDelete (a deleted 'Completed a review on' note reopens the review)
Office note types: 1 Customer Comment, 2 Salesman Comment, 3 First Day No Show, 4 Regular Day No Show, 5 Main Note,
6 Quick Note, 7 Review."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m

REVIEW = 7


def _dt(d):
    if d is None:
        return None
    return d if isinstance(d, datetime) else datetime.combine(d, datetime.min.time())


def short(d) -> str:
    d = d.date() if isinstance(d, datetime) else d
    return f"{d.month}/{d.day}/{d.year}"


def notes(db: Session, employee_id: int, show_completed: bool) -> list[dict]:
    q = select(m.EmployeeNote).where(m.EmployeeNote.EmployeeID == employee_id)
    if not show_completed:
        q = q.where(m.EmployeeNote.EmployeeNoteReviewCompleteDate.is_(None))
    q = q.order_by(m.EmployeeNote.EmployeeNoteTimestamp.desc(), m.EmployeeNote.EmployeeNoteID.desc())
    return [{c.key: getattr(n, c.key) for c in m.EmployeeNote.__table__.columns} for n in db.execute(q).scalars()]


def valid(type_id, note, request, schedule, complete, review_type) -> str | None:
    if type_id is None:
        return "Please select a value for Note Type."
    if type_id in (1, 2) and not (note or "").strip():
        return "Please enter a value for Notes."
    if type_id == REVIEW:
        if request is None and schedule is None and complete is None:
            return "Please enter a value for Review Request Date, Review Schedule Date, or Review Complete Date."
        if review_type is None and request is not None:
            return "A review has been requested.  Please select a value for Review Type."
    return None


def add(db: Session, employee_id: int, note: str | None, type_id: int | None, user_initials: str, *, customer_id=None, week_ending=None,
        assignment_date=None, review_type_id=None, request=None, schedule=None, complete=None) -> m.EmployeeNote:
    """EmployeeNotes_Add."""
    n = m.EmployeeNote(EmployeeID=employee_id, EmployeeNote=note if (note or "").strip() else None, EmployeeNoteTypeID=type_id,
                       EmployeeNoteCustomerID=customer_id, EmployeeNoteWeekEndingDate=_dt(week_ending), EmployeeNoteAssignmentDate=_dt(assignment_date),
                       EmployeeNoteReviewTypeID=review_type_id, EmployeeNoteReviewRequestDate=_dt(request),
                       EmployeeNoteReviewScheduleDate=_dt(schedule), EmployeeNoteReviewCompleteDate=_dt(complete),
                       EmployeeNoteUserName=user_initials, EmployeeNoteTimestamp=datetime.now())
    db.add(n)
    db.flush()
    return n


def default_customer(db: Session, employee_id: int, this_week: date):
    """GetCustomerAndWeekEnding (any calling form but This Week): this week's latest assignment's customer."""
    t = db.execute(select(m.Tracking).where(m.Tracking.EmployeeID == employee_id, m.Tracking.WeekEndingDate == this_week)
                   .order_by(m.Tracking.TrackingID.desc())).scalars().first()
    return t.CustomerID if t else None


def complete_review(db: Session, employee_id: int, done: date, user_initials: str) -> m.EmployeeNote:
    """cmdCompleteAReview_Click after the 'Date Review was Completed' date."""
    n = add(db, employee_id, f"Completed a review on {short(done)}.", REVIEW, user_initials, complete=done)
    for x in db.execute(select(m.EmployeeNote).where(m.EmployeeNote.EmployeeID == employee_id, m.EmployeeNote.EmployeeNoteTypeID == REVIEW,
                                                      m.EmployeeNote.EmployeeNoteReviewCompleteDate.is_(None))).scalars():
        x.EmployeeNoteReviewCompleteDate = _dt(done)
        x.EmployeeNote = f"{x.EmployeeNote or ''}  Completed on {short(done)}."
    return n


def open_scheduled_review(db: Session, employee_id: int):
    """DMax(EmployeeNoteReviewScheduleDate) of the incomplete scheduled reviews."""
    rows = db.execute(select(m.EmployeeNote.EmployeeNoteReviewScheduleDate).where(
        m.EmployeeNote.EmployeeID == employee_id, m.EmployeeNote.EmployeeNoteTypeID == REVIEW,
        m.EmployeeNote.EmployeeNoteReviewScheduleDate.is_not(None), m.EmployeeNote.EmployeeNoteReviewCompleteDate.is_(None))).scalars().all()
    return max(rows) if rows else None


def delete(db: Session, employee_id: int, ids: list[int]) -> int:
    """cmdDelete_Click: deleting a 'Completed a review on' note clears that completion on the other review notes."""
    n = 0
    reopen = []
    for nid in ids:
        x = db.get(m.EmployeeNote, nid)
        if x is None or x.EmployeeID != employee_id:
            continue
        if x.EmployeeNoteReviewCompleteDate is not None and "Completed a review on" in (x.EmployeeNote or ""):
            reopen.append(x.EmployeeNoteReviewCompleteDate)
        db.delete(x)
        n += 1
    db.flush()
    for when in reopen:
        for y in db.execute(select(m.EmployeeNote).where(m.EmployeeNote.EmployeeID == employee_id,
                                                          m.EmployeeNote.EmployeeNoteReviewCompleteDate == when)).scalars():
            y.EmployeeNoteReviewCompleteDate = None
            text = y.EmployeeNote
            if text is not None:
                pos = text.find("Completed on")
                if pos == 0:
                    text = None
                elif pos > 0:
                    text = text[:pos].strip() or None
                y.EmployeeNote = text
    return n
