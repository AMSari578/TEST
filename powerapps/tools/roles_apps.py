#!/usr/bin/env python3
"""
Create the six WBL security roles (docs/02-security.md) and one model-driven app per
role, each showing only that role's pages, then link every app to its role.

  DATAVERSE_TOKEN=... python3 roles_apps.py --env https://<org>.crm4.dynamics.com

Idempotent: roles and apps that already exist (by name) are updated, not duplicated.
Users also need the built-in "Basic User" role to open any app.
"""
from __future__ import annotations

import argparse
import os
import sys
from xml.sax.saxutils import quoteattr

import requests

SOLUTION = "WBLTrainingManagement"
DEFAULT_ICON = "953b9fac-1e5e-e611-80d6-00155ded156f"  # standard model-driven app icon web resource

CONFIG = ["department", "track", "trainingcalendar", "skill", "skillleveldescriptor", "roleprofileitem", "uistring"]
ALL = CONFIG + ["rubric", "flagrule", "riskrule", "engineer", "project", "projectassignment", "sprint", "worklog",
                "workactivity", "flag", "flagdecision", "session", "attendance", "assessment",
                "competencyapproval", "certificate", "toolkititem", "risksnapshot"]

# rights: C R W D A(append) T(append to); depth: U = user (Basic), O = organization (Global)
def grant(tables, rights, depth):
    return {t: (rights, depth) for t in tables}

ROLES = {
    "WBL Engineer": {
        **grant(CONFIG + ["session", "project", "sprint"], "RT", "O"),
        **grant(["engineer", "projectassignment", "workactivity", "attendance", "assessment",
                 "competencyapproval", "certificate"], "RT", "U"),
        "worklog": ("CRWA", "U"),
    },
    "WBL Supervisor": {
        **grant(CONFIG + ["rubric", "flagrule", "riskrule"], "RT", "O"),
        **grant(["project", "sprint"], "CRWAT", "O"),
        **grant(["engineer"], "RWAT", "U"),
        **grant(["projectassignment"], "CRWAT", "U"),
        **grant(["worklog", "workactivity", "attendance", "competencyapproval", "certificate", "risksnapshot"], "R", "U"),
        "flag": ("RWAT", "U"), "flagdecision": ("CRA", "U"), "assessment": ("CRWA", "U"),
        "session": ("R", "O"),
    },
    "WBL Instructor": {
        **grant(CONFIG + ["rubric", "toolkititem"], "RT", "O"),
        "session": ("RWAT", "O"),
        "engineer": ("RT", "U"), "attendance": ("RWA", "U"), "assessment": ("CRWA", "U"),
    },
    "WBL SME": {
        **grant(["skill", "skillleveldescriptor", "roleprofileitem", "rubric", "flagrule", "riskrule"], "CRWDAT", "O"),
        **grant(["department", "track", "trainingcalendar", "uistring", "project", "sprint", "session", "attendance",
                 "assessment", "flag", "flagdecision", "workactivity", "risksnapshot", "certificate"], "RT", "O"),
        "engineer": ("RT", "O"), "competencyapproval": ("CRWA", "O"),
    },
    "WBL Management": {
        **grant(ALL, "RT", "O"),
        **grant(["session", "trainingcalendar", "toolkititem"], "CRWDAT", "O"),
        "certificate": ("CRWAT", "O"), "riskrule": ("RWT", "O"),
    },
    "WBL Administrator": grant(ALL, "CRWDAT", "O"),
}

# Pages per role app: (group title, [(table, page title)])
APPS = {
    "WBL Engineer": ("WBL Engineer - المهندس", [
        ("ملفي · My record", [("engineer", "ملفي · My record"), ("projectassignment", "مشاريعي · My projects")]),
        ("عملي · My work", [("worklog", "سجلات عملي · Work logs"), ("workactivity", "نشاطي من الأدوات · Activity")]),
        ("تقدّمي · My progress", [("competencyapproval", "مستوياتي · My levels"), ("assessment", "تقييماتي · Assessments")]),
        ("التدريب · Learning", [("session", "الجلسات · Sessions"), ("attendance", "حضوري · Attendance"),
                                ("certificate", "شهاداتي · Certificates")]),
    ]),
    "WBL Supervisor": ("WBL Supervisor - المشرف", [
        ("التنبيهات · Flags", [("flag", "صندوق التنبيهات · Flags"), ("flagdecision", "سجل القرارات · Decisions")]),
        ("مهندسيّ · My engineers", [("engineer", "مهندسيّ · Engineers"), ("competencyapproval", "المستويات · Levels"),
                                    ("risksnapshot", "سجل المخاطر · Risk history")]),
        ("العمل · Work", [("worklog", "سجلات العمل · Work logs"), ("workactivity", "النشاط · Activity"),
                          ("project", "المشاريع · Projects"), ("sprint", "السبرنتات · Sprints")]),
        ("التقييم · Assessment", [("assessment", "تقييم سير العمل الكامل · Full workflow"), ("rubric", "المعايير · Rubrics")]),
    ]),
    "WBL Instructor": ("WBL Instructor - المدرب", [
        ("جلساتي · My sessions", [("session", "الجلسات · Sessions"), ("attendance", "الحضور والنتائج · Attendance"),
                                  ("toolkititem", "أدوات الجلسة · Toolkit")]),
        ("التقييم · Assessment", [("assessment", "نتائج التقييم · Results"), ("rubric", "المعايير · Rubrics")]),
    ]),
    "WBL SME": ("WBL SME - الخبير", [
        ("معيار NTG · NTG Standard", [("skill", "المهارات · Skills"), ("skillleveldescriptor", "أوصاف المستويات · Level descriptors"),
                                      ("roleprofileitem", "المستويات المستهدفة · Target levels"), ("rubric", "المعايير · Rubrics")]),
        ("الاعتماد · Approval", [("competencyapproval", "اعتماد الكفاءة · Competency approval"),
                                ("assessment", "الأدلة · Evidence"), ("engineer", "المهندسون · Engineers")]),
        ("القواعد · Rules", [("flagrule", "قواعد التنبيه · Flag rules"), ("riskrule", "قواعد المخاطر · Risk rules")]),
    ]),
    "WBL Management": ("WBL Management - الإدارة", [
        ("المتابعة · Monitoring", [("engineer", "المهندسون · Engineers"), ("flag", "التنبيهات · Flags"),
                                  ("risksnapshot", "سجل المخاطر · Risk history"), ("competencyapproval", "المستويات · Levels")]),
        ("التدريب · Training", [("trainingcalendar", "التقويم السنوي · Calendar"), ("session", "الجلسات · Sessions"),
                                ("attendance", "الحضور · Attendance"), ("toolkititem", "أدوات التدريب · Toolkit"),
                                ("certificate", "الشهادات · Certificates")]),
        ("الإعدادات · Settings", [("riskrule", "قواعد المخاطر · Risk rules"), ("project", "المشاريع · Projects")]),
    ]),
}

DEPTH = {"U": "Basic", "O": "Global"}
PRV = {"C": "prvCreate", "R": "prvRead", "W": "prvWrite", "D": "prvDelete", "A": "prvAppend", "T": "prvAppendTo"}


class DV:
    def __init__(self, env: str, token: str):
        self.base = env.rstrip("/") + "/api/data/v9.2/"
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json",
                               "Content-Type": "application/json; charset=utf-8", "OData-Version": "4.0",
                               "OData-MaxVersion": "4.0", "MSCRM.SolutionUniqueName": SOLUTION})

    def req(self, method: str, path: str, body=None, ok=(200, 201, 204)):
        r = self.s.request(method, self.base + path, json=body)
        if r.status_code not in ok:
            raise RuntimeError(f"{method} {path}: HTTP {r.status_code} {r.text[:700]}")
        return r

    def get(self, path: str) -> dict:
        return self.req("GET", path).json()

    def create(self, path: str, body: dict) -> str:
        r = self.req("POST", path, body)
        return r.headers["OData-EntityId"].rsplit("(", 1)[1].rstrip(")")


def sitemap_xml(app_title: str, groups) -> str:
    def t(s):
        return f'<Titles><Title LCID="1033" Title={quoteattr(s)} /></Titles>'
    out = ['<SiteMap IntroducedVersion="7.0.0.0">',
           f'<Area Id="area_wbl" ShowGroups="true">{t(app_title)}']
    for gi, (gtitle, pages) in enumerate(groups):
        out.append(f'<Group Id="grp_{gi}" IsProfile="false">{t(gtitle)}')
        for table, ptitle in pages:
            out.append(f'<SubArea Id="sub_{gi}_{table}" Entity="wbl_{table}">{t(ptitle)}</SubArea>')
        out.append("</Group>")
    out.append("</Area></SiteMap>")
    return "".join(out)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--env", required=True)
    a = p.parse_args()
    dv = DV(a.env, os.environ.get("DATAVERSE_TOKEN") or sys.exit("Set DATAVERSE_TOKEN"))

    bu = dv.get("businessunits?$select=businessunitid&$filter=_parentbusinessunitid_value eq null")["value"][0]["businessunitid"]
    privs = {}
    for x in dv.get("privileges?$select=privilegeid,name&$filter=contains(name,'wbl_')")["value"]:
        privs[x["name"].lower()] = x["privilegeid"]

    role_ids = {}
    for role, rights in ROLES.items():
        found = dv.get(f"roles?$select=roleid&$filter=name eq '{role}' and _businessunitid_value eq {bu}")["value"]
        rid = found[0]["roleid"] if found else dv.create("roles", {"name": role, "businessunitid@odata.bind": f"/businessunits({bu})"})
        role_ids[role] = rid
        grants = []
        for table, (letters, depth) in rights.items():
            for ch in letters:
                key = f"{PRV[ch]}wbl_{table}".lower()
                if key not in privs:
                    raise RuntimeError(f"privilege {key} not found")
                grants.append({"PrivilegeId": privs[key], "Depth": DEPTH[depth], "BusinessUnitId": bu})
        dv.req("POST", f"roles({rid})/Microsoft.Dynamics.CRM.AddPrivilegesRole", {"Privileges": grants})
        print(f"role     {role}: {len(grants)} privileges")

    meta = {}
    for t in ALL:
        meta[t] = dv.get(f"EntityDefinitions(LogicalName='wbl_{t}')?$select=MetadataId")["MetadataId"]

    for role, (title, groups) in APPS.items():
        unique = "wbl_" + role.split()[-1].lower() + "app"
        found = dv.get(f"appmodules?$select=appmoduleid&$filter=uniquename eq '{unique}'")["value"]
        if found:
            app_id = found[0]["appmoduleid"]
        else:
            app_id = dv.create("appmodules", {"name": title, "uniquename": unique, "webresourceid": DEFAULT_ICON,
                                              "description": f"WBL Training Management - pages for the {role} role",
                                              "clienttype": 4, "navigationtype": 0})
        xml = sitemap_xml(title, groups)
        sm = dv.get(f"sitemaps?$select=sitemapid&$filter=sitemapnameunique eq '{unique}'")["value"]
        if sm:
            sm_id = sm[0]["sitemapid"]
            dv.req("PATCH", f"sitemaps({sm_id})", {"sitemapxml": xml})
        else:
            sm_id = dv.create("sitemaps", {"sitemapname": title, "sitemapnameunique": unique, "sitemapxml": xml,
                                           "isappaware": True})
        tables = sorted({tbl for _, pages in groups for tbl, _ in pages})
        comps = [{"@odata.type": "Microsoft.Dynamics.CRM.sitemap", "sitemapid": sm_id}]
        comps += [{"@odata.type": "Microsoft.Dynamics.CRM.entity", "entityid": meta[t]} for t in tables]
        dv.req("POST", "AddAppComponents", {"AppId": app_id, "Components": comps})
        dv.req("POST", f"appmodules({app_id})/appmoduleroles_association/$ref",
               {"@odata.id": f"{dv.base}roles({role_ids[role]})"}, ok=(200, 204, 412))
        issues = dv.get(f"ValidateApp(AppModuleId={app_id})")["AppValidationResponse"]
        bad = [i for i in issues.get("ValidationIssueList", []) if i.get("ErrorType") == "Error"]
        dv.req("POST", "PublishXml", {"ParameterXml":
               f"<importexportxml><appmodules><appmodule>{app_id}</appmodule></appmodules></importexportxml>"})
        print(f"app      {title}: {len(tables)} tables" + (f"  (validation errors: {[i.get('Message') for i in bad]})" if bad else ""))
    print("Done.")


if __name__ == "__main__":
    main()
