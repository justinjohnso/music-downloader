from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
from typing import Any, Literal
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit

import m3u8
from streamrip.db import Database, Dummy
from streamrip.filepath_utils import clean_filename
from streamrip.media.artwork import download_artwork
from streamrip.metadata import (
    AlbumInfo,
    AlbumMetadata,
    Covers,
    TrackInfo,
    TrackMetadata,
    tag_file,
)
from streamrip.progress import add_title, get_progress_callback, remove_title

MAX_BATCH_SIZE = 50
_SOUNDCLOUD_HOSTS = frozenset(
    {
        "soundcloud.com",
        "www.soundcloud.com",
        "m.soundcloud.com",
        "mobi.soundcloud.com",
        "on.soundcloud.com",
        "w.soundcloud.com",
        "api.soundcloud.com",
        "api-v2.soundcloud.com",
        "soundcloud.app.goo.gl",
    }
)


_CACHED_SC_TOKENS: tuple[str, str] | None = None


async def login_soundcloud_client(client: Any, config: Any) -> None:
    """Log in a SoundcloudClient while caching scraped tokens in memory."""
    global _CACHED_SC_TOKENS
    sc_cfg = getattr(getattr(config, "session", None), "soundcloud", None)
    if (
        _CACHED_SC_TOKENS
        and sc_cfg is not None
        and (not sc_cfg.client_id or not sc_cfg.app_version)
    ):
        sc_cfg.client_id, sc_cfg.app_version = _CACHED_SC_TOKENS
    await client.login()
    if sc_cfg is not None and sc_cfg.client_id and sc_cfg.app_version:
        _CACHED_SC_TOKENS = (sc_cfg.client_id, sc_cfg.app_version)


def is_soundcloud_link(link: str) -> bool:
    """Return True if the string is a supported SoundCloud URL or URI."""
    if not isinstance(link, str):
        return False
    value = link.strip()
    if value.startswith(
        (
            "soundcloud:tracks:",
            "soundcloud:playlists:",
            "soundcloud:system-playlists:",
            "soundcloud:users:",
        )
    ):
        return bool(value.split(":", 2)[2].strip())
    parsed = urlsplit(value)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host not in _SOUNDCLOUD_HOSTS and not host.endswith(".soundcloud.com"):
        return False
    if host == "w.soundcloud.com":
        embedded = parse_qs(parsed.query).get("url", [None])[0]
        return bool(embedded and is_soundcloud_link(embedded))
    return bool(parsed.path and parsed.path != "/")


async def normalize_soundcloud_url(link: str, session: Any = None) -> str:
    """Normalize any SoundCloud URL/URI form for the SoundCloud resolve API."""
    value = link.strip()
    if value.startswith("soundcloud:tracks:"):
        track_id = value.split(":")[-1].strip()
        if not track_id:
            raise ValueError(f"Invalid SoundCloud URI: {link}")
        return f"https://api-v2.soundcloud.com/tracks/{track_id}"
    if value.startswith("soundcloud:playlists:"):
        playlist_id = value.split(":")[-1].strip()
        if not playlist_id:
            raise ValueError(f"Invalid SoundCloud URI: {link}")
        return f"https://api-v2.soundcloud.com/playlists/{playlist_id}"
    if value.startswith("soundcloud:users:"):
        user_id = value.split(":")[-1].strip()
        if not user_id:
            raise ValueError(f"Invalid SoundCloud URI: {link}")
        return f"https://api-v2.soundcloud.com/users/{user_id}"
    if value.startswith("soundcloud:system-playlists:"):
        if not value.split(":", 2)[2].strip():
            raise ValueError(f"Invalid SoundCloud URI: {link}")
        return f"https://api-v2.soundcloud.com/system-playlists/{value}"

    parsed = urlsplit(value)
    host = (parsed.hostname or "").lower()

    if host == "w.soundcloud.com":
        embedded = parse_qs(parsed.query).get("url", [None])[0]
        if not embedded:
            raise ValueError(f"Invalid SoundCloud player link: {link}")
        return await normalize_soundcloud_url(embedded, session=session)

    if host in ("on.soundcloud.com", "soundcloud.app.goo.gl"):
        if session is None:
            raise ValueError(f"HTTP session required to expand short link: {link}")
        async with session.get(value, allow_redirects=True) as resp:
            redirected = str(resp.url)
        target_host = (urlsplit(redirected).hostname or "").lower()
        if target_host != "soundcloud.com" and not target_host.endswith(
            ".soundcloud.com"
        ):
            raise ValueError(
                f"Unexpected redirect target for SoundCloud link: {redirected}"
            )
        return await normalize_soundcloud_url(redirected, session=session)

    if host in ("api.soundcloud.com", "api-v2.soundcloud.com"):
        params = parse_qs(parsed.query)
        kept = (
            urlencode({"secret_token": params["secret_token"][0]})
            if "secret_token" in params and params["secret_token"]
            else ""
        )
        clean_path = parsed.path.rstrip("/")
        if not clean_path:
            raise ValueError(f"Invalid SoundCloud API link: {link}")
        return urlunsplit(("https", "api-v2.soundcloud.com", clean_path, kept, ""))

    if host in (
        "soundcloud.com",
        "www.soundcloud.com",
        "m.soundcloud.com",
        "mobi.soundcloud.com",
    ) or host.endswith(".soundcloud.com"):
        params = parse_qs(parsed.query)
        kept = (
            urlencode({"secret_token": params["secret_token"][0]})
            if "secret_token" in params and params["secret_token"]
            else ""
        )
        clean_path = parsed.path.rstrip("/")
        if not clean_path:
            raise ValueError(f"Invalid SoundCloud link format: {link}")
        return urlunsplit(("https", "soundcloud.com", clean_path, kept, ""))

    raise ValueError(f"Invalid SoundCloud link format: {link}")


def extract_soundcloud_artist_title(
    track: dict[str, Any],
) -> tuple[str, str, str | None]:
    """Extract normalized (artist, title, isrc) from a SoundCloud track dict."""
    pub = track.get("publisher_metadata") or {}
    artist = (
        (pub.get("artist") or "").strip()
        or ((track.get("user") or {}).get("username") or "").strip()
        or "Unknown Artist"
    )
    title = (track.get("title") or "").strip() or "Unknown Title"
    isrc = (pub.get("isrc") or "").strip() or None
    return artist, title, isrc


def build_soundcloud_track_entry(track: dict[str, Any]) -> dict[str, Any]:
    """Build a queue/playlist track dict from a SoundCloud API track object."""
    artist, title, isrc = extract_soundcloud_artist_title(track)
    pub = track.get("publisher_metadata") or {}
    album = (pub.get("album_title") or "").strip() or "SoundCloud"
    raw_ms = track.get("full_duration") or track.get("duration")
    duration = (
        int(raw_ms) // 1000
        if isinstance(raw_ms, (int, float))
        and not isinstance(raw_ms, bool)
        and raw_ms > 0
        else None
    )
    return {
        "id": str(track["id"]),
        "artist": artist,
        "title": title,
        "album": album,
        "duration": duration,
        "explicit": bool(pub.get("explicit", False)),
        "isrc": isrc,
        "soundcloud_track": track,
    }


def select_soundcloud_transcoding(track: dict[str, Any]) -> dict[str, Any] | None:
    """Return the best unencrypted full-length SoundCloud transcoding, or None."""
    if not track.get("streamable"):
        return None
    if (track.get("policy") or "").upper() in ("BLOCK", "SNIP"):
        return None
    transcodings = (track.get("media") or {}).get("transcodings") or []
    valid: list[tuple[int, dict[str, Any]]] = []
    for tc in transcodings:
        if tc.get("snipped") or not tc.get("url"):
            continue
        fmt = tc.get("format") or {}
        protocol = (fmt.get("protocol") or "").lower()
        mime_type = (fmt.get("mime_type") or "").lower()
        if "encrypted" in protocol or "mpegurl" in mime_type:
            continue
        if protocol not in ("hls", "progressive"):
            continue
        preset = (tc.get("preset") or "").lower()
        quality = (tc.get("quality") or "").lower()
        if preset == "aac_160k" or quality == "hq":
            rank = 0
        elif "audio/mpeg" in mime_type:
            rank = 1
        elif "audio/mp4" in mime_type:
            rank = 2
        else:
            rank = 3
        valid.append((rank, tc))
    if not valid:
        return None
    valid.sort(key=lambda item: item[0])
    return valid[0][1]


async def _resolve_stub_tracks(
    client: Any, raw_tracks: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Batch-resolve stub tracks (missing 'media' or 'title') while preserving order."""
    unresolved_ids = [
        str(t["id"])
        for t in raw_tracks
        if isinstance(t, dict) and "id" in t and ("media" not in t or "title" not in t)
    ]
    resolved_map: dict[str, dict[str, Any]] = {}
    for start in range(0, len(unresolved_ids), MAX_BATCH_SIZE):
        batch = unresolved_ids[start : start + MAX_BATCH_SIZE]
        resp, status = await client._api_request(
            "tracks", params={"ids": ",".join(batch)}
        )
        if status == 200 and isinstance(resp, list):
            for item in resp:
                if isinstance(item, dict) and "id" in item:
                    resolved_map[str(item["id"])] = item

    ordered: list[dict[str, Any]] = []
    for item in raw_tracks:
        if not isinstance(item, dict) or "id" not in item:
            continue
        if "media" in item and "title" in item:
            ordered.append(item)
        elif str(item["id"]) in resolved_map:
            ordered.append(resolved_map[str(item["id"])])
    return ordered


_USER_TAB_ENDPOINTS: dict[str, tuple[str, str]] = {
    "likes": ("track_likes", "{username} Likes"),
    "popular-tracks": ("toptracks", "{username} Popular Tracks"),
    "sets": ("playlists", "{username} Sets"),
    "playlists": ("playlists", "{username} Sets"),
    "albums": ("albums", "{username} Albums"),
    "reposts": ("stream/users/{user_id}/reposts", "{username} Reposts"),
    "spotlight": ("spotlight", "{username} Spotlight"),
    "tracks": ("tracks", "{username}"),
}


def _collect_page_tracks(
    collection: list[Any], collected: list[dict[str, Any]]
) -> None:
    """Append tracks (or tracks nested inside playlists/likes/reposts) from an API collection page."""
    for item in collection:
        if not isinstance(item, dict):
            continue
        playlist = (
            item.get("playlist")
            if isinstance(item.get("playlist"), dict)
            else (
                item
                if item.get("kind") in ("playlist", "system-playlist")
                or isinstance(item.get("tracks"), list)
                else None
            )
        )
        if isinstance(playlist, dict):
            for pt in playlist.get("tracks") or []:
                if isinstance(pt, dict) and "id" in pt:
                    collected.append(pt)
            continue
        track = item.get("track") if isinstance(item.get("track"), dict) else item
        if isinstance(track, dict) and "id" in track:
            collected.append(track)


async def _paginate_collection(
    client: Any, initial_resp: dict[str, Any], initial_status: int
) -> list[dict[str, Any]]:
    """Paginate a SoundCloud collection response and batch-resolve any stub tracks."""
    collected: list[dict[str, Any]] = []
    resp, status = initial_resp, initial_status
    while status == 200 and isinstance(resp, dict):
        _collect_page_tracks(resp.get("collection") or [], collected)
        next_href = resp.get("next_href")
        if not next_href:
            break
        resp, status = await client._request(next_href)
    return await _resolve_stub_tracks(client, collected)


async def _fetch_user_tracks(
    client: Any, user_id: str, endpoint: str
) -> list[dict[str, Any]]:
    """Fetch paginated user tracks, likes, sets, albums, reposts, or spotlight from SoundCloud API v2."""
    api_path = (
        endpoint.format(user_id=user_id)
        if endpoint.startswith("stream/")
        else f"users/{user_id}/{endpoint}"
    )
    resp, status = await client._api_request(
        api_path,
        params={"limit": 200, "linked_partitioning": "1"},
    )
    return await _paginate_collection(client, resp, status)


async def get_soundcloud_tracks_Async(
    soundcloud_link: str,
    *,
    client: Any = None,
    config_path: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Resolve a SoundCloud URL into track entries and playlist metadata."""
    from streamrip.client.soundcloud import SoundcloudClient
    from .config import (
        Config,
        apply_config_overrides,
        ensure_streamrip_config_exists,
        load_config,
    )

    owns_client = client is None
    try:
        if owns_client:
            config = Config(config_path or ensure_streamrip_config_exists())
            apply_config_overrides(config, load_config())
            client = SoundcloudClient(config)
            await login_soundcloud_client(client, config)

        normalized = await normalize_soundcloud_url(
            soundcloud_link, session=getattr(client, "session", None)
        )
        if normalized.startswith("https://api-v2.soundcloud.com/"):
            split_api = urlsplit(normalized)
            rel_path = split_api.path.lstrip("/")
            api_params = {
                k: v[0] for k, v in parse_qs(split_api.query).items() if v
            } or None
            resp, status = await client._api_request(rel_path, params=api_params)
        else:
            resp, status = await client._api_request(
                "resolve", params={"url": normalized}
            )
            if status == 404:
                parsed_norm = urlsplit(normalized)
                parts = [p for p in parsed_norm.path.strip("/").split("/") if p]
                if len(parts) == 2 and parts[1].lower() in _USER_TAB_ENDPOINTS:
                    parent_url = urlunsplit(
                        (
                            parsed_norm.scheme,
                            parsed_norm.netloc,
                            f"/{parts[0]}",
                            parsed_norm.query,
                            "",
                        )
                    )
                    resp, status = await client._api_request(
                        "resolve", params={"url": parent_url}
                    )
        if status != 200 or not isinstance(resp, dict):
            raise ValueError(
                f"SoundCloud could not resolve link: {soundcloud_link} (HTTP {status})"
            )

        kind = resp.get("kind")
        if kind == "track":
            resolved = await _resolve_stub_tracks(client, [resp])
            if not resolved:
                return [], {"is_playlist": False, "name": None}
            return [build_soundcloud_track_entry(resolved[0])], {
                "is_playlist": False,
                "name": None,
            }

        if kind in ("playlist", "system-playlist"):
            resolved = await _resolve_stub_tracks(client, resp.get("tracks") or [])
            playlist_name = (
                (resp.get("title") or "").strip()
                or (resp.get("short_title") or "").strip()
                or "SoundCloud Playlist"
            )
            return [build_soundcloud_track_entry(t) for t in resolved], {
                "is_playlist": True,
                "name": playlist_name,
            }

        if kind == "user":
            user_id = str(resp["id"])
            username = (resp.get("username") or "SoundCloud").strip()
            parts = [p for p in urlsplit(normalized).path.strip("/").split("/") if p]
            tab = parts[1].lower() if len(parts) == 2 else "tracks"
            endpoint, title_tmpl = _USER_TAB_ENDPOINTS.get(
                tab, ("tracks", "{username}")
            )
            resolved = await _fetch_user_tracks(client, user_id, endpoint)
            playlist_name = title_tmpl.format(username=username)
            return [build_soundcloud_track_entry(t) for t in resolved], {
                "is_playlist": True,
                "name": playlist_name,
            }

        if kind is None and isinstance(resp.get("collection"), list):
            resolved = await _paginate_collection(client, resp, status)
            return [build_soundcloud_track_entry(t) for t in resolved], {
                "is_playlist": True,
                "name": "SoundCloud Collection",
            }

        raise ValueError(f"Unsupported SoundCloud resource kind: {kind}")
    finally:
        if owns_client:
            session = getattr(client, "session", None)
            if session is not None and not session.closed:
                await session.close()


def get_soundcloud_tracks(
    soundcloud_link: str,
    config_path: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Synchronous wrapper for get_soundcloud_tracks_Async."""
    return asyncio.run(
        get_soundcloud_tracks_Async(soundcloud_link, config_path=config_path)
    )


def build_soundcloud_metadata(
    track: dict[str, Any],
) -> tuple[AlbumMetadata, TrackMetadata]:
    """Construct streamrip AlbumMetadata and TrackMetadata safely from a SoundCloud track."""
    artist, title, isrc = extract_soundcloud_artist_title(track)
    track_id = str(track["id"])
    pub = track.get("publisher_metadata") or {}
    explicit = bool(pub.get("explicit", False))
    genre = (track.get("genre") or "").strip()
    genres = [genre] if genre else []
    created_at = str(track.get("created_at") or "")
    year = created_at[:4] if len(created_at) >= 4 else ""
    album_title = (pub.get("album_title") or "").strip() or "Unknown album"
    copyright_str = (pub.get("p_line") or "").strip() or None
    description = (track.get("description") or "").strip() or None
    label = (track.get("label_name") or "").strip() or None

    covers = Covers()
    raw_cover = track.get("artwork_url") or (track.get("user") or {}).get("avatar_url")
    if isinstance(raw_cover, str) and raw_cover.strip():
        large_url = raw_cover.replace("large", "t500x500")
        for size in ("original", "large", "small", "thumbnail"):
            covers.set_cover_url(size, large_url)

    album_info = AlbumInfo(
        id=track_id,
        quality=0,
        container="MP3",
        label=label,
        explicit=explicit,
        sampling_rate=None,
        bit_depth=None,
        booklets=None,
    )
    album = AlbumMetadata(
        album_info,
        album_title,
        artist,
        year,
        genre=genres,
        covers=covers,
        albumcomposer=None,
        comment=None,
        compilation=None,
        copyright=copyright_str,
        date=created_at or None,
        description=description,
        disctotal=1,
        encoder=None,
        grouping=None,
        lyrics=None,
        purchase_date=None,
        tracktotal=1,
    )
    track_info = TrackInfo(
        id=track_id,
        quality=0,
        bit_depth=None,
        explicit=explicit,
        sampling_rate=None,
        work=None,
    )
    meta = TrackMetadata(
        info=track_info,
        title=title,
        album=album,
        artist=artist,
        tracknumber=1,
        discnumber=1,
        composer=None,
        isrc=isrc,
    )
    return album, meta


def _extract_init_uri(parsed_m3u: Any) -> str | None:
    smap = getattr(parsed_m3u, "segment_map", None)
    if isinstance(smap, list) and smap:
        smap = smap[0]
    if isinstance(smap, dict) and smap.get("uri"):
        return smap["uri"]
    if hasattr(smap, "uri") and smap.uri:
        return smap.uri
    segments = getattr(parsed_m3u, "segments", None) or []
    if segments:
        init_sec = getattr(segments[0], "init_section", None)
        if init_sec is not None and getattr(init_sec, "uri", None):
            return init_sec.uri
    return None


async def _download_hls_or_progressive_to_mp3(
    session: Any,
    stream_url: str,
    protocol: str,
    output_mp3_path: str,
    *,
    show_progress: bool,
    progress_desc: str,
    max_connections: int = 6,
) -> None:
    """Download a SoundCloud HLS (fMP4 or TS) or progressive stream and encode/remux to MP3."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("FFmpeg must be installed to process SoundCloud streams.")

    with tempfile.TemporaryDirectory(prefix="mdl_sc_") as tmpdir:
        raw_path = os.path.join(tmpdir, "stream.bin")
        if protocol == "progressive":
            with get_progress_callback(show_progress, 1, progress_desc) as callback:
                async with session.get(stream_url) as resp:
                    resp.raise_for_status()
                    data = await resp.read()
                    with open(raw_path, "wb") as raw_file:
                        raw_file.write(data)
                    callback(1)
        else:
            async with session.get(stream_url) as resp:
                resp.raise_for_status()
                m3u_content = await resp.text("utf-8")
            parsed_m3u = m3u8.loads(m3u_content)
            init_uri = _extract_init_uri(parsed_m3u)
            raw_uris = ([init_uri] if init_uri else []) + [
                seg.uri
                for seg in (parsed_m3u.segments or [])
                if getattr(seg, "uri", None)
            ]
            uris = [urljoin(stream_url, u) for u in raw_uris if u]
            if not uris:
                raise RuntimeError("SoundCloud HLS playlist contained no segments.")

            conn_limit = len(uris) if max_connections <= 0 else max_connections
            sem = asyncio.Semaphore(max(1, conn_limit))
            chunks: dict[int, bytes] = {}

            async def _fetch_segment(index: int, uri: str) -> tuple[int, bytes]:
                async with sem:
                    async with session.get(uri) as seg_resp:
                        seg_resp.raise_for_status()
                        return index, await seg_resp.read()

            with get_progress_callback(
                show_progress, len(uris), progress_desc
            ) as callback:
                tasks = [
                    asyncio.create_task(_fetch_segment(i, uri))
                    for i, uri in enumerate(uris)
                ]
                try:
                    for coro in asyncio.as_completed(tasks):
                        idx, payload = await coro
                        chunks[idx] = payload
                        callback(1)
                except BaseException:
                    for task in tasks:
                        if not task.done():
                            task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
                    raise

            with open(raw_path, "wb") as raw_file:
                for i in range(len(uris)):
                    raw_file.write(chunks[i])

        temp_mp3 = os.path.join(tmpdir, "out.mp3")
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-y",
            "-i",
            raw_path,
            "-vn",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "320k",
            "-loglevel",
            "error",
            temp_mp3,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, stderr = await proc.communicate()
        except BaseException:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
            raise
        if proc.returncode != 0 or not os.path.isfile(temp_mp3):
            err_msg = stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"FFmpeg failed on SoundCloud stream: {err_msg}")
        os.makedirs(os.path.dirname(output_mp3_path) or ".", exist_ok=True)
        shutil.move(temp_mp3, output_mp3_path)


async def download_soundcloud_track(
    sc_client: Any,
    config: Any,
    track_item: dict[str, Any],
    *,
    db: Database | None = None,
    verbose: bool = False,
    duplicate_mode: Literal["prompt", "skip", "redownload"] = "prompt",
    deezer_fallback: Any = None,
    candidate_callback: Any = None,
    outcome_callback: Any = None,
) -> tuple[Literal["downloaded", "duplicate_skipped", "failed"], str | None]:
    """Download a resolved SoundCloud track directly, or fall back to Deezer if DRM-locked."""
    from .core import (
        _build_database_from_config,
        _ok,
        _resolve_duplicate_action,
        _warn,
    )
    from streamrip import converter

    sc_track = track_item.get("soundcloud_track") or track_item
    artist, title, _ = extract_soundcloud_artist_title(sc_track)
    track_id = str(sc_track.get("id") or track_item.get("id") or "")
    track_label = f"{title} by {artist}"

    transcoding = select_soundcloud_transcoding(sc_track)
    if transcoding is None:
        if deezer_fallback is not None:
            print(
                f"SoundCloud stream for '{title}' by {artist} is DRM-protected or preview-only; searching Deezer..."
            )
            return await deezer_fallback(track_item)
        msg = f"Track '{title}' by {artist} is not streamable on SoundCloud (DRM or preview-only)."
        print(msg)
        if outcome_callback is not None:
            outcome_callback("failed", msg, None)
        return "failed", track_label

    if not track_id:
        print("Error: Could not determine track ID.")
        if outcome_callback is not None:
            outcome_callback("failed", "Could not determine track ID", None)
        return "failed", None

    if candidate_callback is not None:
        candidate_callback(track_item)

    print(f"Found track: {title} by {artist}")

    if db is None:
        db = _build_database_from_config(config)

    effective_db = db
    if db.downloaded(track_id):
        action = _resolve_duplicate_action(track_label, duplicate_mode)
        if action == "skip":
            print(_warn(f"Track already downloaded, skipping: {track_label}"))
            return "duplicate_skipped", track_label
        print(_ok(f"Duplicate detected, re-downloading: {track_label}"))
        effective_db = Database(downloads=Dummy(), failed=db.failed)

    download_folder = os.path.expanduser(config.session.downloads.folder)
    try:
        album, meta = build_soundcloud_metadata(sc_track)
        artwork_folder = os.path.join(download_folder, ".artwork")
        os.makedirs(artwork_folder, exist_ok=True)
        cover_path = None
        if not album.covers.empty():
            cover_path, _ = await download_artwork(
                sc_client.session,
                artwork_folder,
                album.covers,
                config.session.artwork,
                for_playlist=False,
            )

        filepaths_cfg = config.session.filepaths
        track_filename = clean_filename(
            meta.format_track_path(filepaths_cfg.track_format),
            restrict=filepaths_cfg.restrict_characters,
        )
        if (
            filepaths_cfg.truncate_to > 0
            and len(track_filename) > filepaths_cfg.truncate_to
        ):
            track_filename = track_filename[: filepaths_cfg.truncate_to]
        download_path = os.path.join(download_folder, f"{track_filename}.mp3")
    except Exception as e:
        msg = str(e) or type(e).__name__
        print(f"Error preparing download: {msg}")
        if outcome_callback is not None:
            outcome_callback("failed", msg, None)
        return "failed", None

    try:
        print(f"Downloading '{title}' by {artist}...")
        stream_resp, status = await sc_client._request(transcoding["url"])
        if (
            status != 200
            or not isinstance(stream_resp, dict)
            or not stream_resp.get("url")
        ):
            raise RuntimeError(
                f"Failed to resolve SoundCloud stream URL (HTTP {status})"
            )

        protocol = (transcoding.get("format") or {}).get("protocol", "hls").lower()
        downloads_cfg = config.session.downloads
        concurrency = getattr(downloads_cfg, "concurrency", True)
        raw_max_conn = getattr(downloads_cfg, "max_connections", 6)
        max_conn = (
            1 if not concurrency else (raw_max_conn if raw_max_conn is not None else 6)
        )
        add_title(meta.title)
        try:
            await _download_hls_or_progressive_to_mp3(
                sc_client.session,
                stream_resp["url"],
                protocol,
                download_path,
                show_progress=config.session.cli.progress_bars,
                progress_desc=f"Track {meta.tracknumber}",
                max_connections=max_conn,
            )
        finally:
            remove_title(meta.title)

        await tag_file(download_path, meta, cover_path)
        if config.session.conversion.enabled:
            conv_cfg = config.session.conversion
            engine_cls = converter.get(conv_cfg.codec)
            engine = engine_cls(
                filename=download_path,
                sampling_rate=conv_cfg.sampling_rate,
                bit_depth=conv_cfg.bit_depth,
                remove_source=True,
            )
            await engine.convert()
            download_path = engine.final_fn

        effective_db.set_downloaded(track_id)
        if outcome_callback is not None:
            outcome_callback("downloaded", "Download completed", download_path)
        print(f"Successfully downloaded '{title}' by {artist}")
        return "downloaded", track_label
    except Exception as e:
        msg = str(e) or type(e).__name__
        print(f"Error downloading track: {msg}")
        effective_db.set_failed("soundcloud", "track", track_id)
        if outcome_callback is not None:
            outcome_callback("failed", msg, None)
        return "failed", track_label
