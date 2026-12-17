"""YouTube metadata only. Public playback stays inside the official IFrame player."""
import json
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse, urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .db import Course, Resource


def enabled():
    return os.getenv("YOUTUBE_CATALOG") == "1"


def insert_course(db, item, known):
    cid = "yt-" + item["pid"]
    course = db.get(Course, cid)
    videos = [(n, v) for n, v in enumerate(item["videos"], 1) if v[0] not in known]
    if not videos:
        return 0
    if course is None:
        course = Course(id=cid, title=item["title"], category=item["category"], level=item["level"],
                        description=f"{item['author']} · {item['lang']} · Playlist YouTube")
        db.add(course)
        db.flush()
    for n, (vid, title, seconds) in videos:
        if vid in known:
            continue
        db.add(Resource(id=f"{cid}-{n:05}-{vid}", course_id=cid, kind="video", title=title,
            topic=course.title[:100], level=course.level, tags=[course.category, item["lang"], item["author"]],
            description=f"{course.title} · {item['author']} · {item['lang']}", youtube_id=vid,
            url=f"https://www.youtube.com/watch?v={vid}", duration=seconds))
        known.add(vid)
    return len(videos)


def seed_catalog(db):
    known = set(db.scalars(select(Resource.youtube_id).where(Resource.youtube_id.is_not(None))))
    for item in json.loads(Path(__file__).with_name("catalog.json").read_text(encoding="utf8")):
        insert_course(db, item, known)
    db.commit()


def fetch(endpoint, **params):
    key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not key:
        raise HTTPException(503, "Ajoutez YOUTUBE_API_KEY dans .env puis relancez la plateforme.")
    req = Request("https://www.googleapis.com/youtube/v3/" + endpoint + "?" + urlencode(params),
                  headers={"X-Goog-Api-Key": key})
    try:
        with urlopen(req, timeout=8) as response:
            return json.load(response)
    except HTTPError as exc:
        raise HTTPException(502, {400:"Vérifiez la clé et la playlist.",403:"Accès YouTube refusé. Vérifiez la clé, son quota et les droits.",404:"Playlist introuvable ou privée."}.get(exc.code,"Erreur du service YouTube.")) from None
    except (OSError, ValueError):
        raise HTTPException(502, "Service YouTube inaccessible. Réessayez plus tard.") from None


class ImportRequest(BaseModel):
    playlist: str = Field(min_length=1, max_length=500)
    category: str = Field(min_length=1, max_length=80)
    level: str = Field(default="Débutant", max_length=40)
    lang: str = Field(default="FR", max_length=10)


def playlist_data(data):
    value = data.playlist.strip()
    pid = parse_qs(urlparse(value).query).get("list", [value])[0]
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,65}", pid):
        raise HTTPException(422, "Collez un lien de playlist YouTube valide.")
    info = fetch("playlists", part="snippet", id=pid)["items"]
    if not info:
        raise HTTPException(404, "Playlist privée ou introuvable.")
    meta = info[0]["snippet"]
    videos = {}
    token = ""
    for _ in range(4):
        page = fetch("playlistItems", playlistId=pid, part="contentDetails", maxResults=50,
                     **({"pageToken":token} if token else {}))
        ids = [x["contentDetails"]["videoId"] for x in page["items"] if x.get("contentDetails",{}).get("videoId")]
        if ids:
            results = fetch("videos", part="snippet,status,contentDetails", id=",".join(ids))
            by_id = {v["id"]:v for v in results["items"]}
            for vid in ids:
                v = by_id.get(vid)
                if not v or not v["status"].get("embeddable") or v["status"].get("privacyStatus") != "public":
                    continue
                match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", v["contentDetails"].get("duration",""))
                if match:
                    seconds = sum(int(x or 0)*w for x,w in zip(match.groups(),(3600,60,1)))
                    if 0 < seconds <= 86400:
                        videos[vid] = [vid, v["snippet"]["title"][:200], seconds]
        token = page.get("nextPageToken")
        if not token:
            break
    if not videos:
        raise HTTPException(422, "Aucune vidéo publique intégrable dans cette sélection.")
    return dict(pid=pid, title=meta["title"][:200], category=data.category, level=data.level,
                lang=data.lang, author=meta["channelTitle"][:80], videos=list(videos.values()))


def install_youtube(app, db_session, current_user):
    def admin(user=Depends(current_user)):
        if user.role != "admin":
            raise HTTPException(403, "Accès administrateur requis")

    @app.get("/admin/youtube", dependencies=[Depends(admin)])
    def status():
        return {"configured":bool(os.getenv("YOUTUBE_API_KEY","").strip())}

    @app.post("/admin/youtube", dependencies=[Depends(admin)])
    def add(data: ImportRequest, db=Depends(db_session)):
        item = playlist_data(data)
        known = set(db.scalars(select(Resource.youtube_id).where(Resource.youtube_id.is_not(None))))
        try:
            added = insert_course(db, item, known)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Import concurrent. Relancez l’import.") from None
        return {"title":item["title"], "added":added, "duplicates":len(item["videos"])-added}
