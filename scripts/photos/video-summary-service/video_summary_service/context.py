"""Shared reader helpers and bindings to existing saved-context formats."""

import hashlib
import json
import math

KUBECTL = ["/var/lib/household-video/kubectl", "--kubeconfig",
           "/var/lib/household-video/kubeconfig", "--request-timeout=30s"]


def place_label(record: dict | None) -> str | None:
    """Build a display label from the metadata's existing place fields."""
    if not record:
        return None
    place=record.get("place",{})
    fields=dict.fromkeys(value.strip() for name in ("city","state","country")
                         if isinstance(value:=place.get(name),str) and value.strip())
    return ", ".join(fields) or None


def claims(scope: dict, witnesses: set[int]) -> list[dict]:
    """Keep existing location-independent activity candidates and their scope."""
    output=[]
    actors=((a["track"],a.get("activity",{})) for a in scope.get("actors",[]))
    for track,claim in [(None,scope.get("activity",{})),*actors]:
        frames=claim.get("evidence_frames") or []
        if (not frames or not set(frames)<=witnesses or claim.get("binding_errors")
                or not claim.get("evidence") or claim.get("value") in (None,"unknown")):
            continue
        output.append({"scope":scope["id"],"track":track,"value":claim["value"],
                       "frame_indices":frames,"basis":"saved_visual_candidate"})
    return output


def coordinates(lat: object, lon: object) -> tuple[float,float] | None:
    """Match the existing nearby-place cache's valid coordinate domain."""
    if type(lat) not in (int,float) or type(lon) not in (int,float):return None
    if not math.isfinite(lat) or not math.isfinite(lon) or not -90<=lat<=90 or not -180<=lon<=180 or (lat==0 and lon==0):return None
    return float(lat),float(lon)

def place_cache_key(lat: float, lon: float) -> str:
    """Use photo_enrichment.places' existing v1/1,500m rounded-GPS key."""
    return hashlib.sha256(json.dumps(['wikimedia-nearby-v1',round(lat,3),round(lon,3),1500]).encode()).hexdigest()
