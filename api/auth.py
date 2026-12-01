import hashlib
from fastapi import Header,HTTPException

from api import db

def hash_key(key):
    return hashlib.sha256(key.encode()).hexdigest()

def require_project(x_api_key:str|None=Header(default=None)):
    if not x_api_key:
        raise HTTPException(status_code=401,detail="Missing API key")
    project=db.get_project_by_key_hash(hash_key(x_api_key))
    if project is None:
        raise HTTPException(status_code=401,detail="Invalied API key")
    return project
