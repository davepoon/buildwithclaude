"""Present a single local Pitstop handoff without giving the agent the full history."""

import argparse
import json
import re
import subprocess


def brief(data, focus):
    if focus:
        result = {"id": data["id"], "status": data["status"]}
        if data["status"] == "paused":
            result.update({k: data.get(k) for k in ("goal", "note", "facts", "activity", "reason")})
            steps = data["steps"]
            result["latest"] = {k: steps[-1][k] for k in ("step", "result", "next")} if steps else None
        return result
    result = {"phase": data["phase"], "hold": data["hold"]}
    if data["hold"] is False and data["phase"] in {"running", "prepared"} and data["task"]:
        result.update(briefing=data["briefing"], task=data["task"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--focus", metavar="ID", help="inspect a saved Focus checkpoint instead of the queue")
    key = parser.parse_args().focus
    if key is not None and not re.fullmatch("[a-f0-9]{12}", key):
        parser.error("Expected a 12-character Pitstop Focus ID.")
    command = ["focus", "--status", key] if key else ["brief"]
    try:
        response = subprocess.run(
            ["pitstop", *command, "--json"], capture_output=True, check=True, timeout=10, stdin=subprocess.DEVNULL
        )
        view = brief(json.loads(response.stdout), key)
    except FileNotFoundError:
        parser.error("Install pitstop-queue 0.3 or later and put pitstop on PATH.")
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, IndexError):
        parser.error("Cannot read a Pitstop brief. Check the project directory, task ID and CLI version.")
    output = json.dumps(view, ensure_ascii=False)
    if len(output.encode()) > 10000:
        parser.error("Brief too large to display safely. Review the task locally.")
    print(output)


if __name__ == "__main__":
    main()
