# Terraform Plan Risk Checker

A small pre-apply gate: it reads `terraform show -json` output and flags the
changes reviewers most often miss in a long plan — destructive deletes,
internet-open ingress, public buckets, unencrypted storage and wildcard IAM —
across both AWS and GCP resources. Pure Python standard library, no cloud
calls, runs in CI in seconds.

## Problem

`terraform plan` output is long; a single `destroy` or `0.0.0.0/0` hides
easily between fifty creates. Policy engines (OPA/Sentinel) and scanners
(Checkov/tfsec) solve this at scale, but teams often need a readable,
dependency-free check they can drop into any pipeline first — and adapt rule
by rule.

## Honest scope

- **Real:** parses genuine `terraform show -json <planfile>` structure
  (`resource_changes[].change.actions/after`), tested against example plans.
- **Simulated:** the example plans in `examples/` are hand-written fixtures,
  not output from a live AWS/GCP account. No cloud resources were created.
- **Not claimed:** this does not replace OPA/Sentinel/Checkov, does not run
  Terraform, and covers a focused rule set, not every resource type.

## Usage

```bash
terraform plan -out=tfplan
terraform show -json tfplan > plan.json
python3 src/plan_risk.py plan.json            # exit 1 if any error
python3 src/plan_risk.py plan.json --fail-on warning
```

Example (bad plan):

```text
ERROR   aws_db_instance.main [destructive-delete] resource will be DELETED
ERROR   aws_security_group.ssh [public-ingress] ingress open to the internet (from_port=22)
ERROR   aws_s3_bucket.assets [public-bucket] S3 bucket ACL is public-read
ERROR   aws_iam_policy.admin [iam-admin-wildcard] IAM policy allows Action:* on Resource:*
WARNING aws_launch_template.app [replacement] resource will be replaced (delete + create); check downtime/data loss

4 error(s), 1 warning(s) across 5 resource change(s)
```

## Rules

| Rule | Severity | Checks |
|---|---|---|
| destructive-delete | error | `actions == ["delete"]` |
| replacement | warning | delete + create |
| public-ingress | error/warning | AWS SG / GCP firewall open to `0.0.0.0/0` (error for 22/3389) |
| public-bucket | error | S3 ACL `public-read(-write)` |
| unencrypted-storage | error | EBS/RDS encryption disabled |
| bucket-acls | warning | GCS uniform bucket-level access off |
| iam-admin-wildcard | error | IAM `Action:*` on `Resource:*` |
| iam-primitive-role | warning | GCP `roles/owner` / `roles/editor` |

## Tests & CI

```bash
python3 -m pytest tests/ -q
```

GitHub Actions (`.github/workflows/ci.yml`) runs the tests plus both example
plans on every push.

## Design notes

- Plan JSON is the stable contract: checking the plan (what *will* change)
  beats linting `.tf` source, because it sees module-expanded resources and
  computed values.
- Severity split lets teams fail on errors immediately and only warn on
  replacements/primitive roles while they tune rules.
- Each rule is a few lines in one file, so a reviewer can audit the gate
  itself — important for a tool whose job is trust.

Built by Saniya Shaikh — Senior DevOps/Platform Engineer (AWS, GCP,
Kubernetes, Terraform, CI/CD, CKA). Portfolio: https://saniashaikh2025.github.io/
