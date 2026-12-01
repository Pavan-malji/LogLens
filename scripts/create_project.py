import secrets
import sys

from api import db
from api.auth import hash_key

def main():
    if len(sys.argv) < 2:
        print("usage: python -m scripts.create_project <project-name>")
        return

    name = sys.argv[1]
    key = "ll_" + secrets.token_urlsafe(32)

    project_id = db.create_project(name, hash_key(key))

    print(f"Created project '{name}' (id={project_id})")
    print(f"API key (shown only once, copy it now): {key}")


if __name__ == "__main__":
    main()