import json
from uuid import uuid5, UUID

# Fixed namespace for all KitchenOps synthetic data. Never change it: every generated id depends on it.
NAMESPACE = UUID('52573386-9a08-4f3d-8043-4beee84f1696')

def make_id(*parts: object) -> UUID:
    return uuid5(NAMESPACE, json.dumps([str(p) for p in parts]))