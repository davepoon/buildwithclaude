# Risk rules: what each check catches and why

Grounding: public practice only — Google SRE books (change management,
canarying, error budgets), Kubernetes and Argo CD public documentation
(immutable selectors, disruption budgets, rollout strategy semantics),
and the recurring themes of public postmortems: changes as the dominant
incident trigger, config pushes treated as harmless, deletions that
removed a protection, and rollbacks that existed on paper only. No
rule below depends on any one company's internal systems.

Severity: `critical` can take a service down or hand over access by
itself; `high` likely degrades availability or removes a protection;
`medium` needs a named verification step; `low` is informational.
Three or more findings at the top severity escalate the overall risk
one level — several mediums landing together is not a medium change.

## Availability killers

| Rule | Severity | Why |
|---|---|---|
| `replicas-to-zero` | critical | Full outage by declaration. Sometimes intended (shutdown, migration); always worth a human saying so. |
| `replicas-drastic-drop` | high | Halving capacity also halves redundancy; the next node loss or traffic bump lands on a thinner fleet. |
| `replicas-drastic-increase` | medium | Tripling replicas triples load on downstreams (DB connections, API quotas) and the bill. |
| `strategy-max-unavailable-100` | critical/high | A rolling update allowed to take every replica down at once is a restart with extra steps. |
| `strategy-max-unavailable-high`, `strategy-recreate` | medium/high | Same failure, smaller dose: Recreate guarantees a gap; >50% unavailable gambles on remaining capacity. |
| `min-ready-seconds-lowered` | medium | `spec.minReadySeconds` decreased, or removed where it was set above 0 (unset defaults to 0) on a Deployment/StatefulSet: pods count as available sooner, so the rollout proceeds and PodDisruptionBudgets see healthy pods before the app has survived any traffic. Raising it, or setting it where unset, stays clean. |
| `progress-deadline-removed` | medium | `spec.progressDeadlineSeconds` removed where it was set on a Deployment: a stuck rollout stops being reported as failed (`ProgressDeadlineExceeded`) and can sit broken indefinitely without an event anyone alerts on. Setting, raising, lowering, or leaving it unchanged stays clean. |
| `deployment-paused` | medium | Deployment `spec.paused` turned `true` where it was `false` or unset (unset defaults to `false`): the rollout freezes while the manifest applies cleanly and looks deployed, so the change silently never reaches production. Unpausing, removing it, label changes next to an unchanged value, and newly added Deployments stay clean. |
| `revision-history-limit-zero` | medium | `spec.revisionHistoryLimit` set to `0` from a positive value or unset (unset defaults to `10`) on a Deployment/StatefulSet/DaemonSet: old revisions are pruned immediately, removing `kubectl rollout undo` rollback history. Raising it, setting a positive value where unset, and unrelated label changes stay clean. |
| `pod-management-policy-parallel` | medium | StatefulSet `spec.podManagementPolicy` `OrderedReady` (or unset, which defaults to it) -> `Parallel`: pods no longer start/terminate in ordinal order, breaking ordered-bootstrap systems (quorum formation, primary-first startup) silently until a cold start. Returning to `OrderedReady` stays clean. |
| `statefulset-partition-raised` | medium | StatefulSet `spec.updateStrategy.rollingUpdate.partition` increased where it was set: only ordinals >= partition update, so raising it mid-rollout strands the lower ordinals (often the primary) on the old version indefinitely with no error. Lowering it, or setting it where unset, stays clean. |
| `daemonset-update-ondelete` | medium | DaemonSet `spec.updateStrategy.type` `RollingUpdate` (or unset, which defaults to it) -> `OnDelete`: rollouts stop being automatic, so a bad image/config lingers node by node until someone deletes each pod. Returning to `RollingUpdate` stays clean. |
| `daemonset-max-unavailable-raised` | medium | DaemonSet `spec.updateStrategy.rollingUpdate.maxUnavailable` raised substantially (percentage above 25%, or a count of at least 5 and at least 4x the previous count; unset defaults to 1): a node-level agent (CNI, log collector, CSI) can be down on many nodes at once during the rollout. Small steps stay clean. |
| `selector-change` | critical | Deployment/StatefulSet selectors are immutable; the apply fails mid-change or pods are orphaned from their controller. |
| `selector-label-mismatch` | critical | Selector does not match template labels: rejected by the API server, or pods never adopted. |
| `service-selector-change`, `service-selector-no-endpoints` | critical | A Service selecting labels no pod carries has zero endpoints — every request fails while pods look healthy. Classic "everything is green, nothing works". |
| `service-publish-not-ready` | medium | `publishNotReadyAddresses` false/unset -> `true`: pods that are not Ready are published in DNS and endpoints and start receiving traffic. Turning it off stays clean. |
| `service-health-check-port-change` | medium | `healthCheckNodePort` changed or removed on a `type: LoadBalancer`, `externalTrafficPolicy: Local` Service: the cloud load balancer's node health check can start failing every node and blackhole the Service. Unchanged ports, and Services without a Local load balancer, stay clean. |
| `pod-label-change` | medium | Labels are an API: Services, NetworkPolicies, PDBs, dashboards and alerts select on them. |
| `namespace-change` | critical | DNS names, NetworkPolicies, RBAC, quotas and hard-coded references all break at once. A move is a migration, not an edit. |
| `probe-removed` (readiness high, liveness/startup medium) | high/medium | Without readiness, traffic hits pods that cannot serve; without liveness, dead pods are never restarted. Probes are usually deleted to stop flapping — which deletes the signal, not the cause. |
| `probe-weakened` | medium | Detection time is period x failureThreshold; tripling it keeps bad pods in rotation three times longer. |
| `probe-period-stretched` | medium | On an existing readiness/liveness/startup probe (incl. init containers), `periodSeconds` raised 3x or more (unset means 10), `initialDelaySeconds` raised 3x and by at least 30s where set, or a delay of 60s or more added where unset: failure detection slows just as surely as raising the threshold. Explicit `periodSeconds: 10` replacing unset and small raises stay clean. |
| `probe-success-threshold-raised` | medium | On an existing readiness probe (incl. init containers), `successThreshold` raised 3x or more (unset means 1): a pod needs that many consecutive passes before it rejoins rotation, so recovering and new pods stay out of the Service far longer. Liveness/startup probes are not judged: the API server rejects any value but 1 there, so the apply fails loudly. Explicit `successThreshold: 1` replacing unset and small raises stay clean. |
| `probe-timeout-cut` | medium | On an existing readiness/liveness/startup probe (incl. init containers), `timeoutSeconds` cut to a third or less (unset means 1, the API minimum, so only an explicit 3s or more before can fire, including removing it back to unset): slow-but-healthy endpoints start failing probes under load. Explicit `timeoutSeconds: 1` replacing unset and small cuts stay clean. |
| `pdb-deleted`, `pdb-weakened` | high | PodDisruptionBudgets are what stand between a node drain/upgrade and a self-inflicted outage. Deleting one is invisible until the next drain. |
| `hpa-max-halved` | high | The ceiling binds exactly at the next traffic peak, when there is no time to raise it. |
| `hpa-min-halved`, `hpa-drastic-increase` | medium | Floor/ceiling moves change warm capacity, scale-up latency, cost and downstream load envelopes. |
| `pdb-unhealthy-eviction-always-allow` | medium | PDB `spec.unhealthyPodEvictionPolicy` set/changed to `AlwaysAllow` (unset defaults to `IfHealthyBudget`): voluntary disruptions can evict unhealthy pods even when the budget is exhausted, quietly weakening the protection the PDB exists for. Explicit `IfHealthyBudget`, removal back to default, and label changes stay clean. |
| `pdb-tightened` | medium | A matched PDB raises `minAvailable` or cuts `maxUnavailable` (ints compared with ints, percentages with percentages; a switch between the two is not compared because it depends on the replica count): a budget stricter than the replicas can satisfy blocks voluntary evictions, so node drains, upgrades, and rollouts stall at runtime with no error at apply time. `maxUnavailable` cut to 0 is called out as blocking every eviction. Loosening either field, unchanged budgets, and new budgets stay clean. |
| `hpa-scale-down-stabilization-cut` | medium | HPA `spec.behavior.scaleDown.stabilizationWindowSeconds` cut to under 60s, including newly set low against the 300s default: the autoscaler flaps, scaling down on a brief dip then scrambling back up under load. Raising it, explicit 300s, or removal back to default stays clean. |
| `hpa-scale-up-disabled` | medium | HPA `spec.behavior.scaleUp.selectPolicy` set to `Disabled` (unset defaults to `Max`): scale-up is off entirely, so the next traffic spike queues or sheds load at the current replica count. Re-enabling stays clean. |
| `hpa-scale-up-policy-cut` | medium | HPA `spec.behavior.scaleUp.policies` entry (matched by type and `periodSeconds`) `value` cut by 4x or more: scale-up is capped at a quarter or less of its previous rate, so a spike outruns the autoscaler. Raising the value, smaller cuts, and label changes stay clean. |
| `container-removed`, `container-port-removed` | high | Sidecars (proxy, auth, log shipping) and declared ports have consumers that fail only after the change. |
| `container-resize-policy-restart` | medium | Container `resizePolicy` entry for a resource moves to `RestartContainer` from `NotRequired`/unset: the next in-place resize restarts the container instead of resizing live, dropping in-flight work. Moving back to `NotRequired` and new containers stay clean. |
| `affinity-removed`, `tolerations-removed`, `node-selector-change` | medium | Placement guarantees vanish silently: replicas pile onto one node/AZ, or pods sit Pending on tainted/wrong nodes. |
| `affinity-required-terms-removed` | medium | On an existing workload, `nodeAffinity`/`podAntiAffinity`/`podAffinity` `requiredDuringSchedulingIgnoredDuringExecution` present before and absent/empty after while the affinity key remains (e.g. only preferred terms left): a hard placement (or, for podAffinity, co-location) guarantee silently becomes a hint. Whole-block removal is `affinity-removed`; term-level edits inside a retained required block and adding required terms stay clean. |
| `toleration-added` | medium | A pod-spec `tolerations` entry added (compared by key/operator/value/effect): the workload can now schedule onto tainted nodes -- GPU pools, control-plane-adjacent nodes, nodes reserved for another team. A wildcard toleration (empty key, `Exists`, tolerating every taint) fires the same way and is named as wildcard in the evidence. Removing a toleration and unchanged entries stay clean. |

## Config and contract breaks

| Rule | Severity | Why |
|---|---|---|
| `configmap-key-removed`, `secret-key-removed` | high | Consumers read keys at start or reload; a removed key is a crash or a silent default at the next restart — decoupled in time from the change that caused it. |
| `config-immutable-removed` | medium | A matched ConfigMap/Secret went from `immutable: true` to `false`/removed: in-place edits and kubelet watch traffic are silently re-enabled, and consumers can no longer rely on the content never changing under them. `false`/unset -> `true`, unchanged objects, and newly added objects stay clean. |
| `secret-type-change` | medium | A matched Secret's `type` changed (unset counts as `Opaque`, so unset <-> `Opaque` stays clean): the type drives validation and the required-key contract consumers rely on, e.g. `kubernetes.io/tls` retyped to `Opaque` loses the tls.crt/tls.key pairing checks. Values are never printed. |
| `configmap-value-changed`, `secret-value-changed` | medium/high | Config rotation propagates unevenly (restart vs reload vs poll). Old and new values must both work during the overlap. Values are never printed, only key names. |
| `env-var-removed` | high | The app reverts to its built-in default, which may point at the wrong upstream or disable a safeguard. |
| `env-var-changed`, `env-from-removed` | medium | Same propagation problem as ConfigMap changes; env takes effect on pod restart, so the fleet runs mixed config during rollout. `envFrom` entries are matched by source kind and name, so a still-injected source is not reported as removed. |
| `env-valuefrom-optional` | medium | A matched env var's `valueFrom.secretKeyRef`/`configMapKeyRef` (same name and key) went from required to `optional: true`: a missing key is silently skipped and the container starts without that value instead of failing to start. An optional-only flip does not also fire `env-var-changed`; a source/key retarget still does. `true` -> `false` and unchanged entries stay clean. |
| `env-from-optional` | medium | A matched `envFrom` `configMapRef`/`secretRef` went from required to `optional: true`: a missing ConfigMap/Secret is now silently skipped and the pod starts without that configuration instead of failing to start. `true` -> `false` and unchanged entries stay clean. |
| `service-port-change`, `service-targetport-change`, `service-nodeport-change`, `service-port-removed` | high | Ports are hard-coded in clients, probes and firewall rules. Add-alongside-then-migrate beats renumber-in-place. |
| `service-external-name-change` | high | `spec.externalName` changed or removed where it was set on a Service: every client of that Service name is silently redirected to a different host on the next DNS lookup, with no rollout to roll back. Setting it where unset stays clean. |
| `service-cluster-ips-change` | high | An existing Service `spec.clusterIPs` list changed or was removed. Check both address families before migrating clients. Setting the list for the first time stays clean. |
| `service-cluster-ip-change` | high | `spec.clusterIP` changed or removed where it was set on a Service, including headless transitions (`None` -> IP replaces per-pod DNS with a virtual IP; IP -> `None` removes the virtual IP consumers pinned): the address is baked into kube-proxy rules, NetworkPolicies, allowlists and hard-coded client config, and is immutable in practice. Pinning it where unset stays clean. |
| `ingress-host-change`, `ingress-tls-removed` | high | Hostnames are baked into DNS, certificates, client base URLs and bookmarks; removing TLS breaks HTTPS outright. |
| `ingress-tls-secret-change` | high | `spec.tls[].secretName` changed or removed where it was set, matched by the entry's hosts: the host is served a different certificate (wrong SANs, expired, another tenant's) or the controller default, while the Ingress still looks TLS-configured. Adding a `secretName` where unset or a new TLS entry alongside existing ones stays clean; the whole `spec.tls` block disappearing is `ingress-tls-removed`, not double-reported. |
| `ingress-backend-change` | medium | Repointing traffic is a launch decision disguised as a YAML edit. |
| `ingress-class-change` | medium | `spec.ingressClassName` changed or removed: a different controller (or the cluster default) takes over the Ingress, with different annotation semantics. Setting a class where none was set stays clean. |
| `ingress-default-backend-change` | medium | `spec.defaultBackend` added or changed: unmatched traffic that used to 404 now lands on a real Service. |
| `image-latest-or-untagged` | high | Unpinned images mean nodes run different builds at different times, and rollback cannot name what was running. Public postmortems repeat this one. |
| `image-repo-change` | medium | A new repository is a new artifact with new provenance, not a version bump. |
| `image-change` | low | The normal, healthy case: a pinned tag bump. Still recorded so the report names from/to. |
| `image-pull-secret-removed` | medium | An `imagePullSecrets` entry removed from the pod spec: running pods keep working, but new pods can no longer pull from the private registry — the failure surfaces later, under pressure, as ImagePullBackOff on the next rollout or scale-up. Adding an entry stays clean. |
| `image-pull-policy-weakened` | medium | `imagePullPolicy` weakened (Always -> IfNotPresent/Never, IfNotPresent -> Never; unset counts as the Kubernetes default for the tag): nodes keep running a stale cached image while the rollout reports success. Strengthening, and weakening to IfNotPresent on a digest-pinned image, stay clean. |
| `container-command-change` | medium | Entrypoint/flag changes fail at start, or start without the flags that set ports and config paths. |
| `resource-limits-removed` | high | One pod's leak becomes the node's OOM kill, taking neighbours with it. |
| `resource-requests-removed`, `resource-*-halved` | medium | Requests drive scheduling and HPA maths; halving limits invites throttling/OOM at peak. |
| `ephemeral-storage-cut` | medium | Container `resources.requests.ephemeral-storage` or `resources.limits.ephemeral-storage` removed or cut by 4x or more (including init containers): eviction ordering under node disk pressure changes, and a removed limit lets one pod fill the node disk. Raising it and cuts under 4x stay clean; reported once here, not by the generic resource rules. |

## State and data

| Rule | Severity | Why |
|---|---|---|
| `pvc-deleted`, `pvc-storage-shrink`, `volume-claim-template-change` | critical | PVCs cannot shrink and StatefulSet claim templates are immutable; forcing either recreates volumes. Data loss is the one incident class rollback cannot undo. `volume-claim-template-change` evidence names each template (matched by `metadata.name`) and what changed: `storageClassName`/`accessModes` retarget, storage shrink vs grow, template added (including the first on an existing StatefulSet) or removed; all fire since the field is immutable. |
| `pvc-storage-class-change`, `pvc-access-modes-change` | high | Both are effectively recreate-and-migrate operations wearing an edit's clothes. |
| `volume-removed`, `volume-mount-removed`, `volume-source-change` | high/medium | The app starts empty, loses its certs/config, or reads a different volume than intended. |
| `storageclass-reclaim-policy-delete` | high | StorageClass `reclaimPolicy` `Retain` -> `Delete` (removal counts, unset defaults to `Delete`): the next PVC deletion destroys the underlying volume and its data instead of retaining it for recovery. Moving to `Retain` stays clean. |
| `persistent-volume-reclaim-policy-delete` | high | PersistentVolume `spec.persistentVolumeReclaimPolicy` `Retain` -> `Delete` (removal counts, unset defaults to `Delete`): the next PVC deletion destroys this specific volume and its data. Returning to `Retain` stays clean. |
| `statefulset-service-name-change` | high | StatefulSet `spec.serviceName` changed or removed where it was set: the headless Service behind the pods' stable DNS names is swapped, so the apply fails (immutable in practice) or every peer-discovery address changes at once on recreate. Setting it where unset stays clean. |
| `pvc-retention-policy-delete` | high | StatefulSet `persistentVolumeClaimRetentionPolicy.whenDeleted`/`whenScaled` -> `Delete` from `Retain`/unset (unset defaults to `Retain`): PVCs that used to survive now get deleted with the StatefulSet or on scale-down, taking the data with them. Returning to `Retain` stays clean. |
| `storageclass-volume-expansion-disabled` | medium | StorageClass `allowVolumeExpansion: true -> false` or removed (unset defaults to false): volumes on the class can no longer be expanded in place, removing the recovery lever for a filling disk. Enabling expansion and unrelated parameter changes stay clean. |
| `storageclass-provisioner-change` | high | StorageClass `provisioner` changed or removed where previously set: `provisioner` is immutable in Kubernetes, so editing it fails apply or forces recreating the class with a different storage driver. Setting it where unset and unrelated label changes stay clean. |
| `pvc-volume-mode-change` | high | PersistentVolumeClaim `spec.volumeMode` changed or removed where previously set: `volumeMode` is immutable and switches how the volume is presented to pods (Filesystem vs Block), so editing it fails apply or forces recreating the claim. Setting it where unset (explicit `Filesystem`, the default) and unrelated label changes stay clean. |
| `pvc-data-source-change` | high | PersistentVolumeClaim `spec.dataSource`/`spec.dataSourceRef` changed or removed where previously set: the clone/restore origin is immutable, so editing it fails apply or forces recreating the claim from different data. Setting it where unset and unrelated label changes stay clean. |

## Access widening

| Rule | Severity | Why |
|---|---|---|
| `rbac-wildcard-added` | critical | `*` verbs/resources is admin over that scope; a compromised workload inherits it. |
| `rbac-cluster-admin-binding` | critical | cluster-admin is break-glass, not a deployment convenience. |
| `rbac-rules-added`, `rbac-subjects-added` | medium/high | Every permission grant widens the blast radius of a compromise; review for least privilege. |
| `rbac-rules-removed` | medium | A matched Role/ClusterRole loses one or more `rules` entries: every bound subject silently loses those permissions and its next API call fails with Forbidden at runtime. Rules added only, unchanged roles, and newly added roles stay clean. |
| `rbac-subjects-removed` | medium | A matched RoleBinding/ClusterRoleBinding loses a subject: it silently loses every permission the binding granted and its next API call fails with Forbidden at runtime. Subjects added is `rbac-subjects-added` instead; unchanged and newly added bindings stay clean. |
| `clusterrole-aggregation-removed` | medium | A matched ClusterRole loses its `aggregationRule`: the permissions aggregated from every matching ClusterRole silently disappear, so bound subjects lose access at runtime with no error at apply time. Adding an `aggregationRule`, unchanged roles, and newly added ClusterRoles stay clean. |
| `rolebinding-roleref-change` | high | A matched RoleBinding/ClusterRoleBinding changed `roleRef.kind`/`roleRef.name` (or dropped it): roleRef is immutable, so the diff either fails at apply or is a delete-and-recreate re-pointing every subject at a different permission set. Repointing at `cluster-admin` is `rbac-cluster-admin-binding` instead (no double-report); subjects-only changes and newly added bindings stay clean. |
| `namespace-psa-enforce-weakened` | high | A matched Namespace's `pod-security.kubernetes.io/enforce` label moved down the ladder restricted -> baseline -> privileged, or was removed where it was restricted/baseline: the Pod Security admission gate for the whole namespace is weakened or gone. Strengthening, adding the label where unset, privileged -> removed, and newly added Namespaces stay clean. |
| `service-account-change` | high | `serviceAccountName` changed, added, or removed (removal falls back to the default account): the workload's identity and API permissions change wholesale in one line. |
| `privileged-container`, `dangerous-capability-added` | critical | Privileged mode and broad capabilities (SYS_ADMIN, ALL) are container-escape paths to host root. |
| `privilege-escalation-allowed`, `host-network-enabled`, `host-pid-enabled`, `host-ipc-enabled` | high | Each removes a layer of isolation (`hostNetwork`, `hostPID`, `hostIPC` expose node network, processes, or IPC) that incident response later wishes existed. |
| `run-as-root` | high | Effective `securityContext.runAsUser` becomes 0 from a non-zero or unset value (container value overrides pod value, including init containers; removing a container override under a pod-level 0 fires): the container runs as root. Staying 0, moving between non-zero UIDs, and a pod-level 0 under an unchanged non-zero container override stay clean. |
| `readonly-root-filesystem-weakened` | medium | `securityContext.readOnlyRootFilesystem: true -> false` or removed (unset defaults to false): the root filesystem becomes writable, so a compromised process can drop binaries, rewrite config, and persist for the life of the pod. Strengthening stays clean. |
| `host-port-binding` | medium | A container port gains a `hostPort`, or an existing `hostPort` changes value: the workload becomes reachable on the node IP at that port, bypassing the Service, and scheduling can fail where the port is taken. Removing a `hostPort` stays clean. |
| `run-as-root-group` | medium | Effective `securityContext.runAsGroup` becomes 0 from a non-zero or unset value (container value overrides pod value, including init containers; removing a container override under a pod-level 0 fires): the process joins the root group and can reach group-root files/sockets. Staying 0, moving between non-zero groups, and a pod-level 0 under an unchanged non-zero container override stay clean. |
| `run-as-non-root-weakened` | medium | Effective `securityContext.runAsNonRoot: true -> false` or removed (container value overrides pod value, so removal at one level stays clean while the other still sets it; an explicit container `false` overrides a pod `true`): the admission-time check that refuses a root-running image disappears. Strengthening stays clean. |
| `fsgroup-change` | medium | Pod `securityContext.fsGroup` changed or removed where it was set: mounted volumes are re-owned under the workload (recursive chown can stall pod start) and file permissions can break. Adding a non-zero `fsGroup` where unset stays clean; landing on 0 is `fsgroup-root-group` instead (no double-report). |
| `fsgroup-root-group` | medium | Pod `securityContext.fsGroup` becomes 0 from unset or a non-zero value: mounted volumes get group-root ownership, widening who can read/write them, plus the recursive chown on first mount. Staying 0 and leaving 0 for a dedicated group (generic `fsgroup-change`) are not this rule. |
| `fsgroup-change-policy-always` | medium | Pod `securityContext.fsGroupChangePolicy` changed to `Always` from `OnRootMismatch` or unset (unset defaults to `OnRootMismatch`): the kubelet recursively chowns/chmods every file on mounted volumes at pod start, stalling startup on large volumes and rewriting permissions under the workload's data. Switching back to `OnRootMismatch`, removing the field, and unchanged values stay clean. |
| `supplemental-group-added` | medium | A pod `securityContext.supplementalGroups` entry added: the process gains group access to any file owned by that group. Removing a group stays clean; adding 0 is `supplemental-root-group-added` instead. |
| `supplemental-root-group-added` | high | Pod `securityContext.supplementalGroups` gains 0: the process joins the root group, gaining group access to every group-root-owned file on volumes and host paths. Already-present or removed root group stays clean; other added groups still report as `supplemental-group-added`. |
| `proc-mount-unmasked` | medium | Container `securityContext.procMount: Default`/unset -> `Unmasked`: masked `/proc` paths (for example `/proc/kcore`) become readable inside the container. Returning to `Default` stays clean. |
| `windows-host-process-enabled` | high | Effective `securityContext.windowsOptions.hostProcess` `false`/unset -> `true` for a container (including init containers; the container value overrides the pod value, and pod-level `windowsOptions` is the default for every container, so turning it on at pod level fires per container it newly applies to, as does removing a container-level `false` under a pod-level `true`): the container runs directly on the Windows host, outside normal container isolation. Turning it off, an explicit container `false` under a pod `true`, and unchanged values stay clean. |
| `windows-identity-change` | medium | Effective `securityContext.windowsOptions.runAsUserName`, `gmsaCredentialSpecName`, or `gmsaCredentialSpec` added, changed, or removed where set, per container including init containers (the container value overrides the pod value per field, so a pod-level change under an unchanged container override stays clean): the Windows/domain identity the container runs as swaps, changing what it can reach on the domain. Unchanged values stay clean. |
| `share-process-namespace-enabled` | medium | `shareProcessNamespace: true` merges container PID namespaces so a compromised sidecar can inspect and signal the main container's processes. |
| `host-users-weakened` | medium | Pod `hostUsers: false -> true` or removed (unset defaults to `true`): user-namespace isolation is dropped and container UIDs map directly onto host UIDs again. Enabling `hostUsers: false` or keeping it unchanged stays clean. |
| `sysctl-added` | medium | A pod `securityContext.sysctls` entry added: a kernel parameter is set for the pod, possibly beyond node defaults or rejected by admission. Removing an entry stays clean. |
| `sysctl-value-changed` | medium | An existing pod sysctl value changed: kernel behaviour (queue depths, shared-memory/message limits) is retuned under the workload with no other manifest signal. Unchanged values stay clean. |
| `seccomp-unconfined`, `apparmor-unconfined` | high | `seccompProfile`/`appArmorProfile` set to `Unconfined` (pod or container level, including explicitly adding it): the syscall filter / LSM confinement is switched off in one word. |
| `seccomp-profile-removed`, `apparmor-profile-removed` | medium | Profile deleted where it was set: confinement falls back to the node/kubelet default, which may be Unconfined. Removal stays clean when the other level (pod vs container) still confines. |
| `selinux-options-weakened` | medium | `seLinuxOptions` removed where set, or its `type`/`level` changed (pod or container level, including init containers): SELinux confinement falls back to the node/runtime default or moves to a possibly less confined label. Adding options where none were set stays clean, as does removal at one level while the other level still sets options. |
| `ephemeral-container-added` | medium | An entry added to pod-spec `ephemeralContainers` (workloads and bare Pods): a debug shell baked into the manifest ships to production with the next rollout. Removal stays clean — ephemeral containers are immutable on a running pod, so dropping one from the manifest cannot kill a debugging session already attached. |
| `resourcequota-hard-removed` | high | A `spec.hard` entry deleted: the namespace is unbounded for that resource and one runaway workload can consume the cluster. |
| `resourcequota-hard-blowup` | medium | A `spec.hard` limit raised 4x or more (quantities and plain counts alike): the namespace ceiling jumps past the capacity/budget envelope sized for the old bound. Small raises stay clean. |
| `resourcequota-hard-cut` | medium | A `spec.hard` limit cut 4x or more, or to zero (quantities and plain counts alike, units normalised): if current usage is above the new bound, rollouts, restarts and scale-ups are refused and new pods stay Pending, with no error at apply time. Usage is not in the manifests, so the rule is ratio-based. Small cuts, raises, and new quotas stay clean. |
| `resourcequota-scope-widened` | medium | A non-empty `spec.scopeSelector` (matchExpressions and/or matchLabels) removed or emptied: the quota widens from the scoped slice (e.g. one PriorityClass) to every pod in the namespace, so workloads it never governed can be refused at admission. Adding a selector (narrowing), unchanged selectors, and new quotas stay clean. |
| `limitrange-entry-removed` | high | A `spec.limits[]` entry (Container/Pod/PersistentVolumeClaim) deleted: new objects get no default requests/limits and no ceiling. |
| `limitrange-max-removed` | high | A `max` ceiling deleted from an entry: one object can now claim far more of a node than the namespace was sized for. |
| `limitrange-max-blowup` | medium | A `max` ceiling raised 4x or more: node capacity and quota envelopes sized for the old ceiling no longer hold. Small raises (2 -> 3) stay clean. |
| `limitrange-min-raised` | medium | A matched entry's `min` for a resource raised 4x or more, or newly added where the entry had no floor for it: admission rejects every container/pod requesting less than the new floor at its next rollout or restart, while the LimitRange itself applies cleanly. Lowering or removing `min`, small raises, unchanged LimitRanges, and new LimitRanges stay clean. |
| `limitrange-ratio-raised` | medium | A matched entry's `maxLimitRequestRatio` for a resource raised 4x or more, or removed: containers may burst far past their requests relative to what they reserve, past the envelope the namespace was sized for. Small raises, lowering, adding a ratio where none existed, unchanged LimitRanges, and new LimitRanges stay clean. |
| `limitrange-default-removed` | medium | `default`/`defaultRequest` entries deleted: containers that omit resources silently lose their defaults, changing scheduling and eviction math. |
| `dns-policy-change` | medium | `dnsPolicy` leaving the ClusterFirst family (to Default/None; unset counts as ClusterFirst): in-cluster service-name resolution changes silently. Removing an explicit ClusterFirst is a no-op and stays clean. |
| `service-links-disabled` | medium | Pod-template `enableServiceLinks` true/unset (default true) -> `false`: injected `<SVC>_SERVICE_HOST`/`_PORT` env vars vanish from every container, silently breaking apps that read them for service discovery. Restoring it (`false` -> `true`/removed) and unrelated label changes stay clean. |
| `pod-hostname-fqdn-change` | medium | Changing a previously set `setHostnameAsFQDN` switches the hostname format scripts and peers may expect. Removing true restores the default false. First-time settings stay clean. |
| `pod-hostname-change` | medium | Pod-template `hostname`/`subdomain` changed or removed where previously set: together they form the pod DNS identity peer discovery hard-codes, so changing either moves every peer address at once. Setting either where unset and unrelated label changes stay clean. |
| `host-aliases-change` | medium | A `hostAliases` entry added or changed: pod-local hostname resolution is overridden, so traffic to a service name can land on an arbitrary IP, bypassing the Service. Removing an entry restores normal resolution and stays clean. |
| `dns-nameservers-change` | medium | `dnsConfig.nameservers` changed (including set from unset): every lookup the pod makes goes to a different resolver; cluster service names may stop resolving and queries leak to the new operator. |
| `runtime-class-change` | medium | `runtimeClassName` removed or swapped: the sandbox/isolation class changes under the workload. Adding one stays clean. |
| `pod-overhead-raised` | medium | Pod-spec `overhead` entry added where unset, or an existing entry raised by 4x or more: extra CPU/memory charged to scheduling and quota silently shrinks pods per node and can exhaust namespace quota. Removing or lowering overhead, small raises under 4x, unchanged overhead next to a label change, and newly added workloads stay clean. |
| `pod-resource-claims-change` | medium | Pod-spec `resourceClaims` entry added, or an existing entry's `resourceClaimName`/`resourceClaimTemplateName` changed or dropped (matched by entry `name`): Dynamic Resource Allocation changes which scarce devices (such as GPUs) the pod schedules onto and can strand it Pending if the claim or template is missing. Removing a claim, unchanged claims next to a label change, and newly added workloads stay clean. |
| `pod-active-deadline-relaxed` | medium | Pod-spec `activeDeadlineSeconds` removed where previously set, or raised by 4x or more: pods that were force-killed after a deadline can run indefinitely or hold node resources far longer when wedged. Adding a deadline where unset, lowering it, small raises under 4x, unchanged deadlines next to a label change, and newly added workloads stay clean. |
| `priority-class-removed` | medium | `priorityClassName` deleted: pods fall back to priority 0 and lose preemption/eviction fights. |
| `priority-class-lowered` | medium | `system-node-critical`/`system-cluster-critical` swapped for a lower class. Custom-class comparisons need cluster knowledge and are not judged. |
| `priorityclass-value-lowered` | medium | PriorityClass `value` lowered where it was set: every pod using the class is demoted in preemption/eviction fights with no workload manifest change. Raising the value stays clean. |
| `priorityclass-preemption-policy-never` | medium | PriorityClass `preemptionPolicy` `PreemptLowerPriority`/unset -> `Never`: pods on the class can no longer preempt lower-priority pods and may stay Pending under node pressure. Returning to `PreemptLowerPriority` stays clean. |
| `priorityclass-global-default-enabled` | medium | PriorityClass `globalDefault` false/unset -> `true`: the class suddenly applies to every pod in the cluster that does not name one, re-ranking scheduling for workloads nobody edited. Removing `globalDefault` stays clean. |
| `hpa-scale-target-change` | high | HPA `spec.scaleTargetRef` apiVersion/kind/name changed or removed where set: autoscaling silently moves to a different workload, the old target stops scaling under load and the new one inherits bounds/metrics tuned for something else. Adding a field where unset and replica tuning within thresholds stay clean. |
| `pdb-selector-widened` | high | PDB `spec.selector` non-empty (matchLabels/matchExpressions) -> empty `{}` (selects every pod in the namespace, drains block on pods the budget was never written for) or removed/null (selects no pods, protection silently gone). Narrowing empty -> scoped and adding matchLabels stay clean; PDB selectors are mutable, so the generic workload `selector-change` rule does not apply. |
| `scheduling-gate-added` | medium | A pod `schedulingGates` entry added: gated pods stay Pending until an external controller removes the gate; if nothing does, the rollout stalls with no error. Removing a gate stays clean. |
| `readiness-gate-removed` | medium | A pod `readinessGates[].conditionType` present before and absent after: pods can become Ready and receive traffic before the external readiness signal (such as load-balancer target registration) is satisfied. Adding or keeping gates and unrelated label changes stay clean. |
| `preemption-policy-never` | medium | `preemptionPolicy` unset/`PreemptLowerPriority` -> `Never`: the workload can no longer preempt lower-priority pods and may stay Pending under node pressure. |
| `preemption-policy-preempt-lower-priority` | medium | `preemptionPolicy` `Never` -> `PreemptLowerPriority` or removed (unset means `PreemptLowerPriority`): the workload can now evict lower-priority pods under node pressure. Removing an explicit `PreemptLowerPriority`, unchanged `Never` next to a label change, and newly added workloads stay clean. |
| `topology-spread-removed` | medium | A `topologySpreadConstraints` entry (matched by `topologyKey`) deleted: replicas can pile onto one zone/node again. |
| `topology-spread-schedule-anyway` | medium | `whenUnsatisfiable: DoNotSchedule -> ScheduleAnyway` (removal counts, it is the default): the hard spread guarantee becomes best-effort. |
| `topology-spread-max-skew-raised` | medium | `maxSkew` raised 3x or more (1 -> 10): most replicas can land in one domain while the constraint still passes. Small raises (1 -> 2) stay clean. |
| `topology-spread-min-domains-lowered` | medium | `topologySpreadConstraints` entry (matched by `topologyKey`) `minDomains` lowered or removed where previously set: pods can concentrate in fewer domains than designed. Raising `minDomains`, setting it where unset, and newly added constraints stay clean. |
| `termination-grace-period-cut` | medium | `terminationGracePeriodSeconds` cut to a quarter or less (60 -> 5; unset counts as the 30s default): in-flight requests get SIGKILLed mid-drain. Small trims (60 -> 45) stay clean. |
| `prestop-hook-removed` | medium | A container's `lifecycle.preStop` hook deleted: the drain/deregistration step before SIGTERM silently disappears. |
| `poststart-hook-removed`, `poststart-hook-changed` | medium | A container's `lifecycle.postStart` hook deleted or its exec/httpGet/tcpSocket target swapped: startup setup (migrations, warmup, registration) silently drops or runs a different command. Adding a hook where unset stays clean. |
| `interactive-terminal-enabled` | medium | Container `stdin` or `tty` unset/false -> `true` (incl. init containers): an interactive terminal surface production rarely needs. `stdinOnce` alone is out of scope (no effect without `stdin`); turning either off stays clean. |
| `working-dir-change` | medium | Container `workingDir` changed, removed, or added where unset (incl. init containers): relative config/data paths silently resolve from a different start directory. Unchanged stays clean. |
| `mount-propagation-bidirectional` | medium | A volumeMount `mountPropagation` unset/`None`/`HostToContainer` -> `Bidirectional` (matched by name/mountPath, incl. init containers; a newly added Bidirectional mount on an existing container fires too): mounts created inside the container propagate back to the host. Switching away stays clean. |
| `stop-signal-change` | medium | Container `lifecycle.stopSignal` changed, removed, or added where unset (incl. init containers; adding overrides the image `STOPSIGNAL`/SIGTERM default): an app that only handles the old signal can ignore shutdown until SIGKILL. Unchanged stays clean. |
| `volume-subpath-change` | medium | A volumeMount `subPath`/`subPathExpr` changed, added, or removed on an existing mount (matched by name/mountPath, incl. init containers): the container silently reads/writes a different subdirectory. A wholly new mount and unchanged mounts stay clean. |
| `volume-mount-writable` | medium | A volumeMount `readOnly: true` -> `false`/removed on an existing mount (matched by name/mountPath, incl. init containers): the container can write to data it could only read, including shared config/secret volumes. A wholly new writable mount and switching to `readOnly: true` stay clean. |
| `volume-mount-recursive-readonly-weakened` | medium | A volumeMount `recursiveReadOnly` weakened on an existing mount (matched by name/mountPath, incl. init containers): `Enabled` -> `IfPossible`/`Disabled`/removed, or `IfPossible` -> `Disabled`/removed (unset means `Disabled`, the API default), so submounts under a read-only mount can become writable. Strengthening and wholly new mounts stay clean. |
| `container-port-protocol-change` | medium | A container port `protocol` changed on an existing port (matched by containerPort, unset means TCP, incl. init containers): probes and Service traffic speak the wrong protocol and the port silently stops answering. Explicit `protocol: TCP` replacing unset, dual TCP+UDP pairs, and added/removed port entries stay clean. |
| `termination-message-change` | medium | Container `terminationMessagePolicy` changed (unset means `File`) or `terminationMessagePath` changed (unset means `/dev/termination-log`), incl. init containers: the crash evidence in the pod termination message moves or changes shape. Spelling either default out explicitly stays clean. |
| `volume-source-optional` | medium | A matched volume's `secret`/`configMap` source (same name) went from required to `optional: true`: a missing Secret/ConfigMap is silently skipped and the pod starts with an empty mount instead of failing. An optional-only flip does not also fire `volume-source-change`; a source retarget still does. `true` -> `false` and unchanged volumes stay clean. |
| `projected-volume-source-optional` | medium | A matched projected volume's `secret`/`configMap` source (same name) went from required to `optional: true`: a missing Secret/ConfigMap is silently skipped and the projected files never appear at the mount path. An optional-only flip does not also fire `volume-source-change`; a source retarget still does. `true` -> `false` and unchanged projected volumes stay clean. |
| `projected-volume-source-change` | medium | On an existing projected volume (matched by volume name), a source identity (`secret/<name>`, `configMap/<name>`, `serviceAccountToken/<path>/<audience>`, `downwardAPI/<field paths>`, `clusterTrustBundle/<name>`) removed or replaced: files at the same mount path disappear or come from elsewhere. An added source, a wholly new projected volume, and unchanged sources stay clean; `items`-only path remaps inside an unchanged source are out of scope. |
| `volume-default-mode-widened` | medium | On an existing volume (matched by name, same source kind), a `secret`/`configMap`/`projected`/`downwardAPI` `defaultMode` gains permission bits (unset means `0644`, so adding a wider mode or removing a narrower one fires; octal-digit values like `644` are read as the mode meant): mounted credentials/config become readable or writable by more of the pod. Narrowing and explicit `0644` replacing unset stay clean. |
| `emptydir-sizelimit-removed` | medium | On an existing emptyDir volume (matched by name, both sides emptyDir), `sizeLimit` removed or raised 4x or more (quantities parsed like the ResourceQuota rules): a runaway writer fills the node disk and evicts neighbours. Lowering, a small raise, a `medium` change, and a wholly new volume stay clean; a kind swap is `volume-source-change`. |
| `hostpath-volume-added` | high | An existing volume (matched by name) gains a `hostPath` source, or an existing hostPath `path`/`type` changes: the container silently gets node filesystem access it did not have. A wholly new hostPath volume and removing hostPath stay clean for this rule (the generic `volume-source-change` still names the swap). |
| `csi-volume-retargeted` | high | An existing volume (matched by name) gains a `csi` source, or an existing CSI `driver`/`volumeHandle` changes (including dropping the handle): the container silently reads/writes a different underlying volume at the same mount path. A wholly new CSI volume, removing the `csi` source, `readOnly` flips, and `volumeAttributes` changes stay clean for this rule (the generic `volume-source-change` still names the swap). |
| `networkpolicy-deleted`, `networkpolicy-allow-all` | high | Deleting a policy or adding an allow-all rule cancels segmentation silently; nothing breaks, which is the problem. |
| `networkpolicy-rule-removed` | medium | A matched NetworkPolicy loses an `ingress` or `egress` entry: the dropped traffic path is silently denied once the policy applies. Entries added, unchanged policies, and newly added policies stay clean. |
| `networkpolicy-pod-selector-widened` | high | `spec.podSelector` non-empty (`matchLabels`/`matchExpressions`) -> empty `{}` or removed: the policy now selects every pod in the namespace, governing neighbours it was never written for. Narrowing stays clean. |
| `networkpolicy-types-removed` | medium | Dropping a policyType stops enforcing that direction entirely. |
| `service-exposure-change` | medium | ClusterIP -> LoadBalancer/NodePort publishes a service that may never have been hardened for outside traffic. |
| `service-source-ranges-widened` | high | `loadBalancerSourceRanges` removed, or given a range no old range covers (`/32 -> /0`, or a new range added): the load balancer's source allowlist opens up. Dropping or tightening a range, or adding an allowlist where there was none, stays clean. |
| `service-external-ips-added` | high | Service `spec.externalIPs` gains an entry not present before: traffic to that IP is routed directly to the Service, bypassing LoadBalancer/Ingress controls and risking traffic interception. Removing entries and unrelated label changes stay clean. |
| `service-load-balancer-class-change` | high | Service `spec.loadBalancerClass` changed or removed where previously set: the class selects the provisioning load-balancer implementation and is immutable, so editing it fails apply or forces recreating the Service and dropping its load balancer/address. Setting it where unset and unrelated label changes stay clean. |
| `service-ip-family-change` | high | Service `spec.ipFamilyPolicy`/`spec.ipFamilies` changed or removed where previously set: IP family fields are immutable in practice, so editing them fails apply or forces recreating the Service, and a single-stack/dual-stack flip can break clients that only resolve one family. Setting either where unset and unrelated label changes stay clean. |
| `service-load-balancer-ip-change` | high | Service `spec.loadBalancerIP` changed or removed where previously set: the provisioned address is pinned, so editing it can fail apply or force recreating the load balancer at a new address, breaking DNS and client allowlists. Setting it where unset and unrelated label changes stay clean. |
| `service-lb-node-ports-disabled` | medium | Service `spec.allocateLoadBalancerNodePorts` explicit `true` -> `false` or removed: NodePorts stop being allocated for the LoadBalancer Service, breaking node-level health checks and node-port consumers silently. Setting it where unset, `false` -> `true`, and unrelated label changes stay clean. |
| `service-traffic-policy-change` | medium | `externalTrafficPolicy` changed either way (unset counts as `Cluster`): `Cluster -> Local` can blackhole nodes with no local endpoint; `Local -> Cluster` loses the client source IP. |
| `service-internal-traffic-policy-change` | medium | `spec.internalTrafficPolicy` changed or removed where it was set on a Service: in-cluster routing flips between Cluster and Local, which can blackhole callers on nodes without a local endpoint or concentrate load unexpectedly. Setting it where unset stays clean. |
| `service-traffic-distribution-change` | medium | `spec.trafficDistribution` changed or removed where it was set on a Service: in-cluster traffic is re-routed across zones/nodes, changing latency and cross-zone costs for every caller. Setting it where unset stays clean. |
| `service-session-affinity-timeout-cut` | medium | `spec.sessionAffinityConfig.clientIP.timeoutSeconds` cut by 4x or more where previously set on a Service: sticky affinity expires far sooner, breaking in-pod sessions for clients reconnecting after a short idle gap. Raising it, smaller cuts, and setting it where unset stay clean. |
| `service-port-app-protocol-change` | medium | A named Service port's `appProtocol` changed or removed where previously set, matched by port name: load balancers and service meshes reinterpret the port protocol, which can break TLS passthrough, HTTP/2 negotiation, or health checks. Setting it where unset and newly added ports stay clean. |
| `service-port-protocol-change` | medium | A named Service port's `protocol` effectively changed, matched by port name with unset counting as `TCP`: the transport clients must use changes with no port number changing. Removing an explicit `TCP`, setting `TCP` where unset, and newly added ports stay clean; removing `UDP`/`SCTP` fires. |
| `service-exposure-removed` | medium | Service `spec.type` `LoadBalancer`/`NodePort` -> `ClusterIP`/unset/`ExternalName`: the external endpoint and node ports are deleted, breaking external clients and DNS. Moves between `LoadBalancer` and `NodePort` are covered by `service-exposure-change` only. |
| `service-session-affinity-removed` | medium | `sessionAffinity: ClientIP` removed or set to `None`: sticky sessions silently stop sticking. Enabling affinity stays clean. |
| `webhook-failure-policy-weakened` | high | A webhook's `failurePolicy` `Fail` -> `Ignore` or removed (unset defaults to `Ignore`), matched by webhook name on Mutating/ValidatingWebhookConfiguration: the webhook silently stops enforcing whenever it errors or times out, while still looking present. Strengthening to `Fail` stays clean. |
| `webhook-selector-widened` | medium | A webhook's `namespaceSelector`/`objectSelector` `matchLabels` dropped to empty/absent where previously non-empty: the webhook now applies to every namespace/object in scope, including workloads never subject to it. Narrowing or relabeling stays clean. |
| `apiservice-backend-change` | high | APIService `spec.service.name`/`namespace` changed or removed where set: the aggregated API group is served by a different backend (or none), redirecting kubectl and controllers with no rollout to roll back. |
| `apiservice-cabundle-removed` | medium | APIService `spec.caBundle` removed where it was set: the aggregator can no longer verify the backend's serving certificate. Rotating the bundle (changed but present) stays clean. |
| `apiservice-group-version-change` | high | APIService `spec.group`/`spec.version` changed where set: clients of the old group/version lose their endpoint and the new registration may shadow another. |

## Lifecycle

| Rule | Severity | Why |
|---|---|---|
| `resource-deleted` | medium–critical by kind | Deletion removes function/protection immediately; dependents fail at their next request or restart. Deprecate, watch for consumers, then delete. |
| `resource-created` | low/medium | New resources need ownership labels and least-privilege review; new RBAC/NetworkPolicy/Namespace creations get medium. |
| `finalizer-removed` | medium | A `metadata.finalizers` entry removed (evidence names it): whatever external cleanup the finalizer guaranteed (cloud load balancer, volume, DNS record) can now be skipped on deletion, leaking the external resource. Adding a finalizer stays clean. |
| `owner-reference-removed` | medium | A `metadata.ownerReferences` entry removed (matched by uid, falling back to kind+name), or `blockOwnerDeletion: true -> false`/removed on a matched reference: garbage collection no longer cascades, so deleting the owner orphans the dependent. Adding a reference stays clean. |

## Scheduled jobs and GitOps

| Rule | Severity | Why |
|---|---|---|
| `cronjob-suspended` | high | A suspended CronJob silently stops running; for a billing, cleanup, or report job nobody notices until the missing output is noticed. |
| `cronjob-schedule-frequency` | high | Estimated run rate up 4x or more (e.g. hourly -> every minute is 60x): downstream load, cost, and duplicate-work risk scale with it. Frequency is estimated from the cron expression, aliases included. |
| `cronjob-schedule-changed` | medium | Any other schedule move: a slower cadence can starve consumers of the job's output, a shifted one can collide with other batch windows. |
| `cronjob-concurrency-allow` | medium | `Forbid`/`Replace` -> `Allow` (including removing the field, which defaults to Allow) lets runs overlap a job written assuming it never overlaps itself. |
| `argocd-prune-enabled` | critical | The next sync deletes resources Argo CD thinks are orphaned; after a path or chart change that can be a whole namespace's worth of "orphans". |
| `argocd-destination-change` | critical | Pointing an Application at a different cluster/namespace is a migration wearing an edit's clothes. |
| `argocd-target-revision-unpinned` | high | Pinned tag/SHA -> branch or `HEAD`: deploys become "whatever landed most recently" and rollback cannot name what was running. A pinned-tag bump stays clean. |
| `argocd-source-change` | high | New `repoURL`/`path` means a different manifest set; combined with prune, the old source's resources become deletion candidates. |
| `argocd-automated-sync-enabled`, `argocd-selfheal-enabled` | medium | Human-approved deploys become automatic; selfHeal reverts manual incident fixes while you are making them. |
| `job-parallelism-blowup` | medium | `parallelism` up 4x or more (unset counts as 1; CronJob `jobTemplate` included): fan-out against the same downstream jumps in one change. |
| `job-completions-blowup` | medium | `completions` up 4x or more: total work grows far past the reviewed scope. |
| `job-backoff-limit-blowup` | medium | `backoffLimit` up 3x or more, counting removal of an explicit small limit (unset defaults to 6): a failing job retries far longer, re-hammering its downstream. |
| `job-active-deadline-removed` / `job-active-deadline-blowup` | medium | Deadline removed (a hung job hangs until a human notices) or raised 4x or more. |
| `job-ttl-after-finished-cut` | medium | `ttlSecondsAfterFinished` set where unset, or cut 4x or more (CronJob `jobTemplate` included): finished Jobs and their logs are deleted before anyone debugs a failure. Raising/removing the TTL stays clean. |
| `job-completion-mode-change` | medium | `spec.completionMode` switched between `Indexed` and `NonIndexed`/unset (unset defaults to `NonIndexed`; CronJob `jobTemplate` included): completion tracking changes and the field is immutable on an existing Job, so apply fails or recreates the Job and re-runs or loses in-flight work. Explicitly setting `NonIndexed` where unset and unrelated label changes stay clean. |
| `job-pod-failure-policy-weakened` | medium | `spec.podFailurePolicy` removed where set, or a rule with `action: FailJob` dropped from `spec.podFailurePolicy.rules` (CronJob `jobTemplate` included): known-fatal pod failures retry until `backoffLimit` instead of failing the job fast, masking the real failure. Adding a policy/rules and label changes stay clean. |
| `job-pod-replacement-policy-weakened` | medium | `spec.podReplacementPolicy` moved from `Failed` to `TerminatingOrFailed` or removed where `Failed` was set (unset defaults to `TerminatingOrFailed`; CronJob `jobTemplate` included): a replacement pod starts while the old one is still terminating, so two pods can write the same shard/output. Moving to `Failed` and setting it where unset stay clean. |
| `job-manual-selector-enabled` | medium | `spec.manualSelector` turned `true` where it was `false` or unset (unset defaults to `false`; CronJob `jobTemplate` included): the Job controller stops managing the pod selector, so pods not matching the hand-written selector aren't counted toward completions and the job can hang or over-run. Turning it off, removing it, label changes next to an unchanged value, and newly added Jobs stay clean. |
| `job-success-policy-weakened` | medium | `spec.successPolicy` removed where set, or its `rules` list shrinks (CronJob `jobTemplate` included): an indexed Job that used to succeed early on a subset of indexes now waits for every index, so one slow or stuck index holds the whole job open. Adding a policy/rules, label changes next to an unchanged policy, and newly added Jobs stay clean. |
| `job-suspended` | medium | Job `spec.suspend` turned `true` where it was `false` or unset (unset defaults to `false`; CronJob `jobTemplate` included): active pods are deleted and no new pods start, so the work silently stops while the manifest looks deployed. Unsuspending, removing it, label changes next to an unchanged value, and newly added Jobs stay clean. |
| `job-index-failure-limit-raised` | medium | `spec.backoffLimitPerIndex` or `spec.maxFailedIndexes` raised 4x or more where set, or removed where set (removal falls back to the overall `backoffLimit`; CronJob `jobTemplate` included): a broken shard retries far longer, or far more indexes may fail, before the Job is marked failed. Setting either where unset, lowering, label changes next to unchanged values, and newly added Jobs stay clean. |
| `cronjob-starting-deadline-removed` / `cronjob-starting-deadline-blowup` | medium | `startingDeadlineSeconds` removed where set, or raised 4x or more: a missed run can start arbitrarily late, doing stale work outside its window. Setting/lowering it stays clean. |
| `cronjob-timezone-change` | medium | CronJob `spec.timeZone` changed to a different value or removed where previously set (removal falls back to the kube-controller-manager timezone): wall-clock firing times shift silently across hours or DST transitions with no change to the cron expression. Setting it where unset, label changes next to an unchanged `timeZone`, and newly added CronJobs stay clean. |
| `cronjob-history-limit-zero` / `cronjob-history-limit-cut` | medium | `successfulJobsHistoryLimit`/`failedJobsHistoryLimit` cut to 0 (every finished run and its pod logs deleted immediately) or cut 4x or more. Unset is judged against the Kubernetes defaults (3 successful / 1 failed). Raising, small cuts, unchanged limits next to a label change, and newly added CronJobs stay clean. |
| `automount-token-enabled` | medium | `automountServiceAccountToken: false` turned true or removed, on the ServiceAccount (removal defaults to true) or the pod spec (removal inherits the account setting): every pod carries an API token a compromised container inherits. |
| `serviceaccount-pull-secret-removed` | medium | A matched ServiceAccount lost an `imagePullSecrets` entry (matched by name): pods using the account hit ImagePullBackOff on private images at the next rollout or reschedule, with no error at apply time. Entries added, unchanged accounts, and newly added accounts stay clean. |
| `serviceaccount-secret-removed` | medium | A matched ServiceAccount lost a `secrets` entry (matched by name): pods using the account lose the mounted token/credential secret at the next rollout or reschedule, with no error at apply time. Entries added, unchanged accounts, and newly added accounts stay clean. |

## App config (plain YAML, no `kind`)

Config pushes are changes too. These rules fire on value moves large
enough to change system behaviour, not on tuning noise (a pool going
20 -> 25 is clean; 20 -> 200 is not):

| Rule | Severity | Why |
|---|---|---|
| `retry-amplification`, `retry-backoff-removed`, `circuit-breaker-disabled` | medium/high | Retries against a struggling dependency multiply its load exactly when it can least afford it. |
| `timeout-blowup` | medium/high | A much longer timeout holds threads/connections hostage and delays failover. |
| `connection-pool-blowup` / `connection-pool-starvation` | medium/high | Replicas x pool is the real connection count against the downstream; cutting the pool queues invisibly inside the process. |
| `queue-depth-blowup` / `queue-capacity-cut` | medium/high | Deep queues turn fast rejection into silent latency and stale work; shallow cuts shed work producers assumed was buffered. |
| `concurrency-blowup` / `concurrency-cut` | medium/high | In-flight concurrency is instantaneous downstream load and the backpressure protecting it. |
| `rate-limit-removed` / `rate-limit-blowup` | high/medium | Zero usually means unlimited; tripling the admitted rate triples worst-case downstream load. |
| `feature-flag-flip` | medium | A flag flip is a launch: full-traffic exposure of a new code path, and flipping back may not undo data it wrote. |
| `cache-ttl-cut` / `cache-ttl-blowup` / `cache-disabled` | medium/high | Cutting TTL (or disabling the cache) sends absorbed traffic to the origin and can synchronise expiries into a stampede; a much longer TTL serves stale data rollback cannot purge. Token/session TTLs are not cache TTLs and are not flagged. |
| `batch-size-blowup` / `batch-size-cut` | medium/high | A much larger batch multiplies memory, downstream payload, and poison-record blast radius; a much smaller one multiplies flush overhead and can cap throughput below arrival rate. |
| `shard-count-change` | high | Shard count is baked into key hashing/data placement; changing it rehashes keys and moves data unless online resharding is already running. Shard size changes stay clean. |
| `partition-count-change` | medium/high | Raising partitions rehashes keys and breaks per-key ordering; lowering is unsupported in most log/queue systems and can strand data. |
| `autoscaler-target-raised` | medium/high | A 20+ point utilization-target raise runs the same traffic on far fewer replicas with far less headroom; queueing climbs before saturation. Percent and fraction scales both judged; target replica counts stay clean. |
| `flag-rollout-blowup` | medium/high | Jumping a rollout cohort (e.g. 5% -> 100%) skips every intermediate signal; the new path meets full traffic, data variety, and load simultaneously. |

## Plan-text rules (SQL migrations and Terraform plans, `--diff`)

When `--diff` receives a SQL migration plan or Terraform plan text, these
line-level rules flag irreversible or lock-inducing operations (comment lines
starting with `--`, `#`, or `/*` are skipped; in a unified diff only
added lines are judged, so removing a dangerous statement stays clean):

| Rule | Severity | Why |
|---|---|---|
| `destructive-ddl` | critical | `DROP COLUMN`, `DROP TABLE`, and `TRUNCATE TABLE` are irreversible for running binaries and cannot be undone by code rollback. |
| `sql-unscoped-dml` | critical | `DELETE FROM <table>` or `UPDATE <table> SET ...` without a `WHERE` clause affects every row in the table. Single-line and multi-line statements with `WHERE` stay clean. |
| `sql-add-column-not-null` | high | `ADD COLUMN ... NOT NULL` without a `DEFAULT` fails on non-empty tables or rewrites the table under lock; add nullable, backfill, then constrain. Statements with `DEFAULT` stay clean. |
| `sql-non-concurrent-index` | high | `CREATE [UNIQUE] INDEX` without `CONCURRENTLY` holds a write lock on live Postgres tables for the duration of the build. `CREATE [UNIQUE] INDEX CONCURRENTLY` stays clean. |
| `sql-rename-schema-object` | high | `RENAME COLUMN`, `RENAME TABLE`, or `RENAME TO` breaks deployed binaries still reading the old name, and code rollback does not undo schema renames. |
| `sql-set-not-null` | high | `ALTER TABLE ... SET NOT NULL` takes an exclusive lock and full table scan unless preceded by a backfill or validated `NOT VALID` `CHECK` constraint. |
| `resource-destroy` | critical | Terraform plan lines showing resources to destroy or `skip_final_snapshot = true` risk unrecoverable data loss. |

## GitHub Actions workflow rules (`--diff`)

A workflow edit can hand a write token or cloud credentials to untrusted
code while reviewing like a harmless YAML tweak, so diff mode checks
workflow diffs too (the composite Action gets this for free on PR diffs).
Single-line patterns judge added lines; combination patterns judge the
after-state but fire only when the diff introduced a component, so an
unrelated edit to a workflow that already had the shape stays clean.

| Rule | Severity | Why |
|---|---|---|
| `gha-permissions-write-all` | critical | `permissions: write-all` gives every step, including third-party actions, a write token for the whole repo. |
| `gha-permission-write` | high | A write scope is granted (`contents`, `packages`, `id-token`, ...). `id-token: write` can mint cloud credentials; verify the job needs it. Read scopes stay clean. |
| `gha-pwn-request` | critical | `pull_request_target` (secrets + write token) combined with checking out `github.event.pull_request.head.*`: untrusted fork code runs privileged. |
| `gha-script-injection` | high | Untrusted event text (issue/PR title or body, comment, branch name) interpolated into a `run:` script. Passing it via `env:` stays clean. |
| `gha-self-hosted-public-trigger` | high | `runs-on: self-hosted` on a workflow public/fork events can trigger: untrusted code on your machine/network. |
| `gha-action-unpinned` | medium | `uses:` pinned by mutable tag/branch instead of a full commit SHA; the tag can move to different code. SHA pins and local actions stay clean. |

## Rollback-plan checks (`rollback_check.py`)

Public postmortem theme: the rollback existed as a sentence, not a
procedure. Each check demands the concrete artifact:

| Check | Fails when |
|---|---|
| `previous-version-named` | The plan says "previous version" without the exact tag/digest/commit. Unfindable under pressure. |
| `revert-command` | No copy-pasteable command (`kubectl rollout undo`, `helm rollback`, `argocd app rollback`, `git revert`, ...). |
| `data-migration-reversibility` | A migration/stateful signal exists but no backward-compatibility, down-migration, or backup-restore story. Code rollback does not undo schema. |
| `config-code-separated` | Config and code change together with no stated order/separation: two suspects, one incident. |
| `verification-after-rollback` | No post-rollback signal/threshold that means "recovered". |
| `rollback-time-estimate` | No duration estimate to compare against the error budget burn. |
| `rollback-trigger` | No signal + threshold + window decided in advance; the decision then happens mid-incident, late. |
| `owner-named` | Nobody named as watching and empowered to call the rollback. |

## Known limits

- Diff mode (`--diff`) is line heuristics: it cannot tell a moved block
  from a deleted one in all cases, and it has no blast-radius
  semantics. Render manifests when you can.
- The YAML parser covers the manifest subset (block/flow styles,
  anchors on values, block scalars, multi-document). Aliases are left
  unresolved and merge keys are not expanded; exotic YAML degrades to
  fewer findings, never a crash. Render with Helm/Kustomize first —
  rendered output rarely uses aliases.
- The checker knows structure, not meaning: it cannot tell that
  `timeout_ms: 20` is wrong, that an upstream hostname points at the
  wrong environment, or that a flag flip doubles write load. That is
  what the human read and the canary are for.
