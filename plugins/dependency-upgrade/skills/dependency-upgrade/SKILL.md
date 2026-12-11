---
name: dependency-upgrade
description: Use when the user wants to upgrade outdated dependencies, work through a long npm outdated / pip list --outdated / cargo outdated report, or asks why an upgrade broke something.
---

# Dependency Upgrade

Upgrading dependencies is where small changes cause big, confusing breakage. This skill upgrades in small, verified steps instead of one giant leap.

## When to Use This Skill

- The user asks to upgrade dependencies, or pastes a long outdated-package report.
- A project has drifted several versions behind and needs a plan rather than a one-shot update.
- An upgrade already broke the build and the user wants to find which package did it.

## What This Skill Does

1. **Establishes a baseline**: runs the project's own tests, build and typecheck before changing anything, so a later failure can be attributed to a specific step.
2. **Orders the work by risk**: patches first, then minors, then dev-only tooling, then majors one at a time with the changelog read before installing.
3. **Verifies after every step**: install, run the project's own checks, commit that step alone, so a bad step can be reverted by itself.
4. **Reports honestly**: what moved, what was skipped and why, what broke and how it was handled, and which risky majors remain.

## How to Use

### Basic Usage

Ask for a careful upgrade plan, for example "upgrade this project's dependencies, carefully". The skill starts with the baseline, builds the ordered plan from the ecosystem's own outdated report, and works through it one step at a time.

### Example

A Node project with 40 outdated packages, 6 of them majors. The skill upgrades the patches and minors in two commits and runs the tests after each, then takes the 6 majors one at a time, reading each changelog first. When one major breaks the build, it reports the error and rolls that step back instead of forcing it.

## Requirements

- A clean working tree, or the user's agreement on what is uncommitted, so the lockfile can serve as the rollback point.
- The project's own checks, runnable from the command line.
- The ecosystem's outdated report command: `npm outdated`, `pnpm outdated`, `pip list --outdated`, `cargo outdated` or `bundle outdated`.

## Safety

- Never run an upgrade-everything command across majors without explicit approval.
- Never edit a lockfile by hand to force a resolution.
- Never claim an upgrade worked because the install exited 0; only the project's own checks prove that.
