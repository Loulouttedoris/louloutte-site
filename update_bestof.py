
import os
import re
import requests
from datetime import datetime, timezone

API_KEY = os.environ["YOUTUBE_API_KEY"]
HANDLE = "@louloutte_doris"

BASE_URL = "https://www.googleapis.com/youtube/v3"


def api_get(endpoint, params):
    params = params.copy()
    params["key"] = API_KEY

    response = requests.get(
        f"{BASE_URL}/{endpoint}",
        params=params,
        timeout=30
    )
    response.raise_for_status()
    return response.json()


# 1. Trouver la chaîne YouTube
channel_data = api_get(
    "channels",
    {
        "part": "contentDetails",
        "forHandle": HANDLE
    }
)

if not channel_data.get("items"):
    raise RuntimeError("Chaîne YouTube introuvable.")

uploads_playlist = (
    channel_data["items"][0]
    ["contentDetails"]["relatedPlaylists"]["uploads"]
)


# 2. Récupérer toutes les vidéos
video_ids = []
next_page_token = None

while True:
    params = {
        "part": "contentDetails",
        "playlistId": uploads_playlist,
        "maxResults": 50
    }

    if next_page_token:
        params["pageToken"] = next_page_token

    data = api_get("playlistItems", params)

    for item in data.get("items", []):
        video_id = item["contentDetails"].get("videoId")

        if video_id:
            video_ids.append(video_id)

    next_page_token = data.get("nextPageToken")

    if not next_page_token:
        break

if not video_ids:
    raise RuntimeError("Aucune vidéo trouvée.")

print(f"{len(video_ids)} vidéos trouvées.")


# 3. Convertir les durées en secondes
def duration_to_seconds(duration):
    match = re.match(
        r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?",
        duration
    )

    if not match:
        return 0

    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)

    return hours * 3600 + minutes * 60 + seconds


# 4. Récupérer les statistiques
shorts = []

for start in range(0, len(video_ids), 50):

    batch = video_ids[start:start + 50]

    videos_data = api_get(
        "videos",
        {
            "part": "snippet,statistics,contentDetails",
            "id": ",".join(batch)
        }
    )

    for video in videos_data.get("items", []):

        duration = duration_to_seconds(
            video["contentDetails"].get("duration", "")
        )

        # Garder les vidéos de 3 minutes maximum
        if duration > 180 or duration == 0:
            continue

        stats = video.get("statistics", {})
        snippet = video.get("snippet", {})

        views = int(stats.get("viewCount", 0))
        likes = int(stats.get("likeCount", 0))

        published = snippet.get("publishedAt", "")

        try:
            published_date = datetime.fromisoformat(
                published.replace("Z", "+00:00")
            )
        except (ValueError, TypeError):
            published_date = datetime(
                2000, 1, 1, tzinfo=timezone.utc
            )

        age_days = max(
            1,
            (datetime.now(timezone.utc) - published_date).days
        )

        score = views + (likes * 5) + (10000 / age_days)

        shorts.append({
            "id": video["id"],
            "score": score,
            "views": views,
            "likes": likes
        })


# 5. Classer les meilleurs Shorts
shorts.sort(
    key=lambda video: video["score"],
    reverse=True
)

top5 = shorts[:5]

if len(top5) < 5:
    raise RuntimeError(
        f"Seulement {len(top5)} Shorts trouvés. "
        "Il en faut au moins 5."
    )


# 6. Lire bestof.html
with open("bestof.html", "r", encoding="utf-8") as file:
    html = file.read()


# 7. Trouver la section Best Of
section_pattern = re.compile(
    r'(<section\b[^>]*class=["\'][^"\']*\bbestof\b[^"\']*["\'][^>]*>)'
    r'(.*?)'
    r'(</section>)',
    re.IGNORECASE | re.DOTALL
)

section_match = section_pattern.search(html)

if not section_match:
    raise RuntimeError(
        "Section class='bestof' introuvable dans bestof.html"
    )

section = section_match.group(2)


# 8. Remplacer les adresses des 5 vidéos
iframe_pattern = re.compile(
    r'(<iframe\b[^>]*?\bsrc=["\'])'
    r'https://www\.youtube\.com/embed/[^"\']+'
    r'(["\'])',
    re.IGNORECASE | re.DOTALL
)

index = 0

def replace_video(match):
    global index

    if index >= 5:
        return match.group(0)

    video_id = top5[index]["id"]
    index += 1

    return (
        match.group(1)
        + f"https://www.youtube.com/embed/{video_id}"
        + match.group(2)
    )


new_section = iframe_pattern.sub(replace_video, section)

if index != 5:
    raise RuntimeError(
        f"5 vidéos attendues dans bestof.html, "
        f"mais seulement {index} trouvées."
    )


# 9. Mettre à jour le HTML
html = (
    html[:section_match.start(2)]
    + new_section
    + html[section_match.end(2):]
)

with open("bestof.html", "w", encoding="utf-8") as file:
    file.write(html)


# 10. Afficher le résultat
print("\nBEST OF LOULOUTTE ACTUALISÉ !")

for position, video in enumerate(top5, start=1):
    print(
        f"{position}. "
        f"https://www.youtube.com/shorts/{video['id']} | "
        f"{video['views']} vues | "
        f"{video['likes']} J'aime"
    )
