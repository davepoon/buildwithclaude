#!/usr/bin/env python3
"""Deterministic change-risk check for Kubernetes manifests and unified diffs.

Stdlib only. JSON in/out (JSON out; YAML/diff in). No network, no cluster access.

Usage:
  risk_check.py --before <file-or-dir> --after <file-or-dir> [--fail-on high]
  risk_check.py --diff <patch-file> [--fail-on high]

Exit codes: 0 = analysed (and below --fail-on if given),
            2 = risk at/above --fail-on, 1 = input error.
"""

import argparse
import hashlib
import ipaddress
import json
import os
import re
import sys

SEVERITIES = ["low", "medium", "high", "critical"]
SEV_RANK = {s: i for i, s in enumerate(SEVERITIES)}


# ---------------------------------------------------------------------------
# Minimal YAML parser (stdlib only)
#
# Supports the subset real k8s manifests use: block mappings/sequences,
# flow collections ([a, b], {k: v}), quoted/plain scalars, ints/floats/
# bools/null, block scalars (| and >), comments, multi-document files,
# anchors on values (&name value). Aliases (*name) are returned as the
# string "*name" (unresolved) rather than failing. Merge keys (<<) are
# kept as a literal key. That is a deliberate trade: never crash on a
# manifest, degrade on exotic YAML.
# ---------------------------------------------------------------------------


class YamlError(ValueError):
    pass


def _strip_comment(line):
    """Remove a trailing # comment that is outside quotes."""
    in_s = in_d = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            if i == 0 or line[i - 1] != "\\":
                in_d = not in_d
        elif ch == "#" and not in_s and not in_d:
            if i == 0 or line[i - 1] in " \t":
                return line[:i].rstrip()
    return line.rstrip()


def _split_docs(text):
    docs, cur = [], []
    for raw in text.splitlines():
        if re.match(r"^---(\s|$)", raw):
            if any(line.strip() for line in cur):
                docs.append("\n".join(cur))
            cur = []
            rest = raw[3:].strip()
            if rest:
                cur.append(rest)
        elif re.match(r"^\.\.\.(\s|$)", raw):
            if any(line.strip() for line in cur):
                docs.append("\n".join(cur))
            cur = []
        else:
            cur.append(raw)
    if any(line.strip() for line in cur):
        docs.append("\n".join(cur))
    return docs


class _Line:
    __slots__ = ("indent", "content", "raw", "lineno")

    def __init__(self, indent, content, raw, lineno):
        self.indent, self.content, self.raw, self.lineno = indent, content, raw, lineno


def _prepare(text):
    lines = []
    for n, raw in enumerate(text.splitlines(), 1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raw = raw.expandtabs(2)
        stripped = _strip_comment(raw)
        if not stripped.strip():
            continue
        indent = len(stripped) - len(stripped.lstrip(" "))
        lines.append(_Line(indent, stripped.strip(), raw, n))
    return lines


_MAP_RE = re.compile(
    r"""^(?P<key>"[^"]+"|'[^']+'|[^:\s][^:]*?):(?:\s+(?P<val>.*)|\s*)$"""
)


def _is_mapping(content):
    if content.startswith(("[", "{", "- ")):
        return False
    m = _MAP_RE.match(content)
    if not m:
        return False
    # "http://x" style scalars: colon not followed by space/end -> regex
    # already requires that, so a match here is a mapping.
    return True


def _unquote(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] == "'":
        return s[1:-1].replace("''", "'")
    if len(s) >= 2 and s[0] == s[-1] == '"':
        try:
            return json.loads(s)
        except Exception:
            return s[1:-1]
    return s


def parse_scalar(s):
    s = s.strip()
    if s == "" or s in ("~", "null", "Null", "NULL"):
        return None
    if s in ("true", "True", "TRUE"):
        return True
    if s in ("false", "False", "FALSE"):
        return False
    if s[0] in "\"'":
        return _unquote(s)
    # anchors / tags: "&a value", "!!str value"
    m = re.match(r"^(?:&\S+|!!\S+|!\S+)\s+(.*)$", s)
    if m:
        return parse_scalar(m.group(1))
    if re.fullmatch(r"[+-]?\d+", s):
        try:
            return int(s)
        except ValueError:
            pass
    if re.fullmatch(r"[+-]?(\d+\.\d*|\.\d+)([eE][+-]?\d+)?", s):
        try:
            return float(s)
        except ValueError:
            pass
    return s


def _parse_flow(s, i=0, in_seq=False):
    """Parse a flow value starting at i; return (value, next_index)."""
    while i < len(s) and s[i] in " \t":
        i += 1
    if i >= len(s):
        return None, i
    ch = s[i]
    if ch == "[":
        out, i = [], i + 1
        while True:
            while i < len(s) and s[i] in " \t,":
                i += 1
            if i < len(s) and s[i] == "]":
                return out, i + 1
            if i >= len(s):
                return out, i
            v, i = _parse_flow(s, i, in_seq=True)
            out.append(v)
    if ch == "{":
        out, i = {}, i + 1
        while True:
            while i < len(s) and s[i] in " \t,":
                i += 1
            if i < len(s) and s[i] == "}":
                return out, i + 1
            if i >= len(s):
                return out, i
            k, i = _parse_flow(s, i)
            while i < len(s) and s[i] in " \t":
                i += 1
            if i < len(s) and s[i] == ":":
                i += 1
            # A plain flow-mapping value may contain ':' (URLs such
            # as postgres://db); only , ] } terminate it.
            v, i = _parse_flow(s, i, in_seq=True)
            out[str(k)] = v
    if ch in "\"'":
        j = i + 1
        while j < len(s):
            if s[j] == ch and (ch == "'" or s[j - 1] != "\\"):
                break
            j += 1
        return _unquote(s[i : j + 1]), min(j + 1, len(s))
    j = i
    stops = ",]}" if in_seq else ",]}:"
    while j < len(s) and s[j] not in stops:
        j += 1
    return parse_scalar(s[i:j]), j


def parse_value(s):
    s = s.strip()
    if s.startswith(("[", "{")):
        v, _ = _parse_flow(s)
        return v
    m = re.match(r"^(?:&\S+|!!\S+)\s+(\[.*|\{.*)$", s)
    if m:
        return parse_value(m.group(1))
    return parse_scalar(s)


class _Parser:
    def __init__(self, lines):
        self.lines = lines
        self.i = 0

    def peek(self):
        return self.lines[self.i] if self.i < len(self.lines) else None

    def parse(self):
        if not self.lines:
            return None
        v = self._node(self.lines[0].indent)
        return v

    def _node(self, indent):
        line = self.peek()
        if line is None or line.indent < indent:
            return None
        if line.content == "-" or line.content.startswith("- "):
            return self._list(line.indent)
        if _is_mapping(line.content):
            return self._dict(line.indent)
        self.i += 1
        return parse_value(line.content)

    def _dict(self, indent):
        out = {}
        while True:
            line = self.peek()
            if line is None or line.indent != indent or not _is_mapping(line.content):
                return out
            m = _MAP_RE.match(line.content)
            key = _unquote(m.group("key").strip())
            rest = (m.group("val") or "").strip()
            self.i += 1
            if rest in ("|", ">", "|-", ">-", "|+", ">+", "|2", ">2") or re.fullmatch(
                r"[|>][+-]?\d*", rest
            ):
                out[key] = self._block_scalar(indent, folded=rest.startswith(">"))
            elif rest:
                # Flow value may span lines if brackets are unbalanced.
                while rest.count("[") > rest.count("]") or rest.count("{") > rest.count(
                    "}"
                ):
                    nxt = self.peek()
                    if nxt is None:
                        break
                    rest += " " + nxt.content
                    self.i += 1
                out[key] = parse_value(rest)
            else:
                nxt = self.peek()
                if nxt is not None and nxt.indent > indent:
                    out[key] = self._node(nxt.indent)
                elif (
                    nxt is not None
                    and nxt.indent == indent
                    and (nxt.content == "-" or nxt.content.startswith("- "))
                ):
                    out[key] = self._list(indent)
                else:
                    out[key] = None

    def _block_scalar(self, parent_indent, folded=False):
        parts = []
        while True:
            line = self.peek()
            if line is None or line.indent <= parent_indent:
                break
            parts.append(line.content)
            self.i += 1
        return (" " if folded else "\n").join(parts)

    def _list(self, indent):
        out = []
        while True:
            line = self.peek()
            if (
                line is None
                or line.indent != indent
                or not (line.content == "-" or line.content.startswith("- "))
            ):
                return out
            after_dash = line.content[1:]
            rest = after_dash.lstrip(" ")
            item_indent = indent + 1 + (len(after_dash) - len(rest))
            if not rest:
                self.i += 1
                nxt = self.peek()
                if nxt is not None and nxt.indent > indent:
                    out.append(self._node(nxt.indent))
                else:
                    out.append(None)
            elif _is_mapping(rest) or rest == "-" or rest.startswith("- "):
                # Rewrite "- key: v" as a virtual line at item_indent so
                # the following aligned keys join the same mapping.
                self.lines[self.i] = _Line(item_indent, rest, line.raw, line.lineno)
                out.append(self._node(item_indent))
            else:
                self.i += 1
                out.append(parse_value(rest))


def parse_yaml_documents(text):
    """Parse a (possibly multi-document) YAML string -> list of values."""
    docs = []
    for chunk in _split_docs(text):
        docs.append(_Parser(_prepare(chunk)).parse())
    return docs


def parse_yaml(text):
    docs = parse_yaml_documents(text)
    return docs[0] if docs else None


# ---------------------------------------------------------------------------
# Resource loading / normalisation
# ---------------------------------------------------------------------------

STATEFUL_KINDS = {"StatefulSet", "PersistentVolumeClaim", "PersistentVolume"}
WORKLOAD_KINDS = {
    "Deployment",
    "StatefulSet",
    "DaemonSet",
    "ReplicaSet",
    "Job",
    "CronJob",
    "Pod",
    "ReplicationController",
}
CLUSTER_SCOPED = {
    "Namespace",
    "Node",
    "PersistentVolume",
    "ClusterRole",
    "ClusterRoleBinding",
    "CustomResourceDefinition",
    "APIService",
    "StorageClass",
    "MutatingWebhookConfiguration",
    "ValidatingWebhookConfiguration",
}
_VOLATILE_META = {
    "managedFields",
    "resourceVersion",
    "uid",
    "creationTimestamp",
    "generation",
    "selfLink",
}


def load_resources(path):
    """Load k8s resources from a YAML/JSON file or a directory of them."""
    files = []
    if os.path.isdir(path):
        for root, dirs, names in os.walk(path):
            dirs.sort()
            for n in sorted(names):
                if n.endswith((".yaml", ".yml", ".json")):
                    files.append(os.path.join(root, n))
    elif os.path.isfile(path):
        files = [path]
    else:
        raise YamlError("no such file or directory: %s" % path)
    resources = []
    for f in files:
        with open(f, encoding="utf-8") as fh:
            text = fh.read()
        if f.endswith(".json"):
            docs = [json.loads(text)] if text.strip() else []
        else:
            docs = parse_yaml_documents(text)
        for doc in docs:
            if isinstance(doc, dict) and doc.get("kind") == "List":
                resources.extend(
                    i for i in doc.get("items") or [] if isinstance(i, dict)
                )
            elif isinstance(doc, dict) and doc.get("kind"):
                resources.append(doc)
            elif isinstance(doc, dict):
                # App config (no kind): wrap so retry/timeout rules apply.
                name = doc.get("service") or doc.get("name") or "app-config"
                resources.append(
                    {"kind": "AppConfig", "metadata": {"name": str(name)}, "data": doc}
                )
            elif doc is not None:
                raise YamlError("%s: document is not a mapping" % f)
    return resources


def _normalise(res):
    res = json.loads(json.dumps(res))  # deep copy, JSON-safe
    res.pop("status", None)
    meta = res.get("metadata")
    if isinstance(meta, dict):
        for k in _VOLATILE_META:
            meta.pop(k, None)
        ann = meta.get("annotations")
        if isinstance(ann, dict):
            ann.pop("kubectl.kubernetes.io/last-applied-configuration", None)
            if not ann:
                meta.pop("annotations", None)
    return res


def res_id(res):
    meta = res.get("metadata") or {}
    kind = res.get("kind", "?")
    ns = meta.get("namespace") or ("" if kind in CLUSTER_SCOPED else "default")
    return kind, ns, meta.get("name", "?")


def res_label(res):
    kind, ns, name = res_id(res)
    return "%s/%s" % (kind, name) if not ns else "%s/%s/%s" % (kind, ns, name)


def get(obj, *path, default=None):
    cur = obj
    for p in path:
        if not isinstance(cur, dict) or p not in cur:
            return default
        cur = cur[p]
    return cur


def pod_spec(res):
    kind = res.get("kind")
    if kind == "Pod":
        return res.get("spec") or {}
    if kind == "CronJob":
        return (
            get(res, "spec", "jobTemplate", "spec", "template", "spec", default={})
            or {}
        )
    return get(res, "spec", "template", "spec", default={}) or {}


def pod_labels(res):
    if res.get("kind") == "Pod":
        return get(res, "metadata", "labels", default={}) or {}
    return get(res, "spec", "template", "metadata", "labels", default={}) or {}


def containers(res):
    ps = pod_spec(res)
    out = []
    for field in ("containers", "initContainers"):
        for c in ps.get(field) or []:
            if isinstance(c, dict):
                out.append(c)
    return out


def replicas_of(res):
    if res.get("kind") in (
        "Deployment",
        "StatefulSet",
        "ReplicaSet",
        "ReplicationController",
    ):
        v = get(res, "spec", "replicas", default=1)
        return v if isinstance(v, int) else 1
    return 0


def is_stateful(res):
    if res.get("kind") in STATEFUL_KINDS:
        return True
    if get(res, "spec", "volumeClaimTemplates"):
        return True
    for vol in pod_spec(res).get("volumes") or []:
        if isinstance(vol, dict) and "persistentVolumeClaim" in vol:
            return True
    return False


class Findings:
    def __init__(self):
        self.items = []

    def add(self, rule, severity, resource, evidence, message, remediation):
        self.items.append(
            {
                "rule": rule,
                "severity": severity,
                "resource": resource,
                "evidence": evidence,
                "message": message,
                "remediation": remediation,
            }
        )

    def risk_level(self):
        if not self.items:
            return "low"
        top = max(SEV_RANK[f["severity"]] for f in self.items)
        # Three or more findings at the top level escalate one level:
        # several mediums landing together is not a medium change.
        # Count distinct (rule, resource) so e.g. limits.cpu + limits.memory
        # removed counts once, not twice.
        count_top = len(
            {
                (f["rule"], f["resource"])
                for f in self.items
                if SEV_RANK[f["severity"]] == top
            }
        )
        if count_top >= 3 and top < SEV_RANK["critical"]:
            top += 1
        return SEVERITIES[top]


def _fmt(v):
    if isinstance(v, (dict, list)):
        s = json.dumps(v, sort_keys=True)
        return s if len(s) <= 120 else s[:117] + "..."
    return repr(v)


def _pct(v, default=None):
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str) and v.strip().endswith("%"):
        try:
            return float(v.strip()[:-1])
        except ValueError:
            return default
    return default


def _quantity(v):
    """Rough k8s quantity -> float (cpu cores / bytes), for comparisons."""
    if isinstance(v, (int, float)):
        return float(v)
    if not isinstance(v, str):
        return None
    s = v.strip()
    mult = {
        "m": 1e-3,
        "k": 1e3,
        "M": 1e6,
        "G": 1e9,
        "T": 1e12,
        "Ki": 1024,
        "Mi": 1024**2,
        "Gi": 1024**3,
        "Ti": 1024**4,
    }
    for suf in sorted(mult, key=len, reverse=True):
        if s.endswith(suf):
            try:
                return float(s[: -len(suf)]) * mult[suf]
            except ValueError:
                return None
    try:
        return float(s)
    except ValueError:
        return None


def image_tag(image):
    """Return (repo, tag-or-None, digest-or-None)."""
    if not isinstance(image, str):
        return None, None, None
    digest = None
    if "@" in image:
        image, digest = image.split("@", 1)
    last = image.rsplit("/", 1)[-1]
    if ":" in last:
        repo, tag = image.rsplit(":", 1)
        return repo, tag, digest
    return image, None, digest


# ---------------------------------------------------------------------------
# Pairwise rules: one resource, before -> after
# ---------------------------------------------------------------------------


def _check_replicas(F, before, after, label):
    if before.get("kind") not in (
        "Deployment",
        "StatefulSet",
        "ReplicaSet",
        "ReplicationController",
    ):
        return
    b, a = replicas_of(before), replicas_of(after)
    if b == a:
        return
    ev = "%s spec.replicas: %d -> %d" % (label, b, a)
    if a == 0 and b > 0:
        F.add(
            "replicas-to-zero",
            "critical",
            label,
            ev,
            "Scaling to zero takes the workload fully offline.",
            "Confirm this is an intentional shutdown; otherwise restore replicas.",
        )
    elif b >= 4 and a <= b // 2:
        F.add(
            "replicas-drastic-drop",
            "high",
            label,
            ev,
            "Replica count at least halved; capacity and redundancy drop with it.",
            "Stage the scale-down and watch saturation/error rate at each step.",
        )
    elif b > 0 and a >= b * 3 and a - b >= 5:
        F.add(
            "replicas-drastic-increase",
            "medium",
            label,
            ev,
            "Replica count at least tripled; check downstream capacity and cost.",
            "Confirm downstream (DB, APIs) headroom before scaling up.",
        )


def _check_strategy(F, before, after, label):
    bs = get(before, "spec", "strategy", default={}) or {}
    as_ = get(after, "spec", "strategy", default={}) or {}
    if bs == as_:
        return
    if as_.get("type") == "Recreate" and bs.get("type") != "Recreate":
        F.add(
            "strategy-recreate",
            "high",
            label,
            "%s spec.strategy.type: %s -> Recreate" % (label, bs.get("type")),
            "Recreate kills all old pods before starting new ones: a built-in outage window.",
            "Use RollingUpdate unless the workload truly cannot run two versions at once.",
        )
    bmu = _pct(get(bs, "rollingUpdate", "maxUnavailable"))
    amu = _pct(get(as_, "rollingUpdate", "maxUnavailable"))
    raw = get(as_, "rollingUpdate", "maxUnavailable")
    if amu is not None and amu >= 100 and (bmu is None or bmu < 100):
        sev = "critical" if replicas_of(after) > 1 else "high"
        F.add(
            "strategy-max-unavailable-100",
            sev,
            label,
            "%s spec.strategy.rollingUpdate.maxUnavailable: %s -> %s"
            % (label, get(bs, "rollingUpdate", "maxUnavailable"), raw),
            "maxUnavailable 100% lets the rollout take every replica down at once.",
            "Set maxUnavailable to at most 25% (or 1) for anything serving traffic.",
        )
    elif amu is not None and amu > 50 and (bmu is None or amu > bmu):
        F.add(
            "strategy-max-unavailable-high",
            "medium",
            label,
            "%s spec.strategy.rollingUpdate.maxUnavailable -> %s" % (label, raw),
            "Over half the replicas may be unavailable during the rollout.",
            "Lower maxUnavailable or confirm the remaining capacity carries peak load.",
        )


def _check_rollout_timing(F, before, after, label):
    kind = before.get("kind")
    if kind in ("Deployment", "StatefulSet", "DaemonSet"):
        b_rev = _int_or_none(get(before, "spec", "revisionHistoryLimit"))
        a_rev = _int_or_none(get(after, "spec", "revisionHistoryLimit"))
        # Unset defaults to 10; setting 0 discards old revisions and disables
        # kubectl rollout undo.
        if a_rev == 0 and (b_rev is None or b_rev > 0):
            F.add(
                "revision-history-limit-zero",
                "medium",
                label,
                "%s spec.revisionHistoryLimit: %s -> 0"
                % (label, "unset (defaults to 10)" if b_rev is None else b_rev),
                "Setting revisionHistoryLimit to 0 prunes every old "
                "ReplicaSet/ControllerRevision, so `kubectl rollout undo` "
                "has no previous revision to roll back to.",
                "Keep revisionHistoryLimit at 1 or higher (default 10) "
                "so rollback remains available during an incident.",
            )
    if kind not in ("Deployment", "StatefulSet"):
        return
    b_min = get(before, "spec", "minReadySeconds")
    a_min = get(after, "spec", "minReadySeconds")
    if isinstance(b_min, int) and not isinstance(b_min, bool) and b_min > 0:
        if a_min is None:
            evidence = "%s spec.minReadySeconds: %d -> removed (defaults to 0)" % (
                label,
                b_min,
            )
        elif isinstance(a_min, int) and not isinstance(a_min, bool) and a_min < b_min:
            evidence = "%s spec.minReadySeconds: %d -> %d" % (label, b_min, a_min)
        else:
            evidence = None
        if evidence is not None:
            F.add(
                "min-ready-seconds-lowered",
                "medium",
                label,
                evidence,
                "Pods count as available sooner, so the rollout proceeds "
                "and PodDisruptionBudgets see healthy pods before the app "
                "has survived any traffic.",
                "Keep minReadySeconds at or above its current value, or "
                "confirm readiness probes alone prove the pod can serve.",
            )
    # progressDeadlineSeconds exists only on Deployments.
    if kind != "Deployment":
        return
    b_deadline = get(before, "spec", "progressDeadlineSeconds")
    a_deadline = get(after, "spec", "progressDeadlineSeconds")
    if b_deadline is not None and a_deadline is None:
        F.add(
            "progress-deadline-removed",
            "medium",
            label,
            "%s spec.progressDeadlineSeconds: %s -> removed" % (label, b_deadline),
            "A stuck rollout stops being reported as failed "
            "(ProgressDeadlineExceeded) and can sit broken indefinitely "
            "without an event anyone alerts on.",
            "Keep progressDeadlineSeconds set; raise it if rollouts "
            "legitimately need longer, rather than removing it.",
        )
    # paused defaults to false when unset; pausing freezes the rollout
    # while the manifest still applies cleanly.
    b_paused = get(before, "spec", "paused")
    a_paused = get(after, "spec", "paused")
    if b_paused is not True and a_paused is True:
        F.add(
            "deployment-paused",
            "medium",
            label,
            "%s spec.paused: %s -> true"
            % (
                label,
                "false" if b_paused is False else "unset (defaults to false)",
            ),
            "The rollout is frozen: the manifest applies and looks "
            "deployed, but no new pods roll out, so this change "
            "silently never reaches production.",
            "Unpause the Deployment, or name who resumes it and when "
            "if the freeze is deliberate.",
        )


def _int_or_none(value):
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _check_statefulset_daemonset_rollout(F, before, after, label):
    kind = before.get("kind")
    if kind == "StatefulSet":
        b_policy = get(before, "spec", "podManagementPolicy")
        a_policy = get(after, "spec", "podManagementPolicy")
        # Unset defaults to OrderedReady.
        if a_policy == "Parallel" and b_policy != "Parallel":
            F.add(
                "pod-management-policy-parallel",
                "medium",
                label,
                "%s spec.podManagementPolicy: %s -> Parallel"
                % (label, b_policy or "unset (defaults to OrderedReady)"),
                "Pods no longer start or terminate in ordinal order, which "
                "breaks ordered-bootstrap systems (quorum formation, "
                "primary-first startup) silently until a cold start.",
                "Keep OrderedReady unless nothing in the system depends on "
                "ordinal startup order, and test a cold start if you switch.",
            )
        b_part = _int_or_none(
            get(before, "spec", "updateStrategy", "rollingUpdate", "partition")
        )
        a_part = _int_or_none(
            get(after, "spec", "updateStrategy", "rollingUpdate", "partition")
        )
        if b_part is not None and a_part is not None and a_part > b_part:
            F.add(
                "statefulset-partition-raised",
                "medium",
                label,
                "%s spec.updateStrategy.rollingUpdate.partition: %d -> %d"
                % (label, b_part, a_part),
                "Only pods with ordinal >= partition update; raising it "
                "mid-rollout strands the lower ordinals (often the primary) "
                "on the old version indefinitely, with no error.",
                "Lower the partition to continue the rollout, or confirm "
                "the stranded ordinals staying on the old build is intended.",
            )
    elif kind == "DaemonSet":
        b_type = get(before, "spec", "updateStrategy", "type")
        a_type = get(after, "spec", "updateStrategy", "type")
        # Unset defaults to RollingUpdate.
        if a_type == "OnDelete" and b_type != "OnDelete":
            F.add(
                "daemonset-update-ondelete",
                "medium",
                label,
                "%s spec.updateStrategy.type: %s -> OnDelete"
                % (label, b_type or "unset (defaults to RollingUpdate)"),
                "Rollouts stop being automatic: new pods only land where "
                "someone deletes the old pod, so a bad image or config "
                "lingers node by node with no rollout signal.",
                "Keep RollingUpdate unless node-by-node manual replacement "
                "is the plan, and name who deletes pods on every node.",
            )
        b_mu = get(before, "spec", "updateStrategy", "rollingUpdate", "maxUnavailable")
        a_mu = get(after, "spec", "updateStrategy", "rollingUpdate", "maxUnavailable")
        # Unset defaults to 1. Percentages and counts are not comparable
        # without a node count, so each form is judged on its own scale:
        # a percentage above 25% (raised from a count/default or a lower
        # percentage), or a count of at least 5 and at least 4x the
        # previous count.
        a_pct = _pct(a_mu) if isinstance(a_mu, str) else None
        b_pct = _pct(b_mu) if isinstance(b_mu, str) else None
        a_count = _int_or_none(a_mu)
        b_count = _int_or_none(b_mu)
        if b_mu is None:
            b_count = 1
        raised = False
        if a_pct is not None and a_pct > 25 and (b_pct is None or a_pct > b_pct):
            raised = True
        elif (
            a_count is not None
            and b_count is not None
            and a_count >= 5
            and a_count >= 4 * max(b_count, 1)
        ):
            raised = True
        if raised:
            F.add(
                "daemonset-max-unavailable-raised",
                "medium",
                label,
                "%s spec.updateStrategy.rollingUpdate.maxUnavailable: %s -> %s"
                % (label, b_mu if b_mu is not None else "unset (defaults to 1)", a_mu),
                "A DaemonSet pod is node-level infrastructure (CNI, log "
                "collector, CSI); a large maxUnavailable takes it down on "
                "many nodes at once during the rollout.",
                "Keep maxUnavailable at 1 (or a small percentage) for "
                "node agents, or confirm the fleet tolerates that many "
                "nodes losing the agent simultaneously.",
            )


def _check_statefulset_identity(F, before, after, label):
    if before.get("kind") != "StatefulSet":
        return
    b_svc = get(before, "spec", "serviceName")
    a_svc = get(after, "spec", "serviceName")
    # Setting it where unset stays clean; changing/removing the headless
    # Service renames every pod's stable DNS identity at once.
    if b_svc and a_svc != b_svc:
        F.add(
            "statefulset-service-name-change",
            "high",
            label,
            "%s spec.serviceName: %s -> %s" % (label, b_svc, a_svc or "removed"),
            "The headless Service behind the pods' stable DNS names "
            "(<pod>.<service>.<namespace>) is swapped: the field is "
            "immutable in practice, so the apply fails or, on recreate, "
            "every peer-discovery address changes at once.",
            "Keep serviceName; if the headless Service must change, "
            "plan a migration and update every peer address first.",
        )
    problems = []
    for field in ("whenDeleted", "whenScaled"):
        b_val = get(before, "spec", "persistentVolumeClaimRetentionPolicy", field)
        a_val = get(after, "spec", "persistentVolumeClaimRetentionPolicy", field)
        # Unset defaults to Retain, so only an explicit Delete flips it.
        if a_val == "Delete" and b_val != "Delete":
            problems.append(
                "%s: %s -> Delete" % (field, b_val or "unset (defaults to Retain)")
            )
    if problems:
        F.add(
            "pvc-retention-policy-delete",
            "high",
            label,
            "%s spec.persistentVolumeClaimRetentionPolicy: %s"
            % (label, "; ".join(problems)),
            "PVCs that used to survive now get deleted with the "
            "StatefulSet or on scale-down, taking the data with them "
            "on the next routine delete or scale event.",
            "Keep Retain unless deleting the claims with the workload "
            "is the conscious choice and backups cover the data.",
        )


# Kinds whose spec.selector is immutable and must match the pod template.
# Other spec.selector owners (PodDisruptionBudget, ...) have mutable
# selectors and no template; their own checks cover them.
_SELECTOR_WORKLOAD_KINDS = {
    "Deployment",
    "StatefulSet",
    "DaemonSet",
    "ReplicaSet",
    "ReplicationController",
    "Job",
}


def _check_selector_and_labels(F, before, after, label):
    bsel, asel = get(before, "spec", "selector"), get(after, "spec", "selector")
    kind = before.get("kind")
    if (
        bsel is not None
        and asel is not None
        and bsel != asel
        and (kind == "Service" or kind in _SELECTOR_WORKLOAD_KINDS)
    ):
        if before.get("kind") == "Service":
            F.add(
                "service-selector-change",
                "critical",
                label,
                "%s spec.selector: %s -> %s" % (label, _fmt(bsel), _fmt(asel)),
                "Service selector changed: if no pods carry the new labels, "
                "the Service has zero endpoints and traffic blackholes.",
                "Verify pods with the new labels exist and are Ready before switching.",
            )
        else:
            F.add(
                "selector-change",
                "critical",
                label,
                "%s spec.selector: %s -> %s" % (label, _fmt(bsel), _fmt(asel)),
                "Workload selector is immutable in Kubernetes; applying this "
                "either fails or orphans the existing pods from their controller.",
                "Create a new workload and migrate traffic, or keep the selector.",
            )
    # After-state self-consistency: selector must match template labels.
    match = get(after, "spec", "selector", "matchLabels")
    if kind in _SELECTOR_WORKLOAD_KINDS and isinstance(match, dict) and match:
        labels = pod_labels(after)
        missing = {k: v for k, v in match.items() if labels.get(k) != v}
        if missing:
            F.add(
                "selector-label-mismatch",
                "critical",
                label,
                "%s spec.selector.matchLabels %s not present in template labels %s"
                % (label, _fmt(missing), _fmt(labels)),
                "Selector does not match the pod template labels; the API "
                "server rejects this, or pods are never adopted.",
                "Make template labels a superset of selector matchLabels.",
            )
    bl, al = pod_labels(before), pod_labels(after)
    if bl and al and bl != al:
        removed = sorted(set(bl) - set(al))
        changed = sorted(k for k in set(bl) & set(al) if bl[k] != al[k])
        if removed or changed:
            F.add(
                "pod-label-change",
                "medium",
                label,
                "%s template labels removed=%s changed=%s" % (label, removed, changed),
                "Pod label changes can break Services, NetworkPolicies, "
                "PDBs and dashboards that select on the old labels.",
                "Grep Services/NetworkPolicies/PDBs/dashboards for the old labels.",
            )


def _check_containers(F, before, after, label):
    bmap = {c.get("name"): c for c in containers(before)}
    amap = {c.get("name"): c for c in containers(after)}
    for name in sorted(set(bmap) - set(amap)):
        F.add(
            "container-removed",
            "high",
            label,
            "%s container %r removed" % (label, name),
            "A container (often a sidecar: proxy, log shipper, auth) disappears.",
            "Confirm nothing depends on this container before removing it.",
        )
    for name in sorted(set(bmap) & set(amap)):
        b, a = bmap[name], amap[name]
        _check_image(F, b, a, label, name)
        _check_resources(F, b, a, label, name)
        _check_probes(F, b, a, label, name)
        _check_env(F, b, a, label, name)
        _check_security_context(
            F, b, a, label, name, pod_spec(after).get("securityContext")
        )
        if (b.get("command"), b.get("args")) != (
            a.get("command"),
            a.get("args"),
        ) and b.get("command") is not None:
            F.add(
                "container-command-change",
                "medium",
                label,
                "%s container %r command/args changed" % (label, name),
                "Entrypoint change: the new command may not start, or may "
                "start without the old flags (ports, config paths).",
                "Run the exact command locally/in staging before shipping.",
            )
        bports = {
            p.get("containerPort") for p in b.get("ports") or [] if isinstance(p, dict)
        }
        aports = {
            p.get("containerPort") for p in a.get("ports") or [] if isinstance(p, dict)
        }
        if bports - aports:
            F.add(
                "container-port-removed",
                "high",
                label,
                "%s container %r ports removed: %s"
                % (label, name, sorted(x for x in bports - aports if x)),
                "A declared container port disappears; Services/probes may target it.",
                "Check Service targetPort and probe ports against the new list.",
            )
        # hostPort binds the container port directly on the node:
        # it bypasses the Service, collides with anything else on
        # that node port, and widens the node's attack surface.
        # Removing a hostPort restores normal Service routing.
        b_host_ports = {
            (p.get("containerPort"), p.get("protocol") or "TCP"): p.get("hostPort")
            for p in b.get("ports") or []
            if isinstance(p, dict)
        }
        for p in a.get("ports") or []:
            if not isinstance(p, dict) or not p.get("hostPort"):
                continue
            key = (p.get("containerPort"), p.get("protocol") or "TCP")
            b_host = b_host_ports.get(key)
            if b_host != p["hostPort"]:
                F.add(
                    "host-port-binding",
                    "medium",
                    label,
                    "%s container %r ports[containerPort=%s].hostPort: "
                    "%s -> %s"
                    % (
                        label,
                        name,
                        p.get("containerPort"),
                        b_host or "(unset)",
                        p["hostPort"],
                    ),
                    "The workload becomes reachable on the node IP at "
                    "that port, bypassing the Service, and scheduling "
                    "can fail on nodes where the port is taken.",
                    "Expose the port through a Service instead, or "
                    "confirm the node port is free and intended to be "
                    "reachable on every node the pod lands on.",
                )
        # postStart runs startup setup (migrations, cache warmup,
        # registration). Removing it drops that step silently; swapping
        # its target runs a different command at container start. Adding
        # a hook where none was set is a deliberate new step and stays
        # clean, matching prestop-hook-removed.
        b_post = get(b, "lifecycle", "postStart")
        a_post = get(a, "lifecycle", "postStart")
        if b_post and not a_post:
            F.add(
                "poststart-hook-removed",
                "medium",
                label,
                "%s container %r lifecycle.postStart hook removed" % (label, name),
                "The startup setup that ran at container start "
                "disappears: migrations, cache warmup, or registration "
                "the app relied on may silently stop happening.",
                "Keep the postStart hook, or confirm the app does this "
                "setup itself before serving traffic.",
            )
        elif b_post and a_post and b_post != a_post:
            F.add(
                "poststart-hook-changed",
                "medium",
                label,
                "%s container %r lifecycle.postStart hook changed" % (label, name),
                "A different command or endpoint now runs at container "
                "start; a wrong target can block startup or run setup "
                "against the wrong place.",
                "Run the exact new hook in staging and confirm the "
                "container still becomes ready.",
            )
        # stdin/tty give the container an interactive terminal surface
        # production workloads almost never need. stdinOnce alone is
        # out of scope: it only closes stdin after the first attach and
        # does nothing without stdin, which fires on its own. Turning
        # either off stays clean.
        for field in ("stdin", "tty"):
            if a.get(field) is True and b.get(field) is not True:
                F.add(
                    "interactive-terminal-enabled",
                    "medium",
                    label,
                    "%s container %r %s: %s -> true"
                    % (label, name, field, b.get(field) if field in b else "(unset)"),
                    "The container gains an interactive terminal surface "
                    "that production workloads almost never need and that "
                    "is easy to miss in the container spec.",
                    "Leave stdin/tty unset in production unless a human "
                    "genuinely attaches to this container.",
                )
        # workingDir decides where the process starts, so relative
        # config/data paths resolve against it. Changing, removing, or
        # adding one where unset all move that anchor silently; the
        # container can crash-loop or read the wrong files.
        b_workdir = b.get("workingDir")
        a_workdir = a.get("workingDir")
        if a_workdir != b_workdir:
            F.add(
                "working-dir-change",
                "medium",
                label,
                "%s container %r workingDir: %s -> %s"
                % (label, name, b_workdir or "(unset)", a_workdir or "(unset)"),
                "The process starts in a different directory, so "
                "relative config/data paths resolve somewhere else and "
                "the container can crash-loop or read the wrong files.",
                "Confirm every relative path the app opens still "
                "resolves from the new workingDir, or keep the old one.",
            )
        # mountPropagation: Bidirectional lets mounts created inside
        # the container propagate back to the host. Production
        # workloads almost never need it; switching away stays clean.
        # A newly added Bidirectional mount on an existing container
        # fires too (matched by name/mountPath, absent before = unset).
        b_mounts = {
            (m.get("name"), m.get("mountPath")): m.get("mountPropagation")
            for m in b.get("volumeMounts") or []
            if isinstance(m, dict)
        }
        for m in a.get("volumeMounts") or []:
            if not isinstance(m, dict):
                continue
            if m.get("mountPropagation") != "Bidirectional":
                continue
            b_prop = b_mounts.get((m.get("name"), m.get("mountPath")))
            if b_prop != "Bidirectional":
                F.add(
                    "mount-propagation-bidirectional",
                    "medium",
                    label,
                    "%s container %r volumeMounts[%s].mountPropagation: "
                    "%s -> Bidirectional"
                    % (label, name, m.get("name"), b_prop or "(unset)"),
                    "Mounts created inside the container now propagate "
                    "back to the host, which production workloads "
                    "almost never need.",
                    "Keep mountPropagation unset/None or "
                    "HostToContainer unless host mount propagation is "
                    "the explicit point of this workload.",
                )
        # lifecycle.stopSignal decides which signal shutdown sends.
        # Changing or removing it, or adding one where unset (which
        # overrides the image STOPSIGNAL / SIGTERM default), can leave
        # an app that only handles the old signal ignoring shutdown
        # until SIGKILL after the grace period.
        b_stop = get(b, "lifecycle", "stopSignal")
        a_stop = get(a, "lifecycle", "stopSignal")
        if a_stop != b_stop:
            F.add(
                "stop-signal-change",
                "medium",
                label,
                "%s container %r lifecycle.stopSignal: %s -> %s"
                % (label, name, b_stop or "(unset)", a_stop or "(unset)"),
                "Shutdown now sends a different signal; an app that "
                "only handles the old one can ignore it and get "
                "SIGKILLed after the grace period, dropping "
                "in-flight work.",
                "Confirm the app handles the new signal and drains "
                "within terminationGracePeriodSeconds, or keep the "
                "old stopSignal.",
            )
        # volumeMount subPath/subPathExpr pick a subdirectory of the
        # volume. Changing, adding, or removing one on an existing
        # mount (matched by name/mountPath) silently points the
        # container at different data. A wholly new mount stays
        # clean: it is a deliberate new mount, not a retarget.
        b_subpaths = {
            (m.get("name"), m.get("mountPath")): (
                m.get("subPath"),
                m.get("subPathExpr"),
            )
            for m in b.get("volumeMounts") or []
            if isinstance(m, dict)
        }
        for m in a.get("volumeMounts") or []:
            if not isinstance(m, dict):
                continue
            key = (m.get("name"), m.get("mountPath"))
            if key not in b_subpaths:
                continue
            b_sub, b_expr = b_subpaths[key]
            for field, b_val in (("subPath", b_sub), ("subPathExpr", b_expr)):
                a_val = m.get(field)
                if a_val != b_val:
                    F.add(
                        "volume-subpath-change",
                        "medium",
                        label,
                        "%s container %r volumeMounts[%s].%s: %s -> %s"
                        % (
                            label,
                            name,
                            m.get("name"),
                            field,
                            b_val or "(unset)",
                            a_val or "(unset)",
                        ),
                        "The mount now points at a different "
                        "subdirectory of the same volume, so the "
                        "container reads or writes different data "
                        "with no error.",
                        "Confirm the new subdirectory holds the data "
                        "this container expects, or keep the old "
                        "subPath.",
                    )
        # volumeMount readOnly: dropping it on an existing mount
        # (matched by name/mountPath) lets the container write to data
        # it could only read before, including shared config/secret
        # volumes. A wholly new writable mount stays clean: it is a
        # deliberate new mount, like the subPath rule above.
        b_readonly = {
            (m.get("name"), m.get("mountPath")): m.get("readOnly") is True
            for m in b.get("volumeMounts") or []
            if isinstance(m, dict)
        }
        for m in a.get("volumeMounts") or []:
            if not isinstance(m, dict):
                continue
            key = (m.get("name"), m.get("mountPath"))
            if b_readonly.get(key) and m.get("readOnly") is not True:
                F.add(
                    "volume-mount-writable",
                    "medium",
                    label,
                    "%s container %r volumeMounts[%s].readOnly: "
                    "true -> %s"
                    % (
                        label,
                        name,
                        m.get("name"),
                        "false" if m.get("readOnly") is False else "(unset)",
                    ),
                    "The container can now write to a volume it could "
                    "only read before, so a bug or compromise can "
                    "corrupt shared config/secret data.",
                    "Keep readOnly: true unless this container "
                    "genuinely writes to the volume.",
                )

        # volumeMount recursiveReadOnly: Enabled makes submounts under
        # a read-only mount read-only too. Weakening it on an existing
        # mount (matched by name/mountPath) reopens writes below the
        # mount. Unset means Disabled (the API default), so
        # IfPossible -> Disabled/removed and Enabled -> anything weaker
        # fire; strengthening and wholly new mounts stay clean.
        _recursive_rank = {"Enabled": 2, "IfPossible": 1, "Disabled": 0}
        b_recursive = {
            (m.get("name"), m.get("mountPath")): m.get("recursiveReadOnly")
            for m in b.get("volumeMounts") or []
            if isinstance(m, dict)
        }
        for m in a.get("volumeMounts") or []:
            if not isinstance(m, dict):
                continue
            key = (m.get("name"), m.get("mountPath"))
            if key not in b_recursive:
                continue
            b_val = b_recursive[key]
            a_val = m.get("recursiveReadOnly")
            if _recursive_rank.get(b_val, 0) > _recursive_rank.get(a_val, 0):
                F.add(
                    "volume-mount-recursive-readonly-weakened",
                    "medium",
                    label,
                    "%s container %r volumeMounts[%s].recursiveReadOnly: "
                    "%s -> %s"
                    % (
                        label,
                        name,
                        m.get("name"),
                        b_val,
                        a_val or "(unset)",
                    ),
                    "Submounts under this read-only mount can become "
                    "writable again, so data below the mount that was "
                    "protected can now be modified.",
                    "Keep recursiveReadOnly: Enabled unless writes "
                    "below this mount are genuinely required.",
                )

        # Container port protocol: unset means TCP. Switching an
        # existing port TCP <-> UDP (matched by containerPort) leaves
        # probes and Service traffic speaking the wrong protocol, so
        # the port silently stops answering. Compared as a multiset
        # per port number so a dual TCP+UDP pair stays clean and an
        # added/removed port entry is not a protocol switch.
        def _port_protocols(container):
            grouped = {}
            for port in container.get("ports") or []:
                if isinstance(port, dict) and port.get("containerPort"):
                    grouped.setdefault(port["containerPort"], []).append(
                        port.get("protocol") or "TCP"
                    )
            return grouped

        b_ports = _port_protocols(b)
        for port_number, a_protos in _port_protocols(a).items():
            b_protos = b_ports.get(port_number)
            if not b_protos or len(b_protos) != len(a_protos):
                continue
            if sorted(b_protos) != sorted(a_protos):
                F.add(
                    "container-port-protocol-change",
                    "medium",
                    label,
                    "%s container %r ports[containerPort=%s].protocol: "
                    "%s -> %s"
                    % (
                        label,
                        name,
                        port_number,
                        "+".join(sorted(b_protos)),
                        "+".join(sorted(a_protos)),
                    ),
                    "Probes and Service traffic still speak the old "
                    "protocol, so the port silently stops answering.",
                    "Add a new port with the new protocol alongside "
                    "the old one and move traffic over, or keep the "
                    "old protocol.",
                )
        # terminationMessagePath/Policy decide what crash evidence
        # lands in the pod termination message, often the only trace
        # oncall gets. Unset policy means File and unset path means
        # /dev/termination-log, so spelling either default out stays
        # clean; any other change to either field fires (medium for
        # both: evidence changes, the workload itself does not).
        b_tpolicy = b.get("terminationMessagePolicy") or "File"
        a_tpolicy = a.get("terminationMessagePolicy") or "File"
        b_tpath = b.get("terminationMessagePath") or "/dev/termination-log"
        a_tpath = a.get("terminationMessagePath") or "/dev/termination-log"
        for field, b_val, a_val in (
            ("terminationMessagePolicy", b_tpolicy, a_tpolicy),
            ("terminationMessagePath", b_tpath, a_tpath),
        ):
            if a_val != b_val:
                F.add(
                    "termination-message-change",
                    "medium",
                    label,
                    "%s container %r %s: %s -> %s" % (label, name, field, b_val, a_val),
                    "What lands in the pod termination message changes, "
                    "so the crash evidence oncall reads first may move "
                    "or stop matching what runbooks expect.",
                    "Confirm the new termination message still carries "
                    "the failure reason your alerts and runbooks read.",
                )
        if get(b, "lifecycle", "preStop") and not get(a, "lifecycle", "preStop"):
            F.add(
                "prestop-hook-removed",
                "medium",
                label,
                "%s container %r lifecycle.preStop hook removed" % (label, name),
                "The drain/deregistration step that ran before SIGTERM "
                "disappears: endpoints may keep routing to a pod that is "
                "already shutting down.",
                "Keep the preStop hook, or confirm the app drains itself "
                "on SIGTERM within the grace period.",
            )
        # resizePolicy defaults to NotRequired. Switching or adding
        # RestartContainer means the next in-place resize restarts the
        # container instead of resizing live.
        b_resize = {
            r.get("resourceName"): r.get("restartPolicy") or "NotRequired"
            for r in b.get("resizePolicy") or []
            if isinstance(r, dict) and r.get("resourceName")
        }
        b_resize_raw = {
            r.get("resourceName"): r.get("restartPolicy")
            for r in b.get("resizePolicy") or []
            if isinstance(r, dict) and r.get("resourceName")
        }
        for r in a.get("resizePolicy") or []:
            if not isinstance(r, dict):
                continue
            res_name = r.get("resourceName")
            if not res_name:
                continue
            a_pol = r.get("restartPolicy") or "NotRequired"
            b_pol = b_resize.get(res_name, "NotRequired")
            if a_pol == "RestartContainer" and b_pol != "RestartContainer":
                F.add(
                    "container-resize-policy-restart",
                    "medium",
                    label,
                    "%s container %r resizePolicy[%s].restartPolicy: %s -> RestartContainer"
                    % (label, name, res_name, b_resize_raw.get(res_name) or "(unset)"),
                    "The next in-place resource resize restarts the container "
                    "instead of resizing it live, dropping in-flight work the "
                    "resize was meant to avoid interrupting.",
                    "Keep restartPolicy: NotRequired unless the runtime cannot "
                    "pick up the new resource limit without restarting.",
                )


def _check_image(F, b, a, label, name):
    bi, ai = b.get("image"), a.get("image")
    if not ai:
        return
    brepo, btag, _ = image_tag(bi) if bi else (None, None, None)
    arepo, atag, adigest = image_tag(ai)
    if bi != ai:
        if brepo and arepo and brepo != arepo:
            F.add(
                "image-repo-change",
                "medium",
                label,
                "%s container %r image: %s -> %s" % (label, name, bi, ai),
                "Image repository changed, not just the tag: different "
                "artifact, possibly different provenance.",
                "Confirm the new repository is the intended, trusted source.",
            )
        else:
            F.add(
                "image-change",
                "low",
                label,
                "%s container %r image: %s -> %s" % (label, name, bi, ai),
                "Image version change.",
                "Confirm the tag exists and is the build you tested.",
            )
    if adigest is None and (atag is None or atag == "latest"):
        F.add(
            "image-latest-or-untagged",
            "high",
            label,
            "%s container %r image %r has %s"
            % (label, name, ai, "tag 'latest'" if atag == "latest" else "no tag"),
            "Untagged/latest images are unpinned: nodes pull different "
            "builds at different times and rollback cannot name what ran.",
            "Pin an immutable version tag or digest.",
        )

    # imagePullPolicy defaults: Always for latest/untagged, otherwise
    # IfNotPresent. Only weakening fires; strengthening is the fix.
    # Weakening to IfNotPresent on a digest-pinned image is safe (the
    # cached image is byte-identical), but Never can strand pods on
    # nodes that never pulled it.
    def _pull_policy(c, image):
        policy = c.get("imagePullPolicy")
        if policy in ("Always", "IfNotPresent", "Never"):
            return policy
        _, tag, digest = image_tag(image) if image else (None, None, None)
        if digest is None and tag in (None, "latest"):
            return "Always"
        return "IfNotPresent"

    b_policy = _pull_policy(b, bi)
    a_policy = _pull_policy(a, ai)
    rank = {"Never": 0, "IfNotPresent": 1, "Always": 2}
    if rank[a_policy] < rank[b_policy] and not (
        adigest is not None and a_policy == "IfNotPresent"
    ):
        F.add(
            "image-pull-policy-weakened",
            "medium",
            label,
            "%s container %r imagePullPolicy: %s -> %s"
            % (label, name, b_policy, a_policy),
            "Nodes with a cached image stop picking up re-pushed builds "
            "of the same tag, so a rollout can report success while "
            "running old code; with Never, pods also fail outright on "
            "nodes that never pulled the image.",
            "Keep Always for mutable tags, or pin the image by digest "
            "so the cached copy is provably the intended build.",
        )


def _check_resources(F, b, a, label, name):
    for section, sev in (("limits", "high"), ("requests", "medium")):
        bsec = get(b, "resources", section, default={}) or {}
        asec = get(a, "resources", section, default={}) or {}
        # ephemeral-storage gets its own rule below: the generic
        # cpu/memory wording (OOM/throttling) is wrong for disk, and
        # only a removal or a 4x-or-more cut changes eviction
        # ordering enough to flag.
        if "ephemeral-storage" in bsec:
            bv = _quantity(bsec["ephemeral-storage"])
            if "ephemeral-storage" not in asec:
                F.add(
                    "ephemeral-storage-cut",
                    "medium",
                    label,
                    "%s container %r resources.%s.ephemeral-storage: "
                    "%s -> (removed)"
                    % (label, name, section, bsec["ephemeral-storage"]),
                    "Removing the ephemeral-storage %s changes eviction "
                    "ordering under node disk pressure and, for limits, "
                    "lets one pod fill the node disk."
                    % ("limit" if section == "limits" else "request"),
                    "Keep ephemeral-storage set; size it from observed "
                    "scratch/log usage instead of deleting it.",
                )
            else:
                av = _quantity(asec["ephemeral-storage"])
                if bv and av is not None and av <= bv * 0.25:
                    F.add(
                        "ephemeral-storage-cut",
                        "medium",
                        label,
                        "%s container %r resources.%s.ephemeral-storage: "
                        "%s -> %s"
                        % (
                            label,
                            name,
                            section,
                            bsec["ephemeral-storage"],
                            asec["ephemeral-storage"],
                        ),
                        "ephemeral-storage %s cut by 4x or more: the pod "
                        "moves to the front of the eviction queue under "
                        "disk pressure, or is evicted for exceeding the "
                        "new limit on ordinary scratch writes."
                        % ("limit" if section == "limits" else "request"),
                        "Check p95/p99 ephemeral usage (logs, scratch, "
                        "image layers) before cutting this far.",
                    )
        for key in sorted(set(bsec) - set(asec) - {"ephemeral-storage"}):
            F.add(
                "resource-%s-removed" % section,
                sev,
                label,
                "%s container %r resources.%s.%s: %s -> (removed)"
                % (label, name, section, key, bsec[key]),
                "Removing %s.%s lets one pod starve its neighbours "
                "(noisy-neighbour / OOM-kill risk moves to the node)." % (section, key)
                if section == "limits"
                else "Removing requests breaks scheduling and HPA maths.",
                "Keep %s set; tune the value instead of deleting it." % section,
            )
        for key in sorted((set(bsec) & set(asec)) - {"ephemeral-storage"}):
            bv, av = _quantity(bsec[key]), _quantity(asec[key])
            if bv and av and av < bv * 0.5:
                F.add(
                    "resource-%s-halved" % section,
                    "medium",
                    label,
                    "%s container %r resources.%s.%s: %s -> %s"
                    % (label, name, section, key, bsec[key], asec[key]),
                    "%s.%s cut by more than half; throttling/OOM risk."
                    % (section, key),
                    "Check p95/p99 usage before cutting headroom.",
                )


def _check_probes(F, b, a, label, name):
    for probe, sev in (
        ("readinessProbe", "high"),
        ("livenessProbe", "medium"),
        ("startupProbe", "medium"),
    ):
        if b.get(probe) and not a.get(probe):
            F.add(
                "probe-removed",
                sev,
                label,
                "%s container %r %s removed" % (label, name, probe),
                "Without a %s probe, Kubernetes cannot tell healthy "
                "from running: traffic hits unready pods, or dead pods "
                "are never restarted." % probe.replace("Probe", ""),
                "Keep the probe; fix its path/threshold if it misfires.",
            )
        elif b.get(probe) and a.get(probe) and b[probe] != a[probe]:
            bt = (
                b[probe].get("failureThreshold", 3) if isinstance(b[probe], dict) else 3
            )
            at = (
                a[probe].get("failureThreshold", 3) if isinstance(a[probe], dict) else 3
            )
            if (
                isinstance(bt, int)
                and isinstance(at, int)
                and at >= bt * 3
                and at - bt >= 5
            ):
                F.add(
                    "probe-weakened",
                    "medium",
                    label,
                    "%s container %r %s.failureThreshold: %d -> %d"
                    % (label, name, probe, bt, at),
                    "Failure detection gets much slower; bad pods stay in rotation longer.",
                    "Keep detection time (period x threshold) within your error budget.",
                )
            # Stretching the check interval (or delaying the first
            # check) slows detection just as surely as raising the
            # threshold. periodSeconds unset means 10; a 3x raise
            # fires. initialDelaySeconds unset means 0; where set, a
            # raise of 3x and at least 30s fires, and adding a delay
            # of 60s or more where unset fires too. Spelling the
            # period default out (10) and small raises stay clean.
            bp = b[probe] if isinstance(b[probe], dict) else {}
            ap = a[probe] if isinstance(a[probe], dict) else {}
            for field, default in (("periodSeconds", 10), ("initialDelaySeconds", 0)):
                bv = bp.get(field, default)
                av = ap.get(field, default)
                if (
                    not isinstance(bv, int)
                    or isinstance(bv, bool)
                    or not isinstance(av, int)
                    or isinstance(av, bool)
                ):
                    continue
                if field == "periodSeconds":
                    stretched = bv > 0 and av >= bv * 3
                elif bv > 0:
                    stretched = av >= bv * 3 and av - bv >= 30
                else:
                    stretched = av >= 60
                if stretched:
                    F.add(
                        "probe-period-stretched",
                        "medium",
                        label,
                        "%s container %r %s.%s: %ds -> %ds"
                        % (label, name, probe, field, bv, av),
                        "Failure detection gets much slower; bad pods "
                        "stay in rotation (or unready pods stay out of "
                        "it) far longer before Kubernetes reacts.",
                        "Keep detection time (initialDelay + period x "
                        "threshold) within your error budget.",
                    )
            # successThreshold (unset means 1) is how many passes a
            # pod needs before it rejoins rotation. Only readiness is
            # judged: the API server rejects anything but 1 on
            # liveness/startup probes, so such a value fails the apply
            # loudly instead of shipping. A 3x raise fires.
            # timeoutSeconds (unset means 1, the API minimum) cut to a
            # third or less fires, so only an explicit value of 3s or
            # more can trip it, including removing it back to unset.
            # Spelling either default out (1) stays clean.
            for field, _op in (
                ("successThreshold", "raised"),
                ("timeoutSeconds", "cut"),
            ):
                if field == "successThreshold" and probe != "readinessProbe":
                    continue
                bv = bp.get(field, 1)
                av = ap.get(field, 1)
                if (
                    not isinstance(bv, int)
                    or isinstance(bv, bool)
                    or not isinstance(av, int)
                    or isinstance(av, bool)
                    or bv <= 0
                    or av <= 0
                ):
                    continue
                if field == "successThreshold" and av >= bv * 3:
                    F.add(
                        "probe-success-threshold-raised",
                        "medium",
                        label,
                        "%s container %r %s.successThreshold: %d -> %d"
                        % (label, name, probe, bv, av),
                        "A pod must now pass %d checks in a row before it "
                        "rejoins rotation, so recovered and newly started "
                        "pods stay out of the Service far longer and a "
                        "rollout or recovery runs short of capacity." % av,
                        "Keep successThreshold low (usually 1); fix the "
                        "flapping check itself instead.",
                    )
                elif field == "timeoutSeconds" and av * 3 <= bv:
                    F.add(
                        "probe-timeout-cut",
                        "medium",
                        label,
                        "%s container %r %s.timeoutSeconds: %ds -> %ds"
                        % (label, name, probe, bv, av),
                        "A slow-but-healthy endpoint now times out and "
                        "counts as a failure: pods get pulled from "
                        "rotation (readiness) or restarted (liveness/"
                        "startup) under load, exactly when they are slowest.",
                        "Keep timeoutSeconds above the endpoint's p99 "
                        "latency under load.",
                    )


def _env_from_sources(entries):
    """Map envFrom entries by source kind and name.

    An entry is a configMapRef or secretRef (plus an optional prefix);
    formatting the whole entry would report a still-injected source as
    removed when only its optional flag changed.
    """
    sources = {}
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        for kind in ("configMapRef", "secretRef"):
            ref = entry.get(kind)
            if isinstance(ref, dict) and ref.get("name"):
                sources[(kind, ref["name"])] = ref
    return sources


def _check_env(F, b, a, label, name):
    benv = {e.get("name"): e for e in b.get("env") or [] if isinstance(e, dict)}
    aenv = {e.get("name"): e for e in a.get("env") or [] if isinstance(e, dict)}
    for key in sorted(set(benv) - set(aenv)):
        F.add(
            "env-var-removed",
            "high",
            label,
            "%s container %r env %s removed" % (label, name, key),
            "Removing an env var silently reverts the app to its built-in "
            "default, which may point at the wrong place or disable a safeguard.",
            "Confirm the code no longer reads %s, or keep it set." % key,
        )

    def _value_from(entry):
        # Normalize away the optional flag on secret/configMap key
        # refs: an optional-only flip is reported by the specific
        # env-valuefrom-optional rule below, not as a generic change.
        value_from = entry.get("valueFrom")
        if not isinstance(value_from, dict):
            return value_from
        normalized = dict(value_from)
        for kind in ("secretKeyRef", "configMapKeyRef"):
            ref = normalized.get(kind)
            if isinstance(ref, dict):
                normalized[kind] = {k: v for k, v in ref.items() if k != "optional"}
        return normalized

    changed = [
        k
        for k in sorted(set(benv) & set(aenv))
        if benv[k].get("value") != aenv[k].get("value")
        or _value_from(benv[k]) != _value_from(aenv[k])
    ]
    for key in sorted(set(benv) & set(aenv)):
        bfrom = benv[key].get("valueFrom") or {}
        afrom = aenv[key].get("valueFrom") or {}
        if not isinstance(bfrom, dict) or not isinstance(afrom, dict):
            continue
        for kind in ("secretKeyRef", "configMapKeyRef"):
            bref, aref = bfrom.get(kind), afrom.get(kind)
            if not isinstance(bref, dict) or not isinstance(aref, dict):
                continue
            if (
                bref.get("name") == aref.get("name")
                and bref.get("key") == aref.get("key")
                and not bref.get("optional")
                and aref.get("optional")
            ):
                F.add(
                    "env-valuefrom-optional",
                    "medium",
                    label,
                    "%s container %r env %s %s %r key %r became optional"
                    % (label, name, key, kind, aref.get("name"), aref.get("key")),
                    "With optional: true a missing Secret/ConfigMap key "
                    "is silently skipped and the container starts without "
                    "that value instead of failing to start.",
                    "Keep the key required unless the app handles the missing value.",
                )
    secret_re = re.compile(
        r"(PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY|PRIVATE_?KEY|CREDENTIAL)",
        re.IGNORECASE,
    )
    for key in sorted(aenv):
        entry = aenv[key]
        value = entry.get("value")
        if (
            not secret_re.search(key or "")
            or not isinstance(value, str)
            or not value
            or entry.get("valueFrom")
        ):
            continue
        prev = benv.get(key) or {}
        if prev.get("value") == value and not prev.get("valueFrom"):
            continue  # pre-existing literal, not introduced by this change
        # Name only: never emit the value.
        F.add(
            "plaintext-secret-env",
            "critical",
            label,
            "%s container %r env %s set to a literal value in the manifest"
            % (label, name, key),
            "A secret in plaintext in a manifest lands in git history, "
            "CI logs, and every clone; rotating it later does not un-leak it.",
            "Use valueFrom.secretKeyRef (or an external secrets store) "
            "and rotate the exposed value.",
        )
    if changed:
        # Names only: values may be secrets.
        F.add(
            "env-var-changed",
            "medium",
            label,
            "%s container %r env values changed: %s" % (label, name, changed),
            "Env value change is a config change: it takes effect on pod "
            "restart and is easy to fat-finger.",
            "Read each new value in full; canary like a deploy.",
        )
    bfrom = _env_from_sources(b.get("envFrom"))
    afrom = _env_from_sources(a.get("envFrom"))
    for source in sorted(set(bfrom) - set(afrom)):
        F.add(
            "env-from-removed",
            "medium",
            label,
            "%s container %r envFrom source %s %r removed"
            % (label, name, source[0], source[1]),
            "A whole ConfigMap/Secret stops being injected as env vars.",
            "Confirm every key it provided is unused or provided elsewhere.",
        )
    for source in sorted(set(bfrom) & set(afrom)):
        if not bfrom[source].get("optional") and afrom[source].get("optional"):
            F.add(
                "env-from-optional",
                "medium",
                label,
                "%s container %r envFrom source %s %r became optional"
                % (label, name, source[0], source[1]),
                "With optional: true a missing ConfigMap/Secret is silently "
                "skipped and the pod starts without its configuration instead "
                "of failing to start.",
                "Keep the source required unless the app handles the missing "
                "configuration.",
            )


_CONFINEMENT_PROFILES = (
    ("seccompProfile", "seccomp", "syscall filter"),
    ("appArmorProfile", "apparmor", "AppArmor confinement"),
)


def _profile_type(security_context, field):
    profile = (security_context or {}).get(field)
    return profile.get("type") if isinstance(profile, dict) else None


def _check_confinement(F, bsc, asc, label, where, fallback_sc=None):
    """seccomp/AppArmor profiles, pod or container level.

    Container wins over pod, so removing a container profile while the
    pod profile still confines (and vice versa: pod profile removed
    while every container sets its own) is not a weakening. The caller
    passes that still-confining context as fallback_sc.
    """
    for field, slug, desc in _CONFINEMENT_PROFILES:
        bt = _profile_type(bsc, field)
        at = _profile_type(asc, field)
        if at == "Unconfined" and bt != "Unconfined":
            F.add(
                "%s-unconfined" % slug,
                "high",
                label,
                "%s %s %s.type: %s -> Unconfined"
                % (label, where, field, bt or "(unset)"),
                "The %s is switched off in one word: a compromised "
                "container gets the full syscall/LSM surface the "
                "profile was denying it." % desc,
                "Keep RuntimeDefault (or a Localhost profile); if a "
                "syscall is being blocked, extend the profile instead "
                "of dropping it.",
            )
        elif bt and bt != "Unconfined" and at is None:
            ft = _profile_type(fallback_sc, field)
            if ft and ft != "Unconfined":
                continue  # the other level still confines
            F.add(
                "%s-profile-removed" % slug,
                "medium",
                label,
                "%s %s %s: %s -> removed" % (label, where, field, bt),
                "Confinement now falls back to the node/kubelet "
                "default, which may be Unconfined; nothing in the "
                "manifest guarantees the %s any more." % desc,
                "Keep the profile explicit in the manifest so the "
                "guarantee travels with the workload.",
            )


def _selinux_options(security_context):
    opts = (security_context or {}).get("seLinuxOptions")
    return opts if isinstance(opts, dict) and opts else None


def _check_selinux(F, bsc, asc, label, where, fallback_sc=None):
    """SELinux options, pod or container level.

    Container options override pod options, so removing one level
    while the other still sets options is not a weakening (the
    caller passes that still-setting context as fallback_sc).
    Adding options where none were set stays clean; changing the
    type or level of set options fires, since either can move the
    workload to a less confined mandatory-access-control label.
    """
    b_opts = _selinux_options(bsc)
    a_opts = _selinux_options(asc)
    if b_opts is None:
        return
    if a_opts is None:
        if _selinux_options(fallback_sc) is not None:
            return  # the other level still sets options
        F.add(
            "selinux-options-weakened",
            "medium",
            label,
            "%s %s seLinuxOptions: set -> removed" % (label, where),
            "The explicit SELinux label disappears and confinement "
            "falls back to the node/runtime default, loosening "
            "mandatory access control with no other manifest signal.",
            "Keep seLinuxOptions explicit, or confirm the default "
            "label on every target node is at least as confined.",
        )
        return
    changed = [
        "%s: %s -> %s" % (field, b_opts.get(field), a_opts.get(field))
        for field in ("type", "level")
        if b_opts.get(field) != a_opts.get(field)
    ]
    if changed:
        F.add(
            "selinux-options-weakened",
            "medium",
            label,
            "%s %s seLinuxOptions %s" % (label, where, ", ".join(changed)),
            "A type/level change can move the workload to a less "
            "confined SELinux label while the manifest looks like a "
            "routine tweak.",
            "Confirm the new label is at least as confined on every "
            "target node before shipping.",
        )


def _check_security_context(F, b, a, label, name, pod_sc=None):
    bsc = b.get("securityContext") or {}
    asc = a.get("securityContext") or {}
    if asc.get("privileged") is True and bsc.get("privileged") is not True:
        F.add(
            "privileged-container",
            "critical",
            label,
            "%s container %r securityContext.privileged -> true" % (label, name),
            "Privileged containers effectively have host root.",
            "Drop privileged; grant only the specific capability needed.",
        )
    if (
        asc.get("allowPrivilegeEscalation") is True
        and bsc.get("allowPrivilegeEscalation") is not True
    ):
        F.add(
            "privilege-escalation-allowed",
            "high",
            label,
            "%s container %r allowPrivilegeEscalation -> true" % (label, name),
            "Allows setuid binaries to gain privileges inside the container.",
            "Keep allowPrivilegeEscalation: false.",
        )
    bcaps = set(get(bsc, "capabilities", "add", default=[]) or [])
    acaps = set(get(asc, "capabilities", "add", default=[]) or [])
    dangerous = (acaps - bcaps) & {"ALL", "SYS_ADMIN", "NET_ADMIN", "SYS_PTRACE"}
    if dangerous:
        F.add(
            "dangerous-capability-added",
            "critical",
            label,
            "%s container %r capabilities.add += %s" % (label, name, sorted(dangerous)),
            "Broad Linux capabilities are a container-escape path.",
            "Add only the narrow capability the process needs.",
        )
    # readOnlyRootFilesystem defaults to false, so removing an
    # explicit true weakens exactly like setting false.
    if bsc.get("readOnlyRootFilesystem") is True and (
        asc.get("readOnlyRootFilesystem") is not True
    ):
        F.add(
            "readonly-root-filesystem-weakened",
            "medium",
            label,
            "%s container %r securityContext.readOnlyRootFilesystem: "
            "true -> %s"
            % (
                label,
                name,
                "false" if asc.get("readOnlyRootFilesystem") is False else "removed",
            ),
            "The root filesystem becomes writable: a compromised "
            "process can drop binaries, rewrite config, and persist "
            "for the life of the pod.",
            "Keep readOnlyRootFilesystem: true and mount a writable "
            "emptyDir/tmpfs only on the paths that need writes.",
        )
    # procMount defaults to Default (masked /proc paths). Only
    # switching to Unmasked fires; returning to Default is the fix.
    if asc.get("procMount") == "Unmasked" and bsc.get("procMount") != "Unmasked":
        F.add(
            "proc-mount-unmasked",
            "medium",
            label,
            "%s container %r securityContext.procMount: %s -> Unmasked"
            % (label, name, bsc.get("procMount") or "(unset)"),
            "The /proc paths Kubernetes normally masks (for example "
            "/proc/kcore and other sensitive kernel interfaces) "
            "become readable inside the container, widening what a "
            "compromised process can learn about the node.",
            "Keep procMount: Default unless the workload genuinely "
            "needs the unmasked paths, and scope that exception to "
            "the one container that needs it.",
        )
    _check_confinement(
        F, bsc, asc, label, "container %r securityContext" % name, fallback_sc=pod_sc
    )
    _check_selinux(
        F, bsc, asc, label, "container %r securityContext" % name, fallback_sc=pod_sc
    )


def _check_pod_spec(F, before, after, label):
    bps, aps = pod_spec(before), pod_spec(after)
    if not bps and not aps:
        return
    # Pod-level profiles: removal is fine if every container in the
    # after state sets its own confining profile for that field.
    after_containers = containers(after)
    container_fallback = {}
    for field, _slug, _desc in _CONFINEMENT_PROFILES:
        if after_containers and all(
            _profile_type(c.get("securityContext"), field) not in (None, "Unconfined")
            for c in after_containers
        ):
            container_fallback[field] = {"type": "RuntimeDefault"}
    _check_confinement(
        F,
        bps.get("securityContext"),
        aps.get("securityContext"),
        label,
        "pod securityContext",
        fallback_sc=container_fallback,
    )
    selinux_fallback = {}
    if after_containers and all(
        _selinux_options(c.get("securityContext")) is not None for c in after_containers
    ):
        selinux_fallback = {"seLinuxOptions": {"type": "container_t"}}
    _check_selinux(
        F,
        bps.get("securityContext"),
        aps.get("securityContext"),
        label,
        "pod securityContext",
        fallback_sc=selinux_fallback,
    )

    # Ephemeral containers are a live-debugging tool; one appearing
    # in a manifest ships a debug shell with the next rollout.
    # Removal stays clean: ephemeral containers are immutable on a
    # running pod, so dropping one from the manifest cannot kill a
    # debugging session already attached.
    def _ephemeral_names(pod):
        return {
            c.get("name")
            for c in pod.get("ephemeralContainers") or []
            if isinstance(c, dict) and c.get("name")
        }

    added_ephemeral = sorted(_ephemeral_names(aps) - _ephemeral_names(bps))
    if added_ephemeral:
        F.add(
            "ephemeral-container-added",
            "medium",
            label,
            "%s pod spec ephemeralContainers += %s"
            % (label, ", ".join(repr(n) for n in added_ephemeral)),
            "A debug container baked into the workload manifest "
            "ships to production on the next rollout, often with "
            "broader privileges or host access than the app itself.",
            "Debug with kubectl debug against the live pod instead; "
            "keep ephemeralContainers out of the shipped manifest.",
        )

    # runAsNonRoot: the container value overrides the pod value, so
    # judge the effective setting per container. Removing the pod
    # guarantee stays clean if every container still sets it, and
    # removing a container's stays clean while the pod still sets
    # it; an explicit container false overrides a pod true.
    def _effective_non_root(container_sc, pod_sc):
        value = (container_sc or {}).get("runAsNonRoot")
        if value is None:
            value = (pod_sc or {}).get("runAsNonRoot")
        return value

    b_containers = {c.get("name"): c for c in containers(before)}
    weakened = []
    for c in after_containers:
        b_container = b_containers.get(c.get("name"))
        if b_container is None:
            continue
        b_eff = _effective_non_root(
            b_container.get("securityContext"), bps.get("securityContext")
        )
        a_eff = _effective_non_root(
            c.get("securityContext"), aps.get("securityContext")
        )
        if b_eff is True and a_eff is not True:
            weakened.append(
                "%r: true -> %s"
                % (c.get("name"), "false" if a_eff is False else "removed")
            )
    if weakened:
        F.add(
            "run-as-non-root-weakened",
            "medium",
            label,
            "%s securityContext.runAsNonRoot weakened for "
            "container(s) %s" % (label, ", ".join(weakened)),
            "The admission-time check that refuses to start a "
            "root-running image disappears: the next image change "
            "can silently run as UID 0.",
            "Keep runAsNonRoot: true at the pod or container "
            "level, and fix the image to run as a non-root UID "
            "instead of dropping the guard.",
        )

    # runAsUser: the container value overrides the pod value, so
    # judge the effective UID per container (init included).
    # Becoming 0 from a non-zero or unset effective value fires;
    # staying 0, moving between non-zero UIDs, and a pod-level 0
    # under an unchanged non-zero container override stay clean.
    # A wholly new workload has no before state.
    def _effective_user(container_sc, pod_sc):
        for sc in (container_sc, pod_sc):
            value = (sc or {}).get("runAsUser")
            if isinstance(value, int) and not isinstance(value, bool):
                return value
        return None

    root_user = []
    for c in after_containers:
        b_container = b_containers.get(c.get("name"))
        if b_container is None and not b_containers:
            continue
        b_eff = _effective_user(
            b_container.get("securityContext") if b_container else None,
            bps.get("securityContext"),
        )
        a_eff = _effective_user(c.get("securityContext"), aps.get("securityContext"))
        if a_eff == 0 and b_eff != 0:
            root_user.append(
                "%r: %s -> 0" % (c.get("name"), b_eff if b_eff is not None else "unset")
            )
    if root_user:
        F.add(
            "run-as-root",
            "high",
            label,
            "%s securityContext.runAsUser becomes root (0) "
            "for container(s) %s" % (label, ", ".join(root_user)),
            "The container now runs as root: a compromise starts "
            "with full in-container privilege instead of a "
            "dedicated UID.",
            "Run as a non-root UID at the pod or container level.",
        )

    # runAsGroup: the container value overrides the pod value, so
    # judge the effective group per container (init included).
    # Becoming 0 (root group) from a non-zero or unset effective
    # value fires; staying 0, moving between non-zero groups, and
    # a pod-level 0 under an unchanged non-zero container override
    # stay clean. A wholly new workload has no before state.
    def _effective_group(container_sc, pod_sc):
        for sc in (container_sc, pod_sc):
            value = (sc or {}).get("runAsGroup")
            if isinstance(value, int) and not isinstance(value, bool):
                return value
        return None

    root_group = []
    for c in after_containers:
        b_container = b_containers.get(c.get("name"))
        if b_container is None and not b_containers:
            continue
        b_eff = _effective_group(
            b_container.get("securityContext") if b_container else None,
            bps.get("securityContext"),
        )
        a_eff = _effective_group(c.get("securityContext"), aps.get("securityContext"))
        if a_eff == 0 and b_eff != 0:
            root_group.append(
                "%r: %s -> 0" % (c.get("name"), b_eff if b_eff is not None else "unset")
            )
    if root_group:
        F.add(
            "run-as-root-group",
            "medium",
            label,
            "%s securityContext.runAsGroup becomes root group (0) "
            "for container(s) %s" % (label, ", ".join(root_group)),
            "The process joins the root group: group-root files and "
            "sockets the non-root UID alone could not reach become "
            "readable/writable, widening a compromise without the "
            "runAsUser change reviewers usually look for.",
            "Run with a non-root group; grant access to the specific "
            "files/sockets needed instead of group 0.",
        )

    # windowsOptions.hostProcess: the container value overrides the
    # pod value (pod-level windowsOptions is the default for every
    # container), so judge the effective setting per container,
    # init containers included. Turning it on at either level
    # fires for each container it newly applies to; an explicit
    # container false stays clean under a pod true, and turning it
    # off at either level stays clean.
    def _effective_host_process(container_sc, pod_sc):
        for sc in (container_sc, pod_sc):
            opts = (sc or {}).get("windowsOptions")
            if isinstance(opts, dict) and opts.get("hostProcess") is not None:
                return opts.get("hostProcess")
        return None

    host_process = []
    for c in after_containers:
        b_container = b_containers.get(c.get("name"))
        if b_container is None and not b_containers:
            # A wholly new workload has no before state to weaken.
            continue
        # A container added to an existing workload starts from an
        # unset container baseline; only the pod-level before value
        # can already have applied to it.
        b_eff = _effective_host_process(
            b_container.get("securityContext") if b_container else None,
            bps.get("securityContext"),
        )
        a_eff = _effective_host_process(
            c.get("securityContext"), aps.get("securityContext")
        )
        if a_eff is True and b_eff is not True:
            host_process.append(
                "%r: %s -> true"
                % (c.get("name"), "false" if b_eff is False else "unset")
            )
    if host_process:
        F.add(
            "windows-host-process-enabled",
            "high",
            label,
            "%s securityContext.windowsOptions.hostProcess enabled "
            "for container(s) %s" % (label, ", ".join(host_process)),
            "A Windows host-process container runs directly on the "
            "host, outside normal container isolation: the Windows "
            "equivalent of a privileged escape hatch, easy to miss "
            "in the nested windowsOptions block.",
            "Keep hostProcess unset/false unless the workload is "
            "node infrastructure that must run on the Windows host, "
            "and scope that exception to the one container that "
            "needs it.",
        )

    # windowsOptions identity fields (runAsUserName and the gMSA
    # spec/name): the container value overrides the pod value per
    # field, init containers included, same shape as hostProcess
    # above. Any effective change fires -- added where unset,
    # swapped, or removed where set -- because each swaps the
    # Windows/domain identity the container runs as. A pod-level
    # change under an unchanged container override stays clean,
    # since the effective identity did not move.
    def _effective_windows_identity(container_sc, pod_sc):
        out = {}
        for field in (
            "runAsUserName",
            "gmsaCredentialSpecName",
            "gmsaCredentialSpec",
        ):
            for sc in (container_sc, pod_sc):
                opts = (sc or {}).get("windowsOptions")
                if isinstance(opts, dict) and opts.get(field) is not None:
                    out[field] = opts.get(field)
                    break
        return out

    windows_identity = []
    for c in after_containers:
        b_container = b_containers.get(c.get("name"))
        if b_container is None and not b_containers:
            # A wholly new workload has no before state to weaken.
            continue
        b_eff = _effective_windows_identity(
            b_container.get("securityContext") if b_container else None,
            bps.get("securityContext"),
        )
        a_eff = _effective_windows_identity(
            c.get("securityContext"), aps.get("securityContext")
        )
        if b_eff != a_eff:
            changes = []
            for field in sorted(set(b_eff) | set(a_eff)):
                if b_eff.get(field) != a_eff.get(field):
                    changes.append(
                        "%s: %s -> %s"
                        % (
                            field,
                            _fmt(b_eff[field]) if field in b_eff else "unset",
                            _fmt(a_eff[field]) if field in a_eff else "removed",
                        )
                    )
            windows_identity.append("%r (%s)" % (c.get("name"), ", ".join(changes)))
    if windows_identity:
        F.add(
            "windows-identity-change",
            "medium",
            label,
            "%s securityContext.windowsOptions identity changed "
            "for container(s) %s" % (label, "; ".join(windows_identity)),
            "runAsUserName and the gMSA credential spec decide which "
            "Windows/domain identity the container runs as; swapping "
            "or dropping them changes what the workload can reach on "
            "the domain, easy to miss in the nested windowsOptions "
            "block.",
            "Confirm the new identity is the intended domain account "
            "with the intended group memberships, or keep the "
            "existing runAsUserName/gMSA spec.",
        )
    # Pod group ownership: changing or dropping a set fsGroup
    # re-owns mounted volumes under the workload; adding a
    # supplemental group quietly grants group file access.
    # Adding a non-zero fsGroup where unset and removing a
    # supplemental group stay clean. Landing on group 0 is the
    # root group, so it gets its own finding instead of the
    # generic change/addition one (no double-reporting).
    b_pod_sc = bps.get("securityContext") or {}
    a_pod_sc = aps.get("securityContext") or {}
    b_fsgroup = b_pod_sc.get("fsGroup")
    a_fsgroup = a_pod_sc.get("fsGroup")
    if a_fsgroup == 0 and b_fsgroup != 0:
        F.add(
            "fsgroup-root-group",
            "medium",
            label,
            "%s pod securityContext.fsGroup: %s -> 0"
            % (label, b_fsgroup if b_fsgroup is not None else "unset"),
            "Mounted volumes get group-root ownership: anything "
            "running with the root group can read and write them, "
            "widening access well past this workload, and the "
            "recursive chown on first mount can stall pod start.",
            "Use a dedicated non-zero group for the volume, or "
            "confirm group-root ownership is intended and audit "
            "who else carries group 0.",
        )
    elif b_fsgroup is not None and a_fsgroup != b_fsgroup:
        F.add(
            "fsgroup-change",
            "medium",
            label,
            "%s pod securityContext.fsGroup: %s -> %s"
            % (label, b_fsgroup, a_fsgroup if a_fsgroup is not None else "removed"),
            "Mounted volumes are re-owned to the new group (a "
            "recursive chown on first mount can stall pod start), "
            "and file permissions the app relied on can break in "
            "the same change that may ship new code.",
            "Confirm the volume contents and permissions work "
            "under the new group, and expect a slow first mount "
            "while ownership is rewritten.",
        )
    # fsGroupChangePolicy: switching to Always makes the kubelet
    # recursively chown/chmod every file on mounted volumes at
    # pod start. Unset defaults to OnRootMismatch, so removal and
    # switching back stay clean; only landing on Always from
    # OnRootMismatch/unset fires.
    b_policy = b_pod_sc.get("fsGroupChangePolicy")
    a_policy = a_pod_sc.get("fsGroupChangePolicy")
    if a_policy == "Always" and b_policy != "Always":
        F.add(
            "fsgroup-change-policy-always",
            "medium",
            label,
            "%s pod securityContext.fsGroupChangePolicy: %s -> Always"
            % (label, b_policy if b_policy is not None else "unset"),
            "The kubelet will recursively chown/chmod every file "
            "on mounted volumes at pod start: on a large volume "
            "that stalls startup for minutes and rewrites "
            "permissions under the workload's data.",
            "Keep OnRootMismatch (the default) unless volume "
            "ownership is actually drifting, and expect a slow "
            "first start on large volumes if Always is intended.",
        )
    b_groups = set(b_pod_sc.get("supplementalGroups") or [])
    a_groups = set(a_pod_sc.get("supplementalGroups") or [])
    added_groups = a_groups - b_groups
    if 0 in added_groups:
        F.add(
            "supplemental-root-group-added",
            "high",
            label,
            "%s pod securityContext.supplementalGroups += [0]" % label,
            "The process joins the root group, gaining group "
            "access to every group-root-owned file on volumes "
            "and host paths; root-group membership is a common "
            "stepping stone to host-level access.",
            "Drop group 0 and grant a dedicated group scoped to "
            "the files the workload actually needs.",
        )
        added_groups = added_groups - {0}
    if added_groups:
        F.add(
            "supplemental-group-added",
            "medium",
            label,
            "%s pod securityContext.supplementalGroups += %s"
            % (label, sorted(added_groups)),
            "The process gains group access to any file owned by "
            "the added group, on volumes and host paths alike, "
            "without any other manifest change showing it.",
            "Confirm the workload needs that group's files, and "
            "prefer a dedicated group over a shared one.",
        )

    # Pod sysctls retune kernel behaviour under the workload with
    # no other manifest signal; removing an entry stays clean.
    def _sysctls(pod_sc):
        out = {}
        for entry in pod_sc.get("sysctls") or []:
            if isinstance(entry, dict) and entry.get("name"):
                out[str(entry["name"])] = str(entry.get("value"))
        return out

    b_sysctls = _sysctls(b_pod_sc)
    a_sysctls = _sysctls(a_pod_sc)
    added_sysctls = sorted(set(a_sysctls) - set(b_sysctls))
    if added_sysctls:
        F.add(
            "sysctl-added",
            "medium",
            label,
            "%s pod securityContext.sysctls += %s"
            % (
                label,
                ", ".join("%s=%s" % (name, a_sysctls[name]) for name in added_sysctls),
            ),
            "A new kernel parameter is set for the pod; unsafe "
            "sysctls can exceed node defaults or be rejected by "
            "admission, and the change retunes kernel behaviour "
            "in the same change that may ship new code.",
            "Confirm the sysctl is allowlisted on the node pool "
            "and the value is tuned for it, or drop the entry.",
        )
    changed_sysctls = sorted(
        name
        for name in set(a_sysctls) & set(b_sysctls)
        if a_sysctls[name] != b_sysctls[name]
    )
    if changed_sysctls:
        F.add(
            "sysctl-value-changed",
            "medium",
            label,
            "%s pod securityContext.sysctls %s"
            % (
                label,
                ", ".join(
                    "%s: %s -> %s" % (name, b_sysctls[name], a_sysctls[name])
                    for name in changed_sysctls
                ),
            ),
            "An existing kernel parameter silently changes value "
            "under the workload; queue depths, shared-memory and "
            "message limits move with no other manifest signal.",
            "Confirm the new value is tuned for the node pool and "
            "ship it separately from code changes where possible.",
        )
    if bps.get("tolerations") and not aps.get("tolerations"):
        F.add(
            "tolerations-removed",
            "medium",
            label,
            "%s tolerations removed" % label,
            "Pods may no longer schedule onto tainted nodes; rollout can stall Pending.",
            "Confirm the taints are gone or keep the tolerations.",
        )

    # A new toleration lets the workload schedule onto tainted
    # nodes (GPU pools, nodes reserved for another team) with no
    # other manifest signal. Entries compare by
    # key/operator/value/effect; a wildcard toleration (empty key
    # with Exists, which tolerates every taint) is just another
    # entry by that key and fires the same way, named as wildcard
    # in the evidence. Removing a toleration stays with
    # tolerations-removed above / clean here.
    def _tolerations(pod_spec_):
        out = {}
        for entry in pod_spec_.get("tolerations") or []:
            if isinstance(entry, dict):
                key = (
                    entry.get("key") or "",
                    entry.get("operator") or "Equal",
                    entry.get("value") or "",
                    entry.get("effect") or "",
                )
                out[key] = entry
        return out

    b_tolerations = _tolerations(bps)
    a_tolerations = _tolerations(aps)
    added_tolerations = sorted(set(a_tolerations) - set(b_tolerations))
    if added_tolerations:

        def _describe_toleration(key):
            t_key, operator, value, effect = key
            if not t_key and operator == "Exists":
                return "wildcard (empty key, Exists%s)" % (
                    ", effect=%s" % effect if effect else ", all effects"
                )
            parts = ["key=%s" % t_key, "operator=%s" % operator]
            if value:
                parts.append("value=%s" % value)
            if effect:
                parts.append("effect=%s" % effect)
            return ", ".join(parts)

        F.add(
            "toleration-added",
            "medium",
            label,
            "%s tolerations added: %s"
            % (
                label,
                "; ".join(_describe_toleration(k) for k in added_tolerations),
            ),
            "The workload can now schedule onto nodes carrying the "
            "tolerated taints -- GPU pools, control-plane-adjacent "
            "nodes, or nodes reserved for another team -- with no "
            "other manifest change showing the placement widening.",
            "Confirm those tainted nodes are intended capacity for "
            "this workload, and scope the toleration to the one "
            "taint it needs instead of a wildcard.",
        )
    baff, aaff = bps.get("affinity") or {}, aps.get("affinity") or {}
    for key in ("podAntiAffinity", "nodeAffinity", "podAffinity"):
        if baff.get(key) and not aaff.get(key):
            if key == "podAffinity":
                consequence = (
                    "The co-location guarantee disappears: pods that "
                    "had to sit next to a cache or zone-local service "
                    "can land anywhere, with latency or cross-zone "
                    "traffic and no error."
                )
                action = (
                    "Keep required podAffinity for anything that must "
                    "stay co-located, or confirm placement no longer "
                    "matters."
                )
            else:
                consequence = (
                    "Placement guarantees disappear: replicas can pile "
                    "onto one node/AZ, so one failure takes them all."
                )
                action = (
                    "Keep anti-affinity for anything that must survive a node loss."
                )
            F.add(
                "affinity-removed",
                "medium",
                label,
                "%s affinity.%s removed" % (label, key),
                consequence,
                action,
            )

    # Required affinity terms: dropping
    # requiredDuringSchedulingIgnoredDuringExecution while keeping
    # the affinity block (e.g. leaving only preferred terms) turns
    # a hard placement guarantee into a hint. The whole-block
    # removal is affinity-removed above, so this only fires when
    # the key remains. Term-level edits inside a retained required
    # block are not judged (tightening vs loosening is ambiguous
    # from the terms alone), and adding required terms stays clean.
    def _required_terms(block):
        if not isinstance(block, dict):
            return None
        required = block.get("requiredDuringSchedulingIgnoredDuringExecution")
        if isinstance(required, dict):
            # nodeAffinity wraps its terms in nodeSelectorTerms.
            terms = required.get("nodeSelectorTerms")
            return terms if terms else None
        return required or None

    for key in ("podAntiAffinity", "nodeAffinity", "podAffinity"):
        if (
            _required_terms(baff.get(key))
            and aaff.get(key)
            and not _required_terms(aaff.get(key))
        ):
            if key == "podAffinity":
                consequence = (
                    "The hard co-location guarantee becomes a "
                    "preference: pods may land away from the cache or "
                    "zone-local service they had to sit next to, with "
                    "no error."
                )
            else:
                consequence = (
                    "The hard placement guarantee becomes a "
                    "preference: the scheduler may now pile replicas "
                    "onto one node/AZ or place pods on nodes the "
                    "required terms excluded, with no error."
                )
            F.add(
                "affinity-required-terms-removed",
                "medium",
                label,
                "%s affinity.%s required terms removed" % (label, key),
                consequence,
                "Keep the required terms, or confirm the workload "
                "tolerates every placement the preferred terms allow.",
            )
    if bps.get("nodeSelector") != aps.get("nodeSelector") and bps.get("nodeSelector"):
        F.add(
            "node-selector-change",
            "medium",
            label,
            "%s nodeSelector: %s -> %s"
            % (label, _fmt(bps.get("nodeSelector")), _fmt(aps.get("nodeSelector"))),
            "Pods move to a different node pool (or nowhere, if no node matches).",
            "Confirm nodes carry the new labels and have capacity.",
        )
    if bps.get("serviceAccountName") != aps.get("serviceAccountName") and (
        bps.get("serviceAccountName") or aps.get("serviceAccountName")
    ):
        F.add(
            "service-account-change",
            "high",
            label,
            "%s serviceAccountName: %s -> %s"
            % (label, bps.get("serviceAccountName"), aps.get("serviceAccountName")),
            "The workload's identity and API permissions change wholesale.",
            "Diff the two accounts' RBAC before switching.",
        )
    if bps.get("hostNetwork") is not True and aps.get("hostNetwork") is True:
        F.add(
            "host-network-enabled",
            "high",
            label,
            "%s hostNetwork -> true" % label,
            "Pod shares the host network namespace: port collisions and "
            "node-level exposure.",
            "Avoid hostNetwork unless the workload is node infrastructure.",
        )
    if bps.get("hostPID") is not True and aps.get("hostPID") is True:
        F.add(
            "host-pid-enabled",
            "high",
            label,
            "%s hostPID -> true" % label,
            "Pod shares the host PID namespace: containers see and can "
            "signal every process on the node.",
            "Avoid hostPID unless running a node-level diagnostic agent.",
        )
    if bps.get("hostIPC") is not True and aps.get("hostIPC") is True:
        F.add(
            "host-ipc-enabled",
            "high",
            label,
            "%s hostIPC -> true" % label,
            "Pod shares the host IPC namespace: containers can access host "
            "shared memory and semaphores.",
            "Avoid hostIPC unless the workload explicitly requires host shared memory.",
        )
    if (
        bps.get("shareProcessNamespace") is not True
        and aps.get("shareProcessNamespace") is True
    ):
        F.add(
            "share-process-namespace-enabled",
            "medium",
            label,
            "%s shareProcessNamespace -> true" % label,
            "Containers in the pod share a PID namespace, letting a sidecar "
            "see and signal processes (and /proc/<pid>/environ) in the main "
            "container.",
            "Enable shareProcessNamespace only when containers must signal "
            "each other, and run sidecars unprivileged.",
        )
    if bps.get("hostUsers") is False and aps.get("hostUsers") is not False:
        a_host_users = aps.get("hostUsers")
        F.add(
            "host-users-weakened",
            "medium",
            label,
            "%s hostUsers: false -> %s"
            % (
                label,
                "true" if a_host_users is True else "removed (defaults to true)",
            ),
            "Pod drops user-namespace isolation (hostUsers: false), so "
            "container UIDs map directly onto host UIDs again.",
            "Keep hostUsers: false unless the workload requires host UID/GID "
            "mapping or a feature unsupported in user namespaces.",
        )

    # schedulingGates: a new gate keeps new pods Pending until a
    # controller removes it. Removing a gate lets pods schedule: clean.
    def _gates(ps):
        return {
            g.get("name")
            for g in ps.get("schedulingGates") or []
            if isinstance(g, dict) and g.get("name")
        }

    added_gates = sorted(_gates(aps) - _gates(bps))
    if added_gates:
        F.add(
            "scheduling-gate-added",
            "medium",
            label,
            "%s schedulingGates added: %s" % (label, ", ".join(added_gates)),
            "New pods stay Pending until a controller removes the gate; if "
            "nothing does, the rollout stalls with no error.",
            "Confirm the controller that removes %s runs in this cluster "
            "before shipping the gate." % ", ".join(added_gates),
        )

    # readinessGates: removing a conditionType lets pods become Ready
    # without the external readiness signal (e.g. load-balancer target
    # group registration). Adding or keeping gates stays clean.
    def _readiness_gates(ps):
        return {
            g.get("conditionType")
            for g in ps.get("readinessGates") or []
            if isinstance(g, dict) and g.get("conditionType")
        }

    removed_rgates = sorted(_readiness_gates(bps) - _readiness_gates(aps))
    if removed_rgates:
        F.add(
            "readiness-gate-removed",
            "medium",
            label,
            "%s readinessGates removed: %s" % (label, ", ".join(removed_rgates)),
            "Pods can become Ready and receive traffic before the "
            "external readiness condition (%s) is satisfied."
            % ", ".join(removed_rgates),
            "Keep the readinessGate unless the external controller "
            "owning that condition has been retired.",
        )
    # preemptionPolicy: unset means PreemptLowerPriority.
    b_preempt = bps.get("preemptionPolicy")
    a_preempt = aps.get("preemptionPolicy")
    if a_preempt == "Never" and b_preempt != "Never":
        F.add(
            "preemption-policy-never",
            "medium",
            label,
            "%s preemptionPolicy: %s -> Never" % (label, b_preempt or "unset"),
            "The workload can no longer preempt lower-priority pods, so under "
            "node pressure its new pods may stay Pending.",
            "Keep the default PreemptLowerPriority unless the workload must "
            "never evict others, and confirm there is spare capacity.",
        )
    elif b_preempt == "Never" and a_preempt != "Never":
        F.add(
            "preemption-policy-preempt-lower-priority",
            "medium",
            label,
            "%s preemptionPolicy: Never -> %s" % (label, a_preempt or "unset"),
            "The workload can now preempt and evict lower-priority pods "
            "under node pressure, widening its blast radius onto co-located "
            "services.",
            "Keep preemptionPolicy: Never unless this workload is meant to "
            "evict lower-priority pods, and review co-located PriorityClasses.",
        )
    # dnsPolicy: unset means ClusterFirst. Only flag leaving the
    # ClusterFirst family; removing an explicit ClusterFirst is a no-op.
    b_dns = bps.get("dnsPolicy") or "ClusterFirst"
    a_dns = aps.get("dnsPolicy") or "ClusterFirst"
    if b_dns in ("ClusterFirst", "ClusterFirstWithHostNet") and a_dns != b_dns:
        F.add(
            "dns-policy-change",
            "medium",
            label,
            "%s dnsPolicy: %s -> %s" % (label, b_dns, a_dns),
            "Service discovery changes silently: ClusterFirst resolves "
            "cluster service names first, Default/None can break every "
            "in-cluster lookup the app makes.",
            "Keep ClusterFirst (ClusterFirstWithHostNet with hostNetwork) "
            "unless the replacement resolver is tested against service names.",
        )

    # hostAliases entries added or changed override DNS for the pod:
    # a service name can be pointed at an arbitrary IP without touching
    # the Service. Removing an entry restores normal resolution.
    def _aliases(ps):
        out = set()
        for entry in ps.get("hostAliases") or []:
            if isinstance(entry, dict) and entry.get("ip"):
                names = tuple(sorted(entry.get("hostnames") or []))
                out.add((entry["ip"], names))
        return out

    new_aliases = sorted(_aliases(aps) - _aliases(bps))
    if new_aliases:
        F.add(
            "host-aliases-change",
            "medium",
            label,
            "%s hostAliases added/changed: %s"
            % (
                label,
                ", ".join(
                    "%s=%s" % (",".join(names) or "?", ip) for ip, names in new_aliases
                ),
            ),
            "Hostname resolution inside the pod is overridden: traffic "
            "to a service name can land on an arbitrary IP, bypassing "
            "the Service and its endpoints entirely.",
            "Confirm each alias target is intended and owned by you; "
            "prefer a Service/Endpoints object over a pod-local override.",
        )

    # imagePullSecrets: removing an entry does not break running
    # pods; it breaks the next rollout, drain, or scale-up, when new
    # pods can no longer pull from the private registry. Adding an
    # entry is the fix and stays clean.
    def _pull_secrets(ps):
        return {
            entry["name"]
            for entry in ps.get("imagePullSecrets") or []
            if isinstance(entry, dict) and entry.get("name")
        }

    b_secrets, a_secrets = _pull_secrets(bps), _pull_secrets(aps)
    if b_secrets - a_secrets:
        F.add(
            "image-pull-secret-removed",
            "medium",
            label,
            "%s imagePullSecrets: %s -> %s (removed: %s)"
            % (
                label,
                sorted(b_secrets),
                sorted(a_secrets),
                sorted(b_secrets - a_secrets),
            ),
            "New pods can no longer pull from the private registry: "
            "the failure surfaces later, under pressure, as "
            "ImagePullBackOff on the next rollout or scale-up.",
            "Keep the pull secret, or confirm the registry is public "
            "or the credential moved to the service account / node.",
        )
    b_ns = get(bps, "dnsConfig", "nameservers") or []
    a_ns = get(aps, "dnsConfig", "nameservers") or []
    if list(b_ns) != list(a_ns):
        F.add(
            "dns-nameservers-change",
            "medium",
            label,
            "%s dnsConfig.nameservers: %s -> %s"
            % (label, _fmt(list(b_ns)), _fmt(list(a_ns))),
            "Every lookup the pod makes goes to a different resolver: "
            "cluster service names may stop resolving, and queries leak "
            "to whoever runs the new nameserver.",
            "Confirm the new resolver answers cluster service names, "
            "or keep the cluster DNS and scope overrides to hostAliases.",
        )
    b_runtime = bps.get("runtimeClassName")
    a_runtime = aps.get("runtimeClassName")
    if b_runtime and a_runtime != b_runtime:
        F.add(
            "runtime-class-change",
            "medium",
            label,
            "%s runtimeClassName: %s -> %s"
            % (label, b_runtime, a_runtime or "removed"),
            "The sandbox/isolation class changes under the workload: "
            "removing a gVisor/Kata-style class drops its isolation, and "
            "swapping classes changes syscall and performance behaviour.",
            "Confirm the new runtime class gives the isolation and "
            "compatibility the workload was placed on the old one for.",
        )
    b_over = bps.get("overhead")
    a_over = aps.get("overhead")
    b_over = b_over if isinstance(b_over, dict) else {}
    a_over = a_over if isinstance(a_over, dict) else {}
    for res_name in sorted(a_over):
        av = a_over[res_name]
        aq = _quantity(av)
        if aq is None or aq <= 0:
            continue
        bv = b_over.get(res_name)
        bq = _quantity(bv) if bv is not None else None
        if bq is None or bq <= 0:
            F.add(
                "pod-overhead-raised",
                "medium",
                label,
                "%s overhead.%s: unset -> %s" % (label, res_name, av),
                "Pod overhead adds extra %s charged to scheduling and "
                "namespace quota on top of container requests, shrinking "
                "how many pods fit per node." % res_name,
                "Verify node capacity and namespace ResourceQuota headroom "
                "can absorb the added pod overhead across all replicas.",
            )
        elif aq >= 4 * bq:
            F.add(
                "pod-overhead-raised",
                "medium",
                label,
                "%s overhead.%s: %s -> %s (%.1fx)" % (label, res_name, bv, av, aq / bq),
                "Pod overhead for %s jumped %.1fx, silently reducing pods "
                "per node and risking namespace quota exhaustion."
                % (res_name, aq / bq),
                "Confirm node allocatable capacity and namespace "
                "ResourceQuota headroom before rolling out the higher "
                "overhead.",
            )

    def _claim_target(entry):
        src = entry.get("source") if isinstance(entry.get("source"), dict) else {}
        return (
            entry.get("resourceClaimName") or src.get("resourceClaimName"),
            entry.get("resourceClaimTemplateName")
            or src.get("resourceClaimTemplateName"),
        )

    b_claims = {
        c.get("name"): _claim_target(c)
        for c in (bps.get("resourceClaims") or [])
        if isinstance(c, dict) and c.get("name")
    }
    a_claims = {
        c.get("name"): _claim_target(c)
        for c in (aps.get("resourceClaims") or [])
        if isinstance(c, dict) and c.get("name")
    }
    for cname in sorted(a_claims):
        a_target = a_claims[cname]
        if cname not in b_claims:
            ref = a_target[0] or a_target[1] or "unset"
            F.add(
                "pod-resource-claims-change",
                "medium",
                label,
                "%s resourceClaims[%s]: added (%s)" % (label, cname, ref),
                "Adding a Dynamic Resource Allocation claim changes which "
                "scarce devices (such as GPUs) the pod can schedule onto "
                "and can strand pods Pending if the claim or template is "
                "unavailable.",
                "Verify the referenced ResourceClaim or "
                "ResourceClaimTemplate and device capacity exist in the "
                "target namespace/cluster.",
            )
        elif a_target != b_claims[cname]:
            b_ref = b_claims[cname][0] or b_claims[cname][1] or "unset"
            a_ref = a_target[0] or a_target[1] or "removed"
            F.add(
                "pod-resource-claims-change",
                "medium",
                label,
                "%s resourceClaims[%s]: %s -> %s" % (label, cname, b_ref, a_ref),
                "Retargeting or dropping a resourceClaimName / "
                "resourceClaimTemplateName changes which scarce devices "
                "the pod schedules onto and can strand it Pending.",
                "Verify the updated ResourceClaim or ResourceClaimTemplate "
                "exists and matches the workload's device requirements.",
            )
    # Pod-spec activeDeadlineSeconds: removing it or raising it 4x+ allows
    # wedged pods to hold node resources far longer than intended.
    b_pod_dead = _int_field(bps, "activeDeadlineSeconds")
    a_pod_dead = _int_field(aps, "activeDeadlineSeconds")
    if b_pod_dead is not None and a_pod_dead is None:
        F.add(
            "pod-active-deadline-relaxed",
            "medium",
            label,
            "%s pod activeDeadlineSeconds: %d -> removed" % (label, b_pod_dead),
            "Pods that were force-terminated after a deadline can now run "
            "indefinitely, holding node resources if they wedge.",
            "Keep pod activeDeadlineSeconds set, or confirm another mechanism "
            "bounds stuck pods.",
        )
    elif (
        b_pod_dead is not None
        and a_pod_dead is not None
        and b_pod_dead >= 1
        and a_pod_dead >= 4 * b_pod_dead
    ):
        F.add(
            "pod-active-deadline-relaxed",
            "medium",
            label,
            "%s pod activeDeadlineSeconds: %d -> %d" % (label, b_pod_dead, a_pod_dead),
            "Pods can now run %dx longer before being force-killed, extending "
            "how long a stuck pod holds resources." % (a_pod_dead // b_pod_dead),
            "Confirm the longer deadline is intentional for legitimate work "
            "rather than masking hung pods.",
        )
    b_prio = bps.get("priorityClassName")
    a_prio = aps.get("priorityClassName")
    if b_prio and not a_prio:
        F.add(
            "priority-class-removed",
            "medium",
            label,
            "%s priorityClassName: %s -> removed" % (label, b_prio),
            "Pods fall back to default priority (0): under node pressure "
            "they are preempted/evicted before workloads that kept a class.",
            "Keep the priority class, or confirm this workload should "
            "lose scheduling fights to everything with a class.",
        )
    elif (
        b_prio in ("system-node-critical", "system-cluster-critical")
        and a_prio != b_prio
    ):
        F.add(
            "priority-class-lowered",
            "medium",
            label,
            "%s priorityClassName: %s -> %s" % (label, b_prio, a_prio),
            "A system-critical priority class is swapped for a lower one: "
            "preemption and eviction behaviour change under node pressure.",
            "Keep system-critical classes for node/cluster-critical "
            "workloads, or confirm the demotion is intended.",
        )

    old_fqdn = bps.get("setHostnameAsFQDN")
    # Removing the field restores the default short hostname.
    new_fqdn = aps.get("setHostnameAsFQDN", False)
    if old_fqdn is not None and old_fqdn != new_fqdn:
        F.add(
            "pod-hostname-fqdn-change",
            "medium",
            label,
            "%s setHostnameAsFQDN: %s -> %s" % (label, old_fqdn, new_fqdn),
            "Peers and scripts may rely on the current short or fully qualified "
            "hostname returned inside the pod.",
            "Check hostname consumers before rolling out the new format.",
        )

    b_host = bps.get("hostname")
    a_host = aps.get("hostname")
    b_sub = bps.get("subdomain")
    a_sub = aps.get("subdomain")
    # Setting either where unset stays clean; changing or removing a
    # set value moves the pod DNS identity peers hard-code.
    if (b_host and a_host != b_host) or (b_sub and a_sub != b_sub):
        F.add(
            "pod-hostname-change",
            "medium",
            label,
            "%s hostname/subdomain: %s/%s -> %s/%s"
            % (
                label,
                b_host or "unset",
                b_sub or "unset",
                a_host or "removed",
                a_sub or "removed",
            ),
            "hostname and subdomain form the pod DNS identity "
            "(<hostname>.<subdomain>.<namespace>.svc...): changing "
            "either silently moves every peer address StatefulSet "
            "discovery and headless-Service consumers hard-code.",
            "Keep hostname/subdomain stable, or migrate peer "
            "discovery to the new DNS names before rolling this out.",
        )

    # enableServiceLinks defaults to true; flipping to false removes
    # the injected <SVC>_SERVICE_HOST/_PORT env vars. Restoring it
    # (false -> true/removed) or declaring true stays clean.
    if bps.get("enableServiceLinks") is not False and (
        aps.get("enableServiceLinks") is False
    ):
        F.add(
            "service-links-disabled",
            "medium",
            label,
            "%s enableServiceLinks: %s -> false"
            % (
                label,
                "true" if bps.get("enableServiceLinks") is True else "unset (true)",
            ),
            "Service environment variables (<SVC>_SERVICE_HOST, "
            "<SVC>_SERVICE_PORT) stop being injected into every "
            "container: apps reading them for service discovery "
            "lose their endpoints silently.",
            "Keep enableServiceLinks enabled, or move consumers to "
            "DNS-based discovery before disabling it.",
        )

    # topologySpreadConstraints: match entries by topologyKey, in order
    # when a key repeats. whenUnsatisfiable defaults to ScheduleAnyway.
    def _spread_entries(ps):
        out = {}
        for entry in ps.get("topologySpreadConstraints") or []:
            if isinstance(entry, dict) and entry.get("topologyKey"):
                out.setdefault(entry["topologyKey"], []).append(entry)
        return out

    bspread, aspread = _spread_entries(bps), _spread_entries(aps)
    for key in sorted(bspread):
        bentries = bspread[key]
        aentries = aspread.get(key) or []
        for idx, bentry in enumerate(bentries):
            if idx >= len(aentries):
                F.add(
                    "topology-spread-removed",
                    "medium",
                    label,
                    "%s topologySpreadConstraints[topologyKey=%s] removed"
                    % (label, key),
                    "The placement guarantee disappears: replicas can pile "
                    "onto one %s again, so one failure takes them all." % key,
                    "Keep the spread constraint for anything that must "
                    "survive a %s loss." % key,
                )
                continue
            aentry = aentries[idx]
            b_when = bentry.get("whenUnsatisfiable") or "ScheduleAnyway"
            a_when = aentry.get("whenUnsatisfiable") or "ScheduleAnyway"
            if b_when == "DoNotSchedule" and a_when != "DoNotSchedule":
                F.add(
                    "topology-spread-schedule-anyway",
                    "medium",
                    label,
                    "%s topologySpreadConstraints[topologyKey=%s] "
                    "whenUnsatisfiable: %s -> %s" % (label, key, b_when, a_when),
                    "The hard spread guarantee becomes best-effort: the "
                    "scheduler may now place replicas past maxSkew when "
                    "the constraint cannot be satisfied.",
                    "Keep DoNotSchedule, or confirm best-effort spread is "
                    "acceptable during a %s outage." % key,
                )
            b_skew, a_skew = bentry.get("maxSkew"), aentry.get("maxSkew")
            if (
                isinstance(b_skew, int)
                and isinstance(a_skew, int)
                and b_skew > 0
                and a_skew >= 3 * b_skew
            ):
                F.add(
                    "topology-spread-max-skew-raised",
                    "medium",
                    label,
                    "%s topologySpreadConstraints[topologyKey=%s] maxSkew: "
                    "%s -> %s" % (label, key, b_skew, a_skew),
                    "The allowed imbalance across %s at least triples in "
                    "one change: most replicas can land in one domain "
                    "while the constraint still passes." % key,
                    "Confirm capacity and failure tolerance at the new "
                    "skew, or raise maxSkew in steps.",
                )
            b_min, a_min = bentry.get("minDomains"), aentry.get("minDomains")
            if (
                isinstance(b_min, int)
                and not isinstance(b_min, bool)
                and (
                    a_min is None
                    or (
                        isinstance(a_min, int)
                        and not isinstance(a_min, bool)
                        and a_min < b_min
                    )
                )
            ):
                F.add(
                    "topology-spread-min-domains-lowered",
                    "medium",
                    label,
                    "%s topologySpreadConstraints[topologyKey=%s] minDomains: "
                    "%s -> %s"
                    % (label, key, b_min, a_min if a_min is not None else "removed"),
                    "The minimum-domain spread guarantee weakens: pods can "
                    "concentrate in fewer %s domains than designed, so a "
                    "single domain failure takes out more replicas." % key,
                    "Keep minDomains >= %s, or confirm capacity across fewer "
                    "%s domains before lowering it." % (b_min, key),
                )
    # terminationGracePeriodSeconds defaults to 30. Only sharp cuts
    # (to a quarter or less) fire; small trims are tuning.
    b_grace = bps.get("terminationGracePeriodSeconds")
    a_grace = aps.get("terminationGracePeriodSeconds")
    b_grace = b_grace if isinstance(b_grace, int) else 30
    a_grace = a_grace if isinstance(a_grace, int) else 30
    if b_grace > 0 and a_grace * 4 <= b_grace:
        F.add(
            "termination-grace-period-cut",
            "medium",
            label,
            "%s terminationGracePeriodSeconds: %s -> %s" % (label, b_grace, a_grace),
            "The shutdown window is cut to a quarter or less: in-flight "
            "requests and drain hooks get SIGKILLed mid-flight on every "
            "rollout and scale-down.",
            "Keep enough grace for the slowest in-flight request plus "
            "the preStop drain, or prove the app exits faster.",
        )
    # Volumes
    bvol = {v.get("name"): v for v in bps.get("volumes") or [] if isinstance(v, dict)}
    avol = {v.get("name"): v for v in aps.get("volumes") or [] if isinstance(v, dict)}
    for name in sorted(set(bvol) - set(avol)):
        F.add(
            "volume-removed",
            "high",
            label,
            "%s volume %r removed" % (label, name),
            "A volume disappears; mounts referencing it break, and data "
            "on it may be lost.",
            "Confirm the data is migrated or disposable.",
        )

    def _volume_normalized(vol):
        # Normalize away the optional flag on secret/configMap
        # sources (plain and projected): an optional-only flip is
        # reported by the specific volume-source-optional /
        # projected-volume-source-optional rules below, not as a
        # generic change.
        normalized = dict(vol)
        for kind in ("secret", "configMap"):
            source = normalized.get(kind)
            if isinstance(source, dict):
                normalized[kind] = {k: v for k, v in source.items() if k != "optional"}
        projected = normalized.get("projected")
        if isinstance(projected, dict):
            sources = []
            for source in projected.get("sources") or []:
                if isinstance(source, dict):
                    source = dict(source)
                    for kind in ("secret", "configMap"):
                        inner = source.get(kind)
                        if isinstance(inner, dict):
                            source[kind] = {
                                k: v for k, v in inner.items() if k != "optional"
                            }
                sources.append(source)
            normalized["projected"] = {**projected, "sources": sources}
        return normalized

    for name in sorted(set(bvol) & set(avol), key=str):
        for kind, name_field in (("secret", "secretName"), ("configMap", "name")):
            bsource, asource = bvol[name].get(kind), avol[name].get(kind)
            if not isinstance(bsource, dict) or not isinstance(asource, dict):
                continue
            if (
                bsource.get(name_field) == asource.get(name_field)
                and not bsource.get("optional")
                and asource.get("optional")
            ):
                F.add(
                    "volume-source-optional",
                    "medium",
                    label,
                    "%s volume %r %s %r became optional"
                    % (label, name, kind, asource.get(name_field)),
                    "With optional: true a missing Secret/ConfigMap is "
                    "silently skipped and the pod starts with an empty "
                    "mount instead of failing, so the app runs with "
                    "missing credentials or config and no deploy-time "
                    "error.",
                    "Keep the source required unless the app handles the empty mount.",
                )
    for name in sorted(set(bvol) & set(avol)):
        if _volume_normalized(bvol[name]) != _volume_normalized(avol[name]):
            sev = (
                "high"
                if (
                    "persistentVolumeClaim" in bvol[name]
                    or "persistentVolumeClaim" in avol[name]
                )
                else "medium"
            )
            F.add(
                "volume-source-change",
                sev,
                label,
                "%s volume %r source changed: %s -> %s"
                % (
                    label,
                    name,
                    _fmt({k: v for k, v in bvol[name].items() if k != "name"}),
                    _fmt({k: v for k, v in avol[name].items() if k != "name"}),
                ),
                "Volume now points somewhere else; the app may start empty "
                "or read another tenant's data.",
                "Verify the new source holds the expected data before rollout.",
            )

    # Projected volume sources: the generic volume-source-change
    # above says the volume changed; this names the source identity
    # that vanished. Swapping a secret/configMap name or dropping a
    # source silently changes the files read at the same mount path.
    # An added source or a wholly new projected volume stays clean
    # (deliberate new files, like a new mount); items-only path
    # remaps inside an unchanged source are out of scope here.
    def _projected_identities(vol):
        projected = vol.get("projected")
        if not isinstance(projected, dict):
            return None
        identities = []
        for source in projected.get("sources") or []:
            if not isinstance(source, dict):
                continue
            if isinstance(source.get("secret"), dict):
                identities.append("secret/%s" % source["secret"].get("name"))
            elif isinstance(source.get("configMap"), dict):
                identities.append("configMap/%s" % source["configMap"].get("name"))
            elif isinstance(source.get("serviceAccountToken"), dict):
                token = source["serviceAccountToken"]
                identities.append(
                    "serviceAccountToken/%s/%s"
                    % (token.get("path"), token.get("audience") or "(default)")
                )
            elif isinstance(source.get("downwardAPI"), dict):
                paths = sorted(
                    str(
                        (item.get("fieldRef") or {}).get("fieldPath")
                        or (item.get("resourceFieldRef") or {}).get("resource")
                        or item.get("path")
                    )
                    for item in source["downwardAPI"].get("items") or []
                    if isinstance(item, dict)
                )
                identities.append("downwardAPI/%s" % "+".join(paths))
            elif isinstance(source.get("clusterTrustBundle"), dict):
                identities.append(
                    "clusterTrustBundle/%s" % source["clusterTrustBundle"].get("name")
                )
            else:
                identities.append("+".join(sorted(source)) or "(empty)")
        return identities

    for name in sorted(set(bvol) & set(avol), key=str):
        b_ids = _projected_identities(bvol[name])
        if b_ids is None:
            continue
        a_ids = _projected_identities(avol[name]) or []
        remaining = list(a_ids)
        for identity in b_ids:
            if identity in remaining:
                remaining.remove(identity)
                continue
            F.add(
                "projected-volume-source-change",
                "medium",
                label,
                "%s volume %r projected source %s removed or replaced"
                % (label, name, identity),
                "Files projected from that source disappear or now come "
                "from somewhere else at the same mount path, so the "
                "container reads different config or credentials with "
                "no error.",
                "Confirm the replacement source holds the same files "
                "and values, or keep the old projected source.",
            )

    # Projected source optional: same shape as volume-source-optional
    # for sources inside a projected volume. Matched by kind + name;
    # an optional-only flip is normalized away above so the generic
    # volume-source-change does not double-report, while a retarget
    # still fires it (and projected-volume-source-change).
    def _projected_optional_sources(vol):
        projected = vol.get("projected")
        if not isinstance(projected, dict):
            return {}
        found = {}
        for source in projected.get("sources") or []:
            if not isinstance(source, dict):
                continue
            for kind in ("secret", "configMap"):
                inner = source.get(kind)
                if isinstance(inner, dict):
                    found[(kind, inner.get("name"))] = bool(inner.get("optional"))
        return found

    for name in sorted(set(bvol) & set(avol), key=str):
        b_sources = _projected_optional_sources(bvol[name])
        a_sources = _projected_optional_sources(avol[name])
        for (kind, source_name), b_optional in sorted(b_sources.items(), key=str):
            if not b_optional and a_sources.get((kind, source_name)):
                F.add(
                    "projected-volume-source-optional",
                    "medium",
                    label,
                    "%s volume %r projected %s %r became optional"
                    % (label, name, kind, source_name),
                    "With optional: true a missing Secret/ConfigMap is "
                    "silently skipped, so the projected files never "
                    "appear at the mount path and the app starts "
                    "without those credentials or config and no "
                    "deploy-time error.",
                    "Keep the projected source required unless the app "
                    "handles the missing files.",
                )

    # Volume defaultMode: widening it on an existing secret /
    # configMap / projected / downwardAPI volume makes mounted
    # files readable or writable by more of the pod. Unset means
    # 0644, so adding a wider mode fires and removing a narrower
    # one fires (it reverts to 0644); narrowing and spelling 0644
    # out stay clean. The source kind must match on both sides --
    # a kind swap is already volume-source-change. Values above
    # 0777 whose decimal digits are all octal digits (644, 777)
    # are read as the octal mode the author meant, since the YAML
    # parser hands 0644 over as the integer 644.
    def _default_mode(source):
        if not isinstance(source, dict) or "defaultMode" not in source:
            return 0o644
        value = source["defaultMode"]
        if isinstance(value, str):
            text = value.strip().lower()
            try:
                return int(text, 8) if text.startswith("0o") else int(text, 8)
            except ValueError:
                return None
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            return None
        if value > 0o777 and all(ch in "01234567" for ch in str(value)):
            return int(str(value), 8)
        return value

    for name in sorted(set(bvol) & set(avol), key=str):
        for kind in ("secret", "configMap", "projected", "downwardAPI"):
            if kind not in bvol[name] or kind not in avol[name]:
                continue
            bmode = _default_mode(bvol[name][kind])
            amode = _default_mode(avol[name][kind])
            if bmode is None or amode is None:
                continue
            if amode & ~bmode:
                F.add(
                    "volume-default-mode-widened",
                    "medium",
                    label,
                    "%s volume %r %s.defaultMode: %04o -> %04o"
                    % (label, name, kind, bmode, amode),
                    "Mounted files gain permission bits; credentials "
                    "or config become readable or writable by every "
                    "process in the pod.",
                    "Keep the narrowest mode the container user needs "
                    "(0400 for secrets it only reads).",
                )
    # emptyDir sizeLimit: removing it (or raising it 4x or more) on
    # an existing emptyDir volume lets a runaway writer fill the node
    # disk and evict neighbours. Only judged when both sides stay
    # emptyDir -- a kind swap is already volume-source-change, and a
    # medium change ("" <-> Memory) is not judged here. Lowering the
    # limit, a small raise, and a wholly new volume stay clean.
    for name in sorted(set(bvol) & set(avol), key=str):
        if "emptyDir" not in bvol[name] or "emptyDir" not in avol[name]:
            continue
        # `emptyDir:` with no fields parses as None, meaning {}.
        b_ed = bvol[name].get("emptyDir") or {}
        a_ed = avol[name].get("emptyDir") or {}
        if not isinstance(b_ed, dict) or not isinstance(a_ed, dict):
            continue
        if "sizeLimit" not in b_ed:
            continue
        b_limit = _quantity(b_ed.get("sizeLimit"))
        if "sizeLimit" not in a_ed:
            F.add(
                "emptydir-sizelimit-removed",
                "medium",
                label,
                "%s volume %r emptyDir.sizeLimit: %s -> removed"
                % (label, name, b_ed.get("sizeLimit")),
                "The scratch volume is now unbounded: a runaway writer "
                "fills the node disk and evicts neighbouring pods "
                "instead of hitting its own limit.",
                "Keep a sizeLimit sized to the scratch the app "
                "actually needs, or move the data to a PVC.",
            )
            continue
        a_limit = _quantity(a_ed.get("sizeLimit"))
        if b_limit and a_limit and a_limit >= 4 * b_limit:
            F.add(
                "emptydir-sizelimit-removed",
                "medium",
                label,
                "%s volume %r emptyDir.sizeLimit: %s -> %s"
                % (label, name, b_ed.get("sizeLimit"), a_ed.get("sizeLimit")),
                "The scratch limit is raised 4x or more: a runaway "
                "writer can now fill far more of the node disk and "
                "evict neighbouring pods before its own limit bites.",
                "Raise the limit only as far as measured scratch "
                "usage requires, or move the data to a PVC.",
            )

    # hostPath volumes: an existing volume gaining a hostPath source,
    # or an existing hostPath retargeted to another node path (or a
    # changed type, e.g. Directory -> DirectoryOrCreate), silently
    # gives the container node filesystem access it did not have. A
    # wholly new hostPath volume stays clean (deliberate new mount,
    # like a new volumeMount); removing hostPath stays clean here
    # (the generic volume-source-change still names the swap).
    for name in sorted(set(bvol) & set(avol), key=str):
        b_hp = bvol[name].get("hostPath")
        a_hp = avol[name].get("hostPath")
        if "hostPath" not in avol[name]:
            continue
        a_hp = a_hp or {}
        if not isinstance(a_hp, dict):
            continue
        if "hostPath" not in bvol[name] or not isinstance(b_hp or {}, dict):
            F.add(
                "hostpath-volume-added",
                "high",
                label,
                "%s volume %r gains hostPath %s" % (label, name, a_hp.get("path")),
                "The container now reads and writes the node "
                "filesystem at that path: node credentials, other "
                "pods' data, and host config are within reach.",
                "Use a PVC or emptyDir unless node access is the "
                "point; if it is, mount readOnly and scope the path.",
            )
        elif (b_hp.get("path"), b_hp.get("type")) != (
            a_hp.get("path"),
            a_hp.get("type"),
        ):
            F.add(
                "hostpath-volume-added",
                "high",
                label,
                "%s volume %r hostPath: %s (%s) -> %s (%s)"
                % (
                    label,
                    name,
                    b_hp.get("path"),
                    b_hp.get("type") or "unset",
                    a_hp.get("path"),
                    a_hp.get("type") or "unset",
                ),
                "The volume now points at a different place on the "
                "node filesystem: the container reads and writes "
                "host data it never touched before.",
                "Confirm the new node path holds what the app "
                "expects and that the wider host access is intended.",
            )
    # CSI volumes: an existing volume gaining a csi source, or an
    # existing csi volume whose driver/volumeHandle changes,
    # silently points the container at a different underlying
    # volume at the same mount path. A wholly new CSI volume stays
    # clean (deliberate new mount), and removing the csi source
    # stays clean here (the generic volume-source-change still
    # names the swap). readOnly flips and volumeAttributes changes
    # are not judged by this rule for the same reason.
    for name in sorted(set(bvol) & set(avol), key=str):
        if "csi" not in avol[name]:
            continue
        a_csi = avol[name].get("csi") or {}
        if not isinstance(a_csi, dict):
            continue
        if "csi" not in bvol[name] or not isinstance(bvol[name].get("csi") or {}, dict):
            F.add(
                "csi-volume-retargeted",
                "high",
                label,
                "%s volume %r gains csi driver %s handle %s"
                % (label, name, a_csi.get("driver"), a_csi.get("volumeHandle")),
                "The mount now reads and writes a CSI volume it "
                "never touched: different data, possibly another "
                "tenant's, with no error at the same path.",
                "Confirm the CSI volume holds the expected data "
                "and that the driver can provision/attach it here.",
            )
            continue
        b_csi = bvol[name].get("csi") or {}
        if (b_csi.get("driver"), b_csi.get("volumeHandle")) != (
            a_csi.get("driver"),
            a_csi.get("volumeHandle"),
        ):
            F.add(
                "csi-volume-retargeted",
                "high",
                label,
                "%s volume %r csi: %s/%s -> %s/%s"
                % (
                    label,
                    name,
                    b_csi.get("driver"),
                    b_csi.get("volumeHandle"),
                    a_csi.get("driver"),
                    a_csi.get("volumeHandle"),
                ),
                "The volume now points at a different underlying "
                "CSI volume: the app may start empty or read "
                "another tenant's data at the same mount path.",
                "Verify the new driver/handle holds the expected "
                "data before rollout, and snapshot the old volume.",
            )
    bmounts = {
        (c.get("name"), m.get("mountPath"))
        for c in containers(before)
        for m in c.get("volumeMounts") or []
        if isinstance(m, dict)
    }
    amount = {
        (c.get("name"), m.get("mountPath"))
        for c in containers(after)
        for m in c.get("volumeMounts") or []
        if isinstance(m, dict)
    }
    for cname, path in sorted(bmounts - amount):
        F.add(
            "volume-mount-removed",
            "high",
            label,
            "%s container %r mountPath %s removed" % (label, cname, path),
            "The app loses a mounted path (config, certs, or data).",
            "Confirm the app no longer reads %s." % path,
        )


def _check_service(F, before, after, label):
    if before.get("kind") != "Service":
        return
    bports = {
        p.get("name", i): p
        for i, p in enumerate(get(before, "spec", "ports", default=[]) or [])
    }
    aports = {
        p.get("name", i): p
        for i, p in enumerate(get(after, "spec", "ports", default=[]) or [])
    }
    for name in sorted(set(bports) - set(aports), key=str):
        F.add(
            "service-port-removed",
            "high",
            label,
            "%s spec.ports[%s] removed (port %s)"
            % (label, name, bports[name].get("port")),
            "Clients using this port break immediately.",
            "Keep the port until clients have migrated.",
        )
    for name in sorted(set(bports) & set(aports), key=str):
        for field in ("port", "targetPort", "nodePort"):
            if (
                bports[name].get(field) != aports[name].get(field)
                and bports[name].get(field) is not None
            ):
                F.add(
                    "service-%s-change" % field.lower(),
                    "high",
                    label,
                    "%s spec.ports[%s].%s: %s -> %s"
                    % (
                        label,
                        name,
                        field,
                        bports[name].get(field),
                        aports[name].get(field),
                    ),
                    "Port remapping breaks clients and probes that hard-code "
                    "the old number; a wrong targetPort blackholes traffic.",
                    "Add the new port alongside the old, migrate, then remove.",
                )
    bt, at = (
        get(before, "spec", "type", default="ClusterIP"),
        get(after, "spec", "type", default="ClusterIP"),
    )
    if bt != at and at in ("LoadBalancer", "NodePort"):
        F.add(
            "service-exposure-change",
            "medium",
            label,
            "%s spec.type: %s -> %s" % (label, bt, at),
            "Service becomes reachable from outside the cluster.",
            "Confirm this exposure is intended and firewalled.",
        )
    if bt in ("LoadBalancer", "NodePort") and at not in (
        "LoadBalancer",
        "NodePort",
    ):
        F.add(
            "service-exposure-removed",
            "medium",
            label,
            "%s spec.type: %s -> %s" % (label, bt, at),
            "The external endpoint is deleted: external clients and "
            "DNS records pointing at the load balancer or node ports "
            "break immediately.",
            "Keep the exposed type until external clients and DNS have migrated.",
        )
    # Source allowlist: flag its removal, or any after range that no
    # before range already covers (a /32 replaced by /0, or a new range
    # added). Dropping or tightening a range narrows access and stays clean.
    b_ranges = get(before, "spec", "loadBalancerSourceRanges", default=[]) or []
    a_ranges = get(after, "spec", "loadBalancerSourceRanges", default=[]) or []
    if b_ranges and (
        not a_ranges or any(not _cidr_covered(r, b_ranges) for r in a_ranges)
    ):
        F.add(
            "service-source-ranges-widened",
            "high",
            label,
            "%s spec.loadBalancerSourceRanges: %s -> %s"
            % (label, _fmt(b_ranges), _fmt(a_ranges) if a_ranges else "removed"),
            "The load balancer's source allowlist is opened up: clients "
            "outside the old ranges can now reach the Service.",
            "Keep the allowlist; add only the specific ranges that need access.",
        )

    # externalIPs: adding any new external IP exposes the Service on that
    # address. Removing entries or leaving externalIPs unchanged stays clean.
    def _external_ips(doc):
        value = get(doc, "spec", "externalIPs", default=[]) or []
        if isinstance(value, str):
            # A bare scalar is malformed YAML for this field; treat it as
            # the one address it names instead of iterating characters.
            value = [value]
        if not isinstance(value, list):
            return set()
        return {str(ip) for ip in value if ip}

    b_ext_ips = _external_ips(before)
    a_ext_ips = _external_ips(after)
    added_ext_ips = sorted(a_ext_ips - b_ext_ips)
    if added_ext_ips:
        F.add(
            "service-external-ips-added",
            "high",
            label,
            "%s spec.externalIPs added: %s" % (label, ", ".join(added_ext_ips)),
            "Adding externalIPs routes traffic destined for %s straight to "
            "this Service, bypassing LoadBalancer/Ingress controls and "
            "risking traffic interception if the IP is not owned."
            % ", ".join(added_ext_ips),
            "Expose the Service via LoadBalancer or Ingress instead, or "
            "confirm every added IP is owned and intended for this Service.",
        )
    # externalTrafficPolicy: unset means Cluster, so removing an explicit
    # Cluster is a no-op. Either real change is flagged.
    b_etp = get(before, "spec", "externalTrafficPolicy") or "Cluster"
    a_etp = get(after, "spec", "externalTrafficPolicy") or "Cluster"
    if b_etp != a_etp:
        F.add(
            "service-traffic-policy-change",
            "medium",
            label,
            "%s spec.externalTrafficPolicy: %s -> %s" % (label, b_etp, a_etp),
            "Nodes without a local endpoint stop serving external traffic, "
            "so an uneven pod spread can blackhole or overload nodes."
            if a_etp == "Local"
            else "Traffic is spread across all nodes again and the client "
            "source IP is no longer preserved, so IP-based rules and logs "
            "see node addresses.",
            "Confirm the load balancer health checks and any source-IP "
            "based rules match the new policy.",
        )
    # internalTrafficPolicy / trafficDistribution: setting either where
    # unset stays clean; changing or removing a set value re-routes
    # in-cluster traffic under every internal caller at once.
    b_itp = get(before, "spec", "internalTrafficPolicy")
    a_itp = get(after, "spec", "internalTrafficPolicy")
    if b_itp and a_itp != b_itp:
        F.add(
            "service-internal-traffic-policy-change",
            "medium",
            label,
            "%s spec.internalTrafficPolicy: %s -> %s"
            % (label, b_itp, a_itp or "removed"),
            "In-cluster traffic routing flips between Cluster and Local: "
            "Local can blackhole callers on nodes without a local "
            "endpoint during a rollout, and Cluster can concentrate "
            "load differently than callers expect.",
            "Confirm endpoint spread on every node (for Local) and that "
            "internal callers tolerate the new routing before shipping.",
        )
    b_td = get(before, "spec", "trafficDistribution")
    a_td = get(after, "spec", "trafficDistribution")
    if b_td and a_td != b_td:
        F.add(
            "service-traffic-distribution-change",
            "medium",
            label,
            "%s spec.trafficDistribution: %s -> %s" % (label, b_td, a_td or "removed"),
            "In-cluster traffic is silently re-routed across zones or "
            "nodes, changing latency and cross-zone costs for every "
            "caller of this Service.",
            "Confirm zone/node endpoint capacity and cross-zone cost "
            "under the new distribution before shipping.",
        )
    # sessionAffinityConfig.clientIP.timeoutSeconds: cutting the sticky
    # timeout by 4x or more expires client affinity far sooner than
    # clients expect. Raising it, smaller cuts, and setting it where
    # unset stay clean.
    b_timeout = _int_or_none(
        get(before, "spec", "sessionAffinityConfig", "clientIP", "timeoutSeconds")
    )
    a_timeout = _int_or_none(
        get(after, "spec", "sessionAffinityConfig", "clientIP", "timeoutSeconds")
    )
    if b_timeout and a_timeout is not None and a_timeout * 4 <= b_timeout:
        F.add(
            "service-session-affinity-timeout-cut",
            "medium",
            label,
            "%s spec.sessionAffinityConfig.clientIP.timeoutSeconds: %s -> %s"
            % (label, b_timeout, a_timeout),
            "Sticky-session affinity expires at least 4x sooner, so "
            "clients that reconnect after a short idle gap land on a "
            "different pod and lose in-pod sessions and local caches.",
            "Keep the timeout, or confirm clients tolerate losing "
            "affinity after the shorter idle gap before shipping.",
        )
    # ports[].appProtocol: changing or removing it on a named port
    # changes how load balancers and service meshes interpret the
    # protocol. Setting it where unset, and newly added ports, stay
    # clean.
    for name in sorted(set(bports) & set(aports), key=str):
        if not isinstance(name, str):
            continue
        b_proto = bports[name].get("appProtocol")
        a_proto = aports[name].get("appProtocol")
        if b_proto and a_proto != b_proto:
            F.add(
                "service-port-app-protocol-change",
                "medium",
                label,
                "%s spec.ports[%s].appProtocol: %s -> %s"
                % (label, name, b_proto, a_proto or "removed"),
                "Load balancers and service meshes interpret this "
                "port's protocol differently, which can break TLS "
                "passthrough, HTTP/2 negotiation, or health checks "
                "without any port number changing.",
                "Confirm the load balancer / mesh configuration "
                "matches the new appProtocol before shipping.",
            )
    # ports[].protocol: unset counts as TCP, so removing an explicit
    # TCP (or setting TCP where unset) is a no-op, while any effective
    # transport change on a named port breaks existing clients.
    for name in sorted(set(bports) & set(aports), key=str):
        if not isinstance(name, str):
            continue
        b_proto = bports[name].get("protocol") or "TCP"
        a_proto = aports[name].get("protocol") or "TCP"
        if b_proto != a_proto:
            F.add(
                "service-port-protocol-change",
                "medium",
                label,
                "%s spec.ports[%s].protocol: %s -> %s"
                % (label, name, b_proto, a_proto),
                "The transport clients must use changes without any "
                "port number changing, breaking every existing client "
                "speaking the old protocol.",
                "Add a new port with the new protocol alongside the "
                "old, migrate clients, then remove the old port.",
            )
    b_aff = get(before, "spec", "sessionAffinity")
    a_aff = get(after, "spec", "sessionAffinity")
    if b_aff == "ClientIP" and a_aff != "ClientIP":
        F.add(
            "service-session-affinity-removed",
            "medium",
            label,
            "%s spec.sessionAffinity: ClientIP -> %s"
            % (label, a_aff if a_aff else "removed (defaults to None)"),
            "Sticky sessions stop sticking: a client's requests are spread "
            "across pods, breaking in-pod sessions and local caches.",
            "Keep sessionAffinity: ClientIP until the app no longer keeps "
            "per-client state in the pod.",
        )

    b_ext = get(before, "spec", "externalName")
    a_ext = get(after, "spec", "externalName")
    # Setting it where unset (converting to ExternalName) stays clean;
    # repointing or removing it redirects every client at once.
    if b_ext and a_ext != b_ext:
        F.add(
            "service-external-name-change",
            "high",
            label,
            "%s spec.externalName: %s -> %s" % (label, b_ext, a_ext or "removed"),
            "Every client of this Service name is silently redirected "
            "to a different host on the next DNS lookup, with no "
            "rollout and no pod change to roll back.",
            "Confirm the new host serves the same contract, or point "
            "a new Service name at it and migrate clients explicitly.",
        )
    b_ip = get(before, "spec", "clusterIP")
    a_ip = get(after, "spec", "clusterIP")
    # Setting it where unset (pinning the allocated address) stays
    # clean. Any change where it was set is flagged, including
    # headless transitions: "None" -> IP replaces per-pod DNS with a
    # virtual IP, and IP -> "None" removes the virtual IP consumers
    # pinned. Removal reallocates a new address.
    if b_ip and a_ip != b_ip:
        F.add(
            "service-cluster-ip-change",
            "high",
            label,
            "%s spec.clusterIP: %s -> %s" % (label, b_ip, a_ip or "removed"),
            "The cluster IP is baked into kube-proxy rules, "
            "NetworkPolicies, firewall allowlists, and sometimes "
            "hard-coded client config; changing it breaks every "
            "consumer that pinned the old address, and the field is "
            "immutable in practice so the apply fails or the Service "
            "is recreated under traffic.",
            "Keep the allocated clusterIP; create a new Service and "
            "migrate consumers explicitly if the address must change.",
        )
    b_ips = get(before, "spec", "clusterIPs")
    a_ips = get(after, "spec", "clusterIPs")
    if b_ips and b_ips != a_ips:
        F.add(
            "service-cluster-ips-change",
            "high",
            label,
            "%s spec.clusterIPs: %s -> %s" % (label, b_ips, a_ips or "removed"),
            "A Service address change can fail to apply or leave clients "
            "using the previous IPv4 or IPv6 address.",
            "Keep the allocated addresses or migrate clients to a new Service first.",
        )
    b_lbc = get(before, "spec", "loadBalancerClass")
    a_lbc = get(after, "spec", "loadBalancerClass")
    # Setting it where unset stays clean; changing or removing it
    # swaps the provisioning implementation under a live Service.
    if b_lbc and a_lbc != b_lbc:
        F.add(
            "service-load-balancer-class-change",
            "high",
            label,
            "%s spec.loadBalancerClass: %s -> %s" % (label, b_lbc, a_lbc or "removed"),
            "loadBalancerClass selects which load-balancer "
            "implementation provisions this Service and is immutable "
            "after creation: changing or removing it fails apply or "
            "forces recreating the Service, dropping the existing "
            "load balancer and its address.",
            "Create a new Service with the target loadBalancerClass "
            "and migrate clients/DNS explicitly instead of editing "
            "it in place.",
        )
    b_pol = get(before, "spec", "ipFamilyPolicy")
    a_pol = get(after, "spec", "ipFamilyPolicy")
    b_fams = get(before, "spec", "ipFamilies")
    a_fams = get(after, "spec", "ipFamilies")
    # Setting either field where unset stays clean; changing or
    # removing a set value flips single-stack/dual-stack behaviour
    # under live clients.
    if (b_pol and a_pol != b_pol) or (b_fams and a_fams != b_fams):
        F.add(
            "service-ip-family-change",
            "high",
            label,
            "%s spec.ipFamilyPolicy/ipFamilies: %s/%s -> %s/%s"
            % (
                label,
                b_pol or "unset",
                b_fams or "unset",
                a_pol or "removed",
                a_fams or "removed",
            ),
            "IP family fields are immutable after creation in "
            "practice: changing or removing them fails apply or "
            "forces recreating the Service, and a single-stack to "
            "dual-stack flip (or the reverse) can break clients "
            "that only resolve one address family.",
            "Create a new Service with the target IP family "
            "settings and migrate clients/DNS explicitly instead "
            "of editing it in place.",
        )

    b_lbip = get(before, "spec", "loadBalancerIP")
    a_lbip = get(after, "spec", "loadBalancerIP")
    # Setting it where unset stays clean; changing or removing a set
    # address can force recreating the load balancer at a new IP.
    if b_lbip and a_lbip != b_lbip:
        F.add(
            "service-load-balancer-ip-change",
            "high",
            label,
            "%s spec.loadBalancerIP: %s -> %s" % (label, b_lbip, a_lbip or "removed"),
            "The requested load-balancer address is pinned once "
            "provisioned: changing or removing it can fail apply or "
            "force recreating the load balancer at a new address, "
            "breaking DNS records and client allowlists pointing at "
            "the old one.",
            "Keep the provisioned loadBalancerIP; create a new "
            "Service and migrate DNS/clients explicitly if the "
            "address must change.",
        )

    b_node_ports = get(before, "spec", "allocateLoadBalancerNodePorts")
    a_node_ports = get(after, "spec", "allocateLoadBalancerNodePorts")
    # Only an explicit true being turned off counts: setting it where
    # unset or false -> true keeps (or restores) NodePort allocation.
    if b_node_ports is True and a_node_ports is not True:
        F.add(
            "service-lb-node-ports-disabled",
            "medium",
            label,
            "%s spec.allocateLoadBalancerNodePorts: true -> %s"
            % (label, "false" if a_node_ports is False else "removed"),
            "NodePorts stop being allocated for this LoadBalancer "
            "Service: node-level health checks and any consumer "
            "reaching the Service via a node port break silently.",
            "Keep allocateLoadBalancerNodePorts: true until health "
            "checks and node-port consumers have migrated.",
        )


def _cidr_covered(cidr, ranges):
    """True when cidr sits inside one of ranges (same IP version)."""
    try:
        net = ipaddress.ip_network(str(cidr).strip(), strict=False)
    except ValueError:
        return cidr in ranges
    for r in ranges:
        try:
            outer = ipaddress.ip_network(str(r).strip(), strict=False)
        except ValueError:
            continue
        if net.version == outer.version and net.subnet_of(outer):
            return True
    return False


def _ingress_hosts(res):
    return [
        r.get("host")
        for r in get(res, "spec", "rules", default=[]) or []
        if isinstance(r, dict)
    ]


def _check_service_readiness(F, before, after, label):
    if before.get("kind") != "Service":
        return
    b_pnr = get(before, "spec", "publishNotReadyAddresses")
    if get(after, "spec", "publishNotReadyAddresses") is True and b_pnr is not True:
        F.add(
            "service-publish-not-ready",
            "medium",
            label,
            "%s spec.publishNotReadyAddresses: %s -> true"
            % (label, "false" if b_pnr is False else "unset"),
            "Pods that are not Ready yet get published in DNS and endpoints, "
            "so clients that assume readiness start hitting starting or "
            "failing pods.",
            "Keep publishNotReadyAddresses off unless clients (for example "
            "peer discovery in a StatefulSet) need unready addresses.",
        )
    # healthCheckNodePort only matters on a LoadBalancer Service with
    # externalTrafficPolicy: Local, where the cloud load balancer probes
    # each node on it. A policy switch is judged by its own rule.
    b_hc = get(before, "spec", "healthCheckNodePort")
    a_hc = get(after, "spec", "healthCheckNodePort")
    if (
        b_hc is not None
        and a_hc != b_hc
        and get(after, "spec", "type") == "LoadBalancer"
        and get(after, "spec", "externalTrafficPolicy") == "Local"
    ):
        F.add(
            "service-health-check-port-change",
            "medium",
            label,
            "%s spec.healthCheckNodePort: %s -> %s"
            % (label, b_hc, a_hc if a_hc is not None else "removed"),
            "The cloud load balancer health-checks every node on this port; "
            "if its probe does not follow the change, every node can look "
            "unhealthy and the Service is blackholed.",
            "Keep the allocated healthCheckNodePort, or confirm the load "
            "balancer and node firewall rules follow the new port.",
        )


def _check_ingress(F, before, after, label):
    if before.get("kind") != "Ingress":
        return
    bh, ah = _ingress_hosts(before), _ingress_hosts(after)
    if bh != ah:
        F.add(
            "ingress-host-change",
            "high",
            label,
            "%s spec.rules hosts: %s -> %s" % (label, bh, ah),
            "Hostname change breaks DNS, TLS certs and every client "
            "bookmark/API base URL at once.",
            "Add the new host alongside the old; move DNS last.",
        )
    if get(before, "spec", "tls") and not get(after, "spec", "tls"):
        F.add(
            "ingress-tls-removed",
            "high",
            label,
            "%s spec.tls removed" % label,
            "TLS termination disappears: plaintext or broken HTTPS.",
            "Keep TLS configured for every host.",
        )
    elif get(before, "spec", "tls") and get(after, "spec", "tls"):
        # Match TLS entries by their hosts. Adding a secretName where
        # unset, or a whole new entry alongside existing ones, stays
        # clean. Changing or removing a set secretName serves a
        # different certificate, or the controller default. The whole
        # spec.tls block disappearing is ingress-tls-removed above, so
        # it is not reported again here.
        def _tls_by_hosts(res):
            out = {}
            for entry in get(res, "spec", "tls", default=[]) or []:
                if isinstance(entry, dict):
                    hosts = tuple(sorted(entry.get("hosts") or []))
                    out.setdefault(hosts, []).append(entry)
            return out

        b_tls, a_tls = _tls_by_hosts(before), _tls_by_hosts(after)
        problems = []
        for hosts in sorted(b_tls):
            a_entries = a_tls.get(hosts) or []
            for idx, b_entry in enumerate(b_tls[hosts]):
                b_secret = b_entry.get("secretName")
                if not b_secret:
                    continue
                a_secret = (
                    a_entries[idx].get("secretName") if idx < len(a_entries) else None
                )
                if a_secret != b_secret:
                    problems.append(
                        "spec.tls[hosts=%s].secretName: %s -> %s"
                        % (
                            ",".join(hosts) or "(none)",
                            b_secret,
                            a_secret or "removed",
                        )
                    )
        if problems:
            F.add(
                "ingress-tls-secret-change",
                "high",
                label,
                "%s %s" % (label, "; ".join(problems)),
                "The host is served a different certificate than before "
                "(wrong SANs, expired, or another tenant's), or falls "
                "back to the controller's default certificate when "
                "secretName is removed: HTTPS breaks or silently "
                "downgrades while the Ingress still looks TLS-configured.",
                "Keep the existing secretName, or confirm the new "
                "Secret holds a valid certificate for every host on "
                "the entry before shipping.",
            )
    # ingressClassName picks the controller. Pinning a class where none
    # was set is left alone; changing or removing a set class is flagged.
    b_cls = get(before, "spec", "ingressClassName")
    a_cls = get(after, "spec", "ingressClassName")
    if b_cls and a_cls != b_cls:
        F.add(
            "ingress-class-change",
            "medium",
            label,
            "%s spec.ingressClassName: %s -> %s"
            % (label, b_cls, a_cls or "removed (cluster default class)"),
            "A different controller takes over this Ingress, with its own "
            "annotation semantics, TLS handling and address.",
            "Run both controllers side by side and move DNS once the new one "
            "serves every host and path.",
        )
    b_def = get(before, "spec", "defaultBackend")
    a_def = get(after, "spec", "defaultBackend")
    if a_def and a_def != b_def:
        F.add(
            "ingress-default-backend-change",
            "medium",
            label,
            "%s spec.defaultBackend: %s -> %s"
            % (label, _backend_ref(b_def), _backend_ref(a_def)),
            "Requests that match no rule used to get a 404 (or the old "
            "backend); they now land on this Service.",
            "Confirm the default backend is meant to receive unmatched "
            "traffic and is safe to expose for any host or path.",
        )

    def backends(res):
        out = []
        for r in get(res, "spec", "rules", default=[]) or []:
            for p in get(r, "http", "paths", default=[]) or []:
                svc = get(p, "backend", "service", default={}) or {}
                out.append(
                    (
                        r.get("host"),
                        p.get("path"),
                        p.get("pathType"),
                        svc.get("name"),
                        get(svc, "port", "number") or get(svc, "port", "name"),
                    )
                )
        return out

    # Pure additions are safe: a new path alongside existing routes does
    # not repoint anything. Fire only when an existing route disappears
    # or its backend/pathType changes (eval CS54 caught the old
    # any-difference comparison flagging added paths).
    removed_routes = [b for b in backends(before) if b not in backends(after)]
    if removed_routes and bh == ah:
        F.add(
            "ingress-backend-change",
            "medium",
            label,
            "%s backends: %s -> %s"
            % (label, _fmt(backends(before)), _fmt(backends(after))),
            "Traffic is repointed to a different Service/port.",
            "Confirm the new backend is Ready and serves the same paths.",
        )


def _backend_ref(backend):
    if not backend:
        return "unset"
    svc = backend.get("service") if isinstance(backend, dict) else None
    if isinstance(svc, dict) and svc.get("name"):
        port = get(svc, "port", "number") or get(svc, "port", "name")
        return "%s:%s" % (svc["name"], port) if port else svc["name"]
    return _fmt(backend)


def _check_config_data(F, before, after, label):
    if before.get("kind") not in ("ConfigMap", "Secret"):
        return
    kind = before["kind"]
    if kind == "Secret":
        # Unset type means Opaque, so spelling Opaque out (or dropping
        # an explicit Opaque) is clean; any other retype drops the
        # type's validation and required-key contract.
        b_type = before.get("type") or "Opaque"
        a_type = after.get("type") or "Opaque"
        if b_type != a_type:
            F.add(
                "secret-type-change",
                "medium",
                label,
                "%s type: %s -> %s" % (label, b_type, a_type),
                "The Secret type drives validation and how consumers "
                "interpret its keys: a TLS secret retyped to Opaque "
                "loses the tls.crt/tls.key pairing checks, and "
                "bootstrap-token/service-account-token types carry "
                "their own required-key contracts, so a silent retype "
                "usually means a regenerated manifest dropped the "
                "contract.",
                "Keep the original type, or confirm every consumer "
                "accepts the new type's key contract before applying.",
            )
    if before.get("immutable") is True and after.get("immutable") is not True:
        F.add(
            "config-immutable-removed",
            "medium",
            label,
            "%s immutable: true -> %s"
            % (label, "false" if after.get("immutable") is False else "removed"),
            "An immutable %s cannot be edited in place, so consumers "
            "can rely on its content never changing under them and "
            "kubelet skips watching it; dropping the flag silently "
            "re-enables in-place edits and watch traffic, and usually "
            "means the manifest was regenerated without the pin." % kind,
            "Keep immutable: true, or confirm consumers tolerate "
            "in-place content changes before removing it.",
        )
    for field in ("data", "stringData", "binaryData"):
        bdata = before.get(field) or {}
        adata = after.get(field) or {}
        if not isinstance(bdata, dict) or not isinstance(adata, dict):
            continue
        for key in sorted(set(bdata) - set(adata)):
            F.add(
                "%s-key-removed" % kind.lower(),
                "high",
                label,
                "%s %s key %r removed" % (label, field, key),
                "Consumers reading %r get nothing: missing config or "
                "credentials at next restart." % key,
                "Grep consumers for %r before removing it." % key,
            )
        changed = [k for k in sorted(set(bdata) & set(adata)) if bdata[k] != adata[k]]
        if changed:
            # Keys only, never values (Secrets especially).
            F.add(
                "%s-value-changed" % kind.lower(),
                "medium" if kind == "ConfigMap" else "high",
                label,
                "%s %s values changed for keys: %s" % (label, field, changed),
                "Config/credential rotation: consumers pick it up on "
                "restart or reload, possibly at different times.",
                "Canary the rotation; confirm old and new values both work "
                "during the overlap.",
            )


def _check_pdb(F, before, after, label):
    if before.get("kind") != "PodDisruptionBudget":
        return
    bmin, amin = get(before, "spec", "minAvailable"), get(after, "spec", "minAvailable")
    bmax, amax = (
        get(before, "spec", "maxUnavailable"),
        get(after, "spec", "maxUnavailable"),
    )
    weakened = False
    if bmin is not None and amin is not None:
        bp, ap = _pct(bmin), _pct(amin)
        if bp is not None and ap is not None:
            weakened = ap < bp
        elif isinstance(bmin, int) and isinstance(amin, int):
            weakened = amin < bmin
    if bmax is not None and amax is not None:
        bp, ap = _pct(bmax), _pct(amax)
        if bp is not None and ap is not None:
            weakened = weakened or ap > bp
        elif isinstance(bmax, int) and isinstance(amax, int):
            weakened = weakened or amax > bmax
    if weakened or (bmin is not None and amin is None and amax is None):
        F.add(
            "pdb-weakened",
            "high",
            label,
            "%s spec.minAvailable %s -> %s, maxUnavailable %s -> %s"
            % (label, bmin, amin, bmax, amax),
            "Weaker disruption budget lets node drains/upgrades take more "
            "replicas down simultaneously.",
            "Keep the PDB at least as strong as your availability target.",
        )

    # Tightening is the opposite risk: a budget stricter than the
    # replicas can satisfy blocks every voluntary eviction, so drains,
    # node upgrades and rollouts stall at runtime with nothing failing
    # at apply time. Only compare like with like: an int against a
    # percentage depends on the replica count, which the PDB lacks.
    def _budget(v):
        if isinstance(v, bool):
            return None
        if isinstance(v, int):
            return ("count", v)
        if isinstance(v, str) and v.strip().endswith("%"):
            p = _pct(v)
            return ("percent", p) if p is not None else None
        return None

    tightened = []
    bb, ab = _budget(bmin), _budget(amin)
    if bb and ab and bb[0] == ab[0] and ab[1] > bb[1]:
        tightened.append("minAvailable %s -> %s" % (bmin, amin))
    bb, ab = _budget(bmax), _budget(amax)
    if bb and ab and bb[0] == ab[0] and ab[1] < bb[1]:
        tightened.append("maxUnavailable %s -> %s" % (bmax, amax))
    if tightened:
        blocks = _budget(amax) in (("count", 0), ("percent", 0.0))
        F.add(
            "pdb-tightened",
            "medium",
            label,
            "%s spec.%s" % (label, ", spec.".join(tightened)),
            "No voluntary eviction is allowed at all: node drains and "
            "upgrades block on these pods until the budget is relaxed."
            if blocks
            else "A budget stricter than the workload's replicas can "
            "satisfy blocks voluntary evictions: node drains, upgrades "
            "and rollouts stall at runtime with no error at apply time.",
            "Check the budget against the replica count (minAvailable "
            "below replicas, maxUnavailable at least 1) before applying, "
            "and scale the workload up first if the stricter budget is "
            "intended.",
        )

    def _selector_nonempty(sel):
        if not isinstance(sel, dict):
            return False
        return bool(sel.get("matchLabels")) or bool(sel.get("matchExpressions"))

    bsel = get(before, "spec", "selector")
    asel = get(after, "spec", "selector")
    if _selector_nonempty(bsel) and not _selector_nonempty(asel):
        if isinstance(asel, dict):
            effect = (
                "An empty selector selects every pod in the namespace: "
                "node drains then block on, or are governed by, a budget "
                "meant for one workload."
            )
        else:
            effect = (
                "A removed/null PDB selector selects no pods at all: the "
                "budget silently stops protecting the workload it was "
                "written for."
            )
        F.add(
            "pdb-selector-widened",
            "high",
            label,
            "%s spec.selector emptied/removed (was %s)" % (label, _fmt(bsel)),
            effect,
            "Keep the selector scoped to the intended pods, or make the "
            "namespace-wide (or removed) budget its own reviewed change.",
        )

    b_policy = get(before, "spec", "unhealthyPodEvictionPolicy")
    a_policy = get(after, "spec", "unhealthyPodEvictionPolicy")
    # Unset defaults to IfHealthyBudget.
    if a_policy == "AlwaysAllow" and b_policy != "AlwaysAllow":
        F.add(
            "pdb-unhealthy-eviction-always-allow",
            "medium",
            label,
            "%s spec.unhealthyPodEvictionPolicy: %s -> AlwaysAllow"
            % (label, b_policy or "unset (defaults to IfHealthyBudget)"),
            "Voluntary disruptions can evict unhealthy pods even when "
            "the budget is exhausted, quietly weakening the protection "
            "the PDB exists for.",
            "Keep IfHealthyBudget unless evicting unhealthy pods past "
            "the budget is the conscious choice, e.g. to unblock a "
            "drain during an incident.",
        )


def _check_hpa(F, before, after, label):
    if before.get("kind") != "HorizontalPodAutoscaler":
        return
    b_target = get(before, "spec", "scaleTargetRef")
    a_target = get(after, "spec", "scaleTargetRef")
    if isinstance(b_target, dict):
        changed = [
            "%s %s -> %s"
            % (
                field,
                b_target.get(field),
                a_target.get(field) if isinstance(a_target, dict) else None,
            )
            for field in ("apiVersion", "kind", "name")
            if b_target.get(field) is not None
            and (
                not isinstance(a_target, dict)
                or a_target.get(field) != b_target.get(field)
            )
        ]
        if changed:
            F.add(
                "hpa-scale-target-change",
                "high",
                label,
                "%s spec.scaleTargetRef changed: %s" % (label, ", ".join(changed)),
                "Autoscaling silently moves to a different workload: the "
                "old target stops scaling under load and the new one is "
                "scaled by metrics and bounds tuned for something else.",
                "Repoint the HPA in its own reviewed change, with bounds "
                "and metrics re-derived for the new target.",
            )
    for field in ("minReplicas", "maxReplicas"):
        b, a = get(before, "spec", field), get(after, "spec", field)
        if not isinstance(b, int) or not isinstance(a, int) or b == a:
            continue
        ev = "%s spec.%s: %d -> %d" % (label, field, b, a)
        if field == "maxReplicas" and a <= b // 2:
            F.add(
                "hpa-max-halved",
                "high",
                label,
                ev,
                "Autoscaler ceiling at least halved: the next traffic peak "
                "cannot scale out and will queue or shed load.",
                "Check peak replica history before lowering the ceiling.",
            )
        elif field == "minReplicas" and b >= 2 and a <= b // 2:
            F.add(
                "hpa-min-halved",
                "medium",
                label,
                ev,
                "Floor at least halved: less warm capacity, slower scale-up, "
                "thinner redundancy at idle.",
                "Confirm idle load fits the new floor with headroom.",
            )
        elif a >= b * 3 and a - b >= 5:
            F.add(
                "hpa-drastic-increase",
                "medium",
                label,
                ev,
                "Autoscaler bound at least tripled: cost and downstream "
                "load can spike far past today's envelope.",
                "Confirm downstream capacity and budget at the new bound.",
            )

    b_window = _int_or_none(
        get(before, "spec", "behavior", "scaleDown", "stabilizationWindowSeconds")
    )
    a_window = _int_or_none(
        get(after, "spec", "behavior", "scaleDown", "stabilizationWindowSeconds")
    )
    # Unset defaults to 300s; removing the field restores that default.
    b_effective = 300 if b_window is None else b_window
    if a_window is not None and a_window < 60 and a_window < b_effective:
        F.add(
            "hpa-scale-down-stabilization-cut",
            "medium",
            label,
            "%s spec.behavior.scaleDown.stabilizationWindowSeconds: %s -> %d"
            % (
                label,
                b_window if b_window is not None else "unset (defaults to 300)",
                a_window,
            ),
            "The autoscaler reacts to a brief dip by scaling down, then "
            "scrambles to scale back up under load: flapping replicas "
            "and churn exactly when traffic returns.",
            "Keep the stabilization window at 60s or more (300s is the "
            "default) unless the workload is known to tolerate flapping.",
        )
    b_up_window = _int_or_none(
        get(before, "spec", "behavior", "scaleUp", "stabilizationWindowSeconds")
    )
    a_up_window = _int_or_none(
        get(after, "spec", "behavior", "scaleUp", "stabilizationWindowSeconds")
    )
    # Unset defaults to 0s for scaleUp: no delay before reacting.
    b_up_effective = 0 if b_up_window is None else b_up_window
    a_up_effective = 0 if a_up_window is None else a_up_window
    if a_up_effective >= 300 and a_up_effective - b_up_effective >= 300:
        F.add(
            "hpa-scale-up-stabilization-raised",
            "medium",
            label,
            "%s spec.behavior.scaleUp.stabilizationWindowSeconds: %s -> %d"
            % (
                label,
                b_up_window if b_up_window is not None else "unset (defaults to 0)",
                a_up_effective,
            ),
            "The autoscaler now waits at least five minutes longer "
            "before scaling up: a traffic spike queues or sheds load "
            "at the current replica count while the window runs, "
            "with no error at apply time.",
            "Keep the scale-up stabilization window near 0 unless "
            "flapping is proven, or raise it in steps under load "
            "testing.",
        )
    b_select = get(before, "spec", "behavior", "scaleUp", "selectPolicy")
    a_select = get(after, "spec", "behavior", "scaleUp", "selectPolicy")
    # Unset defaults to Max.
    if a_select == "Disabled" and b_select != "Disabled":
        F.add(
            "hpa-scale-up-disabled",
            "medium",
            label,
            "%s spec.behavior.scaleUp.selectPolicy: %s -> Disabled"
            % (label, b_select or "unset (defaults to Max)"),
            "Scale-up is switched off entirely: the next traffic spike "
            "queues or sheds load at the current replica count no "
            "matter what the metrics say.",
            "Keep scale-up enabled (Max or Min) unless freezing "
            "replicas is the conscious choice and someone owns "
            "re-enabling it.",
        )
    b_down_select = get(before, "spec", "behavior", "scaleDown", "selectPolicy")
    a_down_select = get(after, "spec", "behavior", "scaleDown", "selectPolicy")
    # Unset defaults to Max.
    if a_down_select == "Disabled" and b_down_select != "Disabled":
        F.add(
            "hpa-scale-down-select-policy-disabled",
            "medium",
            label,
            "%s spec.behavior.scaleDown.selectPolicy: %s -> Disabled"
            % (label, b_down_select or "unset (defaults to Max)"),
            "Scale-down is switched off entirely: excess replicas "
            "and their cost persist after traffic drops, and node "
            "drains and consolidation can stall waiting for pods "
            "the autoscaler will never remove.",
            "Keep scale-down enabled (Max or Min) unless freezing "
            "replicas is the conscious choice and someone owns "
            "re-enabling it.",
        )
    for direction, rule, message, remediation in (
        (
            "scaleUp",
            "hpa-scale-up-policy-cut",
            "Scale-up is capped at a quarter or less of its "
            "previous rate, so a traffic spike outruns the "
            "autoscaler and queues or sheds load while "
            "replicas trickle in.",
            "Keep the scale-up policy value within 4x of its "
            "previous rate, or confirm peak ramp fits the "
            "new cap.",
        ),
        (
            "scaleDown",
            "hpa-scale-down-policy-cut",
            "Scale-down is capped at a quarter or less of its "
            "previous rate, so excess replicas (and cost) stay "
            "long after traffic drops and can block node "
            "drains and consolidation.",
            "Keep the scale-down policy value within 4x of its "
            "previous rate, or confirm the slower drain and "
            "its cost are acceptable.",
        ),
    ):
        _check_hpa_policy_cut(
            F, before, after, label, direction, rule, message, remediation
        )


def _check_hpa_policy_cut(
    F, before, after, label, direction, rule, message, remediation
):
    b_policies = get(before, "spec", "behavior", direction, "policies")
    a_policies = get(after, "spec", "behavior", direction, "policies")
    if isinstance(b_policies, list) and isinstance(a_policies, list):
        for a_pol in a_policies:
            if not isinstance(a_pol, dict):
                continue
            a_value = _int_or_none(a_pol.get("value"))
            if a_value is None or a_value < 0:
                continue
            for b_pol in b_policies:
                if not isinstance(b_pol, dict):
                    continue
                # Match on type and period: a Pods/15s cap and a
                # Percent/60s cap are different limits, not a cut.
                if b_pol.get("type") != a_pol.get("type") or b_pol.get(
                    "periodSeconds"
                ) != a_pol.get("periodSeconds"):
                    continue
                b_value = _int_or_none(b_pol.get("value"))
                if b_value is None or b_value <= 0:
                    continue
                if a_value * 4 <= b_value:
                    F.add(
                        rule,
                        "medium",
                        label,
                        "%s spec.behavior.%s.policies[%s/%ss].value: "
                        "%d -> %d"
                        % (
                            label,
                            direction,
                            a_pol.get("type"),
                            a_pol.get("periodSeconds"),
                            b_value,
                            a_value,
                        ),
                        message,
                        remediation,
                    )
                break


def _check_pvc(F, before, after, label):
    if before.get("kind") == "PersistentVolumeClaim":
        bstor = _quantity(get(before, "spec", "resources", "requests", "storage"))
        astor = _quantity(get(after, "spec", "resources", "requests", "storage"))
        if bstor and astor and astor < bstor:
            F.add(
                "pvc-storage-shrink",
                "critical",
                label,
                "%s storage request: %s -> %s"
                % (
                    label,
                    get(before, "spec", "resources", "requests", "storage"),
                    get(after, "spec", "resources", "requests", "storage"),
                ),
                "PVCs cannot shrink; the apply fails or, worse, the volume "
                "is recreated and data is lost.",
                "Grow only. To shrink, migrate data to a new PVC explicitly.",
            )
        if get(before, "spec", "storageClassName") != get(
            after, "spec", "storageClassName"
        ):
            F.add(
                "pvc-storage-class-change",
                "high",
                label,
                "%s storageClassName: %s -> %s"
                % (
                    label,
                    get(before, "spec", "storageClassName"),
                    get(after, "spec", "storageClassName"),
                ),
                "storageClassName is immutable; changing it means a new "
                "volume and a data migration, not an edit.",
                "Create a new PVC and migrate; do not edit in place.",
            )
        if (before.get("spec") or {}).get("accessModes") != (
            after.get("spec") or {}
        ).get("accessModes"):
            F.add(
                "pvc-access-modes-change",
                "high",
                label,
                "%s accessModes: %s -> %s"
                % (
                    label,
                    get(before, "spec", "accessModes"),
                    get(after, "spec", "accessModes"),
                ),
                "Access mode change can make the volume unmountable where "
                "it is needed (e.g. ReadWriteMany -> ReadWriteOnce).",
                "Confirm every consumer's mount mode still works.",
            )
        b_mode = get(before, "spec", "volumeMode")
        a_mode = get(after, "spec", "volumeMode")
        # Setting it where unset (explicit Filesystem, the default)
        # stays clean; changing or removing it where set is flagged.
        if b_mode and a_mode != b_mode:
            F.add(
                "pvc-volume-mode-change",
                "high",
                label,
                "%s spec.volumeMode: %s -> %s" % (label, b_mode, a_mode or "removed"),
                "volumeMode is immutable after creation and decides "
                "whether the volume is presented to pods as a "
                "filesystem or a raw block device: an in-place edit "
                "fails apply or forces recreating the claim, which "
                "can mean data loss if the old claim is deleted first.",
                "Create a new PVC with the target volumeMode and "
                "migrate the data explicitly; do not edit in place.",
            )
        for field in ("dataSource", "dataSourceRef"):
            b_src = get(before, "spec", field)
            a_src = get(after, "spec", field)
            # Setting it where unset stays clean; changing or
            # removing it where set repoints the clone/restore
            # origin of the claim's data.
            if b_src and a_src != b_src:
                F.add(
                    "pvc-data-source-change",
                    "high",
                    label,
                    "%s spec.%s: %s -> %s"
                    % (
                        label,
                        field,
                        b_src.get("name", b_src) if isinstance(b_src, dict) else b_src,
                        (a_src.get("name", a_src) if isinstance(a_src, dict) else a_src)
                        or "removed",
                    ),
                    "The data source a claim was cloned or restored "
                    "from is immutable after creation: editing it "
                    "fails apply or forces recreating the claim, "
                    "and a recreated claim cloned from a different "
                    "source silently starts from different data.",
                    "Create a new PVC with the target data source "
                    "and verify its contents explicitly; do not "
                    "edit the existing claim in place.",
                )
    # volumeClaimTemplates are immutable on an existing StatefulSet:
    # any change -- retargeting storageClassName/accessModes,
    # shrinking (or growing) requested storage, adding a template
    # (including the first one), or removing one -- is rejected by
    # the API or wedges the rollout, so all of it fires critical.
    # The evidence names the template and what changed, matched by
    # metadata.name, so the reviewer sees shrink vs grow vs retarget
    # instead of a bare "changed". A newly added StatefulSet is not
    # paired, so its templates stay clean.
    b_templates = get(before, "spec", "volumeClaimTemplates") or []
    a_templates = get(after, "spec", "volumeClaimTemplates") or []
    if (b_templates or a_templates) and b_templates != a_templates:

        def _by_name(templates):
            named = {}
            for i, tpl in enumerate(templates):
                if isinstance(tpl, dict):
                    named[get(tpl, "metadata", "name") or "#%d" % i] = tpl
            return named

        b_named, a_named = _by_name(b_templates), _by_name(a_templates)
        details = []
        for name in sorted(set(b_named) | set(a_named)):
            b_tpl, a_tpl = b_named.get(name), a_named.get(name)
            if b_tpl is None:
                details.append("template %s added" % name)
                continue
            if a_tpl is None:
                details.append("template %s removed" % name)
                continue
            if b_tpl == a_tpl:
                continue
            changes = []
            for field in ("storageClassName", "accessModes"):
                b_val, a_val = get(b_tpl, "spec", field), get(a_tpl, "spec", field)
                if b_val != a_val:
                    changes.append("%s %s -> %s" % (field, _fmt(b_val), _fmt(a_val)))
            b_store = get(b_tpl, "spec", "resources", "requests", "storage")
            a_store = get(a_tpl, "spec", "resources", "requests", "storage")
            if b_store != a_store:
                b_q, a_q = _quantity(b_store), _quantity(a_store)
                if b_q is not None and a_q is not None and a_q < b_q:
                    changes.append("storage shrinks %s -> %s" % (b_store, a_store))
                elif b_q is not None and a_q is not None and a_q > b_q:
                    changes.append("storage grows %s -> %s" % (b_store, a_store))
                else:
                    changes.append("storage %s -> %s" % (b_store, a_store))
            details.append(
                "template %s: %s" % (name, "; ".join(changes) if changes else "changed")
            )
        F.add(
            "volume-claim-template-change",
            "critical",
            label,
            "%s spec.volumeClaimTemplates changed (%s)"
            % (label, "; ".join(details) or "templates changed"),
            "volumeClaimTemplates are immutable on a StatefulSet; this "
            "needs a recreate-and-migrate, with data at stake. A "
            "storage shrink additionally cannot be satisfied by the "
            "existing PVCs at all.",
            "Plan a StatefulSet recreation with an explicit data migration.",
        )


def _check_storage_class(F, before, after, label):
    if before.get("kind") != "StorageClass":
        return
    b_policy = before.get("reclaimPolicy")
    a_policy = after.get("reclaimPolicy")
    # Unset defaults to Delete, so removing Retain is the same flip.
    if b_policy == "Retain" and a_policy != "Retain":
        F.add(
            "storageclass-reclaim-policy-delete",
            "high",
            label,
            "%s reclaimPolicy: Retain -> %s"
            % (label, a_policy or "unset (defaults to Delete)"),
            "The next PVC deletion now destroys the underlying volume "
            "and its data instead of retaining it for recovery: a "
            "one-word change with irreversible consequences.",
            "Keep Retain unless destroying the volume with the claim "
            "is the conscious choice and backups cover the data.",
        )
    # Unset defaults to false: expansion is opt-in.
    if before.get("allowVolumeExpansion") is True and (
        after.get("allowVolumeExpansion") is not True
    ):
        F.add(
            "storageclass-volume-expansion-disabled",
            "medium",
            label,
            "%s allowVolumeExpansion: true -> %s"
            % (
                label,
                "false"
                if after.get("allowVolumeExpansion") is False
                else "unset (defaults to false)",
            ),
            "Volumes on this class can no longer be expanded in "
            "place, removing the recovery lever for a filling disk "
            "before it is needed.",
            "Keep allowVolumeExpansion enabled unless the provisioner "
            "cannot resize and the limitation is documented.",
        )
    b_params = before.get("parameters") or {}
    a_params = after.get("parameters") or {}
    if (
        isinstance(b_params, dict)
        and isinstance(a_params, dict)
        and b_params != a_params
    ):
        changed = sorted(
            key
            for key in set(b_params) | set(a_params)
            if b_params.get(key) != a_params.get(key)
        )
        F.add(
            "storageclass-parameters-change",
            "medium",
            label,
            "%s parameters changed: %s"
            % (
                label,
                ", ".join(
                    "%s: %s -> %s"
                    % (key, b_params.get(key, "unset"), a_params.get(key, "removed"))
                    for key in changed
                ),
            ),
            "StorageClass parameters are immutable in Kubernetes: "
            "editing them fails apply or forces recreating the class, "
            "and future PVCs silently get different performance or "
            "durability characteristics than existing volumes.",
            "Create a new StorageClass with the target parameters "
            "and migrate workloads instead of editing parameters "
            "in place.",
        )
    # Unset defaults to Immediate. volumeBindingMode is immutable:
    # editing it fails apply or forces recreating the class, and the
    # two modes fail differently -- Immediate can bind a volume in a
    # zone no pod can schedule into, WaitForFirstConsumer leaves
    # PVCs Pending until a pod consumes them.
    b_mode = before.get("volumeBindingMode") or "Immediate"
    a_mode = after.get("volumeBindingMode") or "Immediate"
    if b_mode != a_mode:
        F.add(
            "storageclass-volume-binding-mode-change",
            "medium",
            label,
            "%s volumeBindingMode: %s -> %s"
            % (
                label,
                before.get("volumeBindingMode") or "unset (defaults to Immediate)",
                after.get("volumeBindingMode") or "unset (defaults to Immediate)",
            ),
            "volumeBindingMode is immutable in Kubernetes: editing "
            "it fails apply or forces recreating the class, and "
            "future PVCs bind under different rules than existing "
            "volumes -- %s."
            % (
                "Immediate binding can provision a volume in a zone "
                "the consuming pod cannot schedule into, leaving it "
                "Pending with the volume stranded"
                if a_mode == "Immediate"
                else "WaitForFirstConsumer leaves PVCs Pending until "
                "a pod first consumes them, breaking anything that "
                "expects pre-provisioned claims"
            ),
            "Create a new StorageClass with the target "
            "volumeBindingMode and migrate workloads instead of "
            "editing it in place.",
        )
    # mountOptions is immutable like parameters: editing it fails
    # apply or forces recreating the class, and future PVCs mount
    # with different options (e.g. losing noatime) than existing
    # volumes. Compared as a set: order carries no meaning.
    b_opts = before.get("mountOptions") or []
    a_opts = after.get("mountOptions") or []
    if (
        isinstance(b_opts, list)
        and isinstance(a_opts, list)
        and set(map(str, b_opts)) != set(map(str, a_opts))
    ):
        F.add(
            "storageclass-mount-options-change",
            "medium",
            label,
            "%s mountOptions: [%s] -> [%s]"
            % (
                label,
                ", ".join(sorted(map(str, b_opts))) or "none",
                ", ".join(sorted(map(str, a_opts))) or "none",
            ),
            "StorageClass mountOptions are immutable in Kubernetes: "
            "editing them fails apply or forces recreating the class, "
            "and future PVCs mount with different options than "
            "existing volumes.",
            "Create a new StorageClass with the target mountOptions "
            "and migrate workloads instead of editing them in place.",
        )

    # allowedTopologies is immutable like parameters: editing it
    # fails apply or forces recreating the class, and future PVCs
    # provision in different zones than existing volumes -- the
    # classic way a workload ends up with a volume in a zone its
    # pods cannot schedule into. Compared normalized: entry order,
    # expression order, and value order carry no meaning.
    def _topologies(value):
        if not isinstance(value, list):
            return None
        entries = []
        for entry in value:
            if not isinstance(entry, dict):
                return None
            exprs = entry.get("matchLabelExpressions") or []
            if not isinstance(exprs, list):
                return None
            normalized = []
            for expr in exprs:
                if not isinstance(expr, dict) or "key" not in expr:
                    return None
                values = expr.get("values") or []
                if not isinstance(values, list):
                    return None
                normalized.append((str(expr["key"]), frozenset(map(str, values))))
            entries.append(frozenset(normalized))
        return frozenset(entries)

    def _topology_summary(value):
        parts = []
        for entry in value or []:
            if not isinstance(entry, dict):
                continue
            for expr in entry.get("matchLabelExpressions") or []:
                if isinstance(expr, dict) and "key" in expr:
                    parts.append(
                        "%s in [%s]"
                        % (
                            expr["key"],
                            ", ".join(sorted(map(str, expr.get("values") or []))),
                        )
                    )
        return "; ".join(sorted(parts)) or "none"

    b_topo_raw = before.get("allowedTopologies") or []
    a_topo_raw = after.get("allowedTopologies") or []
    b_topo = _topologies(b_topo_raw)
    a_topo = _topologies(a_topo_raw)
    if b_topo is not None and a_topo is not None and b_topo != a_topo:
        F.add(
            "storageclass-allowed-topologies-change",
            "medium",
            label,
            "%s allowedTopologies: %s -> %s"
            % (
                label,
                _topology_summary(b_topo_raw),
                _topology_summary(a_topo_raw),
            ),
            "StorageClass allowedTopologies is immutable in "
            "Kubernetes: editing it fails apply or forces recreating "
            "the class, and future PVCs provision in different zones "
            "than existing volumes, stranding workloads whose pods "
            "cannot schedule where their volume landed.",
            "Create a new StorageClass with the target "
            "allowedTopologies and migrate workloads instead of "
            "editing it in place.",
        )
    b_prov = before.get("provisioner")
    a_prov = after.get("provisioner")
    if b_prov and a_prov != b_prov:
        F.add(
            "storageclass-provisioner-change",
            "high",
            label,
            "%s provisioner: %s -> %s" % (label, b_prov, a_prov or "removed"),
            "StorageClass provisioner is immutable in Kubernetes: "
            "changing or removing it fails apply or forces recreating "
            "the class with a different storage driver for future PVCs.",
            "Create a new StorageClass for the target provisioner and "
            "migrate workloads instead of editing provisioner in place.",
        )


def _check_persistent_volume(F, before, after, label):
    if before.get("kind") != "PersistentVolume":
        return
    b_policy = get(before, "spec", "persistentVolumeReclaimPolicy")
    a_policy = get(after, "spec", "persistentVolumeReclaimPolicy")
    # Unset defaults to Delete, so removing Retain is the same flip
    # as on a StorageClass. Returning to Retain stays clean.
    if b_policy == "Retain" and a_policy != "Retain":
        F.add(
            "persistent-volume-reclaim-policy-delete",
            "high",
            label,
            "%s spec.persistentVolumeReclaimPolicy: Retain -> %s"
            % (label, a_policy or "unset (defaults to Delete)"),
            "The next PVC deletion now destroys this specific volume "
            "and its data instead of retaining it for recovery; a "
            "hand-provisioned volume is often protected with Retain "
            "precisely because someone already learned that lesson.",
            "Keep Retain unless destroying this volume with its "
            "claim is the conscious choice and backups cover the data.",
        )


def _check_priority_class(F, before, after, label):
    if before.get("kind") != "PriorityClass":
        return
    b_value, a_value = before.get("value"), after.get("value")
    if (
        isinstance(b_value, int)
        and not isinstance(b_value, bool)
        and isinstance(a_value, int)
        and not isinstance(a_value, bool)
        and a_value < b_value
    ):
        F.add(
            "priorityclass-value-lowered",
            "medium",
            label,
            "%s value: %s -> %s" % (label, b_value, a_value),
            "Every pod using this class is demoted in preemption and "
            "eviction fights at once, with no change to any workload "
            "manifest to explain why they start losing.",
            "Keep the value, or confirm every workload on this class "
            "should rank below the classes it used to outrank.",
        )
    if (
        isinstance(b_value, int)
        and not isinstance(b_value, bool)
        and isinstance(a_value, int)
        and not isinstance(a_value, bool)
        and b_value > 0
        and a_value >= b_value * 10
        and a_value - b_value >= 1000
    ):
        F.add(
            "priorityclass-value-raised",
            "medium",
            label,
            "%s value: %s -> %s" % (label, b_value, a_value),
            "Every pod using this class is promoted at least tenfold "
            "in preemption and eviction fights at once, so it can "
            "now evict lower-priority workloads cluster-wide with "
            "no change to any workload manifest to explain it.",
            "Keep the value, or confirm every workload on this class "
            "should outrank the classes it used to sit below.",
        )
    # preemptionPolicy: unset means PreemptLowerPriority. Returning
    # to it from Never stays clean.
    b_preempt = before.get("preemptionPolicy")
    if after.get("preemptionPolicy") == "Never" and b_preempt != "Never":
        F.add(
            "priorityclass-preemption-policy-never",
            "medium",
            label,
            "%s preemptionPolicy: %s -> Never" % (label, b_preempt or "unset"),
            "Pods on this class can no longer preempt lower-priority "
            "pods, so under node pressure their new pods may stay "
            "Pending even though the class value did not change.",
            "Keep PreemptLowerPriority unless pods on this class must "
            "never evict others, and confirm there is spare capacity.",
        )
    # globalDefault: unset means false. Removing it stays clean.
    if after.get("globalDefault") is True and before.get("globalDefault") is not True:
        F.add(
            "priorityclass-global-default-enabled",
            "medium",
            label,
            "%s globalDefault: %s -> true"
            % (
                label,
                "false" if before.get("globalDefault") is False else "unset",
            ),
            "This class suddenly applies to every pod in the cluster "
            "that does not name one, re-ranking scheduling, preemption "
            "and eviction for workloads nobody edited.",
            "Keep globalDefault off unless this class is meant to be "
            "the cluster-wide default for pods without a class.",
        )


def _check_deletion_protection(F, before, after, label):
    b_finalizers = get(before, "metadata", "finalizers") or []
    a_finalizers = get(after, "metadata", "finalizers") or []
    removed_finalizers = sorted(
        {f for f in b_finalizers if isinstance(f, str)}
        - {f for f in a_finalizers if isinstance(f, str)}
    )
    if removed_finalizers:
        F.add(
            "finalizer-removed",
            "medium",
            label,
            "%s metadata.finalizers removed: %s"
            % (label, ", ".join(removed_finalizers)),
            "Whatever external cleanup the finalizer guaranteed "
            "(cloud load balancer, volume, DNS record) can now be "
            "skipped when the object is deleted, leaking the "
            "external resource.",
            "Keep the finalizer until the external resource is gone "
            "or its cleanup is owned elsewhere.",
        )

    b_refs = [
        r
        for r in (get(before, "metadata", "ownerReferences") or [])
        if isinstance(r, dict)
    ]
    a_refs = [
        r
        for r in (get(after, "metadata", "ownerReferences") or [])
        if isinstance(r, dict)
    ]
    if not b_refs:
        return
    a_by_uid = {r["uid"]: r for r in a_refs if r.get("uid")}
    a_by_kind_name = {(r.get("kind"), r.get("name")): r for r in a_refs}
    problems = []
    for b_ref in b_refs:
        match = None
        if b_ref.get("uid") and b_ref["uid"] in a_by_uid:
            match = a_by_uid[b_ref["uid"]]
        elif (b_ref.get("kind"), b_ref.get("name")) in a_by_kind_name:
            match = a_by_kind_name[(b_ref.get("kind"), b_ref.get("name"))]
        ref_label = "%s/%s" % (b_ref.get("kind"), b_ref.get("name"))
        if match is None:
            problems.append("%s removed" % ref_label)
        elif b_ref.get("blockOwnerDeletion") is True and (
            match.get("blockOwnerDeletion") is not True
        ):
            problems.append(
                "%s blockOwnerDeletion: true -> %s"
                % (
                    ref_label,
                    "false" if match.get("blockOwnerDeletion") is False else "unset",
                )
            )
    if problems:
        F.add(
            "owner-reference-removed",
            "medium",
            label,
            "%s metadata.ownerReferences: %s" % (label, "; ".join(problems)),
            "Garbage collection no longer cascades from the owner, "
            "so deleting the owner orphans this object, and tooling "
            "that reconciles by owner stops seeing it.",
            "Keep the ownerReference (and blockOwnerDeletion) unless "
            "orphaning this object is the conscious choice.",
        )


def _check_admission_webhooks(F, before, after, label):
    if before.get("kind") not in (
        "MutatingWebhookConfiguration",
        "ValidatingWebhookConfiguration",
    ):
        return
    b_hooks = [h for h in (before.get("webhooks") or []) if isinstance(h, dict)]
    a_by_name = {
        h["name"]: h
        for h in (after.get("webhooks") or [])
        if isinstance(h, dict) and h.get("name")
    }
    policy_problems = []
    selector_problems = []
    for b_hook in b_hooks:
        name = b_hook.get("name")
        a_hook = a_by_name.get(name)
        if a_hook is None:
            continue
        # Unset failurePolicy defaults to Ignore, so removing an
        # explicit Fail weakens enforcement the same way.
        if b_hook.get("failurePolicy") == "Fail" and (
            a_hook.get("failurePolicy") != "Fail"
        ):
            policy_problems.append(
                "%s failurePolicy: Fail -> %s"
                % (
                    name,
                    a_hook.get("failurePolicy") or "unset (defaults to Ignore)",
                )
            )
        for field in ("namespaceSelector", "objectSelector"):
            b_labels = get(b_hook, field, "matchLabels") or {}
            a_labels = get(a_hook, field, "matchLabels") or {}
            if b_labels and not a_labels:
                selector_problems.append(
                    "%s %s.matchLabels: %s -> empty" % (name, field, _fmt(b_labels))
                )
    if policy_problems:
        F.add(
            "webhook-failure-policy-weakened",
            "high",
            label,
            "%s webhooks: %s" % (label, "; ".join(policy_problems)),
            "The webhook now silently stops enforcing whenever it "
            "errors or times out: the policy control still looks "
            "present in the configuration but no longer blocks "
            "anything when it matters.",
            "Keep failurePolicy: Fail for enforcement webhooks, or "
            "make the fail-open choice explicit and alert on webhook "
            "errors so the gap is visible.",
        )
    if selector_problems:
        F.add(
            "webhook-selector-widened",
            "medium",
            label,
            "%s webhooks: %s" % (label, "; ".join(selector_problems)),
            "Dropping the selector labels widens the webhook to "
            "every namespace/object in scope: workloads that were "
            "never subject to it can now be mutated, rejected, or "
            "slowed by it.",
            "Keep the selector labels, or widen in stages while "
            "watching webhook latency and rejection rates.",
        )


def _check_apiservice(F, before, after, label):
    if before.get("kind") != "APIService":
        return
    backend_problems = []
    for field in ("name", "namespace"):
        b_val = get(before, "spec", "service", field)
        a_val = get(after, "spec", "service", field)
        if b_val and a_val != b_val:
            backend_problems.append(
                "spec.service.%s: %s -> %s" % (field, b_val, a_val or "removed")
            )
    if backend_problems:
        F.add(
            "apiservice-backend-change",
            "high",
            label,
            "%s %s" % (label, "; ".join(backend_problems)),
            "The aggregated API group is now served by a different "
            "backend Service (or none): kubectl and controllers "
            "using this API surface hit a different implementation "
            "with no rollout to roll back.",
            "Confirm the new backend serves the same API contract, "
            "or register a new version and migrate clients first.",
        )
    # Rotating caBundle (changed but present) stays clean; removing
    # it leaves the aggregator unable to verify the backend.
    if get(before, "spec", "caBundle") and not get(after, "spec", "caBundle"):
        F.add(
            "apiservice-cabundle-removed",
            "medium",
            label,
            "%s spec.caBundle removed" % label,
            "The aggregator can no longer verify the backend's "
            "serving certificate, so requests to this API group "
            "fail TLS verification or fall back to unverified "
            "connections depending on configuration.",
            "Keep caBundle set; rotate it by replacing the value, not by removing it.",
        )
    gv_problems = []
    for field in ("group", "version"):
        b_val = get(before, "spec", field)
        a_val = get(after, "spec", field)
        if b_val and a_val != b_val:
            gv_problems.append("spec.%s: %s -> %s" % (field, b_val, a_val or "removed"))
    if gv_problems:
        F.add(
            "apiservice-group-version-change",
            "high",
            label,
            "%s %s" % (label, "; ".join(gv_problems)),
            "The APIService now claims a different API "
            "group/version: clients of the old group/version lose "
            "their endpoint, and the new one may shadow another "
            "registration.",
            "Register the new group/version as its own APIService "
            "and migrate clients before removing the old one.",
        )


def _rbac_wildcards(res):
    out = set()
    for rule in res.get("rules") or []:
        if not isinstance(rule, dict):
            continue
        for field in ("verbs", "resources", "apiGroups", "nonResourceURLs"):
            if "*" in (rule.get(field) or []):
                out.add(field)
    return out


def _check_rbac(F, before, after, label):
    kind = before.get("kind")
    if kind in ("Role", "ClusterRole"):
        new_wild = _rbac_wildcards(after) - _rbac_wildcards(before)
        if new_wild:
            F.add(
                "rbac-wildcard-added",
                "critical",
                label,
                "%s rules gain '*' in: %s" % (label, sorted(new_wild)),
                "Wildcard RBAC is effectively admin over that scope; a "
                "compromised workload inherits it.",
                "Grant the exact verbs/resources needed, nothing wider.",
            )
        brules = {_fmt(r) for r in before.get("rules") or []}
        arules = {_fmt(r) for r in after.get("rules") or []}
        if arules - brules and not new_wild:
            F.add(
                "rbac-rules-added",
                "medium",
                label,
                "%s gains %d rule(s)" % (label, len(arules - brules)),
                "New permissions widen the blast radius of a compromise.",
                "Review each new rule for least privilege.",
            )
        if brules - arules:
            F.add(
                "rbac-rules-removed",
                "medium",
                label,
                "%s rules removed: %s" % (label, sorted(brules - arules)),
                "Every bound subject silently loses the removed "
                "permissions; its next API call fails with Forbidden "
                "at runtime, with no error at apply time.",
                "Confirm no bound subject still needs the removed "
                "rules, or restore them to the role.",
            )
        # aggregationRule pulls rules in from every matching
        # ClusterRole; dropping it silently revokes all of those
        # aggregated permissions from bound subjects.
        if (
            kind == "ClusterRole"
            and before.get("aggregationRule")
            and not after.get("aggregationRule")
        ):
            F.add(
                "clusterrole-aggregation-removed",
                "medium",
                label,
                "%s aggregationRule removed" % label,
                "The permissions aggregated from every matching "
                "ClusterRole silently disappear, so bound subjects "
                "lose access at runtime with no error at apply time.",
                "Keep the aggregationRule, or confirm every bound "
                "subject no longer needs the aggregated permissions.",
            )
    if kind in ("RoleBinding", "ClusterRoleBinding"):
        brole = get(before, "roleRef", "name")
        arole = get(after, "roleRef", "name")
        if arole == "cluster-admin" and brole != "cluster-admin":
            F.add(
                "rbac-cluster-admin-binding",
                "critical",
                label,
                "%s roleRef: %s -> cluster-admin" % (label, brole),
                "Binding cluster-admin hands over the whole cluster.",
                "Bind a scoped Role instead; cluster-admin is break-glass only.",
            )
        bkind = get(before, "roleRef", "kind")
        akind = get(after, "roleRef", "kind")
        # roleRef is immutable: a diff that repoints it either fails at
        # apply or is a delete-and-recreate handing every subject a
        # different permission set. The cluster-admin case already
        # fires critical above, so don't double-report it.
        if (bkind, brole) != (akind, arole) and not (
            arole == "cluster-admin" and brole != "cluster-admin"
        ):
            F.add(
                "rolebinding-roleref-change",
                "high",
                label,
                "%s roleRef: %s/%s -> %s/%s"
                % (
                    label,
                    bkind or "unset",
                    brole or "unset",
                    akind or "removed",
                    arole or "removed",
                ),
                "roleRef is immutable in the API server, so this diff "
                "either fails at apply or is part of a "
                "delete-and-recreate that silently re-points every "
                "subject at a different permission set.",
                "Keep the existing roleRef, or recreate the binding "
                "deliberately and confirm every subject should hold "
                "the new role's permissions.",
            )
        bsubj = {_fmt(s) for s in before.get("subjects") or []}
        asubj = {_fmt(s) for s in after.get("subjects") or []}
        if asubj - bsubj:
            F.add(
                "rbac-subjects-added",
                "high" if arole == "cluster-admin" else "medium",
                label,
                "%s subjects added: %s" % (label, sorted(asubj - bsubj)),
                "New subjects inherit this binding's permissions.",
                "Confirm each new subject should hold these permissions.",
            )
        if bsubj - asubj:
            F.add(
                "rbac-subjects-removed",
                "medium",
                label,
                "%s subjects removed: %s" % (label, sorted(bsubj - asubj)),
                "The removed subjects silently lose every "
                "permission this binding granted; their next API "
                "call fails with Forbidden at runtime, with no "
                "error at apply time.",
                "Confirm each removed subject no longer needs "
                "these permissions, or restore it to the binding.",
            )


def _netpol_allow_all(res, direction):
    for rule in get(res, "spec", direction, default=[]) or []:
        if not isinstance(rule, dict):
            continue
        peers = rule.get("from") if direction == "ingress" else rule.get("to")
        if not peers:  # empty peer list = allow all
            return True
        for peer in peers:
            if isinstance(peer, dict):
                cidr = get(peer, "ipBlock", "cidr")
                if cidr in ("0.0.0.0/0", "::/0"):
                    return True
                if peer == {}:
                    return True
    return False


def _check_namespace(F, before, after, label):
    if before.get("kind") != "Namespace":
        return
    ladder = {"privileged": 0, "baseline": 1, "restricted": 2}
    key = "pod-security.kubernetes.io/enforce"
    blevel = (get(before, "metadata", "labels", default={}) or {}).get(key)
    alevel = (get(after, "metadata", "labels", default={}) or {}).get(key)
    # Only a known enforce level can weaken: moving down the ladder,
    # or dropping the label where it gated admission. Strengthening,
    # adding the label where unset, and privileged -> removed (no
    # gate either way) stay clean.
    if blevel in ladder and ladder[blevel] > 0:
        if alevel is None or (alevel in ladder and ladder[alevel] < ladder[blevel]):
            F.add(
                "namespace-psa-enforce-weakened",
                "high",
                label,
                "%s label %s: %s -> %s" % (label, key, blevel, alevel or "removed"),
                "The enforce label is the Pod Security admission gate "
                "for the whole namespace: weakening or dropping it "
                "silently lets privileged/host-namespace pods schedule "
                "where the %s profile used to reject them, with no "
                "error at apply time." % blevel,
                "Keep the enforce level, or confirm every workload in "
                "the namespace is meant to run without the %s profile "
                "before weakening it." % blevel,
            )

    # Warn/audit are the early-warning surface teams watch before
    # tightening enforce: weakening or dropping them stops violations
    # surfacing in kubectl warnings and audit logs, so the next
    # enforce tightening lands blind. Same ladder as enforce;
    # privileged warns on nothing, so dropping it stays clean.
    blabels_all = get(before, "metadata", "labels", default={}) or {}
    alabels_all = get(after, "metadata", "labels", default={}) or {}
    for mode in ("warn", "audit"):
        mkey = "pod-security.kubernetes.io/%s" % mode
        bmode = blabels_all.get(mkey)
        amode = alabels_all.get(mkey)
        if bmode in ladder and ladder[bmode] > 0:
            if amode is None or (amode in ladder and ladder[amode] < ladder[bmode]):
                F.add(
                    "namespace-psa-warn-audit-weakened",
                    "medium",
                    label,
                    "%s label %s: %s -> %s" % (label, mkey, bmode, amode or "removed"),
                    "The %s label is the early-warning surface for Pod "
                    "Security in this namespace: weakening or dropping "
                    "it means %s-profile violations stop surfacing in "
                    "%s, so the next enforce tightening lands blind "
                    "while this change applies cleanly."
                    % (
                        mode,
                        bmode,
                        "kubectl warnings" if mode == "warn" else "the audit log",
                    ),
                    "Keep the %s level until enforce matches it, or "
                    "confirm nobody is watching %s output before "
                    "weakening it."
                    % (mode, "kubectl warning" if mode == "warn" else "audit"),
                )

    # The enforce-version label pins which Pod Security profile
    # revision admission applies; pinning an older version quietly
    # drops checks added since, even at the same enforce level.
    # Unset means latest, so removing the label is an upgrade and
    # newly pinning an older version where unset is a downgrade.
    # Changes where enforce gates nothing on either side
    # (privileged or unset) stay clean: adding the gate itself is
    # a strengthening even with an older version pin.
    vkey = "pod-security.kubernetes.io/enforce-version"
    blabels = get(before, "metadata", "labels", default={}) or {}
    alabels = get(after, "metadata", "labels", default={}) or {}

    def _psa_version(value):
        if value == "latest":
            return (10**9, 10**9)
        if isinstance(value, str) and value.startswith("v"):
            parts = value[1:].split(".")
            if len(parts) == 2 and all(part.isdigit() for part in parts):
                return (int(parts[0]), int(parts[1]))
        return None

    bver = _psa_version(blabels.get(vkey, "latest"))
    aver = _psa_version(alabels.get(vkey, "latest"))
    if (
        blevel in ladder
        and ladder[blevel] > 0
        and alevel in ladder
        and ladder[alevel] > 0
        and bver is not None
        and aver is not None
        and aver < bver
    ):
        F.add(
            "namespace-psa-enforce-version-downgraded",
            "medium",
            label,
            "%s label %s: %s -> %s (enforce=%s)"
            % (
                label,
                vkey,
                blabels.get(vkey, "latest (unset)"),
                alabels.get(vkey, "latest (unset)"),
                alevel,
            ),
            "Admission now applies the %s Pod Security profile as "
            "of %s instead of %s: checks added to the profile since "
            "then silently stop rejecting pods in this namespace, "
            "with no error at apply time."
            % (
                alevel,
                alabels.get(vkey, "latest"),
                blabels.get(vkey, "latest"),
            ),
            "Keep the newer enforce-version, or confirm the pods "
            "the newer profile rejects are meant to run here "
            "before pinning the older one.",
        )

    # Same pinning trap on the early-warning surface: warn-version /
    # audit-version decide which profile revision the warn/audit
    # checks apply, so pinning an older revision quietly drops
    # checks added since and the surface goes blind to exactly the
    # violations the next enforce tightening would catch. Unset
    # means latest; only fires while the matching warn/audit level
    # gates on both sides (adding the gate itself, privileged, or
    # unset stays clean).
    for mode in ("warn", "audit"):
        mkey = "pod-security.kubernetes.io/%s" % mode
        mvkey = "pod-security.kubernetes.io/%s-version" % mode
        bmode = blabels.get(mkey)
        amode = alabels.get(mkey)
        bmver = _psa_version(blabels.get(mvkey, "latest"))
        amver = _psa_version(alabels.get(mvkey, "latest"))
        if (
            bmode in ladder
            and ladder[bmode] > 0
            and amode in ladder
            and ladder[amode] > 0
            and bmver is not None
            and amver is not None
            and amver < bmver
        ):
            F.add(
                "namespace-psa-warn-audit-version-downgraded",
                "medium",
                label,
                "%s label %s: %s -> %s (%s=%s)"
                % (
                    label,
                    mvkey,
                    blabels.get(mvkey, "latest (unset)"),
                    alabels.get(mvkey, "latest (unset)"),
                    mode,
                    amode,
                ),
                "The %s surface now applies the %s Pod Security "
                "profile as of %s instead of %s: checks added to "
                "the profile since then silently stop surfacing in "
                "%s, so the next enforce tightening lands blind."
                % (
                    mode,
                    amode,
                    alabels.get(mvkey, "latest"),
                    blabels.get(mvkey, "latest"),
                    "kubectl warnings" if mode == "warn" else "the audit log",
                ),
                "Keep the newer %s-version, or confirm nobody is "
                "watching %s output for the newer checks before "
                "pinning the older one."
                % (mode, "kubectl warning" if mode == "warn" else "audit"),
            )


def _check_networkpolicy(F, before, after, label):
    if before.get("kind") != "NetworkPolicy":
        return
    for direction in ("ingress", "egress"):
        if _netpol_allow_all(after, direction) and not _netpol_allow_all(
            before, direction
        ):
            F.add(
                "networkpolicy-allow-all",
                "high",
                label,
                "%s spec.%s now allows all peers" % (label, direction),
                "An allow-all rule quietly cancels the policy's protection.",
                "Scope peers to the namespaces/pods that need access.",
            )

    for direction in ("ingress", "egress"):
        bentries = {_fmt(e) for e in get(before, "spec", direction, default=[]) or []}
        aentries = {_fmt(e) for e in get(after, "spec", direction, default=[]) or []}
        if bentries - aentries:
            F.add(
                "networkpolicy-rule-removed",
                "medium",
                label,
                "%s spec.%s entries removed: %s"
                % (label, direction, sorted(bentries - aentries)),
                "The dropped traffic path is silently denied once "
                "the policy applies, so a dependency breaks at "
                "runtime with no error at apply time.",
                "Confirm nothing still needs the removed %s path, "
                "or restore the entry." % direction,
            )

    def _selector_nonempty(sel):
        if not isinstance(sel, dict):
            return False
        return bool(sel.get("matchLabels")) or bool(sel.get("matchExpressions"))

    bsel = get(before, "spec", "podSelector")
    asel = get(after, "spec", "podSelector")
    if _selector_nonempty(bsel) and not _selector_nonempty(asel):
        F.add(
            "networkpolicy-pod-selector-widened",
            "high",
            label,
            "%s spec.podSelector emptied/removed (was %s)" % (label, _fmt(bsel)),
            "An empty podSelector selects every pod in the namespace: "
            "a policy written for one workload suddenly governs its "
            "neighbours too, and the breakage lands on services this "
            "change never mentioned.",
            "Keep the selector scoped to the intended pods, or split "
            "the namespace-wide policy into its own reviewed change.",
        )
    btypes = set(get(before, "spec", "policyTypes", default=[]) or [])
    atypes = set(get(after, "spec", "policyTypes", default=[]) or [])
    if btypes - atypes:
        F.add(
            "networkpolicy-types-removed",
            "medium",
            label,
            "%s policyTypes removed: %s" % (label, sorted(btypes - atypes)),
            "Dropping a policyType stops enforcing that direction entirely.",
            "Keep both directions enforced unless deliberately opening one.",
        )


_CRON_ALIASES = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}
_CRON_RANGES = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 6))


def _cron_field_count(field, lo, hi):
    """How many values in [lo, hi] a cron field matches, or None."""
    total = 0
    for part in field.split(","):
        step = 1
        if "/" in part:
            part, _, step_s = part.partition("/")
            try:
                step = int(step_s)
            except ValueError:
                return None
            if step <= 0:
                return None
        if part == "*":
            start, end = lo, hi
        elif "-" in part:
            a, _, b = part.partition("-")
            try:
                start, end = int(a), int(b)
            except ValueError:
                return None
        else:
            try:
                start = end = int(part)
            except ValueError:
                return None
        if start == 7 and hi == 6:  # cron allows 7 for Sunday
            start = end = 0
        if not (lo <= start <= end <= hi):
            return None
        total += (end - start) // step + 1
    return min(total, hi - lo + 1)


def _cron_runs_per_day(schedule):
    """Estimated runs/day for a 5-field cron schedule, or None.

    Approximation for ratio comparisons only: day-of-month/day-of-week
    use cron's OR semantics when both are restricted, and months are
    averaged over the year.
    """
    if not isinstance(schedule, str):
        return None
    schedule = _CRON_ALIASES.get(schedule.strip().lower(), schedule.strip())
    fields = schedule.split()
    if len(fields) != 5:
        return None
    counts = [
        _cron_field_count(f, lo, hi)
        for f, (lo, hi) in zip(fields, _CRON_RANGES, strict=True)
    ]
    if any(c is None or c == 0 for c in counts):
        return None
    minute, hour, dom, month, dow = counts
    dom_restricted = fields[2] != "*"
    dow_restricted = fields[4] != "*"
    if dom_restricted and dow_restricted:
        p_day = 1 - (1 - dom / 31.0) * (1 - dow / 7.0)
    elif dom_restricted:
        p_day = dom / 31.0
    elif dow_restricted:
        p_day = dow / 7.0
    else:
        p_day = 1.0
    return minute * hour * p_day * (month / 12.0)


def _check_cronjob(F, before, after, label):
    if before.get("kind") != "CronJob":
        return
    b_suspend = get(before, "spec", "suspend", default=False)
    a_suspend = get(after, "spec", "suspend", default=False)
    if a_suspend is True and b_suspend is not True:
        F.add(
            "cronjob-suspended",
            "high",
            label,
            "%s spec.suspend: %s -> true" % (label, b_suspend),
            "A suspended CronJob silently stops running; for a billing, "
            "cleanup, or report job nobody notices until the missing "
            "output is noticed.",
            "Confirm the pause is intended and time-boxed, and alert on "
            "the job's expected output while it is suspended.",
        )
    b_sched = get(before, "spec", "schedule")
    a_sched = get(after, "spec", "schedule")
    if b_sched != a_sched and a_sched is not None:
        b_rate = _cron_runs_per_day(b_sched)
        a_rate = _cron_runs_per_day(a_sched)
        ev = "%s spec.schedule: %r -> %r" % (label, b_sched, a_sched)
        if b_rate and a_rate and a_rate >= 4 * b_rate:
            F.add(
                "cronjob-schedule-frequency",
                "high",
                label,
                ev,
                "Schedule runs about %.0fx as often (est. %.2g -> %.2g "
                "runs/day) against whatever the job touches: downstream "
                "load, cost, and duplicate-work risk scale with it."
                % (a_rate / b_rate, b_rate, a_rate),
                "Confirm the downstream can absorb the new run rate, or "
                "step the frequency up in stages.",
            )
        else:
            detail = ""
            if b_rate and a_rate:
                detail = " (est. %.2g -> %.2g runs/day)" % (b_rate, a_rate)
            F.add(
                "cronjob-schedule-changed",
                "medium",
                label,
                ev,
                "Schedule change moves when (and how often) the job runs"
                + detail
                + "; a slower cadence can starve whatever "
                "consumes its output, and a shifted one can collide "
                "with other batch windows.",
                "Check consumers' freshness expectations and neighbouring "
                "batch windows at the new schedule.",
            )
    # Absent concurrencyPolicy defaults to Allow.
    b_conc = get(before, "spec", "concurrencyPolicy", default="Allow")
    a_conc = get(after, "spec", "concurrencyPolicy", default="Allow")
    if a_conc == "Allow" and b_conc in ("Forbid", "Replace"):
        F.add(
            "cronjob-concurrency-allow",
            "medium",
            label,
            "%s spec.concurrencyPolicy: %s -> Allow" % (label, b_conc),
            "Overlapping runs of a job written assuming it never overlaps "
            "itself: double-processing, lock contention, or partial "
            "writes interleaving.",
            "Confirm the job is idempotent and safe to run concurrently, "
            "or keep Forbid/Replace.",
        )
    b_start = _int_field(before.get("spec") or {}, "startingDeadlineSeconds")
    a_start = _int_field(after.get("spec") or {}, "startingDeadlineSeconds")
    if b_start is not None and a_start is None:
        F.add(
            "cronjob-starting-deadline-removed",
            "medium",
            label,
            "%s spec.startingDeadlineSeconds: %d -> removed" % (label, b_start),
            "Without a starting deadline a missed run can start "
            "arbitrarily late, doing stale work long after its window "
            "(and colliding with the next scheduled run).",
            "Keep a starting deadline sized to how stale the work can "
            "be before it should be skipped instead.",
        )
    elif b_start and a_start and b_start >= 1 and a_start >= 4 * b_start:
        F.add(
            "cronjob-starting-deadline-blowup",
            "medium",
            label,
            "%s spec.startingDeadlineSeconds: %d -> %d" % (label, b_start, a_start),
            "A missed run may now start %dx later than before, doing "
            "stale work well outside its intended window." % (a_start // b_start),
            "Confirm work that old is still worth running, or keep "
            "the tighter deadline and alert on missed runs.",
        )
    # Unset means the Kubernetes defaults: 3 successful / 1 failed runs kept.
    for field_name, default in (
        ("successfulJobsHistoryLimit", 3),
        ("failedJobsHistoryLimit", 1),
    ):
        b_limit = _int_field(before.get("spec") or {}, field_name)
        a_limit = _int_field(after.get("spec") or {}, field_name)
        b_eff = default if b_limit is None else b_limit
        a_eff = default if a_limit is None else a_limit
        if a_eff == 0 and b_eff > 0:
            F.add(
                "cronjob-history-limit-zero",
                "medium",
                label,
                "%s spec.%s: %d -> 0" % (label, field_name, b_eff),
                "With the history limit at 0 every finished run (and its pod "
                "logs) is deleted immediately: a failing nightly job leaves "
                "nothing to debug.",
                "Keep at least a few runs, or ship the logs somewhere "
                "durable before they are deleted.",
            )
        elif b_eff > 0 and a_eff > 0 and b_eff >= 4 * a_eff:
            F.add(
                "cronjob-history-limit-cut",
                "medium",
                label,
                "%s spec.%s: %d -> %d" % (label, field_name, b_eff, a_eff),
                "Run history is cut %dx: fewer past runs (and their logs) "
                "remain to debug a failure." % (b_eff // a_eff),
                "Confirm the retained runs still cover a failure "
                "investigation, or keep the higher limit.",
            )
    b_tz = get(before, "spec", "timeZone")
    a_tz = get(after, "spec", "timeZone")
    b_tz_str = b_tz.strip() if isinstance(b_tz, str) else ""
    a_tz_str = a_tz.strip() if isinstance(a_tz, str) else ""
    if b_tz_str and a_tz_str != b_tz_str:
        F.add(
            "cronjob-timezone-change",
            "medium",
            label,
            "%s spec.timeZone: %s -> %s"
            % (
                label,
                b_tz_str,
                a_tz_str or "removed (falls back to kube-controller-manager timezone)",
            ),
            "Changing or removing spec.timeZone shifts when the schedule "
            "fires in wall-clock terms: a nightly job can silently move "
            "hours, land in peak traffic, or change behavior across DST "
            "transitions with no change to the cron expression itself.",
            "Verify the new wall-clock firing times (including DST "
            "transitions) against downstream batch windows and traffic "
            "peaks.",
        )


_FLOATING_REVISIONS = {
    "HEAD",
    "main",
    "master",
    "develop",
    "trunk",
    "latest",
    "default",
}


def _is_pinned_revision(rev):
    """True for a semver-like tag or a git SHA (short or full)."""
    if not isinstance(rev, str) or not rev:
        return False
    if rev in _FLOATING_REVISIONS:
        return False
    if re.fullmatch(r"[0-9a-f]{7,40}", rev):
        return True
    return bool(re.fullmatch(r"v?\d+\.\d+(\.\d+)?([-.+][0-9A-Za-z.-]+)?", rev))


def _argo_sources(res):
    out = []
    src = get(res, "spec", "source")
    if isinstance(src, dict):
        out.append(src)
    for src in get(res, "spec", "sources", default=[]) or []:
        if isinstance(src, dict):
            out.append(src)
    return out


def _check_argocd_application(F, before, after, label):
    if before.get("kind") != "Application":
        return
    api = before.get("apiVersion") or after.get("apiVersion") or ""
    if api and not str(api).startswith("argoproj.io/"):
        return
    b_auto = get(before, "spec", "syncPolicy", "automated")
    a_auto = get(after, "spec", "syncPolicy", "automated")
    b_auto = b_auto if isinstance(b_auto, dict) else None
    a_auto = a_auto if isinstance(a_auto, dict) else None
    if a_auto is not None and b_auto is None:
        F.add(
            "argocd-automated-sync-enabled",
            "medium",
            label,
            "%s spec.syncPolicy.automated added" % label,
            "A human-approved deploy becomes an automatic one: whatever "
            "lands on the tracked revision syncs without a person "
            "looking at it first.",
            "Confirm the tracked revision is protected and the team "
            "wants unattended syncs for this app.",
        )
    if (a_auto or {}).get("prune") is True and (b_auto or {}).get("prune") is not True:
        F.add(
            "argocd-prune-enabled",
            "critical",
            label,
            "%s spec.syncPolicy.automated.prune -> true" % label,
            "The next sync deletes resources Argo CD thinks are "
            "orphaned; after a path or chart change that can be a "
            "whole namespace's worth of 'orphans'.",
            "Diff the app first and confirm the prune set is exactly "
            "what you intend to delete; enable prune separately from "
            "other changes.",
        )
    if (a_auto or {}).get("selfHeal") is True and (b_auto or {}).get(
        "selfHeal"
    ) is not True:
        F.add(
            "argocd-selfheal-enabled",
            "medium",
            label,
            "%s spec.syncPolicy.automated.selfHeal -> true" % label,
            "Manual fixes made during an incident get reverted by the "
            "controller while you are making them.",
            "Make sure the on-call runbook says to disable auto-sync "
            "before hand-editing this app's resources.",
        )
    for field in ("server", "namespace", "name"):
        b_dest = get(before, "spec", "destination", field)
        a_dest = get(after, "spec", "destination", field)
        if b_dest is not None and a_dest is not None and b_dest != a_dest:
            F.add(
                "argocd-destination-change",
                "critical",
                label,
                "%s spec.destination.%s: %s -> %s" % (label, field, b_dest, a_dest),
                "Pointing an app at a different cluster or namespace is "
                "a migration wearing an edit's clothes: the old copy "
                "keeps running (or gets pruned) and the new one starts "
                "from whatever state it finds.",
                "Treat as a migration: plan data, traffic, and cleanup "
                "of the old destination explicitly.",
            )
    b_sources, a_sources = _argo_sources(before), _argo_sources(after)
    for b_src, a_src in zip(b_sources, a_sources, strict=False):
        b_rev, a_rev = b_src.get("targetRevision"), a_src.get("targetRevision")
        if (
            b_rev != a_rev
            and _is_pinned_revision(b_rev)
            and not _is_pinned_revision(a_rev)
        ):
            F.add(
                "argocd-target-revision-unpinned",
                "high",
                label,
                "%s targetRevision: %s -> %s" % (label, b_rev, a_rev),
                "Deploys stop being a named, reviewed version and become "
                "'whatever landed most recently' on a moving ref; "
                "rollback can no longer name what was running.",
                "Pin to a tag or SHA and bump it deliberately, or "
                "document why this app tracks a branch.",
            )
        for field in ("repoURL", "path"):
            b_val, a_val = b_src.get(field), a_src.get(field)
            if b_val is not None and a_val is not None and b_val != a_val:
                F.add(
                    "argocd-source-change",
                    "high",
                    label,
                    "%s source.%s: %s -> %s" % (label, field, b_val, a_val),
                    "A new source repo/path means a different set of "
                    "manifests; combined with prune, everything from the "
                    "old source becomes a deletion candidate.",
                    "Diff the rendered manifests from old and new source "
                    "before syncing.",
                )


def _job_spec(res):
    """(spec dict, field path prefix) for a Job or a CronJob's jobTemplate."""
    if res.get("kind") == "Job":
        return res.get("spec") or {}, "spec"
    if res.get("kind") == "CronJob":
        return (
            get(res, "spec", "jobTemplate", "spec", default={}) or {},
            "spec.jobTemplate.spec",
        )
    return None, None


def _int_field(spec, field, default=None):
    v = spec.get(field, default)
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def _check_job(F, before, after, label):
    bspec, path = _job_spec(before)
    aspec, _ = _job_spec(after)
    if bspec is None or aspec is None:
        return
    # parallelism defaults to 1 when unset.
    b_par = _int_field(bspec, "parallelism", 1)
    a_par = _int_field(aspec, "parallelism", 1)
    if b_par and a_par and b_par >= 1 and a_par >= 4 * b_par:
        F.add(
            "job-parallelism-blowup",
            "medium",
            label,
            "%s %s.parallelism: %d -> %d" % (label, path, b_par, a_par),
            "The job suddenly runs %dx as many pods at once against "
            "the same downstream: connection, rate-limit, and cost "
            "ceilings sized for the old fan-out are the first thing "
            "it hits." % (a_par // b_par),
            "Confirm downstream headroom at the new fan-out, or step "
            "parallelism up and watch downstream saturation.",
        )
    b_comp = _int_field(bspec, "completions")
    a_comp = _int_field(aspec, "completions")
    if b_comp and a_comp and b_comp >= 1 and a_comp >= 4 * b_comp:
        F.add(
            "job-completions-blowup",
            "medium",
            label,
            "%s %s.completions: %d -> %d" % (label, path, b_comp, a_comp),
            "Total work for the job grows %dx in one change; a "
            "backfill scoped for the old count now reprocesses far "
            "more than anyone reviewed." % (a_comp // b_comp),
            "Confirm the larger scope is intended and the downstream "
            "can absorb the full run, not just the first pods.",
        )
    # backoffLimit defaults to 6 when unset, so removing an explicit
    # small limit silently raises it.
    b_back = _int_field(bspec, "backoffLimit", 6)
    a_back = _int_field(aspec, "backoffLimit", 6)
    if (
        b_back is not None
        and a_back is not None
        and b_back >= 0
        and a_back >= max(3 * b_back, b_back + 3)
        and a_back > b_back
    ):
        removed = "backoffLimit" in bspec and "backoffLimit" not in aspec
        F.add(
            "job-backoff-limit-blowup",
            "medium",
            label,
            "%s %s.backoffLimit: %d -> %d%s"
            % (
                label,
                path,
                b_back,
                a_back,
                " (field removed; defaults to 6)" if removed else "",
            ),
            "A failing job now retries far longer before giving up, "
            "holding resources and re-hammering whatever it talks to "
            "for the whole retry window.",
            "Keep the retry budget deliberate: confirm the failure "
            "mode is transient enough to justify the extra attempts.",
        )
    b_dead = _int_field(bspec, "activeDeadlineSeconds")
    a_dead = _int_field(aspec, "activeDeadlineSeconds")
    if b_dead is not None and "activeDeadlineSeconds" not in aspec:
        F.add(
            "job-active-deadline-removed",
            "medium",
            label,
            "%s %s.activeDeadlineSeconds: %d -> removed" % (label, path, b_dead),
            "The kill switch for a hung job is gone: a stuck run now "
            "hangs until a human notices, holding its slot (and, "
            "under Forbid, blocking every later run).",
            "Keep a deadline, or name what else bounds a hung run "
            "and who gets paged when it trips.",
        )
    elif b_dead and a_dead and b_dead >= 1 and a_dead >= 4 * b_dead:
        F.add(
            "job-active-deadline-blowup",
            "medium",
            label,
            "%s %s.activeDeadlineSeconds: %d -> %d" % (label, path, b_dead, a_dead),
            "A hung or runaway job is allowed to run %dx longer "
            "before the deadline kills it." % (a_dead // b_dead),
            "Confirm the longer bound is for genuinely longer work, "
            "not to stop deadline kills from surfacing a hang.",
        )
    b_ttl = _int_field(bspec, "ttlSecondsAfterFinished")
    a_ttl = _int_field(aspec, "ttlSecondsAfterFinished")
    if (
        a_ttl is not None
        and a_ttl >= 0
        and (b_ttl is None or (b_ttl >= 1 and a_ttl * 4 <= b_ttl and a_ttl < b_ttl))
    ):
        F.add(
            "job-ttl-after-finished-cut",
            "medium",
            label,
            "%s %s.ttlSecondsAfterFinished: %s -> %d"
            % (label, path, "unset" if b_ttl is None else b_ttl, a_ttl),
            "Finished Jobs are now deleted far sooner, taking their "
            "logs and status with them before anyone debugs a failure.",
            "Keep the TTL long enough to debug a failed run, or ship "
            "job logs somewhere durable before shortening it.",
        )
    # completionMode defaults to NonIndexed when unset.
    b_cm_raw = bspec.get("completionMode")
    a_cm_raw = aspec.get("completionMode")
    b_cm = b_cm_raw or "NonIndexed"
    a_cm = a_cm_raw or "NonIndexed"
    if b_cm != a_cm and {b_cm, a_cm} == {"Indexed", "NonIndexed"}:
        F.add(
            "job-completion-mode-change",
            "medium",
            label,
            "%s %s.completionMode: %s -> %s"
            % (
                label,
                path,
                b_cm_raw or "unset (defaults to NonIndexed)",
                a_cm_raw or "unset (defaults to NonIndexed)",
            ),
            "Switching completionMode between Indexed and NonIndexed "
            "changes how completions are tracked; the field is immutable "
            "on an existing Job, so apply fails or recreates the Job "
            "and re-runs or loses in-flight work.",
            "Keep completionMode unchanged on an existing Job, or create "
            "a new Job/CronJob name to migrate completion tracking.",
        )
    # podFailurePolicy: dropping the policy, or a FailJob rule in it,
    # sends known-fatal pod failures back to plain backoffLimit retries.
    b_pfp = bspec.get("podFailurePolicy")
    a_pfp = aspec.get("podFailurePolicy")
    if isinstance(b_pfp, dict) and b_pfp:

        def _failjob_rules(policy):
            if not isinstance(policy, dict):
                return 0
            rules = policy.get("rules")
            if not isinstance(rules, list):
                return 0
            return sum(
                1 for r in rules if isinstance(r, dict) and r.get("action") == "FailJob"
            )

        b_fail = _failjob_rules(b_pfp)
        a_fail = _failjob_rules(a_pfp)
        if not isinstance(a_pfp, dict) or not a_pfp:
            F.add(
                "job-pod-failure-policy-weakened",
                "medium",
                label,
                "%s %s.podFailurePolicy: set -> removed" % (label, path),
                "Pods that fail for a known-fatal reason (bad image, "
                "OOM, fatal exit code) no longer fail the job fast; "
                "they retry until backoffLimit, burning time and "
                "masking the real failure.",
                "Keep podFailurePolicy, or name what else fails the "
                "job fast on a fatal pod failure.",
            )
        elif a_fail < b_fail:
            F.add(
                "job-pod-failure-policy-weakened",
                "medium",
                label,
                "%s %s.podFailurePolicy.rules: FailJob rules %d -> %d"
                % (label, path, b_fail, a_fail),
                "A FailJob rule was dropped: pods matching it now "
                "retry until backoffLimit instead of failing the job "
                "fast, burning time and masking the real failure.",
                "Keep the FailJob rule, or confirm those failures are "
                "genuinely transient enough to retry.",
            )
    # podReplacementPolicy defaults to TerminatingOrFailed when unset;
    # leaving Failed lets a replacement start while the old pod is
    # still terminating.
    b_prp = bspec.get("podReplacementPolicy")
    a_prp = aspec.get("podReplacementPolicy")
    if b_prp == "Failed" and a_prp in (None, "TerminatingOrFailed"):
        F.add(
            "job-pod-replacement-policy-weakened",
            "medium",
            label,
            "%s %s.podReplacementPolicy: Failed -> %s"
            % (
                label,
                path,
                a_prp or "removed (defaults to TerminatingOrFailed)",
            ),
            "A replacement pod now starts while the old one is still "
            "terminating; for indexed Jobs two pods can write the "
            "same shard or output at once.",
            "Keep podReplacementPolicy: Failed unless overlapping "
            "pods are safe for this job's writes.",
        )
    # manualSelector defaults to false when unset; turning it on makes the
    # Job controller stop managing the pod selector.
    b_ms = bspec.get("manualSelector")
    a_ms = aspec.get("manualSelector")
    if b_ms is not True and a_ms is True:
        F.add(
            "job-manual-selector-enabled",
            "medium",
            label,
            "%s %s.manualSelector: %s -> true"
            % (
                label,
                path,
                "false" if b_ms is False else "unset (defaults to false)",
            ),
            "The Job controller stops managing the pod selector: pods "
            "that do not match the hand-written selector are not counted "
            "toward completions, so the job can hang or over-run while "
            "looking correctly configured.",
            "Keep manualSelector false unless you are explicitly managing "
            "the Job selector and matching pod template labels by hand.",
        )
    # successPolicy: dropping the policy, or rules in it, makes an
    # indexed Job wait for every index instead of succeeding early.
    b_sp = bspec.get("successPolicy")
    a_sp = aspec.get("successPolicy")
    if isinstance(b_sp, dict) and b_sp:

        def _success_rules(policy):
            if not isinstance(policy, dict):
                return 0
            rules_list = policy.get("rules")
            return len(rules_list) if isinstance(rules_list, list) else 0

        b_rules = _success_rules(b_sp)
        a_rules = _success_rules(a_sp)
        if not isinstance(a_sp, dict) or not a_sp:
            F.add(
                "job-success-policy-weakened",
                "medium",
                label,
                "%s %s.successPolicy: set -> removed" % (label, path),
                "An indexed Job that used to succeed early on a subset "
                "of indexes now waits for every index, so one slow or "
                "stuck index holds the whole job open.",
                "Keep successPolicy, or confirm every index must "
                "succeed before the job counts as done.",
            )
        elif a_rules < b_rules:
            F.add(
                "job-success-policy-weakened",
                "medium",
                label,
                "%s %s.successPolicy.rules: %d -> %d" % (label, path, b_rules, a_rules),
                "A successPolicy rule was dropped: indexes that used "
                "to satisfy the job early no longer do, so one slow "
                "or stuck index can hold the whole job open.",
                "Keep the successPolicy rule, or confirm the stricter "
                "completion bar is intended.",
            )
    # suspend defaults to false when unset; suspending a Job deletes
    # its active pods and starts no new ones.
    b_susp = bspec.get("suspend")
    a_susp = aspec.get("suspend")
    if b_susp is not True and a_susp is True:
        F.add(
            "job-suspended",
            "medium",
            label,
            "%s %s.suspend: %s -> true"
            % (
                label,
                path,
                "false" if b_susp is False else "unset (defaults to false)",
            ),
            "The Job is suspended: active pods are deleted and no "
            "new pods start, so the work silently stops while the "
            "manifest looks deployed.",
            "Unsuspend the Job, or name who resumes it and when "
            "if the pause is deliberate.",
        )
    # Indexed-Job failure limits: raising either, or removing it
    # (falls back to the overall backoffLimit), lets a broken shard
    # burn compute far longer before the Job is marked failed.
    for field in ("backoffLimitPerIndex", "maxFailedIndexes"):
        b_val = _int_field(bspec, field)
        a_val = _int_field(aspec, field)
        if b_val is None:
            continue
        if field not in aspec:
            F.add(
                "job-index-failure-limit-raised",
                "medium",
                label,
                "%s %s.%s: %d -> removed" % (label, path, field, b_val),
                "The per-index failure limit is gone, so failing "
                "indexes fall back to the overall backoffLimit: a "
                "broken shard retries far longer and the failure "
                "signal arrives late.",
                "Keep the indexed failure limit, or confirm the "
                "overall backoffLimit is the intended bound.",
            )
        elif a_val is not None and (
            (b_val >= 1 and a_val >= 4 * b_val) or (b_val == 0 and a_val > 0)
        ):
            F.add(
                "job-index-failure-limit-raised",
                "medium",
                label,
                "%s %s.%s: %d -> %d" % (label, path, field, b_val, a_val),
                "Failing indexes now retry far longer, or far more "
                "indexes may fail, before the Job is marked failed: "
                "a broken shard burns compute and delays the "
                "failure signal.",
                "Keep the indexed failure limit deliberate: confirm "
                "the failures are transient enough to justify it.",
            )


def _check_service_account(F, before, after, label):
    # ServiceAccount resource: automount defaults to true when unset, so
    # false -> true and false -> removed both re-enable token mounting.
    if before.get("kind") == "ServiceAccount":
        b_auto = before.get("automountServiceAccountToken")
        a_auto = after.get("automountServiceAccountToken")
        if b_auto is False and a_auto is not False:
            F.add(
                "automount-token-enabled",
                "medium",
                label,
                "%s automountServiceAccountToken: false -> %s"
                % (label, "true" if a_auto is True else "removed (defaults to true)"),
                "Every pod using this account now carries a mounted "
                "API token; a compromised container inherits whatever "
                "the account can do, whether the workload needs the "
                "API or not.",
                "Keep automount off unless the workload calls the "
                "Kubernetes API; if it does, scope the account's RBAC "
                "to exactly those calls.",
            )
        b_pull = {
            e.get("name")
            for e in before.get("imagePullSecrets") or []
            if isinstance(e, dict) and e.get("name")
        }
        a_pull = {
            e.get("name")
            for e in after.get("imagePullSecrets") or []
            if isinstance(e, dict) and e.get("name")
        }
        for name in sorted(b_pull - a_pull):
            F.add(
                "serviceaccount-pull-secret-removed",
                "medium",
                label,
                "%s imagePullSecrets entry %r removed" % (label, name),
                "Pods using this account pull private images with "
                "these credentials; dropping the entry means the next "
                "rollout or reschedule hits ImagePullBackOff on every "
                "private image, with no error at apply time.",
                "Keep the pull secret on the account, or confirm every "
                "pod using it carries its own imagePullSecrets entry.",
            )
        b_secrets = {
            e.get("name")
            for e in before.get("secrets") or []
            if isinstance(e, dict) and e.get("name")
        }
        a_secrets = {
            e.get("name")
            for e in after.get("secrets") or []
            if isinstance(e, dict) and e.get("name")
        }
        if b_secrets - a_secrets:
            F.add(
                "serviceaccount-secret-removed",
                "medium",
                label,
                "%s secrets entries removed: %s"
                % (label, sorted(b_secrets - a_secrets)),
                "Pods using this account lose the mounted "
                "token/credential secret at the next rollout or "
                "reschedule, with no error at apply time.",
                "Keep the secret on the account, or confirm no pod "
                "using it still mounts or reads it.",
            )
        return
    # Pod spec wins over the ServiceAccount setting. Removing an
    # explicit false falls back to the account's setting (true unless
    # the account disables it), which this pair cannot see.
    bps, aps = pod_spec(before), pod_spec(after)
    if not bps and not aps:
        return
    b_auto = bps.get("automountServiceAccountToken")
    a_auto = aps.get("automountServiceAccountToken")
    if b_auto is False and a_auto is not False:
        F.add(
            "automount-token-enabled",
            "medium",
            label,
            "%s automountServiceAccountToken: false -> %s"
            % (
                label,
                "true"
                if a_auto is True
                else "removed (inherits ServiceAccount setting)",
            ),
            "Pods now carry a mounted API token unless the "
            "ServiceAccount disables it; a compromised container "
            "inherits the account's permissions.",
            "Keep automountServiceAccountToken: false unless the "
            "workload calls the Kubernetes API.",
        )


def _flatten(obj, prefix="", out=None):
    out = {} if out is None else out
    if isinstance(obj, dict):
        for k, v in obj.items():
            _flatten(v, "%s.%s" % (prefix, k) if prefix else str(k), out)
    else:
        out[prefix] = obj
    return out


def _check_resource_quota(F, before, after, label):
    if before.get("kind") != "ResourceQuota":
        return
    # Dropping scopeSelector widens the quota from the scoped slice
    # (e.g. one PriorityClass) to every pod in the namespace, so
    # workloads it never governed can be refused at admission.
    bsel = get(before, "spec", "scopeSelector", default=None)
    asel = get(after, "spec", "scopeSelector", default=None)

    def _sel_nonempty(sel):
        return isinstance(sel, dict) and bool(
            sel.get("matchExpressions") or sel.get("matchLabels")
        )

    def _sel_norm(sel):
        if not isinstance(sel, dict):
            return {}
        return {k: v for k, v in sel.items() if v}

    if _sel_nonempty(bsel) and not _sel_nonempty(asel):
        F.add(
            "resourcequota-scope-widened",
            "medium",
            label,
            "%s spec.scopeSelector: %s -> removed" % (label, bsel),
            "The quota now governs every pod in the namespace, not "
            "just the scoped slice: workloads it never applied to "
            "can suddenly be refused at admission and sit Pending.",
            "Keep the scopeSelector, or confirm the hard limits fit "
            "the whole namespace before widening the scope.",
        )
    elif (
        _sel_nonempty(bsel)
        and _sel_nonempty(asel)
        and _sel_norm(bsel) != _sel_norm(asel)
    ):
        F.add(
            "resourcequota-scope-changed",
            "medium",
            label,
            "%s spec.scopeSelector: %s -> %s" % (label, bsel, asel),
            "The quota moves wholesale from one scoped slice to another: "
            "the old slice becomes unbounded while workloads in the new "
            "slice are suddenly governed and can be refused at admission.",
            "Keep the scopeSelector, or add a separate quota for the new "
            "slice before retargeting the existing one.",
        )
    elif not _sel_nonempty(bsel) and _sel_nonempty(asel):
        # The mirror image: a newly added selector narrows what the
        # quota counts, so pods outside the slice stop counting
        # against hard limits sized for the whole namespace.
        F.add(
            "resourcequota-scope-added",
            "medium",
            label,
            "%s spec.scopeSelector: unset -> %s (new selector)" % (label, asel),
            "The quota now counts only pods inside the new selector: "
            "pods outside that slice stop counting against the hard "
            "limits, so the namespace can overshoot the bound the "
            "quota was sized for while it applies cleanly.",
            "Confirm the hard limits were sized for the scoped slice "
            "only, or keep the quota unscoped.",
        )
    # spec.scopes is the older narrowing mechanism: dropping a scope
    # widens the quota to pods outside that slice the same way.
    bscopes = get(before, "spec", "scopes", default=None)
    ascopes = get(after, "spec", "scopes", default=None)
    if isinstance(bscopes, list) and bscopes:
        kept = ascopes if isinstance(ascopes, list) else []
        dropped = [scope for scope in bscopes if scope not in kept]
        if dropped:
            F.add(
                "resourcequota-scopes-widened",
                "medium",
                label,
                "%s spec.scopes: dropped %s (was %s)"
                % (label, ", ".join(str(scope) for scope in dropped), bscopes),
                "The quota now governs pods outside the dropped "
                "scope(s), not just that slice: workloads it never "
                "applied to can suddenly be refused at admission "
                "and sit Pending.",
                "Keep the scopes, or confirm the hard limits fit "
                "the whole namespace before widening the scope.",
            )
        added = (
            [scope for scope in ascopes if scope not in bscopes]
            if isinstance(ascopes, list)
            else []
        )
        if added:
            F.add(
                "resourcequota-scopes-narrowed",
                "medium",
                label,
                "%s spec.scopes: added %s (now %s)"
                % (
                    label,
                    ", ".join(str(scope) for scope in added),
                    ascopes,
                ),
                "Each added scope narrows what the quota counts: pods "
                "outside the narrower slice stop counting against the "
                "hard limits, so the namespace can overshoot the bound "
                "the quota was sized for while it applies cleanly.",
                "Confirm the hard limits were sized for the narrower "
                "slice only, or keep the existing scopes.",
            )
    elif not bscopes and isinstance(ascopes, list) and ascopes:
        # The mirror image: a newly added scope narrows what the
        # quota counts, so pods outside the slice stop counting
        # against hard limits sized for the whole namespace.
        F.add(
            "resourcequota-scopes-added",
            "medium",
            label,
            "%s spec.scopes: unset -> %s (new scope)"
            % (label, ", ".join(str(scope) for scope in ascopes)),
            "The quota now counts only pods inside the new scope(s): "
            "pods outside that slice stop counting against the hard "
            "limits, so the namespace can overshoot the bound the "
            "quota was sized for while it applies cleanly.",
            "Confirm the hard limits were sized for the scoped slice "
            "only, or keep the quota unscoped.",
        )
    bhard = get(before, "spec", "hard", default={}) or {}
    ahard = get(after, "spec", "hard", default={}) or {}
    if not isinstance(bhard, dict) or not isinstance(ahard, dict):
        return
    for key in sorted(set(bhard) - set(ahard)):
        F.add(
            "resourcequota-hard-removed",
            "high",
            label,
            "%s spec.hard.%s: %s -> removed" % (label, key, bhard[key]),
            "The namespace is now unbounded for %s: one runaway "
            "workload can consume the cluster before anything stops "
            "it, and neighbours pay for it." % key,
            "Keep a hard bound on %s; raise it deliberately instead "
            "of deleting it." % key,
        )
    for key in sorted(set(bhard) & set(ahard)):
        bv, av = _quantity(bhard[key]), _quantity(ahard[key])
        if bv and av and bv > 0 and av >= 4 * bv:
            F.add(
                "resourcequota-hard-blowup",
                "medium",
                label,
                "%s spec.hard.%s: %s -> %s (%.1fx)"
                % (label, key, bhard[key], ahard[key], av / bv),
                "The namespace ceiling for %s jumps at least 4x in "
                "one change: cost and downstream load envelopes sized "
                "for the old bound no longer hold." % key,
                "Confirm cluster capacity and budget at the new "
                "ceiling, or raise it in steps.",
            )
        # A cut is the mirror image: usage is not in the manifests, so
        # judge by ratio. Workloads already above the new bound keep
        # running, but replacements and new pods are refused and sit
        # Pending, with nothing failing at apply time.
        elif bv and bv > 0 and av is not None and 0 <= av <= bv / 4:
            F.add(
                "resourcequota-hard-cut",
                "medium",
                label,
                "%s spec.hard.%s: %s -> %s (%s)"
                % (
                    label,
                    key,
                    bhard[key],
                    ahard[key],
                    "cut to zero" if av == 0 else "%.1fx lower" % (bv / av),
                ),
                "The namespace ceiling for %s drops at least 4x in one "
                "change: if current usage is above the new bound, "
                "rollouts, restarts and scale-ups are refused and new "
                "pods stay Pending, with no error when this is applied." % key,
                "Check current usage first (kubectl describe "
                "resourcequota) and cut in steps that stay above it.",
            )
    for key in sorted(set(ahard) - set(bhard)):
        F.add(
            "resourcequota-hard-added",
            "medium",
            label,
            "%s spec.hard.%s: unset -> %s (new bound)" % (label, key, ahard[key]),
            "The namespace now enforces a hard bound on %s where none "
            "existed: if current usage is already above it, rollouts, "
            "restarts and scale-ups are refused and new pods stay "
            "Pending, with no error when this is applied." % key,
            "Check current %s usage first (kubectl describe "
            "resourcequota) and start above it before tightening." % key,
        )


def _check_limit_range(F, before, after, label):
    if before.get("kind") != "LimitRange":
        return

    def entries(doc):
        out = {}
        for entry in get(doc, "spec", "limits", default=[]) or []:
            if isinstance(entry, dict) and entry.get("type"):
                out[entry["type"]] = entry
        return out

    bent, aent = entries(before), entries(after)
    for etype in sorted(set(bent) - set(aent)):
        F.add(
            "limitrange-entry-removed",
            "high",
            label,
            "%s spec.limits entry type=%s removed" % (label, etype),
            "New %s objects in the namespace get no default requests/"
            "limits and no ceiling: one container can claim a whole "
            "node, and quota accounting loses its assumptions." % etype,
            "Keep the %s entry; tune its values instead of deleting "
            "the guardrail." % etype,
        )
    # Mirror image: a wholly new entry type starts governing objects
    # that were previously unbounded, so admission can reject them at
    # their next create or rollout while this applies cleanly. A
    # wholly new LimitRange (no before entries) stays clean.
    if bent:
        for etype in sorted(set(aent) - set(bent)):
            F.add(
                "limitrange-entry-added",
                "medium",
                label,
                "%s spec.limits entry type=%s added" % (label, etype),
                "New %s objects in the namespace are now governed by "
                "this entry where none applied before: admission "
                "rejects objects above its ceiling at their next "
                "create or rollout, while the LimitRange itself "
                "applies cleanly." % etype,
                "Check current %s usage in the namespace against the "
                "new entry first, or start with a higher bound and "
                "tighten in steps." % etype,
            )
    for etype in sorted(set(bent) & set(aent)):
        bentry, aentry = bent[etype], aent[etype]
        bmax = bentry.get("max") or {}
        amax = aentry.get("max") or {}
        if isinstance(bmax, dict) and isinstance(amax, dict):
            for key in sorted(set(bmax) - set(amax)):
                F.add(
                    "limitrange-max-removed",
                    "high",
                    label,
                    "%s spec.limits[type=%s].max.%s: %s -> removed"
                    % (label, etype, key, bmax[key]),
                    "The per-%s ceiling for %s disappears: a single "
                    "object can now request far more than the namespace "
                    "was sized for." % (etype, key),
                    "Keep a max ceiling on %s; raise it deliberately "
                    "instead of deleting it." % key,
                )
            for key in sorted(set(bmax) & set(amax)):
                bv, av = _quantity(bmax[key]), _quantity(amax[key])
                if bv and av and bv > 0 and av >= 4 * bv:
                    F.add(
                        "limitrange-max-blowup",
                        "medium",
                        label,
                        "%s spec.limits[type=%s].max.%s: %s -> %s (%.1fx)"
                        % (label, etype, key, bmax[key], amax[key], av / bv),
                        "The per-%s ceiling for %s jumps at least 4x in "
                        "one change: node capacity and quota envelopes "
                        "sized for the old ceiling no longer hold." % (etype, key),
                        "Confirm node capacity at the new ceiling, or "
                        "raise it in steps.",
                    )
                elif bv and bv > 0 and av is not None and 0 <= av <= bv / 4:
                    F.add(
                        "limitrange-max-cut",
                        "medium",
                        label,
                        "%s spec.limits[type=%s].max.%s: %s -> %s (%s)"
                        % (
                            label,
                            etype,
                            key,
                            bmax[key],
                            amax[key],
                            "cut to zero" if av == 0 else "%.1fx lower" % (bv / av),
                        ),
                        "The per-%s ceiling for %s drops at least 4x in "
                        "one change: admission rejects workloads requesting "
                        "above the new ceiling at their next rollout or "
                        "restart, while the LimitRange itself applies "
                        "cleanly." % (etype.lower(), key),
                        "Check current %s requests and limits in the "
                        "namespace against the new ceiling first, or cut "
                        "it in steps." % key,
                    )
            for key in sorted(set(amax) - set(bmax)):
                F.add(
                    "limitrange-max-added",
                    "medium",
                    label,
                    "%s spec.limits[type=%s].max.%s: unset -> %s (new ceiling)"
                    % (label, etype, key, amax[key]),
                    "Admission now enforces a per-%s %s ceiling where "
                    "none existed: workloads requesting above it are "
                    "rejected at their next rollout or restart, while "
                    "the LimitRange itself applies cleanly." % (etype.lower(), key),
                    "Check current %s requests and limits in the "
                    "namespace against the new ceiling first, or start "
                    "with a higher bound and tighten in steps." % key,
                )
        # A raised (or new) floor is enforced at admission: every
        # container requesting less than it is rejected at its next
        # rollout or restart, while the LimitRange itself applies cleanly.
        bmin = bentry.get("min") or {}
        amin = aentry.get("min") or {}
        if isinstance(bmin, dict) and isinstance(amin, dict):
            for key in sorted(set(bmin) - set(amin)):
                F.add(
                    "limitrange-min-removed",
                    "medium",
                    label,
                    "%s spec.limits[type=%s].min.%s: %s -> removed"
                    % (label, etype, key, bmin[key]),
                    "The per-%s %s floor disappears: containers can now "
                    "request arbitrarily little, so scheduling packs "
                    "pods onto nodes the namespace was not sized for "
                    "and tiny requests evade the quota math the floor "
                    "enforced." % (etype.lower(), key),
                    "Keep a min floor on %s; lower it deliberately "
                    "instead of deleting it." % key,
                )
            for key in sorted(amin):
                av = _quantity(amin[key])
                if key not in bmin:
                    if av:
                        change = "unset -> %s (new floor)" % amin[key]
                    else:
                        continue
                else:
                    bv = _quantity(bmin[key])
                    if not (bv and av and bv > 0 and av >= 4 * bv):
                        continue
                    change = "%s -> %s (%.1fx)" % (bmin[key], amin[key], av / bv)
                F.add(
                    "limitrange-min-raised",
                    "medium",
                    label,
                    "%s spec.limits[type=%s].min.%s: %s" % (label, etype, key, change),
                    "Admission now rejects every %s requesting less "
                    "than the new %s floor: workloads below it fail at "
                    "their next rollout or restart, not when this "
                    "LimitRange is applied." % (etype.lower(), key),
                    "Check current %s requests in the namespace against "
                    "the new floor and raise them first, or raise the "
                    "floor in steps." % key,
                )
            for key in sorted(set(bmin) & set(amin)):
                bv, av = _quantity(bmin[key]), _quantity(amin[key])
                if bv and bv > 0 and av is not None and 0 <= av <= bv / 4:
                    F.add(
                        "limitrange-min-cut",
                        "medium",
                        label,
                        "%s spec.limits[type=%s].min.%s: %s -> %s (%s)"
                        % (
                            label,
                            etype,
                            key,
                            bmin[key],
                            amin[key],
                            "cut to zero" if av == 0 else "%.1fx lower" % (bv / av),
                        ),
                        "The per-%s %s floor drops at least 4x in one "
                        "change: containers can now request far less "
                        "than the namespace was sized for, so "
                        "scheduling packs pods onto nodes and tiny "
                        "requests evade the quota math the old floor "
                        "enforced, with no error at apply time." % (etype.lower(), key),
                        "Keep the min floor, or lower it in steps "
                        "after confirming scheduling density and "
                        "quota math still hold at the new floor.",
                    )
        # maxLimitRequestRatio caps how far a limit may exceed its
        # request; loosening it lets workloads reserve little and
        # burst far past the envelope the namespace was sized for.
        bratio = bentry.get("maxLimitRequestRatio") or {}
        aratio = aentry.get("maxLimitRequestRatio") or {}
        if isinstance(bratio, dict) and isinstance(aratio, dict):
            for key in sorted(bratio):
                if key not in aratio:
                    F.add(
                        "limitrange-ratio-raised",
                        "medium",
                        label,
                        "%s spec.limits[type=%s].maxLimitRequestRatio.%s: %s -> removed"
                        % (label, etype, key, bratio[key]),
                        "Containers may now burst far past their %s "
                        "request relative to what they reserve: scheduling "
                        "and quota envelopes sized for the old ratio no "
                        "longer bound the burst." % key,
                        "Keep the ratio, or raise requests so the burst "
                        "envelope stays deliberate.",
                    )
                    continue
                bv, av = _quantity(bratio[key]), _quantity(aratio[key])
                if bv and av and bv > 0 and av >= 4 * bv:
                    F.add(
                        "limitrange-ratio-raised",
                        "medium",
                        label,
                        "%s spec.limits[type=%s].maxLimitRequestRatio.%s: %s -> %s (%.1fx)"
                        % (label, etype, key, bratio[key], aratio[key], av / bv),
                        "Containers may now burst far past their %s "
                        "request relative to what they reserve: scheduling "
                        "and quota envelopes sized for the old ratio no "
                        "longer bound the burst." % key,
                        "Keep the ratio, or raise requests so the burst "
                        "envelope stays deliberate.",
                    )
                elif bv and bv > 0 and av is not None and 0 <= av <= bv / 4:
                    F.add(
                        "limitrange-ratio-cut",
                        "medium",
                        label,
                        "%s spec.limits[type=%s].maxLimitRequestRatio.%s: %s -> %s (%s)"
                        % (
                            label,
                            etype,
                            key,
                            bratio[key],
                            aratio[key],
                            "cut to zero" if av == 0 else "%.1fx lower" % (bv / av),
                        ),
                        "Admission now rejects every %s whose %s limit "
                        "exceeds its request by more than the new, much "
                        "tighter ratio: workloads that were valid under "
                        "the old ratio fail at their next rollout or "
                        "restart, while the LimitRange itself applies "
                        "cleanly." % (etype.lower(), key),
                        "Check current %s limit/request ratios in the "
                        "namespace against the new bound first, or cut "
                        "it in steps." % key,
                    )
            for key in sorted(set(aratio) - set(bratio)):
                F.add(
                    "limitrange-ratio-added",
                    "medium",
                    label,
                    "%s spec.limits[type=%s].maxLimitRequestRatio.%s: "
                    "unset -> %s (new ratio)" % (label, etype, key, aratio[key]),
                    "Admission now enforces a %s limit/request ratio cap "
                    "where none existed: any %s whose %s limit exceeds "
                    "%s times its request is rejected at its next rollout "
                    "or restart, while the LimitRange itself applies cleanly."
                    % (key, etype.lower(), key, aratio[key]),
                    "Check current %s limit/request ratios in the "
                    "namespace against %s first, or start with a looser "
                    "cap and tighten in steps." % (key, aratio[key]),
                )
        for field in ("default", "defaultRequest"):
            bfield = bentry.get(field) or {}
            afield = aentry.get(field) or {}
            if not isinstance(bfield, dict) or not isinstance(afield, dict):
                continue
            # Defaults are stamped onto every container that omits
            # resources, so a large raise inflates scheduling,
            # quota and eviction math namespace-wide at next rollout.
            for key in sorted(set(bfield) & set(afield)):
                bv, av = _quantity(bfield[key]), _quantity(afield[key])
                if bv and av and bv > 0 and av >= 4 * bv:
                    F.add(
                        "limitrange-default-raised",
                        "medium",
                        label,
                        "%s spec.limits[type=%s].%s.%s: %s -> %s (%.1fx)"
                        % (label, etype, field, key, bfield[key], afield[key], av / bv),
                        "Every %s that omits %s now gets a default at "
                        "least 4x larger: scheduling, quota and "
                        "eviction math change namespace-wide, and pods "
                        "can be pushed over quota at their next "
                        "rollout." % (etype.lower(), key),
                        "Check current usage and quota headroom "
                        "first, or raise the default in steps.",
                    )
                elif bv and bv > 0 and av is not None and 0 <= av <= bv / 4:
                    F.add(
                        "limitrange-default-cut",
                        "medium",
                        label,
                        "%s spec.limits[type=%s].%s.%s: %s -> %s (%s)"
                        % (
                            label,
                            etype,
                            field,
                            key,
                            bfield[key],
                            afield[key],
                            "cut to zero" if av == 0 else "%.1fx lower" % (bv / av),
                        ),
                        "Every %s that omits %s now silently gets a "
                        "default at least 4x smaller: containers sized "
                        "by the old default can be throttled or "
                        "OOMKilled after their next rollout, with no "
                        "error when this LimitRange is applied." % (etype.lower(), key),
                        "Check which workloads rely on the %s default "
                        "and set explicit resources on them first, or "
                        "cut the default in steps." % key,
                    )
            for key in sorted(set(afield) - set(bfield)):
                F.add(
                    "limitrange-default-added",
                    "medium",
                    label,
                    "%s spec.limits[type=%s].%s.%s: unset -> %s (new default)"
                    % (label, etype, field, key, afield[key]),
                    "Every %s that omits %s now gets a stamped %s where "
                    "none existed: scheduling, quota, and eviction math "
                    "inflate namespace-wide and pods can be pushed over "
                    "quota at their next rollout, while the LimitRange "
                    "itself applies cleanly." % (etype.lower(), key, field),
                    "Check current %s requests, limits, and namespace quota "
                    "headroom first, or set explicit resources on existing "
                    "workloads." % key,
                )
            for key in sorted(set(bfield) - set(afield)):
                F.add(
                    "limitrange-default-removed",
                    "medium",
                    label,
                    "%s spec.limits[type=%s].%s.%s: %s -> removed"
                    % (label, etype, field, key, bfield[key]),
                    "Containers that omit %s silently lose their "
                    "default: scheduling, quota, and eviction math "
                    "change for every pod that relied on it." % key,
                    "Keep the %s default, or set explicit resources on "
                    "every workload that relied on it first." % field,
                )


def _check_app_config(F, before, after, label):
    if after.get("kind") != "AppConfig":
        return
    b = _flatten(before.get("data") or {})
    a = _flatten(after.get("data") or {})
    for key in sorted(set(b) & set(a)):
        leaf = key.rsplit(".", 1)[-1].lower()
        bv, av = b[key], a[key]
        if (
            "retr" in leaf
            and isinstance(bv, (int, float))
            and isinstance(av, (int, float))
            and av >= 3
            and av > bv
        ):
            sev = "high" if av >= 2 * bv or av >= 5 else "medium"
            F.add(
                "retry-amplification",
                sev,
                label,
                "%s %s: %s -> %s retries" % (label, key, bv, av),
                "More retries against a struggling dependency multiply "
                "its load exactly when it can least afford it (retry storm).",
                "Cap retries, keep exponential backoff with jitter, and "
                "budget retries as a fraction of requests.",
            )
        if (
            "timeout" in leaf
            and isinstance(bv, (int, float))
            and isinstance(av, (int, float))
            and bv > 0
            and av >= 3 * bv
        ):
            F.add(
                "timeout-blowup",
                "high" if av >= 10 * bv else "medium",
                label,
                "%s %s: %s -> %s" % (label, key, bv, av),
                "A much longer timeout holds threads/connections hostage "
                "and delays failure detection and failover.",
                "Keep timeouts inside the caller's deadline budget.",
            )
        if "circuit_breaker" in leaf and bv is True and av is False:
            F.add(
                "circuit-breaker-disabled",
                "high",
                label,
                "%s %s: true -> false" % (label, key),
                "Disabling the breaker removes the mechanism that stops "
                "hammering a failing dependency.",
                "Keep the breaker on; tune its thresholds instead.",
            )
        if (
            "backoff" in leaf
            and isinstance(bv, str)
            and isinstance(av, str)
            and "exponential" in bv
            and "exponential" not in av
        ):
            F.add(
                "retry-backoff-removed",
                "high",
                label,
                "%s %s: %s -> %s" % (label, key, bv, av),
                "Retries without exponential backoff synchronise into "
                "thundering herds.",
                "Restore exponential backoff with jitter.",
            )
        numeric = (
            isinstance(bv, (int, float))
            and not isinstance(bv, bool)
            and isinstance(av, (int, float))
            and not isinstance(av, bool)
        )
        if numeric and bv > 0 and ("pool" in leaf or "max_connections" in leaf):
            if av >= 3 * bv:
                F.add(
                    "connection-pool-blowup",
                    "high" if av >= 5 * bv else "medium",
                    label,
                    "%s %s: %s -> %s" % (label, key, bv, av),
                    "A much larger pool per replica multiplies total "
                    "connections against the downstream (replicas x pool "
                    "is the real number); databases fail by connection "
                    "exhaustion long before CPU.",
                    "Size replicas x pool against the downstream's "
                    "connection budget before raising either.",
                )
            elif 0 < av * 3 <= bv:
                F.add(
                    "connection-pool-starvation",
                    "medium",
                    label,
                    "%s %s: %s -> %s" % (label, key, bv, av),
                    "Cutting the pool to a third or less queues requests "
                    "inside the process, where the queueing is invisible "
                    "to load-balancer and HPA signals.",
                    "Confirm peak concurrency fits the smaller pool, or "
                    "shed load explicitly instead.",
                )
        if numeric and bv > 0 and any(t in leaf for t in ("queue", "backlog")):
            if av >= 3 * bv:
                F.add(
                    "queue-depth-blowup",
                    "high" if av >= 10 * bv else "medium",
                    label,
                    "%s %s: %s -> %s" % (label, key, bv, av),
                    "A much deeper queue converts overload from fast, "
                    "visible rejection into silent latency and memory "
                    "growth; queued work is often stale by the time it "
                    "runs, and retries pile onto it.",
                    "Keep queues shallow and shed or reject early; "
                    "alert on queue age, not just depth.",
                )
            elif av * 4 <= bv:
                F.add(
                    "queue-capacity-cut",
                    "medium",
                    label,
                    "%s %s: %s -> %s" % (label, key, bv, av),
                    "Cutting queue capacity to a quarter or less sheds "
                    "work that previously waited; producers that assumed "
                    "buffering now see errors at peak.",
                    "Check producers handle rejection, or stage the cut.",
                )
        if (
            numeric
            and bv > 0
            and any(
                t in leaf
                for t in (
                    "concurrency",
                    "max_workers",
                    "worker_threads",
                    "max_in_flight",
                    "max_inflight",
                )
            )
        ):
            if av >= 3 * bv:
                F.add(
                    "concurrency-blowup",
                    "high" if av >= 5 * bv else "medium",
                    label,
                    "%s %s: %s -> %s" % (label, key, bv, av),
                    "Tripling in-flight concurrency triples instantaneous "
                    "load on every downstream and removes the backpressure "
                    "that was protecting them.",
                    "Raise concurrency in steps while watching downstream "
                    "saturation, not just local throughput.",
                )
            elif 0 < av * 3 <= bv:
                F.add(
                    "concurrency-cut",
                    "medium",
                    label,
                    "%s %s: %s -> %s" % (label, key, bv, av),
                    "Cutting concurrency to a third or less caps "
                    "throughput regardless of replica count and can "
                    "starve latency-sensitive paths sharing the pool.",
                    "Verify peak demand fits, or split pools by priority.",
                )
        if numeric and "rate_limit" in leaf and bv > 0:
            if av == 0:
                F.add(
                    "rate-limit-removed",
                    "high",
                    label,
                    "%s %s: %s -> 0 (unlimited)" % (label, key, bv),
                    "Zero usually means no limit: the protection against "
                    "a retrying or abusive caller disappears entirely.",
                    "Keep a finite limit; raise it deliberately instead.",
                )
            elif av >= 3 * bv:
                F.add(
                    "rate-limit-blowup",
                    "medium",
                    label,
                    "%s %s: %s -> %s" % (label, key, bv, av),
                    "Tripling an admitted rate triples worst-case load "
                    "the downstream must absorb from this caller.",
                    "Confirm the downstream budget covers the new rate "
                    "times replica count.",
                )
        key_l = key.lower()
        if (
            numeric
            and bv > 0
            and "ttl" in leaf
            and (
                "cache" in key_l
                or leaf
                in ("ttl", "ttl_seconds", "ttl_ms", "cache_ttl", "cache_ttl_seconds")
            )
        ):
            if av == 0 or av * 4 <= bv:
                F.add(
                    "cache-ttl-cut",
                    "high" if av == 0 or av * 10 <= bv else "medium",
                    label,
                    "%s %s: %s -> %s" % (label, key, bv, av),
                    "Cutting cache TTL to a quarter or less (or zero) "
                    "sends the traffic the cache was absorbing straight "
                    "to the origin; expiries that were spread out can "
                    "synchronise into a stampede.",
                    "Stage the cut, add request coalescing / stale-"
                    "while-revalidate, and watch origin load, not just "
                    "hit rate.",
                )
            elif av >= 4 * bv:
                F.add(
                    "cache-ttl-blowup",
                    "high" if av >= 10 * bv else "medium",
                    label,
                    "%s %s: %s -> %s" % (label, key, bv, av),
                    "A much longer cache TTL serves stale data for far "
                    "longer; revocations, price/config changes, and "
                    "bad writes stay visible until expiry, and rollback "
                    "does not purge what is already cached.",
                    "Confirm the staleness budget allows it and that "
                    "there is a purge/invalidation path.",
                )
        if (
            "cache" in key_l
            and leaf in ("enabled", "cache_enabled")
            and bv is True
            and av is False
        ):
            F.add(
                "cache-disabled",
                "high",
                label,
                "%s %s: true -> false" % (label, key),
                "Disabling the cache moves its entire absorbed load "
                "onto the origin at once; origins sized for cache "
                "misses rarely survive cache-off traffic.",
                "Shed or rate-limit first, or disable for a small "
                "cohort while watching origin saturation.",
            )
        if (
            numeric
            and bv > 0
            and "batch" in leaf
            and any(t in leaf for t in ("size", "count", "limit", "max"))
        ):
            if av >= 3 * bv:
                F.add(
                    "batch-size-blowup",
                    "high" if av >= 5 * bv else "medium",
                    label,
                    "%s %s: %s -> %s" % (label, key, bv, av),
                    "A much larger batch multiplies memory per flush, "
                    "payload size against the downstream, and the blast "
                    "radius of one poison record failing the whole batch.",
                    "Raise in steps; check memory headroom and the "
                    "downstream's max payload / timeout at the new size.",
                )
            elif 0 < av * 3 <= bv:
                F.add(
                    "batch-size-cut",
                    "medium",
                    label,
                    "%s %s: %s -> %s" % (label, key, bv, av),
                    "Cutting batch size to a third or less multiplies "
                    "request/flush overhead and can cap throughput "
                    "below the arrival rate, growing lag silently.",
                    "Verify throughput at the smaller batch still "
                    "exceeds peak arrival rate.",
                )
        if (
            numeric
            and bv > 0
            and av > 0
            and av != bv
            and leaf
            in ("shard_count", "num_shards", "total_shards", "shards", "shard_total")
        ):
            F.add(
                "shard-count-change",
                "high",
                label,
                "%s %s: %s -> %s" % (label, key, bv, av),
                "Shard count is usually baked into key hashing and data "
                "placement: changing it rehashes keys, moves data, and "
                "can strand or duplicate records unless the store "
                "supports online resharding and the migration is "
                "already running.",
                "Treat as a data migration with dual-write/backfill and "
                "a read cutover, not a config tweak.",
            )
        if (
            numeric
            and bv > 0
            and av > 0
            and av != bv
            and leaf
            in (
                "partition_count",
                "num_partitions",
                "total_partitions",
                "partitions",
            )
        ):
            F.add(
                "partition-count-change",
                "high" if av < bv else "medium",
                label,
                "%s %s: %s -> %s" % (label, key, bv, av),
                "Partition count drives key-to-partition hashing and "
                "consumer parallelism: raising it rehashes keys and "
                "breaks per-key ordering for existing keys; lowering "
                "it is unsupported in most log/queue systems and can "
                "strand data.",
                "Confirm the system supports the change online, plan "
                "for ordering/rebalance effects, and stage it.",
            )
        if (
            numeric
            and bv > 0
            and ("autoscal" in key_l or "scaling" in key_l)
            and "target" in leaf
            and "replica" not in leaf
            and "count" not in leaf
        ):
            points = (av - bv) * 100 if bv <= 1 and av <= 1 else av - bv
            if points >= 20:
                F.add(
                    "autoscaler-target-raised",
                    "high" if points >= 40 else "medium",
                    label,
                    "%s %s: %s -> %s" % (label, key, bv, av),
                    "Raising the autoscaler utilization target by 20+ "
                    "points runs the same traffic on far fewer "
                    "replicas with far less headroom: queueing delay "
                    "climbs long before saturation, and scale-out "
                    "starts only once latency is already hurt.",
                    "Raise in small steps while watching p95/p99 "
                    "latency and saturation, not just replica count.",
                )
        if (
            numeric
            and 0 <= bv <= 100
            and 0 <= av <= 100
            and (
                "rollout" in key_l
                or ("flag" in key_l and ("percent" in leaf or "percentage" in leaf))
            )
        ):
            if av == 100 and bv <= 25:
                F.add(
                    "flag-rollout-blowup",
                    "high",
                    label,
                    "%s %s: %s%% -> 100%%" % (label, key, bv),
                    "Jumping a rollout from a small cohort straight to "
                    "100% skips every intermediate signal; the new path "
                    "meets full traffic, full data variety, and full "
                    "load for the first time simultaneously.",
                    "Step through intermediate cohorts with a named "
                    "metric and dwell time at each step.",
                )
            elif av - bv >= 40 or (bv > 0 and av >= 5 * bv and av >= 50):
                F.add(
                    "flag-rollout-blowup",
                    "medium",
                    label,
                    "%s %s: %s%% -> %s%%" % (label, key, bv, av),
                    "A large single-step rollout increase exposes far "
                    "more traffic to the new path before the previous "
                    "cohort's signal can be read.",
                    "Increase in smaller steps and let each cohort's "
                    "metrics settle before the next.",
                )
        if (
            "feature" in key.lower()
            and isinstance(bv, bool)
            and isinstance(av, bool)
            and bv != av
        ):
            F.add(
                "feature-flag-flip",
                "medium",
                label,
                "%s %s: %s -> %s" % (label, key, bv, av),
                "A flag flip is a launch, not a config tweak: it can "
                "enable an untested code path for all traffic at once, "
                "and flipping back may not undo data it wrote.",
                "Roll out to a small cohort first, name the metric "
                "that decides, and check the off path still works.",
            )


def compare_pair(F, before, after):
    label = res_label(after)
    _check_replicas(F, before, after, label)
    _check_strategy(F, before, after, label)
    _check_rollout_timing(F, before, after, label)
    _check_statefulset_daemonset_rollout(F, before, after, label)
    _check_statefulset_identity(F, before, after, label)
    _check_selector_and_labels(F, before, after, label)
    _check_containers(F, before, after, label)
    _check_pod_spec(F, before, after, label)
    _check_service(F, before, after, label)
    _check_service_readiness(F, before, after, label)
    _check_ingress(F, before, after, label)
    _check_config_data(F, before, after, label)
    _check_pdb(F, before, after, label)
    _check_hpa(F, before, after, label)
    _check_pvc(F, before, after, label)
    _check_storage_class(F, before, after, label)
    _check_persistent_volume(F, before, after, label)
    _check_priority_class(F, before, after, label)
    _check_deletion_protection(F, before, after, label)
    _check_admission_webhooks(F, before, after, label)
    _check_apiservice(F, before, after, label)
    _check_rbac(F, before, after, label)
    _check_namespace(F, before, after, label)
    _check_networkpolicy(F, before, after, label)
    _check_cronjob(F, before, after, label)
    _check_job(F, before, after, label)
    _check_service_account(F, before, after, label)
    _check_resource_quota(F, before, after, label)
    _check_limit_range(F, before, after, label)
    _check_argocd_application(F, before, after, label)
    _check_app_config(F, before, after, label)


DELETE_SEVERITY = {
    "Namespace": "critical",
    "PersistentVolumeClaim": "critical",
    "PersistentVolume": "critical",
    "Deployment": "high",
    "StatefulSet": "high",
    "DaemonSet": "high",
    "Service": "high",
    "Ingress": "high",
    "ConfigMap": "high",
    "Secret": "high",
    "PodDisruptionBudget": "high",
    "NetworkPolicy": "high",
    "HorizontalPodAutoscaler": "medium",
    "Role": "medium",
    "ClusterRole": "medium",
    "RoleBinding": "medium",
    "ClusterRoleBinding": "medium",
    "CronJob": "high",
    "ResourceQuota": "high",
    "LimitRange": "high",
    "Application": "high",
}
DELETE_RULE = {
    "PodDisruptionBudget": "pdb-deleted",
    "NetworkPolicy": "networkpolicy-deleted",
    "PersistentVolumeClaim": "pvc-deleted",
}


def analyse(before_list, after_list):
    before_list = [_normalise(r) for r in before_list]
    after_list = [_normalise(r) for r in after_list]
    F = Findings()
    bmap = {res_id(r): r for r in before_list}
    amap = {res_id(r): r for r in after_list}
    touched, pairs = [], []

    for key in sorted(set(bmap) & set(amap)):
        if bmap[key] != amap[key]:
            pairs.append((bmap[key], amap[key]))
            touched.append(amap[key])
    only_b = [bmap[k] for k in sorted(set(bmap) - set(amap))]
    only_a = [amap[k] for k in sorted(set(amap) - set(bmap))]

    # Same kind+name, different namespace = a move, not delete+create.
    still_b, still_a = [], []
    used_a = set()
    for b in only_b:
        bk, _, bname = res_id(b)
        match = None
        for idx, a in enumerate(only_a):
            ak, _, aname = res_id(a)
            if idx not in used_a and ak == bk and aname == bname:
                match = idx
                break
        if match is None:
            still_b.append(b)
        else:
            used_a.add(match)
            a = only_a[match]
            F.add(
                "namespace-change",
                "critical",
                res_label(a),
                "%s -> %s (namespace %s -> %s)"
                % (res_label(b), res_label(a), res_id(b)[1], res_id(a)[1]),
                "Moving namespaces breaks DNS names, NetworkPolicies, "
                "RBAC, quotas and every hard-coded reference at once.",
                "Treat as a migration: dual-run, move traffic, then delete.",
            )
            pairs.append((b, a))
            touched.append(a)
    still_a = [a for idx, a in enumerate(only_a) if idx not in used_a]

    for b, a in pairs:
        compare_pair(F, b, a)
    for b in still_b:
        kind = b.get("kind")
        F.add(
            DELETE_RULE.get(kind, "resource-deleted"),
            DELETE_SEVERITY.get(kind, "medium"),
            res_label(b),
            "%s deleted" % res_label(b),
            "Deleting a %s removes its protection/function immediately; "
            "dependents fail at their next restart or request." % kind,
            "Confirm nothing references it; prefer deprecate-then-delete.",
        )
        touched.append(b)
    for a in still_a:
        kind = a.get("kind")
        sev = (
            "medium"
            if kind
            in ("ClusterRoleBinding", "ClusterRole", "NetworkPolicy", "Namespace")
            else "low"
        )
        F.add(
            "resource-created",
            sev,
            res_label(a),
            "%s created" % res_label(a),
            "New %s." % kind,
            "Review new resources for least privilege and ownership labels.",
        )
        if (
            kind in ("RoleBinding", "ClusterRoleBinding")
            and get(a, "roleRef", "name") == "cluster-admin"
        ):
            F.add(
                "rbac-cluster-admin-binding",
                "critical",
                res_label(a),
                "%s binds cluster-admin" % res_label(a),
                "Binding cluster-admin hands over the whole cluster.",
                "Bind a scoped Role instead.",
            )
        if kind in ("Role", "ClusterRole") and _rbac_wildcards(a):
            F.add(
                "rbac-wildcard-added",
                "critical",
                res_label(a),
                "%s created with '*' in: %s"
                % (res_label(a), sorted(_rbac_wildcards(a))),
                "Wildcard RBAC is effectively admin over that scope.",
                "Grant the exact verbs/resources needed.",
            )
        touched.append(a)

    # Cross-resource: a Service whose selector matches no workload pods
    # in the after-state is a blackhole, even if the Service itself
    # did not change in a way the pair rules caught.
    workloads = [r for r in after_list if r.get("kind") in WORKLOAD_KINDS]
    for svc in after_list:
        if svc.get("kind") != "Service":
            continue
        sel = get(svc, "spec", "selector")
        if not isinstance(sel, dict) or not sel:
            continue
        svc_ns = res_id(svc)[1]
        matched = any(
            res_id(w)[1] == svc_ns
            and all(pod_labels(w).get(k) == v for k, v in sel.items())
            for w in workloads
        )
        if workloads and not matched:
            F.add(
                "service-selector-no-endpoints",
                "critical",
                res_label(svc),
                "%s spec.selector %s matches no workload pod labels in "
                "namespace %s" % (res_label(svc), _fmt(sel), svc_ns),
                "Service has zero endpoints: every request to it fails.",
                "Align Service selector with pod template labels.",
            )

    blast = {
        "resources_touched": len(touched),
        "resources": sorted(res_label(r) for r in touched),
        "namespaces": sorted({res_id(r)[1] for r in touched if res_id(r)[1]}),
        "kinds": sorted({r.get("kind") for r in touched}),
        "replicas_before": sum(replicas_of(r) for r in before_list),
        "replicas_after": sum(replicas_of(r) for r in after_list),
        "stateful": any(is_stateful(r) for r in touched),
    }
    return F, blast


# ---------------------------------------------------------------------------
# Unified-diff mode (line heuristics; weaker than manifest mode)
# ---------------------------------------------------------------------------

_DIFF_RULES = [
    (
        r"replicas:\s*0\s*$",
        "+",
        "replicas-to-zero",
        "critical",
        "Diff sets replicas to 0: workload goes fully offline.",
    ),
    (
        r"image:\s*\S+:latest\s*$",
        "+",
        "image-latest-or-untagged",
        "high",
        "Diff introduces an image pinned to 'latest'.",
    ),
    (
        r"image:\s*[^\s:@]+(/[^\s:@]+)*\s*$",
        "+",
        "image-latest-or-untagged",
        "high",
        "Diff introduces an untagged image (implicitly 'latest').",
    ),
    (
        r"maxUnavailable:\s*100%",
        "+",
        "strategy-max-unavailable-100",
        "critical",
        "Diff sets maxUnavailable to 100%.",
    ),
    (
        r"verbs:\s*\[.*\*\]",
        "+",
        "rbac-wildcard-added",
        "critical",
        "Diff grants wildcard verbs.",
    ),
    (
        r"cluster-admin",
        "+",
        "rbac-cluster-admin-binding",
        "critical",
        "Diff references cluster-admin.",
    ),
    (
        r"privileged:\s*true",
        "+",
        "privileged-container",
        "critical",
        "Diff makes a container privileged.",
    ),
    (
        r"kind:\s*PodDisruptionBudget",
        "-",
        "pdb-deleted",
        "high",
        "Diff removes a PodDisruptionBudget.",
    ),
    (
        r"kind:\s*NetworkPolicy",
        "-",
        "networkpolicy-deleted",
        "high",
        "Diff removes a NetworkPolicy.",
    ),
    (
        r"kind:\s*PersistentVolumeClaim",
        "-",
        "pvc-deleted",
        "critical",
        "Diff removes a PersistentVolumeClaim (data loss risk).",
    ),
    (
        r"(readinessProbe|livenessProbe|startupProbe):",
        "-",
        "probe-removed",
        "high",
        "Diff removes a probe.",
    ),
    (
        r"limits:",
        "-",
        "resource-limits-removed",
        "high",
        "Diff removes resource limits.",
    ),
    (
        r"namespace:\s*\S+",
        "+",
        "namespace-change",
        "medium",
        "Diff sets/changes a namespace (verify this is not a move).",
    ),
    (r"selector:", "-", "selector-change", "high", "Diff removes/changes a selector."),
    (
        r"host:\s*\S+",
        "+",
        "ingress-host-change",
        "medium",
        "Diff sets/changes an ingress host.",
    ),
    # Plan-text rules (side "*": scan every line; also catches migration
    # plans and terraform plan output pasted in as text).
    (
        r"(?i)\bDROP\s+(COLUMN|TABLE)\b",
        "*",
        "destructive-ddl",
        "critical",
        "Destructive DDL: dropping a column/table is irreversible for any "
        "binary still reading it, and rollback cannot restore the data.",
    ),
    (
        r"(?i)\bTRUNCATE\s+TABLE\b",
        "*",
        "destructive-ddl",
        "critical",
        "TRUNCATE destroys all rows; there is no rollback.",
    ),
    (
        r"(?i)\bADD\s+(?:COLUMN\s+)?(?!(?:CONSTRAINT|CHECK|PRIMARY|FOREIGN|UNIQUE|INDEX)\b)(?!.*\bDEFAULT\b)(?!.*\bIS\s+NOT\s+NULL\b).*\bNOT\s+NULL\b",
        "*",
        "sql-add-column-not-null",
        "high",
        "Adding a NOT NULL column without a DEFAULT fails on non-empty tables "
        "or forces a blocking table rewrite; add nullable, backfill, then constrain.",
    ),
    (
        r"(?i)\bCREATE\s+(?:UNIQUE\s+)?INDEX\s+(?!CONCURRENTLY\b)",
        "*",
        "sql-non-concurrent-index",
        "high",
        "CREATE INDEX without CONCURRENTLY takes a write lock on live tables "
        "for the duration of the build; use CREATE [UNIQUE] INDEX CONCURRENTLY.",
    ),
    (
        r"(?i)\bRENAME\s+(?:COLUMN|TABLE|TO)\b",
        "*",
        "sql-rename-schema-object",
        "high",
        "Renaming a column or table breaks deployed binaries still reading the "
        "old name, and code rollback does not undo schema renames.",
    ),
    (
        r"(?i)\bDELETE\s+FROM\s+\S+(?!.*\bWHERE\b)",
        "*",
        "sql-unscoped-dml",
        "critical",
        "Unscoped DELETE without a WHERE clause deletes every row in the table; "
        "confirm intent and backup before running.",
    ),
    (
        r"(?i)\bUPDATE\s+\S+\s+SET\b(?!.*\bWHERE\b)",
        "*",
        "sql-unscoped-dml",
        "critical",
        "Unscoped UPDATE without a WHERE clause modifies every row in the table; "
        "confirm intent and backup before running.",
    ),
    (
        r"(?i)\bALTER\b.*\bSET\s+NOT\s+NULL\b",
        "*",
        "sql-set-not-null",
        "high",
        "ALTER TABLE ... SET NOT NULL scans and locks the table unless preceded "
        "by a backfill and validated NOT NULL CHECK constraint.",
    ),
    (
        r"will be destroyed",
        "*",
        "resource-destroy",
        "critical",
        "Plan destroys a resource; if it holds data, confirm a final "
        "snapshot/backup exists and deletion protection was removed on purpose.",
    ),
    (
        r"Plan:.*\b[1-9]\d* to destroy\b",
        "*",
        "resource-destroy",
        "critical",
        "Plan destroys resources; verify each destroy is intended and data "
        "is snapshotted before apply.",
    ),
    (
        r"skip_final_snapshot\s*=\s*true",
        "*",
        "resource-destroy",
        "critical",
        "skip_final_snapshot=true: destroying this database leaves no snapshot.",
    ),
]

_SQL_PLAN_RULES = {
    "destructive-ddl",
    "sql-add-column-not-null",
    "sql-non-concurrent-index",
    "sql-rename-schema-object",
    "sql-unscoped-dml",
    "sql-set-not-null",
}

_SET_NOT_NULL_SAFE_RE = re.compile(
    r"(?i)\b(backfill(?:ed|ing)?|validate\s+constraint|not\s+valid)\b"
)


def _is_comment_line(line):
    """Return True if a diff/plan line is a SQL or shell comment."""
    s = line.lstrip()
    if s.startswith(("---", "+++")):
        return False
    if s.startswith("--"):
        return True
    if s.startswith(("+", "-")):
        s = s[1:].lstrip()
    return s.startswith(("--", "#", "/*", "*"))


def _statement_contains(all_lines, start_idx, pattern):
    """Check whether a SQL statement starting at start_idx matches pattern before ';'."""
    for idx in range(start_idx, len(all_lines)):
        raw = all_lines[idx]
        if _is_comment_line(raw):
            continue
        cleaned = (
            raw[1:]
            if raw.startswith(("+", "-")) and not raw.startswith(("+++", "---"))
            else raw
        )
        if re.search(pattern, cleaned):
            return True
        if ";" in cleaned or (idx > start_idx and not cleaned.strip()):
            return False
    return False


def _statement_has_where(all_lines, start_idx):
    return _statement_contains(all_lines, start_idx, r"(?i)\bWHERE\b")


# GitHub Actions workflow-diff rules (issue #7, design (a): diff rules in
# this checker, so the composite Action gates workflow edits in a PR diff
# with no extra wiring). Line heuristics like the rest of diff mode:
# single-line patterns judge added lines only; combination patterns
# (trigger + checkout, trigger + self-hosted) judge the after-state
# (added + context lines) but fire only when this diff introduced at
# least one component, so touching an unrelated line of a workflow that
# already had the shape does not re-flag it.
_GHA_PERMISSION_SCOPES = (
    "actions|attestations|checks|contents|deployments|discussions|"
    "id-token|issues|models|packages|pages|pull-requests|"
    "repository-projects|security-events|statuses"
)
_GHA_UNTRUSTED_CONTEXT = re.compile(
    r"\$\{\{[^}]*\bgithub\.(?:event\.(?:issue|pull_request|comment|review|"
    r"review_comment|discussion|pages)\.(?:title|body|head\.ref|head\.label)|"
    r"head_ref)\b"
)
_GHA_PUBLIC_TRIGGERS = re.compile(
    r"^\s*-?\s*(?:on:\s*\[?\s*)?(pull_request_target|pull_request|"
    r"issue_comment|pull_request_review|pull_request_review_comment|"
    r"issues|discussion)\b\s*[:\],]?(?!\s*(?:write|read|none)\b)"
)
_GHA_TARGET_TRIGGER = r"^\s*-?\s*(?:on:\s*\[?\s*)?pull_request_target\b"


def _check_gha_diff(F, present):
    """present: list of (line_text, was_added) for the after-state."""
    added = [line for line, was_added in present if was_added]

    def first(pattern, lines):
        for line in lines:
            if re.search(pattern, line):
                return line.strip()
        return None

    def combo(rule, sev, evidence, message, remediation):
        F.add(rule, sev, "(diff)", evidence, message, remediation)

    line = first(r"^\s*permissions:\s*write-all\s*(?:#.*)?$", added)
    if line:
        combo(
            "gha-permissions-write-all",
            "critical",
            "+ " + line,
            "Workflow grants permissions: write-all: every step, including "
            "third-party actions, gets a write token for the whole repo.",
            "Grant the narrow scopes the job needs, read by default.",
        )
    line = first(r"^\s*(?:%s):\s*write\s*(?:#.*)?$" % _GHA_PERMISSION_SCOPES, added)
    if line:
        combo(
            "gha-permission-write",
            "high",
            "+ " + line,
            "Workflow diff grants a write permission scope (id-token: write "
            "can mint cloud credentials; contents/packages write can publish "
            "code or artifacts). Verify the job needs it.",
            "Scope write access to the one job/step that needs it.",
        )
    # pwn-request: privileged trigger + checkout of the PR head.
    trigger = first(_GHA_TARGET_TRIGGER, [text for text, _ in present])
    trigger_added = first(_GHA_TARGET_TRIGGER, added)
    head_checkout = first(
        r"github\.event\.pull_request\.head\.(?:sha|ref)", [text for text, _ in present]
    )
    head_added = first(r"github\.event\.pull_request\.head\.(?:sha|ref)", added)
    if trigger and head_checkout and (trigger_added or head_added):
        combo(
            "gha-pwn-request",
            "critical",
            "+ " + (head_added or trigger_added),
            "pull_request_target runs with repo secrets/write token, and "
            "this workflow checks out the PR head: untrusted fork code "
            "executes in the privileged context.",
            "Check out the base ref, or split into an unprivileged "
            "pull_request workflow plus a workflow_run follow-up.",
        )
    line = first(
        r"^\s*-?\s*uses:\s*(?!\./|docker://)[\w.-]+/[\w./-]+@"
        r"(?![0-9a-f]{40}(?:\s|#|$))\S+",
        added,
    )
    if line:
        combo(
            "gha-action-unpinned",
            "medium",
            "+ " + line,
            "Action pinned by mutable tag/branch, not a full commit SHA: "
            "the tag can be moved to different code that then runs with "
            "this workflow's token and secrets.",
            "Pin to the full 40-character commit SHA (keep the tag as a comment).",
        )
    # Script injection: untrusted context interpolated into a run: script.
    # The same interpolation under env:/with: is the safe indirection and
    # must stay silent, so track run: blocks by indentation.
    run_block_indent = None
    for text, was_added in present:
        stripped = text.strip()
        indent = len(text) - len(text.lstrip())
        if run_block_indent is not None and stripped and indent <= run_block_indent:
            run_block_indent = None
        m = re.match(r"^(\s*)-?\s*run:\s*(.*)$", text)
        if m:
            if m.group(2).strip() in ("|", ">", "|-", ">-", "|+", ">+"):
                run_block_indent = len(m.group(1))
            elif was_added and _GHA_UNTRUSTED_CONTEXT.search(text):
                combo(
                    "gha-script-injection",
                    "high",
                    "+ " + stripped,
                    "Untrusted event text (issue/PR title or body, comment, "
                    "branch name) interpolated directly into a run: script: "
                    "a crafted title executes arbitrary shell.",
                    "Pass it through env: and reference the quoted shell variable.",
                )
                break
            continue
        if (
            run_block_indent is not None
            and was_added
            and _GHA_UNTRUSTED_CONTEXT.search(text)
        ):
            combo(
                "gha-script-injection",
                "high",
                "+ " + stripped,
                "Untrusted event text (issue/PR title or body, comment, "
                "branch name) interpolated directly into a run: script: "
                "a crafted title executes arbitrary shell.",
                "Pass it through env: and reference the quoted shell variable.",
            )
            break
    # Self-hosted runner reachable from public/fork triggers.
    public_trigger = first(_GHA_PUBLIC_TRIGGERS.pattern, [text for text, _ in present])
    public_added = first(_GHA_PUBLIC_TRIGGERS.pattern, added)
    self_hosted = first(r"^\s*runs-on:.*\bself-hosted\b", [text for text, _ in present])
    self_hosted_added = first(r"^\s*runs-on:.*\bself-hosted\b", added)
    if public_trigger and self_hosted and (public_added or self_hosted_added):
        combo(
            "gha-self-hosted-public-trigger",
            "high",
            "+ " + (self_hosted_added or public_added),
            "Self-hosted runner on a workflow public/fork events can "
            "trigger: untrusted code runs on your own machine/network, "
            "and the runner can persist state between jobs.",
            "Use GitHub-hosted runners for public triggers, or gate "
            "self-hosted jobs behind maintainer approval/environment.",
        )


def analyse_diff(text):
    F = Findings()
    files, added, removed, present = [], [], [], []
    for line in text.splitlines():
        if line.startswith("+++ ") or line.startswith("--- "):
            path = line[4:].strip()
            if path.startswith(("a/", "b/")):
                files.append(path[2:])
            elif path != "/dev/null":
                files.append(path)
        elif line.startswith("+") and not line.startswith("+++"):
            added.append(line[1:])
            present.append((line[1:], True))
        elif line.startswith("-") and not line.startswith("---"):
            removed.append(line[1:])
        elif line.startswith(" "):
            present.append((line[1:], False))
    added_text = "\n".join(added)
    all_lines = text.splitlines()
    # In a real unified diff, plan-text SQL rules only judge added lines:
    # removing (or context-showing) a dangerous statement is not the danger.
    is_diff = bool(files) or any(line.startswith("@@") for line in all_lines)
    if not is_diff:
        # Pasted workflow YAML / plan text: every line is "new" content.
        present = [(line, True) for line in all_lines]
    _check_gha_diff(F, present)
    has_set_not_null_prep = bool(_SET_NOT_NULL_SAFE_RE.search(text))
    for pattern, side, rule, sev, msg in _DIFF_RULES:
        if rule == "sql-set-not-null" and has_set_not_null_prep:
            continue
        lines = added if side == "+" else removed if side == "-" else all_lines
        for idx, body in enumerate(lines):
            if rule in _SQL_PLAN_RULES:
                if _is_comment_line(body):
                    continue
                if is_diff and not (
                    body.startswith("+") and not body.startswith("+++")
                ):
                    continue
            if re.search(pattern, body):
                if rule == "sql-unscoped-dml" and _statement_has_where(lines, idx):
                    continue
                if rule == "sql-add-column-not-null" and _statement_contains(
                    lines, idx, r"(?i)\bDEFAULT\b"
                ):
                    continue
                if rule == "sql-rename-schema-object" and re.search(
                    r"(?i)\bALTER\s+INDEX\b", body
                ):
                    continue
                if side == "-" and body.strip() and body.strip() in added_text:
                    continue
                F.add(
                    rule,
                    sev,
                    "(diff)",
                    "%s %s" % (side, body.strip()),
                    msg,
                    "Re-run with --before/--after manifests for a semantic check.",
                )
                break
    if not any(f["rule"] == "sql-unscoped-dml" for f in F.items):
        for idx, body in enumerate(all_lines):
            if _is_comment_line(body):
                continue
            if is_diff and not (body.startswith("+") and not body.startswith("+++")):
                continue
            if (
                re.match(r"(?i)\s*\+?\s*UPDATE\s+\S+\s*$", body)
                and _statement_contains(all_lines, idx, r"(?i)\bSET\b")
                and not _statement_has_where(all_lines, idx)
            ):
                F.add(
                    "sql-unscoped-dml",
                    "critical",
                    "(diff)",
                    "* " + body.strip(),
                    "Unscoped UPDATE without a WHERE clause modifies every "
                    "row in the table; confirm intent and backup before running.",
                    "Re-run with --before/--after manifests for a semantic check.",
                )
                break
    blast = {
        "resources_touched": len(set(files)),
        "resources": sorted(set(files)),
        "namespaces": [],
        "kinds": [],
        "replicas_before": None,
        "replicas_after": None,
        "stateful": any("pvc" in f.lower() or "stateful" in f.lower() for f in files),
        "lines_added": len(added),
        "lines_removed": len(removed),
    }
    return F, blast


SARIF_LEVEL = {
    "critical": "error",
    "high": "error",
    "medium": "warning",
    "low": "note",
}


def to_sarif(findings, source_uri):
    """Render findings as SARIF 2.1.0 for code-scanning / vuln-management tools.

    Findings are semantic (resource-level), not line-level, so every result
    points at the analysed input file without a region; the resource,
    evidence, and remediation ride along in the message and properties.
    Fingerprints are content hashes, stable across runs, so consumers can
    deduplicate alerts between scans.
    """
    rules = {}
    results = []
    for f in findings:
        if f["rule"] not in rules:
            rules[f["rule"]] = {
                "id": f["rule"],
                "shortDescription": {"text": f["message"]},
                "help": {"text": f["remediation"]},
                "defaultConfiguration": {"level": SARIF_LEVEL[f["severity"]]},
                "properties": {"severity": f["severity"], "tags": ["change-safety"]},
            }
        fingerprint = hashlib.sha256(
            "|".join([f["rule"], f["resource"], f["evidence"]]).encode("utf-8")
        ).hexdigest()
        results.append(
            {
                "ruleId": f["rule"],
                "level": SARIF_LEVEL[f["severity"]],
                "message": {
                    "text": "%s [%s] %s Evidence: %s"
                    % (f["message"], f["resource"], f["severity"], f["evidence"])
                },
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": source_uri},
                        }
                    }
                ],
                "partialFingerprints": {"oncallSkills/v1": fingerprint},
                "properties": {
                    "severity": f["severity"],
                    "resource": f["resource"],
                    "evidence": f["evidence"],
                    "remediation": f["remediation"],
                },
            }
        )
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "oncall-skills change-safety",
                        "informationUri": "https://github.com/aniketatgithub/oncall-skills",
                        "rules": [rules[k] for k in sorted(rules)],
                    }
                },
                "results": results,
            }
        ],
    }


GATE = {
    "low": "proceed",
    "medium": "proceed-with-verification",
    "high": "human-approval-required",
    "critical": "stop-human-approval-required",
}


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Deterministic change-risk check for k8s manifests/diffs."
    )
    ap.add_argument("--before", help="before manifests (file or directory)")
    ap.add_argument("--after", help="after manifests (file or directory)")
    ap.add_argument("--diff", help="unified diff file ('-' for stdin)")
    ap.add_argument(
        "--fail-on", choices=SEVERITIES, help="exit 2 if risk is at or above this level"
    )
    ap.add_argument(
        "--format",
        choices=["json", "sarif"],
        default="json",
        help="output format (default json; sarif = SARIF 2.1.0 for code scanning)",
    )
    args = ap.parse_args(argv)
    try:
        if args.diff:
            text = (
                sys.stdin.read()
                if args.diff == "-"
                else open(args.diff, encoding="utf-8").read()
            )
            F, blast = analyse_diff(text)
            mode = "diff"
        elif args.before and args.after:
            F, blast = analyse(load_resources(args.before), load_resources(args.after))
            mode = "manifests"
        else:
            ap.error("give --before and --after, or --diff")
    except (YamlError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    level = F.risk_level()
    findings = sorted(
        F.items, key=lambda f: (-SEV_RANK[f["severity"]], f["rule"], f["resource"])
    )
    if args.format == "sarif":
        source = args.after if mode == "manifests" else args.diff
        if source == "-":
            source = "stdin.diff"
        source = os.path.relpath(source) if os.path.isabs(source) else source
        print(json.dumps(to_sarif(findings, source), indent=2))
    else:
        print(
            json.dumps(
                {
                    "risk_level": level,
                    "gate": GATE[level],
                    "mode": mode,
                    "findings": findings,
                    "blast_radius": blast,
                },
                indent=2,
            )
        )
    if args.fail_on and SEV_RANK[level] >= SEV_RANK[args.fail_on]:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
