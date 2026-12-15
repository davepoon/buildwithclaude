# Change plan: checkout 1.4.2 -> 1.4.3

- Owner: on-call payments rotation (primary: r. example)
- Change: image-only bump, registry.example.com/checkout:1.4.2 -> 1.4.3.
  No config change; config unchanged, code only. No data migration,
  stateless service.
- Blast radius: Deployment/prod/checkout, 4 replicas, one namespace.
- Canary: 1 replica for 15 minutes, watch error rate and p95 latency,
  then full rollout.
- Rollback trigger: roll back if error rate > 2% for 5 minutes or
  p95 latency above 800ms for 5 minutes.
- Previous version: registry.example.com/checkout:1.4.2 (last known good).
- Revert: kubectl rollout undo deployment/checkout -n prod
- Rollback time estimate: 5 minutes including propagation.
- After rollback, verify error rate back under 0.5% and run the smoke
  test against /readyz; watch the checkout dashboard for 15 minutes.
