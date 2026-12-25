#!/usr/bin/env python3
"""A local GitLab with the corpus in it, for automated tests and manual QA.

    up            start GitLab (HTTPS, own CA), create the users and tokens, seed the corpus; safe to repeat
    env           print the `export` lines a test or a shell needs
    run CMD...    run CMD with that environment
    status        the container's state and whether GitLab answers
    down          remove the container and all its data

Needs Docker with compose, openssl, git and Python 3.9+; about 5 GB of free memory. Settings (all optional):
GITLAB_STACK_PORT (8929), GITLAB_STACK_HOST (localhost), GITLAB_STACK_BIND (127.0.0.1), GITLAB_STACK_VERSION.
The credentials below are public test values for a throwaway instance on your own machine. Never expose it.
"""

import ipaddress
import json
import os
import shlex
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, ".build", "gitlab-stack")
SSL = os.path.join(STATE, "ssl")
CA = os.path.join(SSL, "ca.crt")
BUNDLE = os.path.join(SSL, "bundle.crt")     # the system's CAs plus ours, so public hosts keep working
COMPOSE = os.path.join(ROOT, "docker", "gitlab", "compose.yaml")

HOST = os.environ.get("GITLAB_STACK_HOST", "localhost")
PORT = os.environ.get("GITLAB_STACK_PORT", "8929")
URL = f"https://{HOST}:{PORT}"
USER = "root"
PASSWORD = "Vq7-mLz2.Rt9-pXw4.Kd8"
TOKEN = "glpat-corpusqa0000000001"
BOT_USER = "corpus-bot"
BOT_TOKEN = "glpat-corpusbot000000001"
PROJECT = f"{USER}/perusal-corpus"


def run(command, **kwargs):
    done = subprocess.run(command, **kwargs)
    if done.returncode:
        sys.exit(f"{' '.join(command[:4])}... failed")
    return done


def compose(*args, **kwargs):
    env = dict(os.environ, GITLAB_STACK_DIR=STATE, GITLAB_STACK_PASSWORD=PASSWORD, GITLAB_STACK_PORT=PORT,
               GITLAB_STACK_HOST=HOST)
    return run(["docker", "compose", "-f", COMPOSE, *args], env=env, **kwargs)


def environment():
    """What corpus.py, git, curl and perusal-cli need to talk to the stack."""
    # git answers for this URL only, with the token from the environment, so a clone needs no prompt.
    helper = '!f(){ echo username=oauth2; echo "password=$GITLAB_TOKEN"; };f'
    key = f"credential.{URL}.helper"
    return {
        "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": key, "GIT_CONFIG_VALUE_0": "",
        "GIT_CONFIG_KEY_1": key, "GIT_CONFIG_VALUE_1": helper,
        "GITLAB_URL": URL, "GITLAB_TOKEN": TOKEN, "GITLAB_BOT_TOKEN": BOT_TOKEN, "GITLAB_PROJECT": PROJECT,
        "GITLAB_HOST_NAME": f"{HOST}:{PORT}", "GITLAB_USER": USER, "GITLAB_PASSWORD": PASSWORD,
        "SSL_CERT_FILE": BUNDLE, "GIT_SSL_CAINFO": BUNDLE, "PERUSAL_CA_FILE": CA,
    }


def certificates():
    """A CA and a server certificate, made once per host name. Perusal only speaks HTTPS. True if just made."""
    made_for = os.path.join(SSL, "host")
    if os.path.exists(made_for):
        with open(made_for) as handle:
            if handle.read() == HOST:
                bundle()
                return False
    os.makedirs(SSL, exist_ok=True)

    def openssl(*args):
        run(["openssl", *args], cwd=SSL, capture_output=True)

    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "825", "-subj", "/CN=perusal-corpus QA CA",
            "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign",
            "-keyout", "ca.key", "-out", "ca.crt")
    openssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", f"/CN={HOST}", "-keyout", "server.key",
            "-out", "server.csr")
    names = ["DNS:localhost", "IP:127.0.0.1"]
    if HOST not in ("localhost", "127.0.0.1"):
        try:
            names.append(f"IP:{ipaddress.ip_address(HOST)}")
        except ValueError:
            names.append(f"DNS:{HOST}")
    with open(os.path.join(SSL, "server.ext"), "w") as handle:
        handle.write(f"subjectAltName={','.join(names)}\nbasicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\n")
    openssl("x509", "-req", "-in", "server.csr", "-CA", "ca.crt", "-CAkey", "ca.key", "-CAcreateserial",
            "-days", "825", "-extfile", "server.ext", "-out", "server.crt")
    with open(made_for, "w") as handle:
        handle.write(HOST)
    bundle()
    return True


def bundle():
    system = ssl.get_default_verify_paths().openssl_cafile
    with open(BUNDLE, "w") as out:
        for path in (system, CA):
            if path and os.path.exists(path):
                with open(path) as handle:
                    out.write(handle.read() + "\n")


def api(method, path, data=None, token=TOKEN):
    request = urllib.request.Request(f"{URL}/api/v4{path}", method=method,
                                     data=json.dumps(data).encode() if data is not None else None,
                                     headers={"PRIVATE-TOKEN": token, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60, context=ssl.create_default_context(cafile=CA)) as response:
        text = response.read()
        return json.loads(text) if text else None


def answers():
    try:
        context = ssl.create_default_context(cafile=CA)
        with urllib.request.urlopen(f"{URL}/users/sign_in", timeout=10, context=context) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def wait(timeout=900):
    print(f"waiting for {URL} (first start takes several minutes)", flush=True)
    deadline = time.time() + timeout
    while not answers():
        if time.time() > deadline:
            sys.exit("GitLab did not come up; see `docker compose -f docker/gitlab/compose.yaml logs`")
        time.sleep(5)


def works(token):
    try:
        api("GET", "/user", token=token)
        return True
    except urllib.error.HTTPError as error:
        if error.code == 401:
            return False
        raise


def rails(script, **variables):
    args = []
    for name in variables:
        args += ["-e", name]     # values come from the environment, not the command line
    env = dict(os.environ, GITLAB_STACK_DIR=STATE, GITLAB_STACK_PASSWORD=PASSWORD, **variables)
    run(["docker", "compose", "-f", COMPOSE, "exec", "-T", *args, "gitlab", "gitlab-rails", "runner", "-"],
        env=env, input=script, text=True)


def make_token(username, token):
    rails("""
user = User.find_by_username!(ENV['QA_USER'])
user.personal_access_tokens.where(name: 'corpus-qa').find_each(&:destroy!)
pat = user.personal_access_tokens.new(name: 'corpus-qa', scopes: [:api, :read_repository, :write_repository],
                                      expires_at: 360.days.from_now)
pat.organization = user.organizations.first || Organizations::Organization.first if pat.respond_to?(:organization=)
pat.set_token(ENV['QA_TOKEN'])
pat.save!
""", QA_USER=username, QA_TOKEN=token)


def accounts():
    """The tester, the second reviewer and the (private) project both can see."""
    if not works(TOKEN):
        print("creating the tester's token", flush=True)
        make_token(USER, TOKEN)
    found = api("GET", f"/users?username={BOT_USER}")
    if not found:
        found = [api("POST", "/users", {"username": BOT_USER, "name": "Corpus Bot", "password": PASSWORD,
                                        "email": "corpus-bot@lanternfish.example", "skip_confirmation": True})]
    if not works(BOT_TOKEN):
        make_token(BOT_USER, BOT_TOKEN)
    path = f"/projects/{PROJECT.replace('/', '%2F')}"
    try:
        api("GET", path)
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        api("POST", "/projects", {"name": "perusal-corpus", "path": "perusal-corpus", "visibility": "private",
                                  "initialize_with_readme": False})
    try:
        api("POST", f"{path}/members", {"user_id": found[0]["id"], "access_level": 30})
    except urllib.error.HTTPError as error:
        if error.code != 409:     # already a member
            raise


def seed():
    """The exit code of `recreate`: 0, or 3 when the project is seeded but no longer matches the definitions."""
    env = dict(os.environ, **environment())
    command = [sys.executable, os.path.join(ROOT, "scripts", "corpus.py"), "--forge", "gitlab", "recreate"]
    code = subprocess.run(command, env=env).returncode
    if code not in (0, 3):
        sys.exit("seeding failed; run `up` again to finish it")
    return code


def up():
    # A running GitLab keeps serving the certificate it started with, so new ones need a new container.
    compose("up", "-d", *(["--force-recreate"] if certificates() else []))
    wait()
    accounts()
    code = seed()
    print(f"\nready: {URL}/{PROJECT}\nsign in: {USER} / {PASSWORD}\ntoken:   {TOKEN}\n"
          f"CA file: {CA}\nshell:   eval \"$(python3 scripts/gitlab_stack.py env)\"")
    if code:
        print("\nit differs from the definitions (see verify above); after QA activity, restore it with\n"
              "  python3 scripts/gitlab_stack.py run python3 scripts/corpus.py --forge gitlab reset")
        sys.exit(code)


def main():
    command, rest = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else (None, [])
    if command == "up" and not rest:
        up()
    elif command == "down" and not rest:
        os.makedirs(SSL, exist_ok=True)
        compose("down", "--volumes")
    elif command == "status" and not rest:
        compose("ps")
        print(f"{URL} answers" if os.path.exists(CA) and answers() else f"{URL} does not answer")
    elif command == "env" and not rest:
        print("\n".join(f"export {name}={shlex.quote(value)}" for name, value in environment().items()))
    elif command == "run" and rest:
        os.execvpe(rest[0], rest, dict(os.environ, **environment()))
    else:
        sys.exit(__doc__.strip())


if __name__ == "__main__":
    main()
