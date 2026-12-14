"""Reads the cost of a run's sessions from OpenCode's database, for `lead`'s line in `runs.jsonl`.

`lead` runs `python3 ~/.config/opencode/scripts/cost.py start` when a run starts. It prints the cost in USD of
`lead`'s own session so far (`OPENCODE_SESSION_ID`, which OpenCode sets for the shell tool).
`cost.py run --since <that figure> <session ID>...` prints, as one JSON object:

- `sessions`: the cost of each session named, its own steps only (a parent's cost excludes its children's);
- `lead`: the growth of `lead`'s session cost since `--since`;
- `usd`: the sum of those figures;
- `missing`: the sessions the database does not hold, when there are any.

A figure is null when its session used tokens at a cost of 0: the context declares no price for the model and the
provider reported none (Lyceum). Then `usd` is null too. A figure that cannot be read is left out, and so is `usd`.

The database is the file `opencode debug paths db` names, else `opencode.db` in OpenCode's data directory. The
script reads the table `session_v2` (`id`, `cost`, `tokens_*`), which OpenCode does not document (SPEC.md §10).
"""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

TOKENS = "coalesce(tokens_input,0) + coalesce(tokens_output,0) + coalesce(tokens_reasoning,0)" \
         " + coalesce(tokens_cache_read,0) + coalesce(tokens_cache_write,0)"


def database() -> Path:
    """The path of OpenCode's database: what `opencode debug paths db` prints, else the default of OpenCode."""
    try:
        printed = subprocess.run(["opencode", "debug", "paths", "db"], capture_output=True, text=True, timeout=60,
                                 check=True).stdout.split()
        if printed and Path(printed[-1]).is_file():
            return Path(printed[-1])
    except (OSError, subprocess.SubprocessError):
        pass
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "opencode"
    return data / (os.environ.get("OPENCODE_DB") or "opencode.db")


def read(connection: sqlite3.Connection, session: str) -> tuple[float, int] | None:
    """The cost of a session and the tokens it used, or None when the database does not hold it."""
    row = connection.execute(f"select cost, {TOKENS} from session_v2 where id = ?", (session,)).fetchone()
    return None if row is None or row[0] is None else (float(row[0]), int(row[1]))


def figure(cost: float, tokens: int) -> float | None:
    """The cost as recorded: None for tokens used at a cost of 0, which means that nothing priced them."""
    return None if cost == 0 and tokens > 0 else round(cost, 6)


def lead_session() -> str:
    session = os.environ.get("OPENCODE_SESSION_ID")
    if not session:
        sys.exit("OPENCODE_SESSION_ID is not set: run this from the shell tool of lead's session.")
    return session


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Print the cost of a run's sessions from OpenCode's database.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("start", help="print the cost of lead's session so far")
    run = commands.add_parser("run", help="print the cost of the sessions of a run, of lead's part and the sum")
    run.add_argument("--since", type=float, help="what `start` printed when the run started")
    run.add_argument("sessions", nargs="*", help="the session ID of each agent the run started")
    args = parser.parse_args(argv)

    path = database()
    try:
        connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        if args.command == "start":
            found = read(connection, lead_session())
            if found is None:
                sys.exit(f"{path} holds no session {lead_session()}.")
            print(json.dumps(round(found[0], 6)))
            return
        result: dict = {"sessions": {}}
        missing = []
        for session in args.sessions:
            found = read(connection, session)
            if found is None:
                missing.append(session)
            else:
                result["sessions"][session] = figure(*found)
        lead = read(connection, os.environ["OPENCODE_SESSION_ID"]) \
            if args.since is not None and os.environ.get("OPENCODE_SESSION_ID") else None
    except sqlite3.Error as error:
        sys.exit(f"Cannot read {path}: {error}")
    if lead is not None and lead[0] >= args.since:
        result["lead"] = None if figure(*lead) is None else round(lead[0] - args.since, 6)
    figures = list(result["sessions"].values()) + ([result["lead"]] if "lead" in result else [])
    if not missing and "lead" in result:
        result["usd"] = None if None in figures else round(sum(figures), 6)
    if missing:
        result["missing"] = missing
    print(json.dumps(result))


if __name__ == "__main__":
    main()
