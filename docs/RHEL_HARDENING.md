# RHEL 9 Hardening Plan

Target: every production host (AWS or on-prem) is built by Ansible from a minimal RHEL 9 install and must pass **OpenSCAP CIS Red Hat Enterprise Linux 9 Benchmark — Level 2 Server** before it receives traffic. Deviations are listed in §9 with a reason. Nothing here is applied by hand.

Repository layout (Phase 1): `infra/ansible/{inventories,roles,playbooks}`, `infra/quadlet/*.container|*.network|*.volume`, `infra/selinux/edu_app.te`, `infra/openscap/tailoring.xml`.

## 1. Base OS
- Minimal install with no GUI; separate partitions or LVs for `/var`, `/var/log`, `/var/log/audit`, `/var/tmp`, `/home`, `/tmp`, mounted `nodev,nosuid,noexec` where the benchmark requires.
- `dnf-automatic` applying **security updates** daily; full updates in maintenance windows with reboots orchestrated host-by-host.
- System crypto policy `DEFAULT:NO-SHA1` (or `FUTURE` once all clients are verified). **FIPS mode** (`fips-mode-setup --enable`) is a per-deployment option for customers who require it; it's tested in CI on a FIPS VM before it's offered.
- chronyd time sync; UTC system clock.
- Remove/disable unneeded services and packages (CUPS, Avahi, rpcbind, etc.).
- Kernel hardening via sysctl: ASLR full, `kernel.kptr_restrict=2`, `kernel.dmesg_restrict=1`, `fs.protected_*`, IP forwarding off except where Podman networking needs it (scoped), ICMP redirects off, SYN cookies on.
- Core dumps disabled for setuid; `ctrl-alt-del` masked.

## 2. Access
- SSH: key-only, `PermitRootLogin no`, `AllowGroups ops`, modern ciphers from crypto-policy, `MaxAuthTries 3`, `ClientAliveInterval 300`, login banner. Reachable only via bastion/VPN (AWS SSM Session Manager preferred, so no open port 22).
- Named admin accounts with sudo via group, `sudo` logging to journald + audit; no shared accounts.
- MFA on SSH for on-prem (pam_google_authenticator or a Red Hat IdM/FreeIPA OTP) where there is no SSM.
- `faillock` lockout, password quality via `pwquality`, idle shell timeout (`TMOUT`).

## 3. Network
- **firewalld** default zone `drop`. Allow 443 (and 80 for redirect) on web hosts from the load balancer only, PostgreSQL 5432 from app/worker subnets only, and Redis 6379 internal only.
- On-prem: a separate VLAN for kiosks/biometric devices, with only HTTPS to the app allowed.
- Egress allowlist for workers (payment gateways, SES, SMS providers, OS repos).

## 4. SELinux
- `SELINUX=enforcing`, policy `targeted`; **never disabled**. CI fails if any playbook sets permissive.
- Containers run as `container_t` with MCS separation (Podman default). Volumes use `:Z`/`:z` labels correctly.
- A custom module `edu_app` covers any extra access needed (e.g. Nginx `httpd_can_network_connect` to upstream sockets), written from `audit2allow` output and **reviewed line by line**. Blanket allows are not accepted.
- `setroubleshoot` alerts are forwarded to the SIEM.

## 5. Containers (rootless Podman + Quadlet)
- Images built FROM **Red Hat UBI 9** (`ubi9/python-312`, `ubi9/nginx-124`), signed (cosign/sigstore) and verified on pull via `policy.json`.
- Each service runs under its own unprivileged system user with `loginctl enable-linger`, managed by Quadlet `.container` units:
  - `ReadOnly=true` with tmpfs for `/tmp`
  - `DropCapability=ALL` (add back only what's needed)
  - `NoNewPrivileges=true`
  - `UserNS=keep-id` where needed
  - Memory/CPU limits
  - Health checks
  - `AutoUpdate=registry` only in staging
- Secrets are delivered via `podman secret` (populated from Vault/Secrets Manager at deploy), never as env files on disk in prod.
- Trivy scan in CI; images rebuilt weekly for base patches.

## 6. Logging, audit & integrity
- **auditd** rules per CIS: identity files, sudoers, time changes, network config, module loading, privileged commands, failed access, mount, file deletions by users, SELinux changes. Immutable rules (`-e 2`).
- journald persistent + forwarding (rsyslog over TLS or the CloudWatch agent) to a central SIEM; local logs rotated, with permissions locked.
- **AIDE** initialised at build and checked daily, with diffs alerting.
- Application logs are JSON to stdout, collected by Podman/journald with no PII (DATA_DICTIONARY §3).

## 7. PostgreSQL host (on-prem or self-managed)
- `rhel9/postgresql-16` or AppStream `postgresql:16`.
- Settings:
  - `listen_addresses` set to the private IP
  - `password_encryption=scram-sha-256`
  - `ssl=on` with TLS 1.2+
  - `pg_hba` per role and subnet with `hostssl` only
  - `log_connections`, `log_disconnections`
  - pgaudit (`ddl, role` + Restricted tables via object audit)
  - `statement_timeout` per role
- Data directory on an encrypted volume (LUKS on-prem, EBS encryption on AWS).
- pgBackRest: encrypted full backups weekly, differential daily, WAL archive continuous, and a repo in a separate account/site with Object Lock. **Restore test quarterly**, with the result recorded in `docs/runbooks/restore-drills.md`.

## 8. Verification
| Check | When | Pass criteria |
|---|---|---|
| `oscap xccdf eval --profile cis_server_l2 --tailoring-file tailoring.xml` | CI on RHEL 9 VM image; nightly on hosts | No failed rules outside §9 |
| `getenforce` | Every deploy | `Enforcing` |
| `podman inspect` policy check | CI | Rootless, read-only, caps dropped |
| Trivy image + IaC | CI | No High/Critical without a waiver |
| Lynis (secondary) | Monthly | Score tracked, findings triaged |
| External TLS scan | After each cert/proxy change | Grade A |
| Restore drill | Quarterly | RPO ≤ 5 min, RTO ≤ 4 h |

## 9. Documented deviations (initial)
| Rule | Reason | Compensating control |
|---|---|---|
| IP forwarding (Podman networks) | Required for rootless container networking | firewalld zones restrict traffic; scoped to the podman interface |
| Separate `/home` partition on small on-prem servers | Single-disk school servers | Quotas + noexec on /home |

## 10. Dev workspace note (ADR-0016)
The cloud dev workspace runs Ubuntu + Docker and is **not** hardened to this standard. It holds seed data only. The RHEL standard is proven in CI (RHEL 9 VM job + OpenSCAP) so the AWS move doesn't surface surprises.
