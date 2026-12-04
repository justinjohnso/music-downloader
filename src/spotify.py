import base64
import logging
from typing import List, Dict, Tuple, Any
import spotipy
from spotipy.oauth2 import SpotifyClientCredentials, SpotifyOAuth
from pathlib import Path

logging.getLogger("spotipy").setLevel(logging.CRITICAL)


# Pre-configured default Spotify credentials (base64 obfuscated)
_DEFAULT_CLIENT_ID = base64.b64decode(
    b"ZDczNzQ4YjdjZjU1NGJjNjg3NWQ2MmYyZmJhZmM5M2I="
).decode()
_DEFAULT_CLIENT_SECRET = base64.b64decode(
    b"MTc0YjRhOWMxNTMzNDU1M2I3NjhjMDViZDQwMTBmNGE="
).decode()


def _get_spotify_app_client(client_id: str, client_secret: str) -> spotipy.Spotify:
    """App-only Spotify client for simple public metadata lookups."""
    import spotipy.cache_handler

    return spotipy.Spotify(
        auth_manager=SpotifyClientCredentials(
            client_id=client_id,
            client_secret=client_secret,
            cache_handler=spotipy.cache_handler.MemoryCacheHandler(),
        )
    )


def _get_spotify_user_client(client_id: str, client_secret: str) -> spotipy.Spotify:
    """User-authenticated Spotify client for playlist access."""
    cache_path = str(Path.home() / ".cache-music-downloader-spotify")

    auth_manager = SpotifyOAuth(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri="http://127.0.0.1:8888/callback",
        scope="playlist-read-private playlist-read-collaborative",
        open_browser=True,
        show_dialog=True,
        cache_path=cache_path,
    )

    return spotipy.Spotify(auth_manager=auth_manager)


def is_spotify_link(link: str) -> bool:
    """Check if the provided string is a Spotify link."""
    return link.startswith("https://open.spotify.com/") or link.startswith("spotify:")


def extract_spotify_info(link: str) -> Tuple[str, str]:
    """Extract Spotify ID and type from a link."""
    # Handle URI format (spotify:track:1234567890)
    if link.startswith("spotify:"):
        parts = link.split(":")
        if len(parts) >= 3:
            return parts[2], parts[1]  # ID, type

    # Handle URL format (https://open.spotify.com/track/1234567890)
    elif link.startswith("https://open.spotify.com/"):
        # Remove query parameters if present
        base_url = link.split("?")[0]
        parts = base_url.split("/")
        if len(parts) >= 5:
            return parts[4], parts[3]  # ID, type

    raise ValueError(f"Invalid Spotify link format: {link}")


def get_spotify_tracks(
    spotify_link: str,
) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
    """
    Get track information from Spotify link.

    Args:
        spotify_link: Spotify track or playlist link

    Returns:
        Tuple of (tracks list, info dict with 'is_playlist' and 'name')
    """
    from src.config import load_config  # Import here to avoid circular import

    # Load configuration from mdl-config.toml file
    config_data = load_config()

    # Set up Spotify client
    client_id = config_data.get("spotify", {}).get("client_id") or _DEFAULT_CLIENT_ID
    client_secret = (
        config_data.get("spotify", {}).get("client_secret") or _DEFAULT_CLIENT_SECRET
    )

    # Extract Spotify ID and type
    spotify_id, spotify_type = extract_spotify_info(spotify_link)

    tracks = []

    if spotify_type == "track":
        sp = _get_spotify_app_client(client_id, client_secret)
        try:
            track = sp.track(spotify_id)
        except spotipy.SpotifyException as error:
            if error.http_status == 403:
                raise RuntimeError(
                    "Spotify returned 403 Forbidden for this track. Spotify restricts "
                    "Web API catalog access for unapproved apps; configure your own "
                    "Spotify app credentials via 'mdl setup'."
                ) from error
            if error.http_status == 404:
                raise RuntimeError(
                    "Spotify returned 404 Not Found for this track. Check that the "
                    "Spotify track link is valid and publicly available."
                ) from error
            raise
        artist = track["artists"][0]["name"]
        title = track["name"]
        tracks.append({"artist": artist, "title": title})
        return tracks, {"is_playlist": False, "name": None}

    elif spotify_type == "playlist":
        sp = _get_spotify_app_client(client_id, client_secret)
        for user_authenticated in (False, True):
            tracks = []
            try:
                playlist_info = sp.playlist(spotify_id)
                results = sp.playlist_items(spotify_id, additional_types=["track"])
                while True:
                    for item in results["items"]:
                        track = item.get("track") or item.get("item")
                        if not track or track.get("type") != "track":
                            continue
                        artist = (
                            track["artists"][0]["name"]
                            if track.get("artists")
                            else "Unknown Artist"
                        )
                        tracks.append(
                            {
                                "artist": artist,
                                "title": track.get("name", "Unknown Title"),
                            }
                        )
                    if not results["next"]:
                        return tracks, {
                            "is_playlist": True,
                            "name": playlist_info["name"],
                        }
                    results = sp.next(results)
            except spotipy.SpotifyException as error:
                if error.http_status == 404 and spotify_id.startswith("37i9dQZ"):
                    raise RuntimeError(
                        "Spotify's Web API blocks third-party access to Spotify-generated "
                        "playlists (such as Wrapped, Discover Weekly, Release Radar, and "
                        "Daily Mixes), returning 404 Not Found. Workaround: copy the tracks "
                        "into a new playlist in your Spotify account and pass that new "
                        "playlist link to mdl."
                    ) from error
                if not user_authenticated and error.http_status in (401, 403, 404):
                    sp = _get_spotify_user_client(client_id, client_secret)
                    continue
                if error.http_status == 401:
                    raise RuntimeError(
                        "Spotify rejected this playlist request (401 Unauthorized). "
                        "The authenticated Spotify user may not have access to this playlist, "
                        "or the OAuth token is stale. Try a playlist owned by the logged-in user "
                        "or re-authenticate."
                    ) from error
                if error.http_status == 403:
                    raise RuntimeError(
                        "Spotify returned 403 Forbidden for this playlist. Spotify restricts "
                        "Web API access for unapproved apps and accounts not on the app's "
                        "allowlist, or the logged-in Spotify account cannot access this "
                        "playlist. Try a public user-owned playlist or configure your own "
                        "Spotify app credentials via 'mdl setup'."
                    ) from error
                if error.http_status == 404:
                    raise RuntimeError(
                        "Spotify returned 404 Not Found for this playlist. The playlist may "
                        "be deleted, private to another Spotify account, or a Spotify-owned "
                        "playlist blocked by Spotify's Web API. If you can open it in Spotify, "
                        "copy its tracks into a new playlist you own and pass that link to mdl."
                    ) from error
                raise

    elif spotify_type == "album":
        sp = _get_spotify_app_client(client_id, client_secret)
        try:
            album_info = sp.album(spotify_id)
            album_name = album_info["name"]
            results = sp.album_tracks(spotify_id)
            while True:
                for item in results["items"]:
                    if item:
                        artist = (
                            item["artists"][0]["name"]
                            if item["artists"]
                            else "Unknown Artist"
                        )
                        title = item["name"]
                        tracks.append({"artist": artist, "title": title})
                if not results["next"]:
                    return tracks, {"is_playlist": True, "name": album_name}
                results = sp.next(results)
        except spotipy.SpotifyException as error:
            if error.http_status == 403:
                raise RuntimeError(
                    "Spotify returned 403 Forbidden for this album. Spotify restricts "
                    "Web API catalog access for unapproved apps; configure your own "
                    "Spotify app credentials via 'mdl setup'."
                ) from error
            if error.http_status == 404:
                raise RuntimeError(
                    "Spotify returned 404 Not Found for this album. Check that the "
                    "Spotify album link is valid and publicly available."
                ) from error
            raise

    else:
        raise ValueError(f"Unsupported Spotify link type: {spotify_type}")
