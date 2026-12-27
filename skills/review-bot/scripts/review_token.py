#!/usr/bin/env python3
"""Mint a GitHub App installation token and report the app's identity.

Usage: python3 scripts/review_token.py token --client-id ID OWNER/REPO
       python3 scripts/review_token.py whoami (--client-id ID | --tracker FILE) OWNER/REPO

Inputs: the app's client id, the repository the token is scoped to (always
named; never inferred from a remote), and the app's private key, resolved as
--key, then REVIEW_BOT_KEY, then ~/.config/review-bot/<client id>.pem, then
~/.config/review-bot/key.pem. --api or REVIEW_BOT_API replaces the forge base
(default https://api.github.com; a base ending in /api/v3 is GitHub
Enterprise). REVIEW_BOT_CACHE_DIR replaces ~/.cache/review-bot, where minted
tokens live under <client id>/<owner>/<repo>.json (directories 700, files
600) and are reused while more than five minutes remain; REVIEW_BOT_NO_CACHE=1
always mints. --tracker reads the Reviewing identity block in the checkout's
docs/agents/issue-tracker.md.

`token` prints the installation token, and nothing else, on stdout. `whoami`
prints the app's name and slug, its REST login (<slug>[bot]), its GraphQL
login read with the minted token, the installation id and permissions, and
the review-token command a publisher runs to obtain the token. A cached token
the probe refuses is dropped and minted again, once.

Exit 0: success.
Exit 1: the forge answered and refused: the app is not installed on the
        repository, HTTP 401/403/404, or the minted token failed the probe.
Exit 2: no answer or no local input: key missing or unreadable, openssl absent
        or refusing the key, network or TLS failure, naming the failing
        command on stderr.
With `whoami --handoff AUTHENTICATED_LOGIN`, stdout carries the JSON identity
packet. Provider failures also exit 0 with the authenticated login, an empty
token command and the failure reason in publication.fallback_reason.
Other modes print failures on stderr. Tokens stay out of subprocess arguments.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import http.client
import json
import os
import re
import shlex
import ssl
import stat
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_API = "https://api.github.com"
CACHE_MARGIN = 300
TLS_HINT = (
    "TLS certificate verification failed; on a python.org macOS build run "
    "Install Certificates.command, or point SSL_CERT_FILE at a CA bundle"
)


class Refused(Exception):
    """The forge answered and refused: exit 1."""


class Unavailable(Exception):
    """No answer or no local input: exit 2."""


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def split_repo(value: str) -> tuple[str, str]:
    owner, sep, name = value.partition("/")
    if (not sep or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", owner)
            or not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or name in (".", "..")):
        raise argparse.ArgumentTypeError("repository must be OWNER/REPO")
    return owner, name


def client_id(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value):
        raise argparse.ArgumentTypeError("invalid reviewing app client id")
    return value


def tracker_client_id(path: Path) -> str:
    limit = 1024 * 1024
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
        with os.fdopen(fd, "rb") as tracker:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise Unavailable("reviewing identity tracker must be a regular file")
            data = tracker.read(limit + 1)
            if len(data) > limit:
                raise Unavailable("reviewing identity tracker exceeds 1 MiB")
            lines = data.decode("utf-8").splitlines()
    except (OSError, UnicodeError) as error:
        raise Unavailable(f"could not read reviewing identity: {error}") from error
    section = False
    fence = ""
    fields = {}
    for line in lines:
        marker = re.fullmatch(r" {0,3}(`{3,}|~{3,})(.*)", line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
            continue
        if marker and (marker[1][0] == "~" or "`" not in marker[2]):
            fence = marker[1]
            continue
        heading = re.fullmatch(r" {0,3}(#{1,2})(?:[ \t]+(.*)|$)", line)
        if heading:
            title = (heading[2] or "").strip()
            section = heading[1] == "##" and re.fullmatch(r"Reviewing identity(?:[ \t]+#+)?", title) is not None
        if section:
            field = re.fullmatch(r" {0,3}- \*\*(Reviewing app|Client id)\*\*:[ \t]*(.*)", line.rstrip())
            if field:
                name, value = field.groups()
                if name in fields:
                    raise Unavailable(f"duplicate {name} in reviewing identity")
                fields[name] = value
    if not fields.get("Reviewing app") or not fields.get("Client id"):
        raise Unavailable("missing reviewing app or client id in tracker doc")
    try:
        return client_id(fields["Client id"])
    except argparse.ArgumentTypeError as error:
        raise Unavailable(str(error)) from error


def graphql_url(api: str) -> str:
    base = api.rstrip("/")
    if base.endswith("/api/v3"):
        return base[: -len("/api/v3")] + "/api/graphql"
    return base + "/graphql"


def resolve_key(option: str | None, client_id: str) -> Path:
    if option:
        candidates = [Path(option)]
    elif os.environ.get("REVIEW_BOT_KEY"):
        candidates = [Path(os.environ["REVIEW_BOT_KEY"])]
    else:
        config = Path("~/.config/review-bot").expanduser()
        candidates = [config / f"{client_id}.pem", config / "key.pem"]
    for path in candidates:
        if path.is_file():
            return path
    raise Unavailable("key not found at " + " or ".join(str(p) for p in candidates))


def warn_if_shared(key: Path) -> None:
    try:
        mode = stat.S_IMODE(key.stat().st_mode)
    except OSError:
        return
    if mode & 0o077:
        print(f"review_token: warning: {key} is readable by other users; chmod 600 it", file=sys.stderr)


def app_jwt(key: Path, client_id: str) -> str:
    warn_if_shared(key)
    now = int(dt.datetime.now(dt.timezone.utc).timestamp())
    header = b64url(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
    claims = b64url(
        json.dumps({"iat": now - 60, "exp": now + 540, "iss": client_id}, separators=(",", ":")).encode()
    )
    signing_input = f"{header}.{claims}".encode("ascii")
    command = ["openssl", "dgst", "-sha256", "-sign", str(key)]
    try:
        with open(key, "rb"):
            pass
    except OSError as error:
        raise Unavailable(f"key unreadable at {key}: {error.strerror}") from error
    try:
        result = subprocess.run(command, input=signing_input, capture_output=True, check=False)
    except OSError as error:
        raise Unavailable(f"{shlex.join(command)} could not run: {error.strerror}") from error
    if result.returncode != 0 or not result.stdout:
        detail = result.stderr.decode("utf-8", "replace").strip().splitlines()
        reason = detail[-1] if detail else f"exit {result.returncode}"
        raise Unavailable(f"signing failed with {shlex.join(command)}: {reason} (not an app private key?)")
    return f"{header}.{claims}.{b64url(result.stdout)}"


def request(url: str, bearer: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {
        "Authorization": f"Bearer {bearer}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "review-bot",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            payload = response.read()
    except urllib.error.HTTPError as error:
        try:
            message = json.loads(error.read().decode("utf-8", "replace")).get("message", "")
        except (ValueError, AttributeError, OSError, http.client.HTTPException):
            message = ""
        raise Refused(f"forge refused {req.get_method()} {url}: HTTP {error.code}: {message or error.reason}") from error
    except urllib.error.URLError as error:
        if isinstance(error.reason, ssl.SSLCertVerificationError):
            raise Unavailable(f"{req.get_method()} {url}: {TLS_HINT}") from error
        raise Unavailable(f"{req.get_method()} {url}: network failure: {error.reason}") from error
    except (OSError, http.client.HTTPException) as error:
        raise Unavailable(f"{req.get_method()} {url}: network failure: {error}") from error
    try:
        document = json.loads(payload.decode("utf-8"))
    except ValueError as error:
        raise Unavailable(f"{req.get_method()} {url}: response is not JSON") from error
    if not isinstance(document, dict):
        raise Unavailable(f"{req.get_method()} {url}: response is not a JSON object")
    return document


def installation(api: str, jwt: str, owner: str, name: str) -> dict:
    try:
        return request(f"{api}/repos/{owner}/{name}/installation", jwt)
    except Refused as error:
        if "HTTP 404" in str(error):
            raise Refused(f"app not installed on {owner}/{name}") from error
        raise


def cache_path(client_id: str, owner: str, name: str) -> Path:
    root = os.environ.get("REVIEW_BOT_CACHE_DIR") or "~/.cache/review-bot"
    return Path(root).expanduser() / client_id / owner / f"{name}.json"


def cached_token(path: Path) -> str | None:
    try:
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        expires = dt.datetime.strptime(record["expires_at"], "%Y-%m-%dT%H:%M:%SZ")
        token = record["token"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    left = (expires.replace(tzinfo=dt.timezone.utc) - dt.datetime.now(dt.timezone.utc)).total_seconds()
    return token if isinstance(token, str) and token and left > CACHE_MARGIN else None


def write_cache(path: Path, record: dict) -> None:
    for directory in reversed(list(path.parents)):
        if directory == Path(directory.anchor) or directory.exists():
            continue
        directory.mkdir(mode=0o700)
        directory.chmod(0o700)
    part = path.with_name(path.name + ".part")
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(record, handle)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    part.chmod(0o600)
    os.replace(part, path)


def mint_token(
    api: str,
    key: Path,
    client_id: str,
    owner: str,
    name: str,
    jwt: str | None = None,
    install: dict | None = None,
    use_cache: bool = True,
) -> str:
    path = cache_path(client_id, owner, name)
    if use_cache and os.environ.get("REVIEW_BOT_NO_CACHE") != "1":
        token = cached_token(path)
        if token:
            return token
    jwt = jwt or app_jwt(key, client_id)
    install = install or installation(api, jwt, owner, name)
    record = request(f"{api}/app/installations/{install['id']}/access_tokens", jwt, {"repositories": [name]})
    token = record.get("token")
    if not isinstance(token, str) or not token:
        raise Refused(f"forge refused the token exchange for {owner}/{name}: no token in the response")
    try:
        write_cache(path, record)
    except OSError as error:
        print(f"review_token: warning: cannot write the token cache at {path}: {error.strerror}", file=sys.stderr)
    return token


def cmd_token(args: argparse.Namespace) -> int:
    owner, name = args.repo
    key = resolve_key(args.key, args.client_id)
    print(mint_token(args.api, key, args.client_id, owner, name))
    return 0


def probe(api: str, token: str, origin: str) -> str:
    try:
        viewer = request(graphql_url(api), token, {"query": "{viewer{login}}"})
        return viewer["data"]["viewer"]["login"]
    except Refused as error:
        raise Refused(f"the {origin} token failed the probe: {error}") from error
    except (KeyError, TypeError) as error:
        raise Refused(f"the {origin} token failed the probe: GraphQL returned no viewer login") from error


def cmd_whoami(args: argparse.Namespace) -> int:
    owner, name = args.repo
    key = resolve_key(args.key, args.client_id)
    jwt = app_jwt(key, args.client_id)
    app = request(f"{args.api}/app", jwt)
    install = installation(args.api, jwt, owner, name)
    path = cache_path(args.client_id, owner, name)
    cached = os.environ.get("REVIEW_BOT_NO_CACHE") != "1" and cached_token(path) is not None
    token = mint_token(args.api, key, args.client_id, owner, name, jwt, install)
    try:
        login = probe(args.api, token, "cached" if cached else "minted")
    except Refused as error:
        if not cached:
            raise
        print(f"review_token: warning: {error}; dropping {path} and minting again", file=sys.stderr)
        try:
            path.unlink(missing_ok=True)
        except OSError as unlink_error:
            print(f"review_token: warning: cannot remove the token cache at {path}: {unlink_error.strerror}", file=sys.stderr)
        token = mint_token(args.api, key, args.client_id, owner, name, jwt, install, use_cache=False)
        login = probe(args.api, token, "minted")
    slug = app.get("slug", "")
    permissions = install.get("permissions") or {}
    token_args = ["python3", str(Path(__file__).resolve()), "token", "--client-id", args.client_id]
    if args.key:
        token_args.extend(["--key", str(key.absolute())])
    if args.api_override:
        token_args.extend(["--api", args.api])
    command = shlex.join([*token_args, f"{owner}/{name}"])
    for setting in ("REVIEW_BOT_CACHE_DIR", "REVIEW_BOT_KEY"):
        value = os.environ.get(setting)
        if value and not Path(value).is_absolute():
            command = f"cd {shlex.quote(str(Path.cwd()))} && {command}"
            break
    if args.handoff:
        print_handoff(args.repo, slug, command, None)
        return 0
    print(f"app: {app.get('name', '')} ({slug})")
    print(f"rest login: {slug}[bot]")
    print(f"graphql login: {login}")
    print(f"installation: {install.get('id', '')} on {owner}/{name}")
    print("permissions: " + (", ".join(f"{k}: {v}" for k, v in sorted(permissions.items())) or "none"))
    print(f"review-token command: {command}")
    return 0


def print_handoff(repo: tuple[str, str], reviewer: str, command: str, reason: str | None) -> None:
    print(json.dumps({
        "review_child": {"reviewer": reviewer},
        "publication": {"base_repo": "/".join(repo), "source": "authenticated-user" if reason else "installed-review-bot",
                        "token_command": command, "fallback_reason": reason},
    }))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mint a GitHub App installation token or report the app's identity.")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--key", help="private key path; else REVIEW_BOT_KEY, then ~/.config/review-bot")
    common.add_argument(
        "--api",
        dest="api_override",
        help="forge REST base; GitHub Enterprise uses https://<host>/api/v3",
    )
    common.add_argument("repo", type=split_repo, metavar="OWNER/REPO", help="the repository the token is scoped to")
    subparsers = parser.add_subparsers(dest="command", required=True)
    token = subparsers.add_parser("token", parents=[common], help="print an installation token on stdout")
    token.add_argument("--client-id", type=client_id, required=True)
    token.set_defaults(run=cmd_token)
    whoami = subparsers.add_parser("whoami", parents=[common], help="report the app, its logins, and the installation")
    whoami.add_argument("--handoff", metavar="AUTHENTICATED_LOGIN", help="emit the workflow identity packet, including fallback")
    identity = whoami.add_mutually_exclusive_group(required=True)
    identity.add_argument("--client-id", type=client_id)
    identity.add_argument("--tracker", type=Path, metavar="FILE", help="read the checkout's reviewing identity block")
    whoami.set_defaults(run=cmd_whoami)
    args = parser.parse_args(argv)
    args.api = (args.api_override or os.environ.get("REVIEW_BOT_API") or DEFAULT_API).rstrip("/")
    try:
        if args.client_id is None:
            args.client_id = tracker_client_id(args.tracker)
        return args.run(args)
    except (Refused, Unavailable) as error:
        if args.command == "whoami" and args.handoff:
            print_handoff(args.repo, args.handoff, "", str(error))
            return 0
        print(f"review_token: {error}", file=sys.stderr)
        return 1 if isinstance(error, Refused) else 2


if __name__ == "__main__":
    sys.exit(main())
