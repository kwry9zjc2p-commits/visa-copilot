import os
RETENTION_DAYS=int(os.getenv("RETENTION_DAYS","365"))
def should_delete(created_at,now)->bool:
    return (now-created_at).days>RETENTION_DAYS
