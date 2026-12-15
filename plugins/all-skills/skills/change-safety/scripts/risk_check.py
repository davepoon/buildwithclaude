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
            if any(l.strip() for l in cur):
                docs.append("\n".join(cur))
            cur = []
            rest = raw[3:].strip()
            if rest:
                cur.append(rest)
        elif re.match(r"^\.\.\.(\s|$)", raw):
            if any(l.strip() for l in cur):
                docs.append("\n".join(cur))
            cur = []
        else:
            cur.append(raw)
    if any(l.strip() for l in cur):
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


_MAP_RE = re.compile(r"""^(?P<key>"[^"]+"|'[^']+'|[^:\s][^:]*?):(?:\s+(?P<val>.*)|\s*)$""")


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
            v, i = _parse_flow(s, i)
            out[str(k)] = v
    if ch in "\"'":
        j = i + 1
        while j < len(s):
            if s[j] == ch and (ch == "'" or s[j - 1] != "\\"):
                break
            j += 1
        return _unquote(s[i:j + 1]), min(j + 1, len(s))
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
            if rest in ("|", ">", "|-", ">-", "|+", ">+", "|2", ">2") or \
                    re.fullmatch(r"[|>][+-]?\d*", rest):
                out[key] = self._block_scalar(indent, folded=rest.startswith(">"))
            elif rest:
                # Flow value may span lines if brackets are unbalanced.
                while rest.count("[") > rest.count("]") or \
                        rest.count("{") > rest.count("}"):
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
                elif nxt is not None and nxt.indent == indent and \
                        (nxt.content == "-" or nxt.content.startswith("- ")):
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
            if line is None or line.indent != indent or not (
                    line.content == "-" or line.content.startswith("- ")):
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
WORKLOAD_KINDS = {"Deployment", "StatefulSet", "DaemonSet", "ReplicaSet",
                  "Job", "CronJob", "Pod", "ReplicationController"}
CLUSTER_SCOPED = {"Namespace", "Node", "PersistentVolume", "ClusterRole",
                  "ClusterRoleBinding", "CustomResourceDefinition",
                  "APIService", "StorageClass", "MutatingWebhookConfiguration",
                  "ValidatingWebhookConfiguration"}
_VOLATILE_META = {"managedFields", "resourceVersion", "uid",
                  "creationTimestamp", "generation", "selfLink"}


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
                resources.extend(i for i in doc.get("items") or []
                                 if isinstance(i, dict))
            elif isinstance(doc, dict) and doc.get("kind"):
                resources.append(doc)
            elif isinstance(doc, dict):
                # App config (no kind): wrap so retry/timeout rules apply.
                name = doc.get("service") or doc.get("name") or "app-config"
                resources.append({"kind": "AppConfig",
                                  "metadata": {"name": str(name)},
                                  "data": doc})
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
        return get(res, "spec", "jobTemplate", "spec", "template", "spec",
                   default={}) or {}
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
    if res.get("kind") in ("Deployment", "StatefulSet", "ReplicaSet",
                           "ReplicationController"):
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
        self.items.append({
            "rule": rule, "severity": severity, "resource": resource,
            "evidence": evidence, "message": message,
            "remediation": remediation,
        })

    def risk_level(self):
        if not self.items:
            return "low"
        top = max(SEV_RANK[f["severity"]] for f in self.items)
        # Three or more findings at the top level escalate one level:
        # several mediums landing together is not a medium change.
        # Count distinct (rule, resource) so e.g. limits.cpu + limits.memory
        # removed counts once, not twice.
        count_top = len({(f["rule"], f["resource"]) for f in self.items
                         if SEV_RANK[f["severity"]] == top})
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
    mult = {"m": 1e-3, "k": 1e3, "M": 1e6, "G": 1e9, "T": 1e12,
            "Ki": 1024, "Mi": 1024 ** 2, "Gi": 1024 ** 3, "Ti": 1024 ** 4}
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
    if before.get("kind") not in ("Deployment", "StatefulSet", "ReplicaSet",
                                  "ReplicationController"):
        return
    b, a = replicas_of(before), replicas_of(after)
    if b == a:
        return
    ev = "%s spec.replicas: %d -> %d" % (label, b, a)
    if a == 0 and b > 0:
        F.add("replicas-to-zero", "critical", label, ev,
              "Scaling to zero takes the workload fully offline.",
              "Confirm this is an intentional shutdown; otherwise restore replicas.")
    elif b >= 4 and a <= b // 2:
        F.add("replicas-drastic-drop", "high", label, ev,
              "Replica count at least halved; capacity and redundancy drop with it.",
              "Stage the scale-down and watch saturation/error rate at each step.")
    elif b > 0 and a >= b * 3 and a - b >= 5:
        F.add("replicas-drastic-increase", "medium", label, ev,
              "Replica count at least tripled; check downstream capacity and cost.",
              "Confirm downstream (DB, APIs) headroom before scaling up.")


def _check_strategy(F, before, after, label):
    bs = get(before, "spec", "strategy", default={}) or {}
    as_ = get(after, "spec", "strategy", default={}) or {}
    if bs == as_:
        return
    if as_.get("type") == "Recreate" and bs.get("type") != "Recreate":
        F.add("strategy-recreate", "high", label,
              "%s spec.strategy.type: %s -> Recreate" % (label, bs.get("type")),
              "Recreate kills all old pods before starting new ones: a built-in outage window.",
              "Use RollingUpdate unless the workload truly cannot run two versions at once.")
    bmu = _pct(get(bs, "rollingUpdate", "maxUnavailable"))
    amu = _pct(get(as_, "rollingUpdate", "maxUnavailable"))
    raw = get(as_, "rollingUpdate", "maxUnavailable")
    if amu is not None and amu >= 100 and (bmu is None or bmu < 100):
        sev = "critical" if replicas_of(after) > 1 else "high"
        F.add("strategy-max-unavailable-100", sev, label,
              "%s spec.strategy.rollingUpdate.maxUnavailable: %s -> %s"
              % (label, get(bs, "rollingUpdate", "maxUnavailable"), raw),
              "maxUnavailable 100% lets the rollout take every replica down at once.",
              "Set maxUnavailable to at most 25% (or 1) for anything serving traffic.")
    elif amu is not None and amu > 50 and (bmu is None or amu > bmu):
        F.add("strategy-max-unavailable-high", "medium", label,
              "%s spec.strategy.rollingUpdate.maxUnavailable -> %s" % (label, raw),
              "Over half the replicas may be unavailable during the rollout.",
              "Lower maxUnavailable or confirm the remaining capacity carries peak load.")


def _check_selector_and_labels(F, before, after, label):
    bsel, asel = get(before, "spec", "selector"), get(after, "spec", "selector")
    if bsel is not None and asel is not None and bsel != asel:
        if before.get("kind") == "Service":
            F.add("service-selector-change", "critical", label,
                  "%s spec.selector: %s -> %s" % (label, _fmt(bsel), _fmt(asel)),
                  "Service selector changed: if no pods carry the new labels, "
                  "the Service has zero endpoints and traffic blackholes.",
                  "Verify pods with the new labels exist and are Ready before switching.")
        else:
            F.add("selector-change", "critical", label,
                  "%s spec.selector: %s -> %s" % (label, _fmt(bsel), _fmt(asel)),
                  "Workload selector is immutable in Kubernetes; applying this "
                  "either fails or orphans the existing pods from their controller.",
                  "Create a new workload and migrate traffic, or keep the selector.")
    # After-state self-consistency: selector must match template labels.
    match = get(after, "spec", "selector", "matchLabels")
    if isinstance(match, dict) and match:
        labels = pod_labels(after)
        missing = {k: v for k, v in match.items() if labels.get(k) != v}
        if missing:
            F.add("selector-label-mismatch", "critical", label,
                  "%s spec.selector.matchLabels %s not present in template labels %s"
                  % (label, _fmt(missing), _fmt(labels)),
                  "Selector does not match the pod template labels; the API "
                  "server rejects this, or pods are never adopted.",
                  "Make template labels a superset of selector matchLabels.")
    bl, al = pod_labels(before), pod_labels(after)
    if bl and al and bl != al:
        removed = sorted(set(bl) - set(al))
        changed = sorted(k for k in set(bl) & set(al) if bl[k] != al[k])
        if removed or changed:
            F.add("pod-label-change", "medium", label,
                  "%s template labels removed=%s changed=%s" % (label, removed, changed),
                  "Pod label changes can break Services, NetworkPolicies, "
                  "PDBs and dashboards that select on the old labels.",
                  "Grep Services/NetworkPolicies/PDBs/dashboards for the old labels.")


def _check_containers(F, before, after, label):
    bmap = {c.get("name"): c for c in containers(before)}
    amap = {c.get("name"): c for c in containers(after)}
    for name in sorted(set(bmap) - set(amap)):
        F.add("container-removed", "high", label,
              "%s container %r removed" % (label, name),
              "A container (often a sidecar: proxy, log shipper, auth) disappears.",
              "Confirm nothing depends on this container before removing it.")
    for name in sorted(set(bmap) & set(amap)):
        b, a = bmap[name], amap[name]
        _check_image(F, b, a, label, name)
        _check_resources(F, b, a, label, name)
        _check_probes(F, b, a, label, name)
        _check_env(F, b, a, label, name)
        _check_security_context(F, b, a, label, name)
        if (b.get("command"), b.get("args")) != (a.get("command"), a.get("args")) \
                and b.get("command") is not None:
            F.add("container-command-change", "medium", label,
                  "%s container %r command/args changed" % (label, name),
                  "Entrypoint change: the new command may not start, or may "
                  "start without the old flags (ports, config paths).",
                  "Run the exact command locally/in staging before shipping.")
        bports = {p.get("containerPort") for p in b.get("ports") or []
                  if isinstance(p, dict)}
        aports = {p.get("containerPort") for p in a.get("ports") or []
                  if isinstance(p, dict)}
        if bports - aports:
            F.add("container-port-removed", "high", label,
                  "%s container %r ports removed: %s"
                  % (label, name, sorted(x for x in bports - aports if x)),
                  "A declared container port disappears; Services/probes may target it.",
                  "Check Service targetPort and probe ports against the new list.")


def _check_image(F, b, a, label, name):
    bi, ai = b.get("image"), a.get("image")
    if not ai:
        return
    brepo, btag, _ = image_tag(bi) if bi else (None, None, None)
    arepo, atag, adigest = image_tag(ai)
    if bi != ai:
        if brepo and arepo and brepo != arepo:
            F.add("image-repo-change", "medium", label,
                  "%s container %r image: %s -> %s" % (label, name, bi, ai),
                  "Image repository changed, not just the tag: different "
                  "artifact, possibly different provenance.",
                  "Confirm the new repository is the intended, trusted source.")
        else:
            F.add("image-change", "low", label,
                  "%s container %r image: %s -> %s" % (label, name, bi, ai),
                  "Image version change.",
                  "Confirm the tag exists and is the build you tested.")
    if adigest is None and (atag is None or atag == "latest"):
        F.add("image-latest-or-untagged", "high", label,
              "%s container %r image %r has %s"
              % (label, name, ai, "tag 'latest'" if atag == "latest" else "no tag"),
              "Untagged/latest images are unpinned: nodes pull different "
              "builds at different times and rollback cannot name what ran.",
              "Pin an immutable version tag or digest.")


def _check_resources(F, b, a, label, name):
    for section, sev in (("limits", "high"), ("requests", "medium")):
        bsec = get(b, "resources", section, default={}) or {}
        asec = get(a, "resources", section, default={}) or {}
        for key in sorted(set(bsec) - set(asec)):
            F.add("resource-%s-removed" % section, sev, label,
                  "%s container %r resources.%s.%s: %s -> (removed)"
                  % (label, name, section, key, bsec[key]),
                  "Removing %s.%s lets one pod starve its neighbours "
                  "(noisy-neighbour / OOM-kill risk moves to the node)."
                  % (section, key) if section == "limits" else
                  "Removing requests breaks scheduling and HPA maths.",
                  "Keep %s set; tune the value instead of deleting it." % section)
        for key in sorted(set(bsec) & set(asec)):
            bv, av = _quantity(bsec[key]), _quantity(asec[key])
            if bv and av and av < bv * 0.5:
                F.add("resource-%s-halved" % section, "medium", label,
                      "%s container %r resources.%s.%s: %s -> %s"
                      % (label, name, section, key, bsec[key], asec[key]),
                      "%s.%s cut by more than half; throttling/OOM risk."
                      % (section, key),
                      "Check p95/p99 usage before cutting headroom.")


def _check_probes(F, b, a, label, name):
    for probe, sev in (("readinessProbe", "high"), ("livenessProbe", "medium"),
                       ("startupProbe", "medium")):
        if b.get(probe) and not a.get(probe):
            F.add("probe-removed", sev, label,
                  "%s container %r %s removed" % (label, name, probe),
                  "Without a %s probe, Kubernetes cannot tell healthy "
                  "from running: traffic hits unready pods, or dead pods "
                  "are never restarted." % probe.replace("Probe", ""),
                  "Keep the probe; fix its path/threshold if it misfires.")
        elif b.get(probe) and a.get(probe) and b[probe] != a[probe]:
            bt = b[probe].get("failureThreshold", 3) if isinstance(b[probe], dict) else 3
            at = a[probe].get("failureThreshold", 3) if isinstance(a[probe], dict) else 3
            if isinstance(bt, int) and isinstance(at, int) and at >= bt * 3 and at - bt >= 5:
                F.add("probe-weakened", "medium", label,
                      "%s container %r %s.failureThreshold: %d -> %d"
                      % (label, name, probe, bt, at),
                      "Failure detection gets much slower; bad pods stay in rotation longer.",
                      "Keep detection time (period x threshold) within your error budget.")


def _check_env(F, b, a, label, name):
    benv = {e.get("name"): e for e in b.get("env") or [] if isinstance(e, dict)}
    aenv = {e.get("name"): e for e in a.get("env") or [] if isinstance(e, dict)}
    for key in sorted(set(benv) - set(aenv)):
        F.add("env-var-removed", "high", label,
              "%s container %r env %s removed" % (label, name, key),
              "Removing an env var silently reverts the app to its built-in "
              "default, which may point at the wrong place or disable a safeguard.",
              "Confirm the code no longer reads %s, or keep it set." % key)
    changed = [k for k in sorted(set(benv) & set(aenv))
               if benv[k].get("value") != aenv[k].get("value")
               or benv[k].get("valueFrom") != aenv[k].get("valueFrom")]
    secret_re = re.compile(
        r"(PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY|PRIVATE_?KEY|CREDENTIAL)",
        re.IGNORECASE)
    for key in sorted(aenv):
        entry = aenv[key]
        value = entry.get("value")
        if not secret_re.search(key or "") or not isinstance(value, str) \
                or not value or entry.get("valueFrom"):
            continue
        prev = benv.get(key) or {}
        if prev.get("value") == value and not prev.get("valueFrom"):
            continue  # pre-existing literal, not introduced by this change
        # Name only: never emit the value.
        F.add("plaintext-secret-env", "critical", label,
              "%s container %r env %s set to a literal value in the manifest"
              % (label, name, key),
              "A secret in plaintext in a manifest lands in git history, "
              "CI logs, and every clone; rotating it later does not un-leak it.",
              "Use valueFrom.secretKeyRef (or an external secrets store) "
              "and rotate the exposed value.")
    if changed:
        # Names only: values may be secrets.
        F.add("env-var-changed", "medium", label,
              "%s container %r env values changed: %s" % (label, name, changed),
              "Env value change is a config change: it takes effect on pod "
              "restart and is easy to fat-finger.",
              "Read each new value in full; canary like a deploy.")
    bfrom = {_fmt(e) for e in b.get("envFrom") or []}
    afrom = {_fmt(e) for e in a.get("envFrom") or []}
    if bfrom - afrom:
        F.add("env-from-removed", "medium", label,
              "%s container %r envFrom source removed" % (label, name),
              "A whole ConfigMap/Secret stops being injected as env vars.",
              "Confirm every key it provided is unused or provided elsewhere.")


def _check_security_context(F, b, a, label, name):
    bsc = b.get("securityContext") or {}
    asc = a.get("securityContext") or {}
    if asc.get("privileged") is True and bsc.get("privileged") is not True:
        F.add("privileged-container", "critical", label,
              "%s container %r securityContext.privileged -> true" % (label, name),
              "Privileged containers effectively have host root.",
              "Drop privileged; grant only the specific capability needed.")
    if asc.get("allowPrivilegeEscalation") is True and \
            bsc.get("allowPrivilegeEscalation") is not True:
        F.add("privilege-escalation-allowed", "high", label,
              "%s container %r allowPrivilegeEscalation -> true" % (label, name),
              "Allows setuid binaries to gain privileges inside the container.",
              "Keep allowPrivilegeEscalation: false.")
    if asc.get("runAsUser") == 0 and bsc.get("runAsUser") != 0:
        F.add("run-as-root", "high", label,
              "%s container %r runAsUser -> 0" % (label, name),
              "Container now runs as root.",
              "Run as a non-root UID.")
    bcaps = set(get(bsc, "capabilities", "add", default=[]) or [])
    acaps = set(get(asc, "capabilities", "add", default=[]) or [])
    dangerous = (acaps - bcaps) & {"ALL", "SYS_ADMIN", "NET_ADMIN", "SYS_PTRACE"}
    if dangerous:
        F.add("dangerous-capability-added", "critical", label,
              "%s container %r capabilities.add += %s" % (label, name, sorted(dangerous)),
              "Broad Linux capabilities are a container-escape path.",
              "Add only the narrow capability the process needs.")


def _check_pod_spec(F, before, after, label):
    bps, aps = pod_spec(before), pod_spec(after)
    if not bps and not aps:
        return
    if bps.get("tolerations") and not aps.get("tolerations"):
        F.add("tolerations-removed", "medium", label,
              "%s tolerations removed" % label,
              "Pods may no longer schedule onto tainted nodes; rollout can stall Pending.",
              "Confirm the taints are gone or keep the tolerations.")
    baff, aaff = bps.get("affinity") or {}, aps.get("affinity") or {}
    for key in ("podAntiAffinity", "nodeAffinity"):
        if baff.get(key) and not aaff.get(key):
            F.add("affinity-removed", "medium", label,
                  "%s affinity.%s removed" % (label, key),
                  "Placement guarantees disappear: replicas can pile onto "
                  "one node/AZ, so one failure takes them all.",
                  "Keep anti-affinity for anything that must survive a node loss.")
    if bps.get("nodeSelector") != aps.get("nodeSelector") and bps.get("nodeSelector"):
        F.add("node-selector-change", "medium", label,
              "%s nodeSelector: %s -> %s"
              % (label, _fmt(bps.get("nodeSelector")), _fmt(aps.get("nodeSelector"))),
              "Pods move to a different node pool (or nowhere, if no node matches).",
              "Confirm nodes carry the new labels and have capacity.")
    if bps.get("serviceAccountName") != aps.get("serviceAccountName") \
            and bps.get("serviceAccountName"):
        F.add("service-account-change", "high", label,
              "%s serviceAccountName: %s -> %s"
              % (label, bps.get("serviceAccountName"), aps.get("serviceAccountName")),
              "The workload's identity and API permissions change wholesale.",
              "Diff the two accounts' RBAC before switching.")
    if bps.get("hostNetwork") is not True and aps.get("hostNetwork") is True:
        F.add("host-network-enabled", "high", label,
              "%s hostNetwork -> true" % label,
              "Pod shares the host network namespace: port collisions and "
              "node-level exposure.",
              "Avoid hostNetwork unless the workload is node infrastructure.")
    # Volumes
    bvol = {v.get("name"): v for v in bps.get("volumes") or [] if isinstance(v, dict)}
    avol = {v.get("name"): v for v in aps.get("volumes") or [] if isinstance(v, dict)}
    for name in sorted(set(bvol) - set(avol)):
        F.add("volume-removed", "high", label,
              "%s volume %r removed" % (label, name),
              "A volume disappears; mounts referencing it break, and data "
              "on it may be lost.",
              "Confirm the data is migrated or disposable.")
    for name in sorted(set(bvol) & set(avol)):
        if bvol[name] != avol[name]:
            sev = "high" if ("persistentVolumeClaim" in bvol[name]
                             or "persistentVolumeClaim" in avol[name]) else "medium"
            F.add("volume-source-change", sev, label,
                  "%s volume %r source changed: %s -> %s"
                  % (label, name, _fmt({k: v for k, v in bvol[name].items() if k != "name"}),
                     _fmt({k: v for k, v in avol[name].items() if k != "name"})),
                  "Volume now points somewhere else; the app may start empty "
                  "or read another tenant's data.",
                  "Verify the new source holds the expected data before rollout.")
    bmounts = {(c.get("name"), m.get("mountPath"))
               for c in containers(before) for m in c.get("volumeMounts") or []
               if isinstance(m, dict)}
    amount = {(c.get("name"), m.get("mountPath"))
              for c in containers(after) for m in c.get("volumeMounts") or []
              if isinstance(m, dict)}
    for cname, path in sorted(bmounts - amount):
        F.add("volume-mount-removed", "high", label,
              "%s container %r mountPath %s removed" % (label, cname, path),
              "The app loses a mounted path (config, certs, or data).",
              "Confirm the app no longer reads %s." % path)


def _check_service(F, before, after, label):
    if before.get("kind") != "Service":
        return
    bports = {p.get("name", i): p for i, p in enumerate(get(before, "spec", "ports", default=[]) or [])}
    aports = {p.get("name", i): p for i, p in enumerate(get(after, "spec", "ports", default=[]) or [])}
    for name in sorted(set(bports) - set(aports), key=str):
        F.add("service-port-removed", "high", label,
              "%s spec.ports[%s] removed (port %s)" % (label, name, bports[name].get("port")),
              "Clients using this port break immediately.",
              "Keep the port until clients have migrated.")
    for name in sorted(set(bports) & set(aports), key=str):
        for field in ("port", "targetPort", "nodePort"):
            if bports[name].get(field) != aports[name].get(field) \
                    and bports[name].get(field) is not None:
                F.add("service-%s-change" % field.lower(), "high", label,
                      "%s spec.ports[%s].%s: %s -> %s"
                      % (label, name, field, bports[name].get(field), aports[name].get(field)),
                      "Port remapping breaks clients and probes that hard-code "
                      "the old number; a wrong targetPort blackholes traffic.",
                      "Add the new port alongside the old, migrate, then remove.")
    bt, at = get(before, "spec", "type", default="ClusterIP"), \
        get(after, "spec", "type", default="ClusterIP")
    if bt != at and at in ("LoadBalancer", "NodePort"):
        F.add("service-exposure-change", "medium", label,
              "%s spec.type: %s -> %s" % (label, bt, at),
              "Service becomes reachable from outside the cluster.",
              "Confirm this exposure is intended and firewalled.")


def _ingress_hosts(res):
    return [r.get("host") for r in get(res, "spec", "rules", default=[]) or []
            if isinstance(r, dict)]


def _check_ingress(F, before, after, label):
    if before.get("kind") != "Ingress":
        return
    bh, ah = _ingress_hosts(before), _ingress_hosts(after)
    if bh != ah:
        F.add("ingress-host-change", "high", label,
              "%s spec.rules hosts: %s -> %s" % (label, bh, ah),
              "Hostname change breaks DNS, TLS certs and every client "
              "bookmark/API base URL at once.",
              "Add the new host alongside the old; move DNS last.")
    if get(before, "spec", "tls") and not get(after, "spec", "tls"):
        F.add("ingress-tls-removed", "high", label,
              "%s spec.tls removed" % label,
              "TLS termination disappears: plaintext or broken HTTPS.",
              "Keep TLS configured for every host.")
    def backends(res):
        out = []
        for r in get(res, "spec", "rules", default=[]) or []:
            for p in get(r, "http", "paths", default=[]) or []:
                svc = get(p, "backend", "service", default={}) or {}
                out.append((r.get("host"), p.get("path"), svc.get("name"),
                            get(svc, "port", "number") or get(svc, "port", "name")))
        return out
    if backends(before) != backends(after) and bh == ah:
        F.add("ingress-backend-change", "medium", label,
              "%s backends: %s -> %s" % (label, _fmt(backends(before)), _fmt(backends(after))),
              "Traffic is repointed to a different Service/port.",
              "Confirm the new backend is Ready and serves the same paths.")


def _check_config_data(F, before, after, label):
    if before.get("kind") not in ("ConfigMap", "Secret"):
        return
    kind = before["kind"]
    for field in ("data", "stringData", "binaryData"):
        bdata = before.get(field) or {}
        adata = after.get(field) or {}
        if not isinstance(bdata, dict) or not isinstance(adata, dict):
            continue
        for key in sorted(set(bdata) - set(adata)):
            F.add("%s-key-removed" % kind.lower(), "high", label,
                  "%s %s key %r removed" % (label, field, key),
                  "Consumers reading %r get nothing: missing config or "
                  "credentials at next restart." % key,
                  "Grep consumers for %r before removing it." % key)
        changed = [k for k in sorted(set(bdata) & set(adata))
                   if bdata[k] != adata[k]]
        if changed:
            # Keys only, never values (Secrets especially).
            F.add("%s-value-changed" % kind.lower(),
                  "medium" if kind == "ConfigMap" else "high", label,
                  "%s %s values changed for keys: %s" % (label, field, changed),
                  "Config/credential rotation: consumers pick it up on "
                  "restart or reload, possibly at different times.",
                  "Canary the rotation; confirm old and new values both work "
                  "during the overlap.")


def _check_pdb(F, before, after, label):
    if before.get("kind") != "PodDisruptionBudget":
        return
    bmin, amin = get(before, "spec", "minAvailable"), get(after, "spec", "minAvailable")
    bmax, amax = get(before, "spec", "maxUnavailable"), get(after, "spec", "maxUnavailable")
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
        F.add("pdb-weakened", "high", label,
              "%s spec.minAvailable %s -> %s, maxUnavailable %s -> %s"
              % (label, bmin, amin, bmax, amax),
              "Weaker disruption budget lets node drains/upgrades take more "
              "replicas down simultaneously.",
              "Keep the PDB at least as strong as your availability target.")


def _check_hpa(F, before, after, label):
    if before.get("kind") != "HorizontalPodAutoscaler":
        return
    for field in ("minReplicas", "maxReplicas"):
        b, a = get(before, "spec", field), get(after, "spec", field)
        if not isinstance(b, int) or not isinstance(a, int) or b == a:
            continue
        ev = "%s spec.%s: %d -> %d" % (label, field, b, a)
        if field == "maxReplicas" and a <= b // 2:
            F.add("hpa-max-halved", "high", label, ev,
                  "Autoscaler ceiling at least halved: the next traffic peak "
                  "cannot scale out and will queue or shed load.",
                  "Check peak replica history before lowering the ceiling.")
        elif field == "minReplicas" and b >= 2 and a <= b // 2:
            F.add("hpa-min-halved", "medium", label, ev,
                  "Floor at least halved: less warm capacity, slower scale-up, "
                  "thinner redundancy at idle.",
                  "Confirm idle load fits the new floor with headroom.")
        elif a >= b * 3 and a - b >= 5:
            F.add("hpa-drastic-increase", "medium", label, ev,
                  "Autoscaler bound at least tripled: cost and downstream "
                  "load can spike far past today's envelope.",
                  "Confirm downstream capacity and budget at the new bound.")


def _check_pvc(F, before, after, label):
    if before.get("kind") == "PersistentVolumeClaim":
        bstor = _quantity(get(before, "spec", "resources", "requests", "storage"))
        astor = _quantity(get(after, "spec", "resources", "requests", "storage"))
        if bstor and astor and astor < bstor:
            F.add("pvc-storage-shrink", "critical", label,
                  "%s storage request: %s -> %s"
                  % (label, get(before, "spec", "resources", "requests", "storage"),
                     get(after, "spec", "resources", "requests", "storage")),
                  "PVCs cannot shrink; the apply fails or, worse, the volume "
                  "is recreated and data is lost.",
                  "Grow only. To shrink, migrate data to a new PVC explicitly.")
        if get(before, "spec", "storageClassName") != get(after, "spec", "storageClassName"):
            F.add("pvc-storage-class-change", "high", label,
                  "%s storageClassName: %s -> %s"
                  % (label, get(before, "spec", "storageClassName"),
                     get(after, "spec", "storageClassName")),
                  "storageClassName is immutable; changing it means a new "
                  "volume and a data migration, not an edit.",
                  "Create a new PVC and migrate; do not edit in place.")
        if (before.get("spec") or {}).get("accessModes") != \
                (after.get("spec") or {}).get("accessModes"):
            F.add("pvc-access-modes-change", "high", label,
                  "%s accessModes: %s -> %s"
                  % (label, get(before, "spec", "accessModes"),
                     get(after, "spec", "accessModes")),
                  "Access mode change can make the volume unmountable where "
                  "it is needed (e.g. ReadWriteMany -> ReadWriteOnce).",
                  "Confirm every consumer's mount mode still works.")
    if get(before, "spec", "volumeClaimTemplates") and \
            get(before, "spec", "volumeClaimTemplates") != \
            get(after, "spec", "volumeClaimTemplates"):
        F.add("volume-claim-template-change", "critical", label,
              "%s spec.volumeClaimTemplates changed" % label,
              "volumeClaimTemplates are immutable on a StatefulSet; this "
              "needs a recreate-and-migrate, with data at stake.",
              "Plan a StatefulSet recreation with an explicit data migration.")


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
            F.add("rbac-wildcard-added", "critical", label,
                  "%s rules gain '*' in: %s" % (label, sorted(new_wild)),
                  "Wildcard RBAC is effectively admin over that scope; a "
                  "compromised workload inherits it.",
                  "Grant the exact verbs/resources needed, nothing wider.")
        brules = {_fmt(r) for r in before.get("rules") or []}
        arules = {_fmt(r) for r in after.get("rules") or []}
        if arules - brules and not new_wild:
            F.add("rbac-rules-added", "medium", label,
                  "%s gains %d rule(s)" % (label, len(arules - brules)),
                  "New permissions widen the blast radius of a compromise.",
                  "Review each new rule for least privilege.")
    if kind in ("RoleBinding", "ClusterRoleBinding"):
        brole = get(before, "roleRef", "name")
        arole = get(after, "roleRef", "name")
        if arole == "cluster-admin" and brole != "cluster-admin":
            F.add("rbac-cluster-admin-binding", "critical", label,
                  "%s roleRef: %s -> cluster-admin" % (label, brole),
                  "Binding cluster-admin hands over the whole cluster.",
                  "Bind a scoped Role instead; cluster-admin is break-glass only.")
        bsubj = {_fmt(s) for s in before.get("subjects") or []}
        asubj = {_fmt(s) for s in after.get("subjects") or []}
        if asubj - bsubj:
            F.add("rbac-subjects-added",
                  "high" if arole == "cluster-admin" else "medium", label,
                  "%s subjects added: %s" % (label, sorted(asubj - bsubj)),
                  "New subjects inherit this binding's permissions.",
                  "Confirm each new subject should hold these permissions.")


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


def _check_networkpolicy(F, before, after, label):
    if before.get("kind") != "NetworkPolicy":
        return
    for direction in ("ingress", "egress"):
        if _netpol_allow_all(after, direction) and \
                not _netpol_allow_all(before, direction):
            F.add("networkpolicy-allow-all", "high", label,
                  "%s spec.%s now allows all peers" % (label, direction),
                  "An allow-all rule quietly cancels the policy's protection.",
                  "Scope peers to the namespaces/pods that need access.")
    btypes = set(get(before, "spec", "policyTypes", default=[]) or [])
    atypes = set(get(after, "spec", "policyTypes", default=[]) or [])
    if btypes - atypes:
        F.add("networkpolicy-types-removed", "medium", label,
              "%s policyTypes removed: %s" % (label, sorted(btypes - atypes)),
              "Dropping a policyType stops enforcing that direction entirely.",
              "Keep both directions enforced unless deliberately opening one.")


def _flatten(obj, prefix="", out=None):
    out = {} if out is None else out
    if isinstance(obj, dict):
        for k, v in obj.items():
            _flatten(v, "%s.%s" % (prefix, k) if prefix else str(k), out)
    else:
        out[prefix] = obj
    return out


def _check_app_config(F, before, after, label):
    if after.get("kind") != "AppConfig":
        return
    b = _flatten(before.get("data") or {})
    a = _flatten(after.get("data") or {})
    for key in sorted(set(b) & set(a)):
        leaf = key.rsplit(".", 1)[-1].lower()
        bv, av = b[key], a[key]
        if "retr" in leaf and isinstance(bv, (int, float)) \
                and isinstance(av, (int, float)) and av >= 3 and av > bv:
            sev = "high" if av >= 2 * bv or av >= 5 else "medium"
            F.add("retry-amplification", sev, label,
                  "%s %s: %s -> %s retries" % (label, key, bv, av),
                  "More retries against a struggling dependency multiply "
                  "its load exactly when it can least afford it (retry storm).",
                  "Cap retries, keep exponential backoff with jitter, and "
                  "budget retries as a fraction of requests.")
        if "timeout" in leaf and isinstance(bv, (int, float)) \
                and isinstance(av, (int, float)) and bv > 0 and av >= 3 * bv:
            F.add("timeout-blowup", "high" if av >= 10 * bv else "medium",
                  label, "%s %s: %s -> %s" % (label, key, bv, av),
                  "A much longer timeout holds threads/connections hostage "
                  "and delays failure detection and failover.",
                  "Keep timeouts inside the caller's deadline budget.")
        if "circuit_breaker" in leaf and bv is True and av is False:
            F.add("circuit-breaker-disabled", "high", label,
                  "%s %s: true -> false" % (label, key),
                  "Disabling the breaker removes the mechanism that stops "
                  "hammering a failing dependency.",
                  "Keep the breaker on; tune its thresholds instead.")
        if "backoff" in leaf and isinstance(bv, str) and isinstance(av, str) \
                and "exponential" in bv and "exponential" not in av:
            F.add("retry-backoff-removed", "high", label,
                  "%s %s: %s -> %s" % (label, key, bv, av),
                  "Retries without exponential backoff synchronise into "
                  "thundering herds.",
                  "Restore exponential backoff with jitter.")
        numeric = isinstance(bv, (int, float)) and not isinstance(bv, bool) \
            and isinstance(av, (int, float)) and not isinstance(av, bool)
        if numeric and bv > 0 and ("pool" in leaf or "max_connections" in leaf):
            if av >= 3 * bv:
                F.add("connection-pool-blowup",
                      "high" if av >= 5 * bv else "medium", label,
                      "%s %s: %s -> %s" % (label, key, bv, av),
                      "A much larger pool per replica multiplies total "
                      "connections against the downstream (replicas x pool "
                      "is the real number); databases fail by connection "
                      "exhaustion long before CPU.",
                      "Size replicas x pool against the downstream's "
                      "connection budget before raising either.")
            elif 0 < av * 3 <= bv:
                F.add("connection-pool-starvation", "medium", label,
                      "%s %s: %s -> %s" % (label, key, bv, av),
                      "Cutting the pool to a third or less queues requests "
                      "inside the process, where the queueing is invisible "
                      "to load-balancer and HPA signals.",
                      "Confirm peak concurrency fits the smaller pool, or "
                      "shed load explicitly instead.")
        if numeric and bv > 0 and any(t in leaf for t in
                                      ("queue", "backlog")):
            if av >= 3 * bv:
                F.add("queue-depth-blowup",
                      "high" if av >= 10 * bv else "medium", label,
                      "%s %s: %s -> %s" % (label, key, bv, av),
                      "A much deeper queue converts overload from fast, "
                      "visible rejection into silent latency and memory "
                      "growth; queued work is often stale by the time it "
                      "runs, and retries pile onto it.",
                      "Keep queues shallow and shed or reject early; "
                      "alert on queue age, not just depth.")
            elif av * 4 <= bv:
                F.add("queue-capacity-cut", "medium", label,
                      "%s %s: %s -> %s" % (label, key, bv, av),
                      "Cutting queue capacity to a quarter or less sheds "
                      "work that previously waited; producers that assumed "
                      "buffering now see errors at peak.",
                      "Check producers handle rejection, or stage the cut.")
        if numeric and bv > 0 and any(t in leaf for t in
                                      ("concurrency", "max_workers",
                                       "worker_threads", "max_in_flight",
                                       "max_inflight")):
            if av >= 3 * bv:
                F.add("concurrency-blowup",
                      "high" if av >= 5 * bv else "medium", label,
                      "%s %s: %s -> %s" % (label, key, bv, av),
                      "Tripling in-flight concurrency triples instantaneous "
                      "load on every downstream and removes the backpressure "
                      "that was protecting them.",
                      "Raise concurrency in steps while watching downstream "
                      "saturation, not just local throughput.")
            elif 0 < av * 3 <= bv:
                F.add("concurrency-cut", "medium", label,
                      "%s %s: %s -> %s" % (label, key, bv, av),
                      "Cutting concurrency to a third or less caps "
                      "throughput regardless of replica count and can "
                      "starve latency-sensitive paths sharing the pool.",
                      "Verify peak demand fits, or split pools by priority.")
        if numeric and "rate_limit" in leaf and bv > 0:
            if av == 0:
                F.add("rate-limit-removed", "high", label,
                      "%s %s: %s -> 0 (unlimited)" % (label, key, bv),
                      "Zero usually means no limit: the protection against "
                      "a retrying or abusive caller disappears entirely.",
                      "Keep a finite limit; raise it deliberately instead.")
            elif av >= 3 * bv:
                F.add("rate-limit-blowup", "medium", label,
                      "%s %s: %s -> %s" % (label, key, bv, av),
                      "Tripling an admitted rate triples worst-case load "
                      "the downstream must absorb from this caller.",
                      "Confirm the downstream budget covers the new rate "
                      "times replica count.")
        key_l = key.lower()
        if numeric and bv > 0 and "ttl" in leaf and \
                ("cache" in key_l
                 or leaf in ("ttl", "ttl_seconds", "ttl_ms",
                             "cache_ttl", "cache_ttl_seconds")):
            if av == 0 or av * 4 <= bv:
                F.add("cache-ttl-cut",
                      "high" if av == 0 or av * 10 <= bv else "medium",
                      label, "%s %s: %s -> %s" % (label, key, bv, av),
                      "Cutting cache TTL to a quarter or less (or zero) "
                      "sends the traffic the cache was absorbing straight "
                      "to the origin; expiries that were spread out can "
                      "synchronise into a stampede.",
                      "Stage the cut, add request coalescing / stale-"
                      "while-revalidate, and watch origin load, not just "
                      "hit rate.")
            elif av >= 4 * bv:
                F.add("cache-ttl-blowup",
                      "high" if av >= 10 * bv else "medium", label,
                      "%s %s: %s -> %s" % (label, key, bv, av),
                      "A much longer cache TTL serves stale data for far "
                      "longer; revocations, price/config changes, and "
                      "bad writes stay visible until expiry, and rollback "
                      "does not purge what is already cached.",
                      "Confirm the staleness budget allows it and that "
                      "there is a purge/invalidation path.")
        if "cache" in key_l and leaf in ("enabled", "cache_enabled") \
                and bv is True and av is False:
            F.add("cache-disabled", "high", label,
                  "%s %s: true -> false" % (label, key),
                  "Disabling the cache moves its entire absorbed load "
                  "onto the origin at once; origins sized for cache "
                  "misses rarely survive cache-off traffic.",
                  "Shed or rate-limit first, or disable for a small "
                  "cohort while watching origin saturation.")
        if numeric and bv > 0 and "batch" in leaf and any(
                t in leaf for t in ("size", "count", "limit", "max")):
            if av >= 3 * bv:
                F.add("batch-size-blowup",
                      "high" if av >= 5 * bv else "medium", label,
                      "%s %s: %s -> %s" % (label, key, bv, av),
                      "A much larger batch multiplies memory per flush, "
                      "payload size against the downstream, and the blast "
                      "radius of one poison record failing the whole batch.",
                      "Raise in steps; check memory headroom and the "
                      "downstream's max payload / timeout at the new size.")
            elif 0 < av * 3 <= bv:
                F.add("batch-size-cut", "medium", label,
                      "%s %s: %s -> %s" % (label, key, bv, av),
                      "Cutting batch size to a third or less multiplies "
                      "request/flush overhead and can cap throughput "
                      "below the arrival rate, growing lag silently.",
                      "Verify throughput at the smaller batch still "
                      "exceeds peak arrival rate.")
        if numeric and 0 <= bv <= 100 and 0 <= av <= 100 and (
                "rollout" in key_l
                or ("flag" in key_l and ("percent" in leaf
                                         or "percentage" in leaf))):
            if av == 100 and bv <= 25:
                F.add("flag-rollout-blowup", "high", label,
                      "%s %s: %s%% -> 100%%" % (label, key, bv),
                      "Jumping a rollout from a small cohort straight to "
                      "100% skips every intermediate signal; the new path "
                      "meets full traffic, full data variety, and full "
                      "load for the first time simultaneously.",
                      "Step through intermediate cohorts with a named "
                      "metric and dwell time at each step.")
            elif av - bv >= 40 or (bv > 0 and av >= 5 * bv and av >= 50):
                F.add("flag-rollout-blowup", "medium", label,
                      "%s %s: %s%% -> %s%%" % (label, key, bv, av),
                      "A large single-step rollout increase exposes far "
                      "more traffic to the new path before the previous "
                      "cohort's signal can be read.",
                      "Increase in smaller steps and let each cohort's "
                      "metrics settle before the next.")
        if "feature" in key.lower() and isinstance(bv, bool) \
                and isinstance(av, bool) and bv != av:
            F.add("feature-flag-flip", "medium", label,
                  "%s %s: %s -> %s" % (label, key, bv, av),
                  "A flag flip is a launch, not a config tweak: it can "
                  "enable an untested code path for all traffic at once, "
                  "and flipping back may not undo data it wrote.",
                  "Roll out to a small cohort first, name the metric "
                  "that decides, and check the off path still works.")


def compare_pair(F, before, after):
    label = res_label(after)
    _check_replicas(F, before, after, label)
    _check_strategy(F, before, after, label)
    _check_selector_and_labels(F, before, after, label)
    _check_containers(F, before, after, label)
    _check_pod_spec(F, before, after, label)
    _check_service(F, before, after, label)
    _check_ingress(F, before, after, label)
    _check_config_data(F, before, after, label)
    _check_pdb(F, before, after, label)
    _check_hpa(F, before, after, label)
    _check_pvc(F, before, after, label)
    _check_rbac(F, before, after, label)
    _check_networkpolicy(F, before, after, label)
    _check_app_config(F, before, after, label)


DELETE_SEVERITY = {
    "Namespace": "critical", "PersistentVolumeClaim": "critical",
    "PersistentVolume": "critical", "Deployment": "high",
    "StatefulSet": "high", "DaemonSet": "high", "Service": "high",
    "Ingress": "high", "ConfigMap": "high", "Secret": "high",
    "PodDisruptionBudget": "high", "NetworkPolicy": "high",
    "HorizontalPodAutoscaler": "medium", "Role": "medium",
    "ClusterRole": "medium", "RoleBinding": "medium",
    "ClusterRoleBinding": "medium",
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
            F.add("namespace-change", "critical", res_label(a),
                  "%s -> %s (namespace %s -> %s)"
                  % (res_label(b), res_label(a), res_id(b)[1], res_id(a)[1]),
                  "Moving namespaces breaks DNS names, NetworkPolicies, "
                  "RBAC, quotas and every hard-coded reference at once.",
                  "Treat as a migration: dual-run, move traffic, then delete.")
            pairs.append((b, a))
            touched.append(a)
    still_a = [a for idx, a in enumerate(only_a) if idx not in used_a]

    for b, a in pairs:
        compare_pair(F, b, a)
    for b in still_b:
        kind = b.get("kind")
        F.add(DELETE_RULE.get(kind, "resource-deleted"),
              DELETE_SEVERITY.get(kind, "medium"), res_label(b),
              "%s deleted" % res_label(b),
              "Deleting a %s removes its protection/function immediately; "
              "dependents fail at their next restart or request." % kind,
              "Confirm nothing references it; prefer deprecate-then-delete.")
        touched.append(b)
    for a in still_a:
        kind = a.get("kind")
        sev = "medium" if kind in ("ClusterRoleBinding", "ClusterRole",
                                   "NetworkPolicy", "Namespace") else "low"
        F.add("resource-created", sev, res_label(a),
              "%s created" % res_label(a),
              "New %s." % kind,
              "Review new resources for least privilege and ownership labels.")
        if kind in ("RoleBinding", "ClusterRoleBinding") and \
                get(a, "roleRef", "name") == "cluster-admin":
            F.add("rbac-cluster-admin-binding", "critical", res_label(a),
                  "%s binds cluster-admin" % res_label(a),
                  "Binding cluster-admin hands over the whole cluster.",
                  "Bind a scoped Role instead.")
        if kind in ("Role", "ClusterRole") and _rbac_wildcards(a):
            F.add("rbac-wildcard-added", "critical", res_label(a),
                  "%s created with '*' in: %s"
                  % (res_label(a), sorted(_rbac_wildcards(a))),
                  "Wildcard RBAC is effectively admin over that scope.",
                  "Grant the exact verbs/resources needed.")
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
            res_id(w)[1] == svc_ns and
            all(pod_labels(w).get(k) == v for k, v in sel.items())
            for w in workloads)
        if workloads and not matched:
            F.add("service-selector-no-endpoints", "critical", res_label(svc),
                  "%s spec.selector %s matches no workload pod labels in "
                  "namespace %s" % (res_label(svc), _fmt(sel), svc_ns),
                  "Service has zero endpoints: every request to it fails.",
                  "Align Service selector with pod template labels.")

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
    (r"replicas:\s*0\s*$", "+", "replicas-to-zero", "critical",
     "Diff sets replicas to 0: workload goes fully offline."),
    (r"image:\s*\S+:latest\s*$", "+", "image-latest-or-untagged", "high",
     "Diff introduces an image pinned to 'latest'."),
    (r"image:\s*[^\s:@]+(/[^\s:@]+)*\s*$", "+", "image-latest-or-untagged", "high",
     "Diff introduces an untagged image (implicitly 'latest')."),
    (r"maxUnavailable:\s*100%", "+", "strategy-max-unavailable-100", "critical",
     "Diff sets maxUnavailable to 100%."),
    (r"verbs:\s*\[.*\*\]", "+", "rbac-wildcard-added", "critical",
     "Diff grants wildcard verbs."),
    (r"cluster-admin", "+", "rbac-cluster-admin-binding", "critical",
     "Diff references cluster-admin."),
    (r"privileged:\s*true", "+", "privileged-container", "critical",
     "Diff makes a container privileged."),
    (r"kind:\s*PodDisruptionBudget", "-", "pdb-deleted", "high",
     "Diff removes a PodDisruptionBudget."),
    (r"kind:\s*NetworkPolicy", "-", "networkpolicy-deleted", "high",
     "Diff removes a NetworkPolicy."),
    (r"kind:\s*PersistentVolumeClaim", "-", "pvc-deleted", "critical",
     "Diff removes a PersistentVolumeClaim (data loss risk)."),
    (r"(readinessProbe|livenessProbe|startupProbe):", "-", "probe-removed", "high",
     "Diff removes a probe."),
    (r"limits:", "-", "resource-limits-removed", "high",
     "Diff removes resource limits."),
    (r"namespace:\s*\S+", "+", "namespace-change", "medium",
     "Diff sets/changes a namespace (verify this is not a move)."),
    (r"selector:", "-", "selector-change", "high",
     "Diff removes/changes a selector."),
    (r"host:\s*\S+", "+", "ingress-host-change", "medium",
     "Diff sets/changes an ingress host."),
    # Plan-text rules (side "*": scan every line; also catches migration
    # plans and terraform plan output pasted in as text).
    (r"(?i)\bDROP\s+(COLUMN|TABLE)\b", "*", "destructive-ddl", "critical",
     "Destructive DDL: dropping a column/table is irreversible for any "
     "binary still reading it, and rollback cannot restore the data."),
    (r"(?i)\bTRUNCATE\s+TABLE\b", "*", "destructive-ddl", "critical",
     "TRUNCATE destroys all rows; there is no rollback."),
    (r"will be destroyed", "*", "resource-destroy", "critical",
     "Plan destroys a resource; if it holds data, confirm a final "
     "snapshot/backup exists and deletion protection was removed on purpose."),
    (r"Plan:.*\b[1-9]\d* to destroy\b", "*", "resource-destroy", "critical",
     "Plan destroys resources; verify each destroy is intended and data "
     "is snapshotted before apply."),
    (r"skip_final_snapshot\s*=\s*true", "*", "resource-destroy", "critical",
     "skip_final_snapshot=true: destroying this database leaves no snapshot."),
]


def analyse_diff(text):
    F = Findings()
    files, added, removed = [], [], []
    for line in text.splitlines():
        if line.startswith("+++ ") or line.startswith("--- "):
            path = line[4:].strip()
            if path.startswith(("a/", "b/")):
                files.append(path[2:])
            elif path != "/dev/null":
                files.append(path)
        elif line.startswith("+") and not line.startswith("+++"):
            added.append(line[1:])
        elif line.startswith("-") and not line.startswith("---"):
            removed.append(line[1:])
    added_text = "\n".join(added)
    all_lines = text.splitlines()
    for pattern, side, rule, sev, msg in _DIFF_RULES:
        lines = added if side == "+" else removed if side == "-" else all_lines
        for body in lines:
            if re.search(pattern, body):
                if side == "-" and body.strip() and body.strip() in added_text:
                    continue
                F.add(rule, sev, "(diff)", "%s %s" % (side, body.strip()), msg,
                      "Re-run with --before/--after manifests for a semantic check.")
                break
    blast = {
        "resources_touched": len(set(files)),
        "resources": sorted(set(files)),
        "namespaces": [], "kinds": [],
        "replicas_before": None, "replicas_after": None,
        "stateful": any("pvc" in f.lower() or "stateful" in f.lower() for f in files),
        "lines_added": len(added), "lines_removed": len(removed),
    }
    return F, blast


GATE = {
    "low": "proceed",
    "medium": "proceed-with-verification",
    "high": "human-approval-required",
    "critical": "stop-human-approval-required",
}


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Deterministic change-risk check for k8s manifests/diffs.")
    ap.add_argument("--before", help="before manifests (file or directory)")
    ap.add_argument("--after", help="after manifests (file or directory)")
    ap.add_argument("--diff", help="unified diff file ('-' for stdin)")
    ap.add_argument("--fail-on", choices=SEVERITIES,
                    help="exit 2 if risk is at or above this level")
    args = ap.parse_args(argv)
    try:
        if args.diff:
            text = sys.stdin.read() if args.diff == "-" else \
                open(args.diff, encoding="utf-8").read()
            F, blast = analyse_diff(text)
            mode = "diff"
        elif args.before and args.after:
            F, blast = analyse(load_resources(args.before),
                               load_resources(args.after))
            mode = "manifests"
        else:
            ap.error("give --before and --after, or --diff")
    except (YamlError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    level = F.risk_level()
    findings = sorted(F.items, key=lambda f: (-SEV_RANK[f["severity"]],
                                              f["rule"], f["resource"]))
    print(json.dumps({
        "risk_level": level, "gate": GATE[level], "mode": mode,
        "findings": findings, "blast_radius": blast,
    }, indent=2))
    if args.fail_on and SEV_RANK[level] >= SEV_RANK[args.fail_on]:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
