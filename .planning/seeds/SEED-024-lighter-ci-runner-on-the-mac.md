---
id: SEED-024
status: dormant
planted: 2026-11-29
planted_during: "v1.2, owner's question on why the Mac runners are virtual machines and not Docker containers"
trigger_when: "Milestone v1.3; surface it at /gsd-new-milestone, and in any case before CI_RUNS_ON is set again for the switch to a private repository (SEED-023)."
target_milestone: v1.3
scope: small
---

# SEED-024: A lighter CI runner on the owner's Mac

## Why This Matters

The CI runners planned for after the repository goes private are two Linux
virtual machines made with Lima on the owner's Mac (`deploy/runner/`), 2 CPUs
and 6 GiB of memory each, one job per registration. A full CI run takes about
50 to 60 minutes there, against about 9 minutes on GitHub-hosted runners. The
owner finds that heavy and asked whether Docker would be lighter.

Docker was studied and set aside in the research of the private-repository
phase, for reasons that still hold:

- On a Mac, Docker already runs inside a hidden Linux virtual machine, so a
  container runner adds a layer instead of removing one.
- `firmware/build.sh` runs `docker run` with the project folder mounted. From a
  container runner that needs the Docker socket (administrator access on the
  host) and a mapping of host paths. In a virtual machine the runner and Docker
  share one system.
- Pull-request code runs on the Mac. The virtual machine has no host folder
  mounted and no Docker socket reaches macOS; a third-party runner image would
  also add a supply chain to watch.

So the question for this seed is not "Docker or virtual machine" but "how to make
the virtual machine lighter without losing that isolation".

## When to Surface

Milestone v1.3, planned before the runners are switched on again. The hosted CI
stays in place until the close of v1.4 (owner decision of 2026-11-27), so nothing
is urgent.

## Scope Estimate

**Small, mostly measurement.** Candidates to compare with the same full run, the
same tests and the same isolation rules (no host mounts, no forwarded ports, no
Docker socket on the Mac, one job per runner, no production secret or key):

- One virtual machine instead of two, with more CPUs and memory.
- Another virtual machine tool on the Mac (Colima, OrbStack, Tart), measured for
  memory use and time per run.
- Smaller memory and disk per virtual machine, and stopping them when idle.
- A shorter run: the browser shards and the coverage run are the long part; check
  whether a pull-request run can skip work the main-branch run keeps.

Record per candidate: time of a full run, memory and CPU held on the Mac while
idle and while running, and whether every isolation rule above still holds. Keep
the one-line fallback to hosted runners (`CI_RUNS_ON`).

## Breadcrumbs

- `deploy/runner/README.md`, `deploy/runner/lima-skypane-ci.yaml`,
  `deploy/runner/skypane-runner-loop.sh` (the current kit)
- `.planning/workstreams/v1-2/phases/70-private-repository-and-ci/70-RESEARCH.md`
  (options considered: VM, container runner, native macOS runner)
- `.planning/workstreams/v1-2/phases/70-private-repository-and-ci/70-MEASUREMENTS.md`
  (measured runs on the Mac)
- `.planning/seeds/SEED-023-private-repository-switch.md` (when the Mac runners
  are switched on)

## Notes

A native macOS runner stays rejected: tests need Linux and pull-request code
would run as the owner's macOS user.
