# aws-terraform-platform

A production-style, three-tier platform on AWS, defined entirely as code with Terraform. A small URL shortener (FastAPI + PostgreSQL) runs on top as the sample workload.

> **Status: work in progress.** Built in phases as a hands-on way to learn cloud engineering. See the [roadmap](#roadmap) for what is done and what is next.

## Architecture

> Architecture diagram coming soon (`docs/architecture.png`).

```
Internet
   |
   v
Application Load Balancer   (public subnets)
   |
   v
ECS Fargate service         (private subnets)
   |
   v
RDS PostgreSQL              (private subnets)
```

- **Network:** custom VPC across 2 Availability Zones with public and private subnets, internet gateway, NAT gateway and route tables
- **Compute:** containerized FastAPI app on ECS Fargate, image stored in ECR
- **Database:** RDS PostgreSQL in private subnets, credentials managed by AWS Secrets Manager
- **Traffic:** ALB in public subnets; security groups chained so the database is reachable only from the app, and the app only from the ALB
- **State:** Terraform remote state in S3 with locking

## Tech stack

AWS (VPC, ALB, ECS Fargate, ECR, RDS, IAM, Secrets Manager, CloudWatch), Terraform, Docker, Python, FastAPI, PostgreSQL, GitHub Actions

## Repository structure

```
.
├── bootstrap/        # one-time setup: S3 bucket for remote state
├── modules/          # reusable Terraform modules (vpc, rds, ecs, alb, ...)
├── envs/
│   └── dev/          # dev environment configuration
├── app/              # FastAPI URL shortener + Dockerfile
└── docs/             # architecture diagram and notes per phase
```

## Sample app

| Endpoint | Description |
|----------|-------------|
| `POST /shorten` | Takes a long URL, stores it, returns a short code |
| `GET /{code}` | Redirects to the original URL |
| `GET /health` | Health check used by the load balancer |

## Getting started

**Prerequisites:** AWS account, [Terraform](https://developer.hashicorp.com/terraform/install), [AWS CLI](https://aws.amazon.com/cli/), Docker

```bash
# 1. Create the remote state bucket (one time)
cd bootstrap
terraform init && terraform apply

# 2. Deploy the dev environment
cd ../envs/dev
cp example.tfvars terraform.tfvars   # fill in your values
terraform init
terraform plan
terraform apply

# 3. Tear everything down when finished (avoids ongoing cost)
terraform destroy
```

## Cost note

The NAT gateway, ALB and RDS instance are billed hourly, so this environment is designed to be created and destroyed on demand with `terraform apply` / `terraform destroy`.

## Roadmap

- [ ] **Phase 1:** Networking and infrastructure as code (VPC, ALB, ECS Fargate, RDS, remote state)
- [ ] **Phase 2:** CI/CD with GitHub Actions (plan on pull request, apply on merge, OIDC auth, image scanning)
- [ ] **Phase 3:** Kubernetes (local kind/k3s, then EKS), Helm, autoscaling
- [ ] **Phase 4:** Observability (Prometheus, Grafana, centralized logs, alerts)
- [ ] **Phase 5:** Security and reliability (least-privilege IAM, backups, multi-AZ, DR test, cost review)

## What I'm learning

Notes on what I built and what broke in each phase will be added to [`docs/`](docs/).

## License

MIT