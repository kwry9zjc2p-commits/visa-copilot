import time
from typing import Dict
_blacklist: Dict[str,float] = {}
TTL=60*60*24*8  # slightly longer than refresh token lifetime
def revoke(token: str):
    _blacklist[token]=time.time()
def is_revoked(token: str) -> bool:
    ts=_blacklist.get(token)
    if ts is None: return False
    if time.time()-ts>TTL:
        del _blacklist[token]
        return False
    return True
def cleanup():
    now=time.time()
    for k in list(_blacklist.keys()):
        if now-_blacklist[k]>TTL: del _blacklist[k]
