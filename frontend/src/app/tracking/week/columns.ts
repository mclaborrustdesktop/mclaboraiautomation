/* The Access Weekly Tracking datasheet's saved views, extracted from the original front-end's
 * tblDatasheetColumnInfo (the form's own saved column layouts, read from a scratch copy):
 *   01 Tracking, 02 Hours, 03 Benefits, 05 Hours 2  - the bottom Tracking/Hours/Benefits/Hours 2 tabs.
 * Each entry: [column key, caption, width in twips] in the exact saved order; "" = spacer column.
 * Widths divide by 15 for px. Column keys are the holding-table field names.
 */
export type ColSpec = { key: string; cap: string; w: number };

const C = (key: string, cap: string, w: number): ColSpec => ({ key, cap, w: Math.round(w / 15) });

export const VIEW_TRACKING: ColSpec[] = [
  C("PayrollCoOnSiteInitials", "Payroll Co", 390), C("Job", "Job", 1275), C("Spare20", "Info", 255),
  C("Semus", "S", 270), C("JobApplicationStatusDesc", "J App", 630), C("OSHA10StatusDesc", "OSHA", 630),
  C("HealthInsuranceDesc", "Health", 630), C("EmFirstName", "First", 750), C("EmMiddle", "MI", 330),
  C("EmLastName", "Last", 945), C("EmCity", "City", 945), C("EmMobilePhone", "Cell #", 1440),
  C("GradeChange", "Grade Change", 375), C("SiteState", "WCC State", 450), C("WCCDesc", "WCC", 960),
  C("ExpenseType", "Per Diem", 630), C("WccTracking", "OH", 540), C("E", "E", 420), C("T", "T", 480),
  C("", "", 150), C("DV", "DV", 390), C("", "", 150), C("TrackMargin", "%", 630), C("", "", 150),
  C("SatStatusFlagID", "Sat S", 750), C("SunStatusFlagID", "Sun S", 750), C("MonStatusFlagID", "Mon S", 750),
  C("TueStatusFlagID", "Tue S", 750), C("WedStatusFlagID", "Wed S", 750), C("ThuStatusFlagID", "Thu S", 750),
  C("FriStatusFlagID", "Fri S", 750), C("", "", 150), C("PayRate", "Pay Rate", 900), C("", "", 150),
  C("BillRate", "Bill Rate", 1185), C("", "", 150), C("BillRateOT", "Bill Rate OT", 1590), C("", "", 150),
  C("EmployeeNotesHistory", "Emp Notes", 675), C("AssignmentUserName", "Assignment User Name", 900),
  C("AssignmentTimestamp", "Assignment Timestamp", 2295), C("HLinkTimesheetCV", "HL CV", 750),
  C("SendAutoText", "Send Auto Text", 420), C("AutoTextUserName1", "Hrs AutoText User", 1515),
  C("AutoTextTimestamp1", "Hrs AutoText Timestamp", 1440), C("AutoTextUserName2", "HL AutoText User", 1440),
  C("AutoTextTimestamp2", "HL AutoText Timestamp", 1440), C("CoExpParkingPerHr", "Parking Per Hr", 1440),
  C("S2ID", "S2", 1440), C("S2IDUserName", "S2 User", 1110), C("S2IDTimestamp", "S2 Date", 1440),
  C("S2NotesHistory", "S2 History", 1335),
];

export const VIEW_HOURS: ColSpec[] = [
  C("Job", "Job", 825), C("TextVerified", "TV", 405), C("Spare20", "Info", 255), C("Semus", "S", 315),
  C("PayrollCoOnSiteInitials", "Payroll Co", 750), C("SmartPhone", "S P", 510), C("EmFirstName", "First", 750),
  C("EmMiddle", "MI", 540), C("EmLastName", "Last", 945), C("EmMobilePhone", "Cell #", 1440),
  C("GradeChange", "Grade Change", 390), C("SiteState", "WCC State", 450), C("WCCDesc", "WCC", 780),
  C("", "", 150),
  C("SatHours", "Sat", 750), C("SunHours", "Sun", 750), C("MonHours", "Mon", 750), C("TueHours", "Tue", 750),
  C("WedHours", "Wed", 750), C("ThuHours", "Thu", 750), C("FriHours", "Fri", 750), C("", "", 150),
  C("TotalHours", "TH", 660), C("RegularHours", "RH", 675), C("OvertimeHours", "OT", 660), C("", "", 270),
  C("PayRate", "Pay Rate", 870), C("", "", 150), C("BillRate", "Bill Rate", 870),
  C("BillRateOT", "Bill Rate OT", 1245), C("InvoiceAmount", "Invoice Amount", 1095),
  C("HoursNote", "Hours Note", 2295), C("TimeTextSummary", "Time Text Summary", 2250),
  C("VerifySentUserName", "Verify Sent User Name", 1605), C("VerifySentTimestamp", "Verify Sent Timestamp", 2160),
  C("EmployeeNotesHistory", "Emp Notes", 780), C("JobApplicationStatusDesc", "J App", 630),
  C("ExpenseType", "Per Diem", 1440), C("HealthInsuranceDesc", "Health", 630),
  C("TimeTextUserDate", "Time Text UserDate", 2400), C("AutoTextUserName1", "Hrs AutoText User", 1515),
  C("AutoTextTimestamp1", "Hrs AutoText Timestamp", 1440), C("AutoTextUserName2", "HL AutoText User", 1440),
  C("AutoTextTimestamp2", "HL AutoText Timestamp", 1440), C("CoExpParkingPerHr", "Parking Per Hr", 1440),
];

export const VIEW_BENEFITS: ColSpec[] = [
  C("Job", "Job", 1275), C("Semus", "S", 300), C("PayrollCoOnSiteInitials", "Payroll Co", 750),
  C("OSHA10StatusDesc", "OSHA", 750), C("SmartPhone", "S P", 660), C("EmFirstName", "First", 750),
  C("EmLastName", "Last", 945), C("EmCity", "City", 1005), C("EmMobilePhone", "Cell #", 1440),
  C("GradeChange", "Grade Change", 375), C("SiteState", "WCC State", 450), C("WCCDesc", "WCC", 960),
  C("TrackMargin", "%", 630), C("TrackMarginCostPerHr", "$", 840), C("PayRate", "Pay Rate", 870),
  C("BillRate", "Bill Rate", 870), C("", "", 630), C("CoExpHealthInsPerHr", "Health Ins", 1230),
  C("", "", 150), C("CoExpTravelPerHr", "Travel/Hr", 1230), C("", "", 150),
  C("CoExpVacationPerHr", "Vac/Hr", 1350), C("", "", 150), C("SickTime", "Sick Time", 1290), C("", "", 150),
  C("CoExpSchoolingPerHr", "Schooling Per Hr", 1440), C("CoExpToolsPerHr", "Tools Per Hr", 1440),
  C("AccumulatedReferral", "Bonus Exp Rate", 1560), C("AccumulatedReferralStartDate", "Bonus Exp Start Date", 2055),
  C("AccumulatedReferralEmployeeName", "Bonus Exp to Employee", 2310),
  C("EmployeeReferralRatePerHr", "Em Referral/Hr", 1980), C("ReferrerEmployee", "Referrer Employee", 1440),
  C("", "", 150), C("PullDownReferralAgency", "Referral Agency", 2115), C("", "", 150),
  C("AgencyReferralRatePerHr", "Agency Referral Rate Per Hr", 2955), C("", "", 150),
  C("JobApplicationStatusDesc", "J App", 630), C("ExpenseType", "Per Diem", 1440),
  C("HealthInsuranceDesc", "Health", 630), C("CoExpParkingPerHr", "Parking Per Hr", 1440),
  C("CoExpSpare1PerHr", "Spare 1 Per Hr", 1440), C("CoExpSpare2PerHr", "Spare 2 Per Hr", 1440),
];

export const VIEW_HOURS2: ColSpec[] = [
  C("Job", "Job", 825), C("TextVerified", "TV", 405), C("Spare20", "Info", 255), C("Semus", "S", 315),
  C("PayrollCoOnSiteInitials", "Payroll Co", 750), C("SmartPhone", "S P", 510), C("EmFirstName", "First", 750),
  C("EmMiddle", "MI", 540), C("EmLastName", "Last", 945), C("EmMobilePhone", "Cell #", 1440),
  C("GradeChange", "Grade Change", 390), C("SiteState", "WCC State", 450), C("WCCDesc", "WCC", 780),
  C("", "", 150),
  C("SatHours", "Sat", 750), C("SunHours", "Sun", 750), C("MonHours", "Mon", 750), C("TueHours", "Tue", 750),
  C("WedHours", "Wed", 750), C("ThuHours", "Thu", 750), C("FriHours", "Fri", 750), C("", "", 150),
  C("TotalHours", "TH", 660), C("RegularHours", "RH", 675), C("OvertimeHours", "OT", 660), C("", "", 390),
  C("SendAutoText", "Send Auto Text", 420), C("", "", 390), C("ActionSelect", "Select", 990),
  C("HLinkTimesheet", "HL", 645), C("", "", 390), C("HLinkTimesheetCV", "HL CV", 945), C("", "", 390),
  C("AutoTextUserName1", "Hrs AutoText User", 1515), C("AutoTextTimestamp1", "Hrs AutoText Timestamp", 1440),
  C("AutoTextUserName2", "HL AutoText User", 1440), C("AutoTextTimestamp2", "HL AutoText Timestamp", 1440),
  C("HoursNote", "Hours Note", 3270), C("CoExpParkingPerHr", "Parking Per Hr", 1440),
];

export const VIEWS: Record<string, { name: string; cols: ColSpec[] }> = {
  "1": { name: "01 Tracking", cols: VIEW_TRACKING },
  "2": { name: "02 Hours", cols: VIEW_HOURS },
  "3": { name: "03 Benefits", cols: VIEW_BENEFITS },
  "5": { name: "05 Hours 2", cols: VIEW_HOURS2 },
};
