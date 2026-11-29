#!/usr/bin/env python3
"""
Load clearly-marked SAMPLE data into a WBL Dataverse environment so the apps can be
tried before real data exists: projects, sprints, engineers, flags, sessions,
attendance, assessments, competency approvals, risk history and toolkit items.

All engineers, e-mails and results are fictitious. Every sample row's name starts with
"[Sample]" where the table has free text, so it can be found and deleted later:

  python3 sample_data.py --env https://<org>.crm4.dynamics.com            # load
  python3 sample_data.py --env https://<org>.crm4.dynamics.com --delete   # remove

Needs DATAVERSE_TOKEN (see dataverse_schema.py). Run `dataverse_schema.py seed` first.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import random
import sys

import requests

TAG = "[Sample] "
random.seed(42)

# Tables written by this script, children first (delete order).
SAMPLE_TABLES = [
    "wbl_flagdecision", "wbl_flag", "wbl_workactivity", "wbl_worklog", "wbl_risksnapshot",
    "wbl_competencyapproval", "wbl_assessment", "wbl_attendance", "wbl_toolkititem",
    "wbl_session", "wbl_rubric", "wbl_sprint", "wbl_projectassignment", "wbl_engineer",
    "wbl_project", "wbl_trainingcalendar",
]


class DV:
    def __init__(self, env: str, token: str):
        self.base = env.rstrip("/") + "/api/data/v9.2/"
        self.s = requests.Session()
        self.s.headers.update({
            "Authorization": f"Bearer {token}", "Accept": "application/json",
            "Content-Type": "application/json; charset=utf-8",
            "OData-MaxVersion": "4.0", "OData-Version": "4.0",
            "Prefer": "return=representation",
        })
        self._sets: dict[str, str] = {}
        self._opts: dict[str, dict[str, int]] = {}

    def get(self, path: str) -> dict:
        r = self.s.get(self.base + path)
        r.raise_for_status()
        return r.json()

    def set_name(self, table: str) -> str:
        if table not in self._sets:
            self._sets[table] = self.get(f"EntityDefinitions(LogicalName='{table}')?$select=EntitySetName")["EntitySetName"]
        return self._sets[table]

    def opt(self, choice: str, label: str) -> int:
        if choice not in self._opts:
            meta = self.get(f"GlobalOptionSetDefinitions(Name='{choice}')")
            self._opts[choice] = {o["Label"]["LocalizedLabels"][0]["Label"]: o["Value"] for o in meta["Options"]}
        return self._opts[choice][label]

    def create(self, table: str, body: dict) -> str:
        r = self.s.post(self.base + self.set_name(table), json=body)
        if r.status_code >= 400:
            raise RuntimeError(f"{table}: HTTP {r.status_code} {r.text[:600]}")
        return r.json()[f"{table}id"]

    def find(self, table: str, name: str) -> str:
        safe = name.replace("'", "''")
        v = self.get(f"{self.set_name(table)}?$select={table}id&$filter=wbl_name eq '{safe}'")["value"]
        if not v:
            raise RuntimeError(f"{table} '{name}' not found - run dataverse_schema.py seed first")
        return v[0][f"{table}id"]

    def bind(self, table: str, rid: str) -> str:
        return f"/{self.set_name(table)}({rid})"

    def delete_samples(self) -> None:
        for t in SAMPLE_TABLES:
            es = self.set_name(t)
            while True:
                rows = self.get(f"{es}?$select={t}id&$filter=startswith(wbl_name,'[Sample]')&$top=200")["value"]
                if not rows:
                    break
                for row in rows:
                    self.s.delete(self.base + f"{es}({row[t + 'id']})").raise_for_status()
                print(f"deleted {len(rows)} from {t}")


ENGINEERS = [
    # name, track, risk, attendance, punctuality, score
    ("Sara Alqahtani", "QA", "On track", 97, 90, 88), ("Abdullah Alharbi", "QA", "On track", 100, 89, 87),
    ("Reem Alzahrani", "QA", "On track", 95, 93, 91), ("Mohammed Alghamdi", "QA", "On track", 93, 95, 79),
    ("Lama Alenazi", "QA", "At risk", 84, 78, 68), ("Turki Almutairi", "QA", "On track", 98, 92, 84),
    ("Haya Alsubaie", "QA", "High risk", 70, 66, 58), ("Yousef Alshammari", "QA", "On track", 94, 96, 86),
    ("Joud Alrasheed", "QA", "At risk", 86, 80, 71), ("Faisal Albuqami", "QA", "On track", 99, 91, 90),
    ("Asma Alomari", "QA", "On track", 92, 88, 82),
    ("Nawaf Aljuhani", "AI", "On track", 96, 94, 85), ("Dana Almalki", "AI", "At risk", 82, 75, 66),
    ("Sultan Alkhalidi", "AI", "On track", 95, 89, 89), ("Rahaf Alqarni", "AI", "On track", 97, 99, 92),
    ("Majed Alyami", "AI", "High risk", 66, 62, 55), ("Shahad Alhamdan", "AI", "On track", 93, 90, 81),
]
TRACK = {"QA": "Quality Assurance", "AI": "Artificial Intelligence"}
PROJECTS = [
    ("Simulated - Banking App QA", "Simulated", "QA", "TestFlair", True,
     "1. Each test case has a short description.\n2. Automated tests pass in CI.\n3. Bugs are logged with steps to reproduce.\n4. Test report attached to the sprint."),
    ("Client Mobile App Testing", "Real", "QA", "TestFlair", True,
     "1. Regression suite updated.\n2. Each defect triaged within 1 day.\n3. Test evidence uploaded."),
    ("Simulated - Customer Churn Model", "Simulated", "AI", "Git", True,
     "1. Notebook runs end to end.\n2. Data sources documented.\n3. Model metrics reported on a hold-out set.\n4. README explains how to retrain."),
    ("Client Document AI Pilot", "Real", "AI", "None (manual logs)", False,
     "1. Extraction accuracy reported per field.\n2. No client data leaves NTG.\n3. Weekly summary written."),
]
SESSIONS = [  # title, type, track, days from today, attendance %, avg score
    ("Test automation basics", "Track Training", "QA", -70, 96, 84),
    ("Professional communication", "General Skills", None, -63, 91, 88),
    ("Performance and load testing", "Track Training", "QA", -49, 82, 66),
    ("Introduction to machine learning", "Track Training", "AI", -42, 94, 79),
    ("Problem solving and decision making", "General Skills", None, -35, 76, 81),
    ("Data engineering for models", "Track Training", "AI", -21, 88, 63),
    ("TestFlair in practice", "Track Training", "QA", -14, 97, 86),
    ("Security, privacy and ethics", "General Skills", None, -7, 85, 90),
    ("QA final assessment", "Final Assessment", "QA", 10, None, None),
    ("AI final assessment", "Final Assessment", "AI", 12, None, None),
]
FLAG_TYPES = [  # title, rule name (None = AI), weight
    ("Late commit", "Late commit", 14), ("No activity for 3 working days", "Inactivity", 9),
    ("Repeated failed builds", "Failed builds", 6), ("Failed test runs", "Failed tests (TestFlair)", 10),
    ("No work log for 2 days", "Missing work log", 4),
    ("Test cases without descriptions", None, 12), ("Missing documentation required by DoD", None, 11),
]
DISMISS_REASONS = ["Approved leave", "Build broke because of a shared pipeline issue", "Task due date was moved"]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--env", required=True)
    p.add_argument("--delete", action="store_true", help="remove all [Sample] rows instead of loading")
    a = p.parse_args()
    token = os.environ.get("DATAVERSE_TOKEN") or sys.exit("Set DATAVERSE_TOKEN")
    dv = DV(a.env, token)
    if a.delete:
        dv.delete_samples()
        return

    me = dv.get("WhoAmI")["UserId"]
    me_bind = dv.bind("systemuser", me) if False else f"/systemusers({me})"
    today = dt.datetime.now(dt.timezone.utc).replace(hour=9, minute=0, second=0, microsecond=0)
    iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")
    day = lambda d: d.strftime("%Y-%m-%d")

    tracks = {k: dv.find("wbl_track", v) for k, v in TRACK.items()}
    tracks["GEN"] = dv.find("wbl_track", "General Skills")
    dept = dv.find("wbl_department", "Nearshore")
    rules = {r: dv.find("wbl_flagrule", r) for _, r, _ in FLAG_TYPES if r}
    profile = dv.get("wbl_roleprofileitems?$select=wbl_targetlevel,_wbl_trackid_value,_wbl_skillid_value")["value"]

    # Calendars for the current year (the seeded 2027 ones stay for planning).
    cal = {}
    for k, tid in (("QA", tracks["QA"]), ("AI", tracks["AI"]), ("GEN", tracks["GEN"])):
        cal[k] = dv.create("wbl_trainingcalendar", {
            "wbl_name": f"{TAG}{k} {today.year}", "wbl_year": today.year, "wbl_ispublished": True,
            "wbl_TrackId@odata.bind": dv.bind("wbl_track", tid)})
    print("calendars")

    # Projects, three sprints each (the last one active).
    projects, sprints = {}, {}
    for name, ptype, tr, tool, permits, dod in PROJECTS:
        pid = dv.create("wbl_project", {
            "wbl_name": TAG + name, "wbl_projecttype": dv.opt("wbl_projecttype", ptype),
            "wbl_client": "NTG (internal)" if ptype == "Simulated" else "Sample client",
            "wbl_TrackId@odata.bind": dv.bind("wbl_track", tracks[tr]),
            "wbl_definitionofdone": dod, "wbl_toolintegration": dv.opt("wbl_toolintegration", tool),
            "wbl_clientpermitsdata": permits, "wbl_codestaysinntg": ptype == "Real",
            "wbl_startdate": day(today - dt.timedelta(days=42))})
        projects[name] = (pid, tr, ptype)
        sprints[name] = []
        for n in (1, 2, 3):
            start = today - dt.timedelta(days=42 - (n - 1) * 14)
            sid = dv.create("wbl_sprint", {
                "wbl_name": f"{TAG}{name.split(' - ')[-1]} - Sprint {n}", "wbl_sprintnumber": n,
                "wbl_ProjectId@odata.bind": dv.bind("wbl_project", pid),
                "wbl_startdate": day(start), "wbl_enddate": day(start + dt.timedelta(days=13)),
                "wbl_sprintstatus": dv.opt("wbl_sprintstatus", "Active" if n == 3 else "Closed")})
            sprints[name].append(sid)
    print("projects and sprints")

    # Rubrics for full workflow assessments.
    skills = {r["_wbl_skillid_value"] for r in profile}
    rubric = {}
    for tr, title in (("QA", "QA end-to-end test delivery"), ("AI", "AI model delivery")):
        rubric[tr] = dv.create("wbl_rubric", {
            "wbl_name": TAG + title, "wbl_TrackId@odata.bind": dv.bind("wbl_track", tracks[tr]),
            "wbl_criteria": "Planning (20)\nQuality of work (30)\nDocumentation against DoD (20)\nCommunication (15)\nUse of tools (15)",
            "wbl_maxscore": 100, "wbl_version": "0.1"})

    # Engineers. All supervised by the signed-in user so the supervisor views have data.
    engineers = []
    for i, (name, tr, risk, att, pun, score) in enumerate(ENGINEERS):
        eid = dv.create("wbl_engineer", {
            "wbl_name": TAG + name, "wbl_email": f"engineer{i + 1:02d}@example.com",
            "wbl_employeeno": f"NS-{1040 + i}",
            "wbl_SupervisorId@odata.bind": me_bind,
            "wbl_TrackId@odata.bind": dv.bind("wbl_track", tracks[tr]),
            "wbl_DepartmentId@odata.bind": dv.bind("wbl_department", dept),
            "wbl_CalendarId@odata.bind": dv.bind("wbl_trainingcalendar", cal[tr]),
            "wbl_startdate": day(today - dt.timedelta(days=80)),
            "wbl_ndasigned": True, "wbl_ndasignedon": day(today - dt.timedelta(days=85)),
            "wbl_securityapproved": True, "wbl_sourcecodeaccess": i % 4 != 0,
            "wbl_riskstatus": dv.opt("wbl_riskstatus", risk), "wbl_riskupdatedon": iso(today),
            "wbl_riskreason": {"On track": "", "At risk": "Attendance below 90% and 2 open flags",
                               "High risk": "Attendance below 75% and an escalated flag"}[risk]})
        engineers.append(dict(id=eid, name=name, tr=tr, risk=risk, att=att, pun=pun, score=score))
    print(f"{len(engineers)} engineers")

    # Assignments, work logs, activities.
    for e in engineers:
        for pname, (pid, tr, ptype) in projects.items():
            if tr != e["tr"]:
                continue
            dv.create("wbl_projectassignment", {
                "wbl_name": f"{TAG}{e['name']} - {pname}", "wbl_EngineerId@odata.bind": dv.bind("wbl_engineer", e["id"]),
                "wbl_ProjectId@odata.bind": dv.bind("wbl_project", pid),
                "wbl_role": "Tester" if tr == "QA" else "ML engineer", "wbl_fromdate": day(today - dt.timedelta(days=42))})
        manual = "Client Document AI Pilot" if e["tr"] == "AI" else None
        sprint = sprints[manual or ("Client Mobile App Testing" if e["tr"] == "QA" else "Simulated - Customer Churn Model")][2]
        for d in range(1, 4):
            dv.create("wbl_worklog", {
                "wbl_name": f"{TAG}{e['name']} - day {d}", "wbl_EngineerId@odata.bind": dv.bind("wbl_engineer", e["id"]),
                "wbl_SprintId@odata.bind": dv.bind("wbl_sprint", sprint),
                "wbl_logdate": day(today - dt.timedelta(days=d)), "wbl_hours": random.choice([6, 7, 8]),
                "wbl_summary": random.choice(["Wrote regression tests for login", "Triaged 5 bugs from TestFlair",
                                              "Cleaned training data and documented sources", "Pair-reviewed a test plan",
                                              "Tuned model features and logged metrics"]),
                "wbl_source": dv.opt("wbl_worksource", "Manual")})
        dv.create("wbl_workactivity", {
            "wbl_name": f"{TAG}Commit by {e['name']}", "wbl_EngineerId@odata.bind": dv.bind("wbl_engineer", e["id"]),
            "wbl_SprintId@odata.bind": dv.bind("wbl_sprint", sprint),
            "wbl_activitytype": dv.opt("wbl_activitytype", "Commit"), "wbl_occurredon": iso(today - dt.timedelta(days=1)),
            "wbl_duedate": iso(today - dt.timedelta(days=2)), "wbl_result": dv.opt("wbl_activityresult", "Not Applicable"),
            "wbl_url": "https://git.example.com/sample/commit/3f2a9c1", "wbl_externalid": f"sample-{e['id'][:8]}",
            "wbl_source": dv.opt("wbl_worksource", "TestFlair")})
    print("assignments, work logs, activities")

    # Flags with decisions.
    weights = [w for *_, w in FLAG_TYPES]
    n_flags = 0
    for e in engineers:
        k = {"On track": random.randint(1, 3), "At risk": random.randint(4, 6), "High risk": random.randint(6, 8)}[e["risk"]]
        proj = [n for n, (_, tr, _) in projects.items() if tr == e["tr"]]
        for _ in range(k):
            title, rule, _ = random.choices(FLAG_TYPES, weights)[0]
            pname = random.choice(proj)
            sn = random.choice([0, 1, 2, 2])
            if sn < 2:
                status = random.choices(["Resolved", "Dismissed", "Accepted"], [60, 25, 15])[0]
            else:
                status = random.choices(["New", "Accepted", "Escalated", "Resolved"],
                                        [50, 30, 10 if e["risk"] != "On track" else 0, 10])[0]
            detected = today - dt.timedelta(days=(2 - sn) * 14 + random.randint(0, 10))
            body = {
                "wbl_name": f"{TAG}{title} - {e['name']}", "wbl_EngineerId@odata.bind": dv.bind("wbl_engineer", e["id"]),
                "wbl_SprintId@odata.bind": dv.bind("wbl_sprint", sprints[pname][sn]),
                "wbl_flagsource": dv.opt("wbl_flagsource", "Rule check" if rule else "AI review"),
                "wbl_flagcategory": dv.opt("wbl_flagcategory", "Performance"),
                "wbl_severity": dv.opt("wbl_severity", random.choice(["Low", "Medium", "Medium", "High"])),
                "wbl_flagstatus": dv.opt("wbl_flagstatus", status), "wbl_detectedon": iso(detected),
                "wbl_evidenceurl": "https://git.example.com/sample/commit/3f2a9c1",
            }
            if rule:
                body["wbl_RuleId@odata.bind"] = dv.bind("wbl_flagrule", rules[rule])
                body["wbl_evidence"] = f"{title}: detected by the rule check on {detected:%d/%m/%Y}."
                body["wbl_reason"] = f"Rule '{rule}' threshold reached."
            else:
                body["wbl_doditem"] = "Each test case has a short description" if "test cases" in title else "Documentation required by the Definition of Done"
                body["wbl_evidence"] = "4 new items in the commit have no description (test_login_ok, test_login_locked, ...)."
                body["wbl_reason"] = "The commit does not meet this Definition of Done item."
            if status != "New":
                body["wbl_decisionreason"] = random.choice(DISMISS_REASONS) if status == "Dismissed" else "Discussed with the engineer"
                body["wbl_DecidedbyId@odata.bind"] = me_bind
                body["wbl_decidedon"] = iso(detected + dt.timedelta(days=1))
            fid = dv.create("wbl_flag", body)
            if status != "New":
                dv.create("wbl_flagdecision", {
                    "wbl_name": f"{TAG}{title} -> {status}", "wbl_FlagId@odata.bind": dv.bind("wbl_flag", fid),
                    "wbl_newstatus": dv.opt("wbl_flagstatus", status), "wbl_reason": body["wbl_decisionreason"],
                    "wbl_DecidedbyId@odata.bind": me_bind, "wbl_decidedon": body["wbl_decidedon"]})
            n_flags += 1
    print(f"{n_flags} flags")

    # Sessions (signed-in user is the instructor), attendance and results.
    for title, stype, tr, offset, att_rate, avg in SESSIONS:
        start = today + dt.timedelta(days=offset)
        sid = dv.create("wbl_session", {
            "wbl_name": TAG + title, "wbl_sessiontype": dv.opt("wbl_sessiontype", stype),
            **({"wbl_TrackId@odata.bind": dv.bind("wbl_track", tracks[tr])} if tr else {}),
            "wbl_CalendarId@odata.bind": dv.bind("wbl_trainingcalendar", cal[tr or "GEN"]),
            "wbl_InstructorId@odata.bind": me_bind, "wbl_topic": title,
            "wbl_startson": iso(start), "wbl_endson": iso(start + dt.timedelta(hours=2)),
            "wbl_platform": dv.opt("wbl_deliveryplatform", random.choice(["NTG Connect", "Microsoft Teams", "In person"])),
            "wbl_passmark": 60, "wbl_latethreshold": 10})
        for item, itype, ready in (("Test lab licence" if tr == "QA" else "GPU notebook access", "Licence", offset < 0 or tr != "QA"),
                                   ("Session slides", "Material", True)):
            dv.create("wbl_toolkititem", {
                "wbl_name": f"{TAG}{item} - {title}", "wbl_SessionId@odata.bind": dv.bind("wbl_session", sid),
                **({"wbl_TrackId@odata.bind": dv.bind("wbl_track", tracks[tr])} if tr else {}),
                "wbl_itemtype": dv.opt("wbl_toolkititemtype", itype), "wbl_deliverymode": dv.opt("wbl_deliverymode", "Online"),
                "wbl_readiness": dv.opt("wbl_readiness", "Ready" if ready else "Not ready"),
                "wbl_qtyrequired": 11 if tr == "QA" else 6, "wbl_qtyready": (11 if tr == "QA" else 6) if ready else 3,
                "wbl_responsible": "IT support", "wbl_duedate": day(start - dt.timedelta(days=2))})
        if offset > 0:
            continue
        for e in (x for x in engineers if not tr or x["tr"] == tr):
            r = random.random() * 100
            status = "Absent" if r > e["att"] else ("Late" if random.random() * 100 > e["pun"] else "Present")
            body = {"wbl_name": f"{TAG}{e['name']} - {title}", "wbl_SessionId@odata.bind": dv.bind("wbl_session", sid),
                    "wbl_EngineerId@odata.bind": dv.bind("wbl_engineer", e["id"]),
                    "wbl_attendancestatus": dv.opt("wbl_attendancestatus", status),
                    "wbl_attendancesource": dv.opt("wbl_datasource", "Conference platform")}
            if status != "Absent":
                late = random.randint(11, 25) if status == "Late" else 0
                score = max(30, min(100, round(random.gauss((e["score"] + avg) / 2, 7))))
                body.update({"wbl_jointime": iso(start + dt.timedelta(minutes=late)), "wbl_minuteslate": late,
                             "wbl_score": score, "wbl_scoresource": dv.opt("wbl_datasource", "External service"),
                             "wbl_passed": score >= 60, "wbl_isconfirmed": offset < -7,
                             **({"wbl_ConfirmedbyId@odata.bind": me_bind, "wbl_confirmedon": iso(start + dt.timedelta(days=2))}
                                if offset < -7 else {})})
            dv.create("wbl_attendance", body)
    print("sessions, toolkit, attendance")

    # Assessments (evidence) and SME competency approvals for each role profile skill.
    sim = {"QA": projects["Simulated - Banking App QA"][0], "AI": projects["Simulated - Customer Churn Model"][0]}
    for e in engineers:
        items = [r for r in profile if r["_wbl_trackid_value"] == tracks[e["tr"]]]
        drop = {"On track": [0, 0, 0, 1], "At risk": [0, 1, 1], "High risk": [1, 2, 2]}[e["risk"]]
        for it in items:
            target = it["wbl_targetlevel"]
            approved = max(1, target - random.choice(drop))
            for atype in ("Standardized", "Observed", "Full workflow"):
                body = {"wbl_name": f"{TAG}{atype} - {e['name']}", "wbl_EngineerId@odata.bind": dv.bind("wbl_engineer", e["id"]),
                        "wbl_SkillId@odata.bind": dv.bind("wbl_skill", it["_wbl_skillid_value"]),
                        "wbl_assessmenttype": dv.opt("wbl_assessmenttype", atype),
                        "wbl_score": max(30, min(100, round(random.gauss(e["score"], 6)))), "wbl_maxscore": 100,
                        "wbl_indicativelevel": approved, "wbl_AssessedbyId@odata.bind": me_bind,
                        "wbl_assessedon": iso(today - dt.timedelta(days=random.randint(5, 40)))}
                if atype == "Standardized":
                    body.update({"wbl_externalsource": "Kahoot", "wbl_task": "End-of-session quiz (20 questions)"})
                elif atype == "Observed":
                    body.update({"wbl_task": "Write and run a test for a given user story",
                                 "wbl_observation": "Planned the cases first, asked for missing acceptance criteria, ran the suite and explained one failure."})
                else:
                    body.update({"wbl_ProjectId@odata.bind": dv.bind("wbl_project", sim[e["tr"]]),
                                 "wbl_RubricId@odata.bind": dv.bind("wbl_rubric", rubric[e["tr"]]),
                                 "wbl_task": "Deliver the sprint deliverable from start to end",
                                 "wbl_deliverableurl": "https://git.example.com/sample/deliverable",
                                 "wbl_observation": "Corrected 6 generated tests, triaged 4 bugs and found 2 coverage gaps."})
                dv.create("wbl_assessment", body)
            dv.create("wbl_competencyapproval", {
                "wbl_name": f"{TAG}{e['name']} - level", "wbl_EngineerId@odata.bind": dv.bind("wbl_engineer", e["id"]),
                "wbl_SkillId@odata.bind": dv.bind("wbl_skill", it["_wbl_skillid_value"]),
                "wbl_targetlevel": target, "wbl_approvedlevel": approved, "wbl_gap": target - approved,
                "wbl_decision": dv.opt("wbl_approvaldecision", "Approved" if random.random() > 0.08 else "Further review requested"),
                "wbl_comments": "Based on the standardized, observed and full workflow results.",
                "wbl_ApprovedbyId@odata.bind": me_bind, "wbl_approvedon": iso(today - dt.timedelta(days=3)), "wbl_iscurrent": True})
    print("assessments and competency approvals")

    # Risk history: one snapshot per sprint.
    path = {"On track": ["On track"] * 3, "At risk": ["On track", "At risk", "At risk"], "High risk": ["On track", "At risk", "High risk"]}
    for e in engineers:
        proj = "Client Mobile App Testing" if e["tr"] == "QA" else "Simulated - Customer Churn Model"
        for n, status in enumerate(path[e["risk"]]):
            dv.create("wbl_risksnapshot", {
                "wbl_name": f"{TAG}{e['name']} - sprint {n + 1}", "wbl_EngineerId@odata.bind": dv.bind("wbl_engineer", e["id"]),
                "wbl_SprintId@odata.bind": dv.bind("wbl_sprint", sprints[proj][n]),
                "wbl_riskstatus": dv.opt("wbl_riskstatus", status), "wbl_calculatedon": iso(today - dt.timedelta(days=(2 - n) * 14)),
                "wbl_attendancerate": min(100, e["att"] + (2 - n) * 3), "wbl_punctualityrate": e["pun"],
                "wbl_avgscore": e["score"], "wbl_openflags": {"On track": 0, "At risk": 2, "High risk": 4}[status],
                "wbl_maxgap": {"On track": 0, "At risk": 1, "High risk": 2}[status]})
    print("risk history")
    print("Sample data loaded.")


if __name__ == "__main__":
    main()
