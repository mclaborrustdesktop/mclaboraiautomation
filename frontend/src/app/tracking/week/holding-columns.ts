// Generated from the office frmTrackingEditHolding (SaveAsText): each datasheet column's ControlSource ->
// its Access control, Format, DecimalPlaces, Locked, TextAlign and value list. Regenerate, don't hand-edit.
export type HCol = { ctl: string; fmt?: string; dp?: string; locked?: boolean; type: string; ta?: string; rs?: string };
export const HOLDING_COLS: Record<string, HCol> = {
"SiteState": {
"ctl": "txtSiteState",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"EmLastName": {
"ctl": "txtEmLastName",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"EmFirstName": {
"ctl": "txtEmFirstName",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"PayRate": {
"ctl": "txtPayRate",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"OvertimeHours": {
"ctl": "txtOvertimeHours",
"fmt": "General Number",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"BillRate": {
"ctl": "txtBillRate",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"AgencyReferralRatePerHr": {
"ctl": "txtAgencyReferralRatePerHr",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"CoExpHealthInsPerHr": {
"ctl": "txtCoExpHealthInsPerHr",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"WCCDesc": {
"ctl": "txtWCCDesc",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"EmMobilePhone": {
"ctl": "txtCell #",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"Job": {
"ctl": "txtJob",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"Semus": {
"ctl": "cboSemus",
"type": "ComboBox",
"ta": "2",
"rs": "X;Y"
},
"JobApplicationStatusDesc": {
"ctl": "txtJobApplicationStatusDesc",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"DirVerified": {
"ctl": "cboDirVerified",
"type": "ComboBox",
"ta": "2",
"rs": "0;\"\";-1;\"X\""
},
"EmployeeNotesHistory": {
"ctl": "txtEmployeeNotesHistory",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"AssignmentUserName": {
"ctl": "txtAssignmentUserName",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"AssignmentTimestamp": {
"ctl": "txtAssignmentTimestamp",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"CalcProfitMargin": {
"ctl": "txtCalcProfitMargin",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"DirectionsSentEmailText": {
"ctl": "txtDirectionsSentEmailText",
"fmt": "Yes/No",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"SmartPhone": {
"ctl": "txtSmartPhone",
"fmt": "Yes/No",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"Grade": {
"ctl": "txtGrade",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"SatHours": {
"ctl": "txtSatHours",
"fmt": "General Number",
"type": "TextBox",
"ta": "2"
},
"SunHours": {
"ctl": "txtSunHours",
"fmt": "General Number",
"type": "TextBox",
"ta": "2"
},
"MonHours": {
"ctl": "txtMonHours",
"fmt": "General Number",
"type": "TextBox",
"ta": "2"
},
"TueHours": {
"ctl": "txtTueHours",
"fmt": "General Number",
"type": "TextBox",
"ta": "2"
},
"WedHours": {
"ctl": "txtWedHours",
"fmt": "General Number",
"type": "TextBox",
"ta": "2"
},
"ThuHours": {
"ctl": "txtThuHours",
"fmt": "General Number",
"type": "TextBox",
"ta": "2"
},
"FriHours": {
"ctl": "txtFriHours",
"fmt": "General Number",
"type": "TextBox",
"ta": "2"
},
"SatStatusFlagID": {
"ctl": "cboSatStatusFlagID",
"type": "ComboBox",
"ta": "2"
},
"SunStatusFlagID": {
"ctl": "cboSunStatusFlagID",
"type": "ComboBox",
"ta": "2"
},
"MonStatusFlagID": {
"ctl": "cboMonStatusFlagID",
"type": "ComboBox",
"ta": "2"
},
"TueStatusFlagID": {
"ctl": "cboTueStatusFlagID",
"type": "ComboBox",
"ta": "2"
},
"WedStatusFlagID": {
"ctl": "cboWedStatusFlagID",
"type": "ComboBox",
"ta": "2"
},
"ThuStatusFlagID": {
"ctl": "cboThuStatusFlagID",
"type": "ComboBox",
"ta": "2"
},
"FriStatusFlagID": {
"ctl": "cboFriStatusFlagID",
"type": "ComboBox",
"ta": "2"
},
"TotalHours": {
"ctl": "txtTotalHours",
"fmt": "General Number",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"RegularHours": {
"ctl": "txtRegularHours",
"fmt": "General Number",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"OTPayRate": {
"ctl": "txtOTPayRate",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"WccCode": {
"ctl": "txtWccCode",
"fmt": "Fixed",
"dp": "2",
"locked": true,
"type": "TextBox",
"ta": "3"
},
"WccTracking": {
"ctl": "txtWccTracking",
"fmt": "Fixed",
"dp": "2",
"locked": true,
"type": "TextBox",
"ta": "3"
},
"CostPerHrWithOhWccCode": {
"ctl": "txtCostPerHrWithOhWccCode",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"CostPerHrWithOhWccTracking": {
"ctl": "txtCostPerHrWithOhWccTracking",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"TotalPayrollWccCode": {
"ctl": "txtTotalPayrollWccCode",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"TotalPayrollWccTracking": {
"ctl": "txtTotalPayrollWccTracking",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"BillRateOT": {
"ctl": "txtBillRateOT",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"InvoiceAmount": {
"ctl": "txtInvoiceAmount",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"EmployeeReferralRatePerHr": {
"ctl": "txtEmployeeReferralRatePerHr",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"AccumulatedReferral": {
"ctl": "txtAccumulatedReferral",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"CoExpTravelPerHr": {
"ctl": "txtCoExpTravelPerHr",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"CoExpHolidaysPerHr": {
"ctl": "txtCoExpHolidaysPerHr",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"CoExpVacationPerHr": {
"ctl": "txtCoExpVacationPerHr",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"SickTime": {
"ctl": "txtSickTime",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"TotalBenAndReferralPerHr": {
"ctl": "txtTotalBenAndReferralPerHr",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"TotalBenPerHr": {
"ctl": "txtTotalBenPerHr",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"TotalBenCostsPerWeek": {
"ctl": "txtTotalBenCostsPerWeek",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"TotalReferralCostPaidToAgent": {
"ctl": "txtTotalReferralCostPaidToAgent",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax": {
"ctl": "txtCoExpTravelPerHrXworkHoursPaidToEmployeeNoTax",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"TotalReferralAndBenCostPerWeek": {
"ctl": "txtTotalReferralAndBenCostPerWeek",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"WccCodeProfit": {
"ctl": "txtWccCodeProfit",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"WccTrackingProfit": {
"ctl": "txtWccTrackingProfit",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"TrackMarginCostPerHr": {
"ctl": "txtTrackMarginCostPerHr",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"TrackMargin": {
"ctl": "txtTrackMargin",
"fmt": "Fixed",
"dp": "2",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"WccCode_WccTracking": {
"ctl": "txtWccCode_WccTracking",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"EmCity": {
"ctl": "txtEmCity",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"OSHA10StatusDesc": {
"ctl": "txtOSHA10StatusDesc",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"HealthInsuranceDesc": {
"ctl": "txtHealthInsuranceDesc",
"locked": true,
"type": "TextBox"
},
"GradeChange": {
"ctl": "txtGradeChange",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"ActionSelect": {
"ctl": "txtActionSelect",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"DirectionsSentTextText": {
"ctl": "DirectionsSentTextText",
"fmt": "Yes/No",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"OCIPJobText": {
"ctl": "txtOCIPJobText",
"fmt": "Yes/No",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"RateJobText": {
"ctl": "txtRateJobText",
"fmt": "Yes/No",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"ShiftDifferentialText": {
"ctl": "txtShiftDifferentialText",
"fmt": "Yes/No",
"locked": true,
"type": "TextBox"
},
"EmReferralRatePerHrXWorkHoursPaidToReferrerEmployeeNoTax": {
"ctl": "txtEmReferralRatePerHrXWorkHoursPaidToReferrerEmployeeNoTax",
"fmt": "$#,##0.00;($#,##0.00)",
"type": "TextBox",
"ta": "2"
},
"ReferrerEmployee": {
"ctl": "txtReferrerEmployee",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"PullDownReferralAgency": {
"ctl": "txtPullDownReferralAgency",
"type": "TextBox",
"ta": "2"
},
"EmGrossPayroll": {
"ctl": "txtEmGrossPayroll",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"EmMiddle": {
"ctl": "txtEmMiddle",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"HLinkTimesheet": {
"ctl": "txtHLinkTimesheet",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"HLinkTimesheetColor": {
"ctl": "txtHLinkTimesheetColor",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"HoursNote": {
"ctl": "txtHoursNote",
"type": "TextBox",
"ta": "1"
},
"FaceMeetingText": {
"ctl": "txtFaceMeetingText",
"fmt": "Yes/No",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"PayrollInfoSentText": {
"ctl": "txtPayrollInfoSentText",
"fmt": "Yes/No",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"AccumulatedReferralStartDate": {
"ctl": "txtAccumulatedReferralStartDate",
"fmt": "Short Date",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"AccumulatedReferralEmployeeName": {
"ctl": "txtAccumulatedReferralEmployeeName",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"VerifySentUserName": {
"ctl": "txtVerifySentUserName",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"VerifySentTimestamp": {
"ctl": "txtVerifySentTimestamp",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"Spare1": {
"ctl": "txtSpare1",
"type": "TextBox",
"ta": "2"
},
"Spare2": {
"ctl": "txtSpare2",
"type": "TextBox",
"ta": "2"
},
"Spare3": {
"ctl": "txtSpare3",
"type": "TextBox",
"ta": "2"
},
"Spare4": {
"ctl": "txtSpare4",
"type": "TextBox",
"ta": "2"
},
"Spare5": {
"ctl": "txtSpare5",
"type": "TextBox",
"ta": "2"
},
"Spare6": {
"ctl": "txtSpare6",
"type": "TextBox",
"ta": "2"
},
"Spare7": {
"ctl": "txtSpare7",
"type": "TextBox",
"ta": "2"
},
"Spare8": {
"ctl": "txtSpare8",
"type": "TextBox",
"ta": "2"
},
"Spare9": {
"ctl": "txtSpare9",
"type": "TextBox",
"ta": "2"
},
"Spare10": {
"ctl": "txtSpare10",
"type": "TextBox",
"ta": "2"
},
"Spare11": {
"ctl": "txtSpare11",
"type": "TextBox",
"ta": "2"
},
"Spare12": {
"ctl": "txtSpare12",
"type": "TextBox",
"ta": "2"
},
"Spare13": {
"ctl": "txtSpare13",
"type": "TextBox",
"ta": "2"
},
"Spare14": {
"ctl": "txtSpare14",
"type": "TextBox",
"ta": "2"
},
"Spare15": {
"ctl": "txtSpare15",
"type": "TextBox",
"ta": "2"
},
"Spare16": {
"ctl": "txtSpare16",
"type": "TextBox",
"ta": "2"
},
"Spare17": {
"ctl": "txtSpare17",
"type": "TextBox",
"ta": "2"
},
"Spare18": {
"ctl": "txtSpare18",
"type": "TextBox",
"ta": "2"
},
"Spare19": {
"ctl": "txtSpare19",
"type": "TextBox",
"ta": "2"
},
"Spare20": {
"ctl": "txtSpare20",
"type": "TextBox",
"ta": "2"
},
"TimeTextSummary": {
"ctl": "txtTimeTextSummary",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"TimeTextUserDate": {
"ctl": "txtTimeTextUserDate",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"TextVerified": {
"ctl": "txtTextVerified",
"fmt": "Yes/No",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"HLinkTimesheetCV": {
"ctl": "txtHLinkTimesheetCV",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"HLinkTimesheetColorCV": {
"ctl": "txtHLinkTimesheetColorCV",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"AutoTextUserName1": {
"ctl": "txtAutoTextUserName1",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"AutoTextTimestamp1": {
"ctl": "txtAutoTextTimestamp1",
"fmt": "ddd hh:nn AM/PM",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"AutoTextUserName2": {
"ctl": "txtAutoTextUserName2",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"AutoTextTimestamp2": {
"ctl": "txtAutoTextTimestamp2",
"fmt": "ddd hh:nn AM/PM",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"SendAutoText": {
"ctl": "txtSendAutoText",
"type": "TextBox",
"ta": "2"
},
"PayrollChangeColor": {
"ctl": "txtPayrollChangeColor",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"ProjectID": {
"ctl": "txtProjectID",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"PayrollCoOnSiteInitials": {
"ctl": "txtPayrollCoOnSiteInitials",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"PayrollCoOnSiteColorID": {
"ctl": "txtPayrollCoOnSiteColorID",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"ExpenseType": {
"ctl": "txtExpenseType",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"CoExpSchoolingPerHr": {
"ctl": "txtCoExpSchoolingPerHr",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"CoExpToolsPerHr": {
"ctl": "txtCoExpToolsPerHr",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"CoExpSpare1PerHr": {
"ctl": "txtCoExpSpare1PerHr",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"CoExpSpare2PerHr": {
"ctl": "txtCoExpSpare2PerHr",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"CoExpParkingPerHr": {
"ctl": "txtCoExpParkingPerHr",
"fmt": "$#,##0.00;($#,##0.00)",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"EmployeeNotesCount": {
"ctl": "txtEmployeeNotesCount",
"locked": true,
"type": "TextBox",
"ta": "2"
},
"S2NotesHistory": {
"ctl": "txtS2NotesHistory",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"S2IDUserName": {
"ctl": "txtS2IDUserName",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"S2IDTimestamp": {
"ctl": "txtS2IDTimestamp",
"fmt": "Short Date",
"locked": true,
"type": "TextBox",
"ta": "1"
},
"S2ID": {
"ctl": "cboS2ID",
"type": "ComboBox",
"ta": "1"
}
};
