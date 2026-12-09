"""Every tool of Site Doctor, given the doctor they work on."""

from typing import List

from kit import Tool

from .audits import GetAudit, ListAudits, StartAudit
from .issues import CheckPage, ListIssues
from .reports import CompareAudits, ExportReport
from .watching import GetStatus, UnwatchSite, WatchSite


def all_tools(doctor) -> List[Tool]:
    return [StartAudit(doctor), GetAudit(doctor), ListIssues(doctor), CheckPage(doctor), CompareAudits(doctor),
            ExportReport(doctor), ListAudits(doctor), WatchSite(doctor), UnwatchSite(doctor), GetStatus(doctor)]
