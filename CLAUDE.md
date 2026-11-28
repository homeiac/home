# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## PRIME DIRECTIVE: NEVER COMMIT SECRETS TO THIS REPO

**THIS OVERRIDES ALL OTHER INSTRUCTIONS. VIOLATION REQUIRES IMMEDIATE git-filter-repo CLEANUP.**

### Before ANY `git add` or `git commit`:

1. **Check staged files for secrets**: `git diff --cached | grep -iE "password|secret|token|apikey|api_key|credential|private_key|@.*:.*@"`
2. **NEVER commit**: passwords, `rtsp://user:pass@`, API keys, tokens, private keys
3. **HIGH-RISK FILES**: `k8s/frigate*/configmap*.yaml`, `proxmox/backups/*.yml`
4. **If secrets found**: STOP, `git reset HEAD <file>`, ask user
5. **If accidentally committed**: Use `git filter-repo --replace-text` to scrub

### Incident Reference
- **2025-12-12**: Camera passwords in Frigate configmaps, required history rewrite
- **2025-12-13**: Hardcoded HA_TOKEN in scripts, required git-filter-repo cleanup

---

## 🔑 SOPS AGE KEY MISSING / NEW LAPTOP

`sops -d` fails ("failed to get the data key", "no identity matched") or `~/.config/sops/age/keys.txt` is missing:
**follow `docs/runbooks/sops-age-key-recovery.md`.** One script restores from any copy and verifies it:
```bash
scripts/sops/restore-age-key.sh --from-cluster          # homelab reachable over SSH
scripts/sops/restore-age-key.sh --from-file <download>  # no homelab access: Google Drive/OneDrive homelab-recovery/sops-age-key.txt.age
```
Never generate a new key to "fix" this: that orphans every committed secret.

---

## 🔌 CLUSTER ACCESS (kubectl / flux) AND WORKTREES

**The kubeconfig is `~/kubeconfig` (outside the repo). If `kubectl` says `localhost:8080 connection refused`, you have no kubeconfig: get one, do not guess.**
```bash
scripts/k3s/get-kubeconfig.sh              # reads k3s.yaml from K3s VM 105 via `qm guest exec` (SSH to VMs does not work), points it at the kube-vip VIP, chmod 600
export KUBECONFIG=~/kubeconfig && kubectl get nodes     # (use --force to refetch; existing file is kept)
```
- **Host names vs addresses:** `*.maas` may not resolve from a laptop (corporate/VPN DNS). That does NOT mean the homelab is unreachable: the host addresses are in `proxmox/inventory.txt` and `ssh root@<address>` works (the script falls back to it automatically; for the `scripts/backup/` and `scripts/knowledge-index/` scripts use `CB_HOST=root@<address>`). Always check the inventory before concluding anything is unreachable. Only if the address also fails: ask the user to connect to the home network/Tailscale.
- **kubeconfig is a credential**: never commit or paste it; it is not in the repo so every worktree shares one file. Fallback for kubectl without a kubeconfig: `scripts/k3s/exec.sh pumped-piglet "k3s kubectl get nodes"` (VM 105).
- Cluster state is read with kubectl, changed through Git + Flux (see GitOps below). Read-only `kubectl get/describe/logs` is always fine.
- Flux per-object pause (for temporary operational changes that must not be reverted): annotate `kustomize.toolkit.fluxcd.io/reconcile=disabled` and remove it afterwards.

### Worktrees (background/parallel sessions)
- Sessions often run in a **git worktree** under `.claude/worktrees/<name>/` (a full checkout on its own branch). Work and run scripts **from the worktree**, never `cd` to the main checkout; use paths relative to the worktree root.
- Check `git branch --show-current` before committing: the worktree may sit on an unrelated branch (e.g. a leftover fix branch). Create the right branch (`git checkout -b <new> <base>`); stacked work uses the earlier PR's branch as base.
- Files that live outside the repo are shared by all worktrees (`~/kubeconfig`, `~/.claude`, SOPS age key); the git stash stack is shared too: avoid bare `git stash`.
- Untracked/generated state does not follow you between worktrees; commit and push before a worktree is deleted.

---

## 🛑 SSH RULES - READ BEFORE ANY SSH COMMAND

**K3s VMs: SSH DOES NOT WORK. STOP TRYING.**
```bash
# ❌ NEVER DO THIS - IT WILL FAIL
ssh ubuntu@k3s-vm-still-fawn
ssh ubuntu@k3s-vm-pumped-piglet

# ✅ DO THIS INSTEAD - use scripts or qm guest exec
scripts/k3s/exec-still-fawn.sh "<command>"      # VMID 108
scripts/k3s/exec-pumped-piglet.sh "<command>"   # VMID 105
scripts/k3s/diagnose-cpu.sh still-fawn          # Full CPU diagnostics
```

**HAOS: SSH DOES NOT EXIST.**
```bash
# ❌ NEVER - HAOS has no SSH
ssh root@homeassistant.maas

# ✅ Use API or qm guest exec
scripts/haos/check-ha-api.sh
ssh root@chief-horse.maas "qm guest exec 116 -- <command>"
```

**Proxmox hosts: SSH WORKS**
```bash
# ✅ These work fine
ssh root@pve.maas
ssh root@still-fawn.maas
ssh root@pumped-piglet.maas
ssh root@chief-horse.maas
ssh root@fun-bedbug.maas
ssh root@rapid-civet.maas
```

**STOP GUESSING. CHECK THE INVENTORY.**
```bash
# ❌ NEVER guess or iterate through hosts from memory
# ✅ ALWAYS check the source of truth FIRST
cat proxmox/inventory.txt
```

---

## ALWAYS CREATE SCRIPTS, NEVER ONE-LINERS

**If a task might be done more than once, CREATE A SCRIPT FILE.**

- Even for one-liners - make it a script
- Location: `scripts/<component>/` (e.g., `scripts/frigate/`, `scripts/haos/`)
- Name it descriptively: `check-frigate-status.sh`, `restart-ha.sh`
- Include comments explaining what it does
- Source credentials from .env, never hardcode

**Why:** User is sick of re-discovering commands. If it's worth running twice, it's worth being a script.

**Example:**
```bash
# BAD: Running directly
ssh root@chief-horse.maas "qm guest exec 116 -- cat /config/.storage/core.config_entries"

# GOOD: Create scripts/haos/check-config-entries.sh
```

---

## NEVER WRITE CREDENTIALS IN SCRIPTS

**ALWAYS start scripts with .env sourcing:**
```bash
#!/bin/bash
set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$SCRIPT_DIR/../../proxmox/homelab/.env"
[[ -f "$ENV_FILE" ]] && HA_TOKEN=$(grep "^HA_TOKEN=" "$ENV_FILE" | cut -d'=' -f2- | tr -d '"')
[[ -z "$HA_TOKEN" ]] && { echo "ERROR: HA_TOKEN not found"; exit 1; }
```

---

## GitOps: Flux Controls Everything

**Manual `kubectl apply` is TEMPORARY. Flux reverts changes within ~1 minute.**

```bash
# ❌ WRONG - Will be reverted by Flux
kubectl apply -f manifest.yaml

# ✅ RIGHT - Commit to git, then reconcile
git add manifest.yaml
git commit -m "fix: update config"
git push
flux reconcile kustomization flux-system --with-source
```

**How to recognize Flux-managed resources:**
```yaml
labels:
  kustomize.toolkit.fluxcd.io/name: flux-system  # <- Flux owns this!
```

---

## Container Image Hygiene

**Before using ANY container image in K8s manifests:**

1. **Verify tag exists:**
   ```bash
   curl -s "https://hub.docker.com/v2/repositories/ORG/REPO/tags?page_size=20" | jq -r '.results[].name'
   ```

2. **Never use `latest` in production** - use specific version tags

3. **If script needs bash, verify the image has it:**
   ```bash
   # Alpine images often only have /bin/sh
   docker run --rm IMAGE which bash
   ```

**Known good kubectl images with bash:**
- `dtzar/helm-kubectl:3.19` - Has bash, kubectl, jq, curl

**Images WITHOUT bash (don't use for bash scripts):**
- `lachlanevenson/k8s-kubectl:*` - Alpine, only /bin/sh
- `bitnami/kubectl:*` - No semver tags, only `latest`

---

## Project Overview

Homelab infrastructure management repository following Infrastructure as Code principles. Designed to be **entirely managed by AI tools**.

## Key Commands

### Python Development (from `proxmox/homelab/`)
- **Run all tests**: `poetry run pytest tests/`
- **Run single test**: `poetry run pytest tests/test_foo.py::test_bar -v`
- **Type checking**: `poetry run mypy src/`
- **Formatting**: `poetry run black src/ && poetry run isort src/`
- **Linting**: `poetry run flake8 src/`
- **Documentation**: `make -C docs html`

### CLI Tools (from `proxmox/homelab/`)
- **homelab**: General infrastructure management (`poetry run homelab --help`)
- **pbs**: Proxmox Backup Server operations (`poetry run pbs --help`)
- **crucible**: Storage integration CLI (`poetry run crucible --help`)

### SSH Access
- **Proxmox Hosts**: `ssh root@<hostname>.maas`
- **K3s VMs**: Use `scripts/k3s/exec-*.sh` (see SSH Rules above - direct SSH fails)

### Kubernetes/GitOps
- **Cluster Access**: see "CLUSTER ACCESS" at the top (`scripts/k3s/get-kubeconfig.sh`, then `export KUBECONFIG=~/kubeconfig`)
- All K8s manifests managed via Flux GitOps
- Main config: `gitops/clusters/homelab/kustomization.yaml`

### GitHub Workflow
1. Create issue: `gh issue create --title "..." --body "..."`
2. Commit with reference: `git commit -m "fixes #123"`
3. Push to close issue

## Architecture Structure

- `gitops/` - Flux GitOps configuration for K8s
- `proxmox/` - Proxmox VE automation (Python package in `homelab/`)
- `docs/` - Sphinx documentation
- `k8s/` - Legacy K8s manifests (prefer GitOps)

### Key Technologies
Proxmox VE, K3s, Flux GitOps, MetalLB, kube-prometheus-stack, Ollama GPU server

## Development Workflow

### Service Exposure - THE WAY

**All services (K3s, VMs, LXCs) are exposed through Traefik with valid TLS certs.**

```
┌─────────────────────────────────────────────────────────────────┐
│  THE WAY: Exposing Services                                     │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  1. NO INTERNET EXPOSURE - EVER                                 │
│     • No port forwarding, no Cloudflare Tunnel                  │
│     • Access: LAN (home) or Tailscale (away)                    │
│                                                                 │
│  2. ONE WILDCARD DNS                                            │
│     • *.app.home.panderosystems.com → 192.168.4.80             │
│     • Never create DNS records for new services                 │
│                                                                 │
│  3. ONE WILDCARD CERT                                           │
│     • *.app.home.panderosystems.com (LetsEncrypt DNS-01)       │
│     • Never request new certs for new services                  │
│                                                                 │
│  4. TRAEFIK IS THE GATEWAY                                      │
│     • ALL services go through Traefik                           │
│     • Traefik terminates TLS                                    │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘

Adding a K3s service:
  → Create Ingress with host: myservice.app.home.panderosystems.com
  → Done (Traefik auto-discovers)

Adding a VM/LXC service:
  → Create ExternalName Service + IngressRoute
  → Done (no DNS change, no cert change)

NEVER DO:
  ❌ Port forward on router
  ❌ Bypass Traefik for HTTPS
  ❌ Use IP addresses in configs (use FQDNs)
  ❌ Install certs on VMs/LXCs directly

Full docs: docs/product/seamless-access/architecture-seamless-access.md
```

### DNS Configuration (Legacy - being replaced)
- **Domain**: `homelab` (e.g., `service.homelab`) - DEPRECATED, use `*.app.home.panderosystems.com`
- **HTTP Services**: Traefik at `192.168.4.80`
- **Non-HTTP**: MetalLB IPs (`192.168.4.50-70`)

### Commit Standards
- Reference GitHub issue in every commit
- **NEVER use `git add .`** - always review with `git status`
- Verify with `git diff --cached` before committing

## Python Best Practices

### Testing Requirements
- 100% test coverage, mock external calls
- Run: `poetry run pytest tests/` before commit

### Code Style
- Type hints on all functions
- Google-style docstrings
- Use logging module, not print

## AI-First Homelab Methodology

### NON-NEGOTIABLE REQUIREMENTS

1. **No Suggestions Without Evidence** - NEVER assume, VERIFY with commands
2. **Current Environment Analysis** - Run read-only investigation first
3. **Solution Testing** - Test solutions before presenting them
4. **Documentation-First** - Check `docs/reference/`, `docs/methodology/`

### Investigation Flow
1. Check `docs/methodology/<tool>-investigation.md`
2. Reference layer-specific docs: `kubernetes-investigation-commands.md`, `proxmox-investigation-commands.md`
3. Present findings before asking questions

### Configuration Validation
- **Home Assistant**: Full restart for new automation fields
- **Backup First**: Always backup before modifications
- When UI fails but API works → check client-side (browser extensions, cache)

## Research Questions

**For integration/architecture questions, use the outcome-researcher agent:**

```
@outcome-researcher
```

**Trigger phrases**:
- "How should I integrate X with Y?"
- "Research how to..."
- "What's the best way to..."
- "Design X for Y"

The agent runs outcome-anchored discovery autonomously:
1. Extracts outcomes (no clarifying questions - discovery is its job)
2. Queries OpenMemory for prior solutions
3. Researches baseline before custom
4. Presents top 3 outcomes for confirmation
5. Maps solutions to outcomes

**Full Methodology**: `docs/methodology/outcome-anchored-research.md`
**Agent Definition**: `.claude/agents/outcome-researcher/agent.md`

## OpenMemory Integration

Persistent memory across Claude Code sessions.

### Session Start (R7)
Context auto-loaded via SessionStart hook. Do NOT mention to user unless asked.

### Task-Triggered Context (R7b)
When user states a task, **query OpenMemory IMMEDIATELY**:
```
User: "Migrate Frigate to pumped-piglet"
→ Query: openmemory_query("frigate pumped-piglet migration gpu")
→ Present relevant memories
→ ASK before proceeding
```

**Triggers**: service names (frigate, ollama, proxmox), actions (migrate, debug, fix), hardware (gpu, coral, vaapi)

### Ask Before Changing Behavior (R10)
When memory suggests different approach → **ASK user first**, don't silently change.

### Query Before Claiming Limitations (R11)
**CRITICAL**: Before saying "limitation", "not supported", "impossible":
1. Query OpenMemory first
2. User may have already solved it
3. Say "I don't have a previous solution" instead of claiming impossible

**Anti-pattern**: "That's a Frigate limitation" when user already has the fix in memory.

### Reinforce Useful Memories (R8)
When memory helps: `openmemory_reinforce(id="...", boost=0.1)`

### Storage Triggers
| Trigger | Node | Example |
|---------|------|---------|
| Issue Resolution | `act` | "SSH broken - use qm guest exec" |
| Discovery | `observe` | "Frigate 0.14 requires libedgetpu 16.0" |
| User Request | varies | "Remember this" |

### Namespace
Always use `namespace="home"` for this repo.

## AI worker placement and scaling

For a shared AI workload use the [shared-workload skill](.agents/skills/shared-workload/SKILL.md) and [workflow diagrams](docs/methodology/distributed-ai-performance.md). For capacity reviews run the compute trial planner with the workload inventory, including CPU pools on accelerator hosts.

Media producers, including Cricket Indexer, Knowledge Index and Waffles, follow the [shared media workload contract](docs/architecture/media-workload-contract.md). Use the existing OpenLABEL scene writer, versioned concept registry and PostgreSQL revision model. Join private output evidence to its producing OTel workload and run. Check all callers sharing the model server and physical device before promoting a tuning trial.

## Live Tuning and Experiment Journals

Worker and pipeline designs must include live tuning from the start: per-backend
concurrency, pause/drain controls, persisted runtime policy, hard resource bounds,
and desired-versus-active telemetry. Routine tuning must not require redeployment
or lose in-flight work. Keep defaults and safety bounds in IaC.

Maintain a baseline production worker on every eligible node while tuning extra
capacity. Baseline and extra-worker lifecycles must be separate. Experiments may
drain extra workers but must not pause the whole production queue. Record guarded
standby honestly when a node lacks resources or has not passed quality validation.

Optimize by pushing measured throughput while preserving quality. Before trials,
record hypotheses, fixed input hashes, settings, acceptance criteria, and resource
conditions in a timestamped experiment journal. Record every change, raw aggregate
measurement, quality check, failed trial, rollback, and selection decision. Use
matched inputs and counterbalanced order; do not change success criteria after
seeing results. Keep private inputs, credentials, and per-photo identifiers out
of Git. Prefer the fastest reproducibly correct configuration, not the highest
worker count.

## Performance Diagnosis - USE Method

**TRIGGER**: When user reports: slow, latency, performance degraded, timeout, lag, unresponsive

**RECOMMENDED STEPS** (in this order):

1. **Check OpenMemory FIRST** for existing fix:
   ```
   openmemory_query("<service> <symptom> solved fix", k=5)
   ```
   If found → Report it was already solved, don't re-investigate

2. **Run USE Method** via orchestrator:
   ```bash
   scripts/perf/diagnose.sh --target <context>
   ```
   Contexts: `proxmox-vm:116` (HAOS), `proxmox-vm:108` (K3s VM), `k8s-pod:ns/pod`, `ssh:root@host.maas`

3. **Follow the flowchart** - don't skip to conclusions:
   - Check Errors → Utilization → Saturation (E→U→S order)
   - Check ALL resources (CPU, Memory, Disk, Network, GPU)
   - Check BOTH layers for VMs/containers (workload + host)

4. **Store resolution** in OpenMemory if new issue solved:
   ```
   openmemory_lgm_store(node="act", content="<service> <symptom> - SOLVED. Fix: <resolution>", tags=["performance", "solved"])
   ```

**ANTI-PATTERNS**:
- Jumping to "it's probably network" without data
- Skipping USE Method to check app logs first
- Not checking OpenMemory for previous fixes
- Stopping after finding one issue without checking other resources

**Note**: These are strong recommendations. Skip with explicit justification if user requests specific investigation (e.g., "just check the logs").

**Reference**: `docs/methodology/performance-diagnosis-runbook.md`

## Service-Specific Update Policies

### Frigate NVR
- Runs as a K3s pod (namespace `frigate`) pinned to `k3s-vm-pumped-piglet-gpu` via nodeSelector
- Detector: ONNX on RTX 3070 (`nvidia.com/gpu: 1`) — Coral TPU no longer used by Frigate
- Manifests: `gitops/clusters/homelab/apps/frigate/` (Flux-managed)
- URL: https://frigate.app.home.panderosystems.com
- **DEPRECATED**: Frigate previously ran as LXC 113 on fun-bedbug; that LXC is gone. Migration history is in `docs/runbooks/frigate-migration-to-still-fawn-k3s.md` and `scripts/frigate/virtiofs-import/`.
- Reference: `docs/reference/frigate-upgrade-decision-framework.md` (parts about LXC 113 are historical)

### Coral USB TPU - CRITICAL
**NEVER test the Coral from a Proxmox host while a VM/LXC has it passed through!**
- Corrupts Coral state ("did not claim interface 0")
- ONLY FIX: Physical unplug/replug
- Coral USB is currently passed through to `k3s-vm-still-fawn` (VMID 108 on still-fawn). It is **not** in use by Frigate anymore (Frigate uses RTX 3070 ONNX detector); check whether any pod still needs it before touching.

### GPU Passthrough (VFIO)
**MANDATORY FIRST**: Check BIOS VT-d
```bash
ls /sys/kernel/iommu_groups/ | wc -l  # If 0 → VT-d disabled in BIOS
```
- **ASUS BIOS**: Advanced → System Agent Configuration → VT-d → Enabled
- VT-x (CPU virt) ≠ VT-d (I/O virt) - VMs work with VT-x only, passthrough needs VT-d
- Reference: `proxmox/guides/nvidia-RTX-3070-k3s-PCI-passthrough.md`

## Proxmox Host Inventory
| Hostname | Role | Key Hardware |
|----------|------|--------------|
| still-fawn.maas | K3s VM host | AMD Radeon GPU (VAAPI), Coral USB TPU (idle — was Frigate) |
| pumped-piglet.maas | K3s VM host | RTX 3070 GPU — runs Frigate pod (ONNX detector) |
| chief-horse.maas | HAOS host (VMID 116) | - |
| fun-bedbug.maas | LXC host | (formerly hosted Frigate LXC 113 — now decommissioned) |
| pve.maas | K3s + LXC host | OPNsense, MAAS, cloudflared, docker LXC, k3s-vm-pve |
| rapid-civet.maas | (intentionally offline) | - |
