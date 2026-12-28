# 04. AWS network and EKS cluster in Terraform

Two Terraform modules: a private network across several availability zones, and an
Amazon EKS cluster that runs inside it. The same code builds a cheaper dev
environment and a stricter production one. All the checks run without an AWS
account.

**Skills:** Terraform, Terraform test, AWS VPC, Amazon EKS, IAM, EKS Pod Identity,
KMS, GitHub Actions, Trivy

## How it fits together

```mermaid
flowchart LR
    internet((Internet))
    subgraph vpc[Network, repeated in each zone]
        nat[NAT gateway<br/>public subnet]
        nodes[Worker nodes<br/>private subnet]
    end
    api[EKS control plane]
    s3[(S3, image layers)]
    nodes -- outbound only --> nat --> internet
    nodes -- free gateway endpoint --> s3
    nodes -- private endpoint --> api
    roles[Named IAM roles] -- access entries --> api
```

| | dev | prod |
|---|---|---|
| NAT gateways | 1, shared | 1 in each zone |
| Kubernetes API | Private, plus listed address ranges | Private only |
| Nodes | 1 to 3, spot | 3 to 9, on demand |
| Deletion protection | Off | On |

## Try it

You need Terraform 1.11 or later. The tests use a mocked provider:

```bash
terraform init
terraform test
```

`simulate.sh` goes further. It runs the real AWS provider against
[moto](https://github.com/getmoto/moto), a simulated AWS on your own machine:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
./simulate.sh
```

It plans both environments in full. Then it builds each network, checks that a
second plan finds nothing to change, and removes everything.

**Using a real AWS account costs money.** The control plane, the NAT gateways and
the nodes are all billed for as long as they exist. Replace the example account ID
and address range in `environments/dev.tfvars` first, then:

```bash
terraform apply -var-file=environments/dev.tfvars
terraform destroy -var-file=environments/dev.tfvars
```

## Design decisions

- **The role that runs Terraform gets no access to the cluster by itself.** EKS can
  make it a permanent admin that is easy to overlook. Here every admin is on a list
  in Git, and an empty list is refused because it would lock everyone out.
- **The API is private unless address ranges are given.** `0.0.0.0/0` is refused,
  and so is splitting it into two halves.
- **Pods can't borrow the node's IAM role.** Node metadata needs a session token and
  answers within one network hop, and pods on the pod network are one hop further.
- **The network plugin has its own role** through EKS Pod Identity, so the nodes have
  no right to change network interfaces.
- **Production must have a NAT gateway in every zone.** With a shared one, losing that
  zone cuts off all nodes. Dev accepts the risk to save money.
- **Image layers come through a free S3 endpoint** instead of the NAT gateway, which
  charges per gigabyte.
- **The cluster stays on standard support.** AWS then upgrades an outdated version
  instead of moving it to extended support, which costs more.

## Limits

- It has not been applied to a real AWS account. The simulated AWS lacks EKS add-ons
  and access entries, so the cluster is planned and tested, but only the network is
  built.
- State is kept in a local file. A team needs a shared, locked backend.
- With a private API, production needs a VPN or another way into the network. That is
  not included.
- No autoscaler, ingress controller or storage driver is installed.
- Trivy's two findings about dev's public API are accepted in
  [`dev.trivyignore`](environments/dev.trivyignore). Its low-severity advice to use a
  customer-managed key for log groups is not followed.
