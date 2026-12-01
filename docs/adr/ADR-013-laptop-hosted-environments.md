# ADR-013 — Laptop-hosted environments: no cloud VM, no shared dev server

> **Repo path:** `docs/adr/ADR-013-laptop-hosted-environments.md` · Template: SAD Appendix A (Nygard format)
> Working text. It will be humanized when it is copied into the M3 PDF "Design changes" section.

| Field | Value |
|---|---|
| **Status** | Accepted |
| **Date** | 1 Dec 2026 |
| **Deciders** | Group 7SE2 (Moaz Wael, Shahd Osama, Youstina Mamdouh, Zeyad Mohamed, David Atif) |
| **Refines** | D8-1 (one Linux cloud VM for the demo), SAD §3.5 Deployment view, Table 3.12 (environments) · **Replaces** D-M3-2 (shared dev VM) |

## Context
The SAD placed the demo on one rented Linux VM (e.g., Azure for Students) with Supabase Storage. M3 planning added a shared dev VM deployed from `dev`. In H-02 Azure for Students did not activate and asked for payment verification; other clouds with always-free VMs (Oracle, Google, AWS) also require a card. What the M3 rubric actually requires: the prototype runs **with one documented command** (`docker compose up`). It does not require cloud hosting. All five laptops have 16 GB RAM or more and run Docker.

## Alternatives considered
| Option | Pros | Cons |
|---|---|---|
| Cloud VM (Azure/Oracle/GCP/AWS) | Always-on shared URL | Card or verification needed — blocked |
| GitHub Codespaces as shared host | Free monthly quota on personal accounts | Stops when idle, quota runs out fast on 4 cores, not a persistent shared DB |
| **Everyone runs the full stack locally; the final demo runs on one laptop; a free Cloudflare Quick Tunnel gives a temporary public HTTPS URL when needed (chosen)** | Zero cost; exactly the graders' path (`git clone && docker compose up`); no SSH keys or deploy pipeline to maintain | No always-on shared environment; the demo depends on one laptop |

## Decision
1. **Local** (`compose.yaml` + auto-loaded `compose.override.yaml`) on every laptop, same seed manifest → identical users, categories, zones and crews (fixed UUIDs).
2. **Demo** = `compose.yaml` + `compose.demo.yaml` on the presenter's laptop (Moaz, 32 GB; any member can run it): built images, no hot reload, web console served by the gateway, MinIO storage, live providers (`SMS_PROVIDER=android_gateway`, `PUSH_PROVIDER=fcm`, `VOICE_PROVIDER=webrtc`, `GEOCODER_PROVIDER=nominatim`). Phones join by `adb reverse` (USB/emulator) or the laptop's LAN IP on the same Wi-Fi/hotspot.
3. **Temporary public URL** (only if a device is not on the same network): optional compose service `tunnel` (`cloudflare/cloudflared`, `profiles: [tunnel]`) running a Quick Tunnel to the gateway — no account, random `trycloudflare.com` HTTPS URL, testing use only.
4. **MinIO in every environment.** Supabase Storage is dropped from the demo.
5. Removed from the plan: `compose.shared.yaml`, `.github/workflows/deploy-shared.yml`, the VM, team SSH keys, the deploy key, `make pull-shared-db`, `infra/scripts/tunnel.sh`. Integration across members happens on `dev` through CI plus each member running `dev` locally; gate demos are run on the presenter's laptop from the gate commit.
6. To share a bug's data: `make db-dump` / `make db-restore` (a local `pg_dump` file, shared offline like other team files; never committed).

## Rationale
It removes the last paid dependency, matches the rubric's one-command rule literally, and cuts setup work (VM, SSH, deploy workflow) from a 9-day schedule. The architecture is unchanged: same containers, networks (`edge`, `backend`), health checks and secrets handling; only the host node changes from a cloud VM to a laptop.

## Consequences
- **Positive:** zero cost; fewer moving parts; graders reproduce exactly what we demo.
- **Negative:** no always-on shared server; teammates cannot browse someone else's data unless a dump or a tunnel is shared; HTTPS only through the tunnel.
- **Risks:** demo laptop failure → a second member rehearses the demo on their laptop before 9 Dec (R-M3-8). Quick Tunnels have no uptime guarantee → used only as an extra, not for the core demo.
- **Follow-up / ripple:** CLAUDE.md §3, §9; Kickoff Plan §1.2, §1.3, §2.1, §5.5; tracker D-M3-2 and P7-01; `architecture.md` §8 environments table; SAD Figure 12 / Table 3.12 notes in the M3 report ("host = presenter laptop; storage = MinIO", P7-05 updates `deployment.mmd`).
