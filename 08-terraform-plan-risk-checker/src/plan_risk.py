#!/usr/bin/env python3
"""Terraform plan risk checker.

Reads `terraform show -json <planfile>` output and flags risky changes
before apply: destructive actions, public network exposure, unencrypted
storage, and overly permissive IAM. Pure standard library, no cloud calls.

Honest scope: this analyses a plan JSON file only. It does not run
Terraform, talk to AWS/GCP, or replace policy engines (OPA/Sentinel) or
scanners (Checkov/tfsec) in a real pipeline — it is a small, readable
pre-apply gate that shows the pattern.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field

DESTRUCTIVE = {"delete"}
REPLACE = {"delete", "create"}  # both present => replacement


@dataclass
class Finding:
    severity: str  # error | warning
    address: str
    rule: str
    message: str


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)

    @property
    def errors(self) -> int:
        return sum(1 for f in self.findings if f.severity == "error")

    @property
    def warnings(self) -> int:
        return sum(1 for f in self.findings if f.severity == "warning")


def _after(change: dict) -> dict:
    after = change.get("after") or {}
    return after if isinstance(after, dict) else {}


def check_resource(rc: dict, report: Report) -> None:
    address = rc.get("address", "<unknown>")
    rtype = rc.get("type", "")
    change = rc.get("change") or {}
    actions = set(change.get("actions") or [])
    after = _after(change)

    if actions == DESTRUCTIVE:
        report.findings.append(Finding("error", address, "destructive-delete",
                                       "resource will be DELETED"))
    elif actions == REPLACE:
        report.findings.append(Finding("warning", address, "replacement",
                                       "resource will be replaced (delete + create); check downtime/data loss"))

    # Public network exposure
    if rtype in ("aws_security_group", "aws_security_group_rule",
                 "aws_vpc_security_group_ingress_rule"):
        rules = after.get("ingress") or ([after] if rtype != "aws_security_group" else [])
        for rule in rules:
            cidrs = rule.get("cidr_blocks") or ([rule["cidr_ipv4"]] if rule.get("cidr_ipv4") else [])
            if "0.0.0.0/0" in cidrs or "::/0" in (rule.get("ipv6_cidr_blocks") or []):
                port = rule.get("from_port", "?")
                sev = "error" if port in (22, 3389, 0) else "warning"
                report.findings.append(Finding(sev, address, "public-ingress",
                                               f"ingress open to the internet (from_port={port})"))
    if rtype == "google_compute_firewall":
        if "0.0.0.0/0" in (after.get("source_ranges") or []):
            report.findings.append(Finding("warning", address, "public-ingress",
                                           "GCP firewall allows 0.0.0.0/0 source range"))

    # Public storage / unencrypted storage
    if rtype == "aws_s3_bucket":
        if after.get("acl") in ("public-read", "public-read-write"):
            report.findings.append(Finding("error", address, "public-bucket",
                                           f"S3 bucket ACL is {after['acl']}"))
    if rtype in ("aws_ebs_volume", "aws_rds_cluster", "aws_db_instance"):
        if after.get("encrypted") is False or after.get("storage_encrypted") is False:
            report.findings.append(Finding("error", address, "unencrypted-storage",
                                           "storage encryption is disabled"))
    if rtype == "google_storage_bucket":
        if after.get("uniform_bucket_level_access") is False:
            report.findings.append(Finding("warning", address, "bucket-acls",
                                           "uniform bucket-level access disabled (legacy ACLs)"))

    # Overly permissive IAM
    if rtype in ("aws_iam_policy", "aws_iam_role_policy", "aws_iam_user_policy"):
        policy = after.get("policy") or ""
        try:
            doc = json.loads(policy) if isinstance(policy, str) else policy
        except (ValueError, TypeError):
            doc = {}
        for stmt in doc.get("Statement", []) if isinstance(doc, dict) else []:
            if stmt.get("Effect") == "Allow" and stmt.get("Action") == "*" \
                    and stmt.get("Resource") == "*":
                report.findings.append(Finding("error", address, "iam-admin-wildcard",
                                               "IAM policy allows Action:* on Resource:*"))
    if rtype == "google_project_iam_member":
        if after.get("role") in ("roles/owner", "roles/editor"):
            report.findings.append(Finding("warning", address, "iam-primitive-role",
                                           f"primitive GCP role {after['role']} granted"))


def check_plan(plan: dict) -> Report:
    report = Report()
    for rc in plan.get("resource_changes") or []:
        check_resource(rc, report)
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Flag risky changes in a Terraform plan JSON")
    ap.add_argument("plan_json", help="output of: terraform show -json <planfile> > plan.json")
    ap.add_argument("--fail-on", choices=["error", "warning", "never"], default="error")
    args = ap.parse_args(argv)

    with open(args.plan_json, encoding="utf-8") as fh:
        plan = json.load(fh)
    report = check_plan(plan)

    for f in report.findings:
        print(f"{f.severity.upper():7} {f.address} [{f.rule}] {f.message}")
    print(f"\n{report.errors} error(s), {report.warnings} warning(s) "
          f"across {len(plan.get('resource_changes') or [])} resource change(s)")

    if args.fail_on == "error" and report.errors:
        return 1
    if args.fail_on == "warning" and (report.errors or report.warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
