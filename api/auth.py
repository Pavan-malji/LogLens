import hashlib
from fastapi import Header,HTTPException

from api import db,queue

def hash_key(key):
    return hashlib.sha256(key.encode()).hexdigest()

def require_project(x_api_key:str|None=Header(default=None)):
    if not x_api_key:
        raise HTTPException(status_code=401,detail="Missing API key")
    project=db.get_project_by_key_hash(hash_key(x_api_key))
    if project is None:
        raise HTTPException(status_code=401,detail="Invalied API key")
    if queue.hit_rate_limit(project["id"]):
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After":"60"},
        )
    return project
