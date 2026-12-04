from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.soundcloud import (
    build_soundcloud_metadata,
    download_soundcloud_track,
    get_soundcloud_tracks_Async,
    is_soundcloud_link,
    normalize_soundcloud_url,
    select_soundcloud_transcoding,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://on.soundcloud.com/FHGNXgMqCGTJ0RQVGB",
        "https://on.soundcloud.com/ayL3gCICWSNEjxOzJT",
        "https://soundcloud.com/discover/sets/your-playback::pineapplesounddesign:2026",
        "https://www.soundcloud.com/artist/track-name",
        "https://m.soundcloud.com/artist/sets/playlist-name",
        "https://mobi.soundcloud.com/artist/track-name",
        "http://soundcloud.com/artist/likes",
        "https://soundcloud.app.goo.gl/abc123",
        "https://w.soundcloud.com/player/?url=https%3A//api.soundcloud.com/tracks/123",
        "https://api-v2.soundcloud.com/tracks/12345",
        "soundcloud:tracks:12345",
        "soundcloud:playlists:67890",
        "soundcloud:users:777",
        "soundcloud:system-playlists:your-playback:1331956833:2026",
    ],
)
def test_is_soundcloud_link_accepts_all_valid_forms(url: str) -> None:
    assert is_soundcloud_link(url) is True


@pytest.mark.parametrize(
    "value",
    [
        "https://open.spotify.com/track/123",
        "spotify:track:123",
        "https://soundcloud.com/",
        "https://w.soundcloud.com/player/",
        "https://w.soundcloud.com/player/?url=https%3A//evil.com/track",
        "https://evil-soundcloud.com/artist/track",
        "just a search query",
        "",
    ],
)
def test_is_soundcloud_link_rejects_non_soundcloud_inputs(value: str) -> None:
    assert is_soundcloud_link(value) is False


def test_normalize_soundcloud_url_handles_short_links_mobile_and_player() -> None:
    class FakeResp:
        def __init__(self, url: str):
            self.url = url

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    session = MagicMock()
    session.get.return_value = FakeResp(
        "https://soundcloud.com/discover/sets/your-playback::pineapplesounddesign:2026?si=e75936&utm_source=clipboard"
    )

    resolved = asyncio.run(
        normalize_soundcloud_url(
            "https://on.soundcloud.com/FHGNXgMqCGTJ0RQVGB", session=session
        )
    )
    assert (
        resolved
        == "https://soundcloud.com/discover/sets/your-playback::pineapplesounddesign:2026"
    )

    mobile = asyncio.run(
        normalize_soundcloud_url(
            "https://m.soundcloud.com/user/sets/private-set?secret_token=s-xyz&si=123"
        )
    )
    assert mobile == "https://soundcloud.com/user/sets/private-set?secret_token=s-xyz"

    player = asyncio.run(
        normalize_soundcloud_url(
            "https://w.soundcloud.com/player/?url=https%3A//soundcloud.com/user/track%3Fsi%3Dabc&color=%23ff5500"
        )
    )
    assert player == "https://soundcloud.com/user/track"

    uri = asyncio.run(normalize_soundcloud_url("soundcloud:tracks:999"))
    assert uri == "https://api-v2.soundcloud.com/tracks/999"


def test_normalize_soundcloud_url_rejects_external_redirect() -> None:
    class FakeResp:
        url = "https://example.com/phishing"

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    session = MagicMock()
    session.get.return_value = FakeResp()
    with pytest.raises(ValueError, match="Unexpected redirect"):
        asyncio.run(
            normalize_soundcloud_url("https://on.soundcloud.com/bad", session=session)
        )


def test_select_soundcloud_transcoding_prefers_unencrypted_aac_160k_and_rejects_drm() -> (
    None
):
    track = {
        "streamable": True,
        "policy": "MONETIZE",
        "media": {
            "transcodings": [
                {
                    "url": "https://api-v2.soundcloud.com/stream/96",
                    "preset": "aac_96k",
                    "snipped": False,
                    "format": {
                        "protocol": "hls",
                        "mime_type": 'audio/mp4; codecs="mp4a.40.2"',
                    },
                    "quality": "lq",
                },
                {
                    "url": "https://api-v2.soundcloud.com/stream/160",
                    "preset": "aac_160k",
                    "snipped": False,
                    "format": {
                        "protocol": "hls",
                        "mime_type": 'audio/mp4; codecs="mp4a.40.2"',
                    },
                    "quality": "sq",
                },
                {
                    "url": "https://api-v2.soundcloud.com/stream/abr",
                    "preset": "abr_sq",
                    "snipped": False,
                    "format": {"protocol": "hls", "mime_type": "audio/mpegurl"},
                    "quality": "sq",
                },
            ]
        },
    }
    chosen = select_soundcloud_transcoding(track)
    assert chosen is not None
    assert chosen["preset"] == "aac_160k"

    drm_only = {
        "streamable": True,
        "policy": "MONETIZE",
        "media": {
            "transcodings": [
                {
                    "url": "https://api-v2.soundcloud.com/stream/enc",
                    "preset": "aac_160k",
                    "snipped": False,
                    "format": {
                        "protocol": "cbc-encrypted-hls",
                        "mime_type": 'audio/mp4; codecs="mp4a.40.2"',
                    },
                }
            ]
        },
    }
    assert select_soundcloud_transcoding(drm_only) is None

    snipped = {
        "streamable": True,
        "policy": "SNIP",
        "media": {
            "transcodings": [
                {
                    "url": "https://api-v2.soundcloud.com/stream/snip",
                    "preset": "aac_160k",
                    "snipped": True,
                    "format": {"protocol": "hls", "mime_type": "audio/mp4"},
                }
            ]
        },
    }
    assert select_soundcloud_transcoding(snipped) is None


def test_get_soundcloud_tracks_resolves_system_playlist_and_stubs() -> None:
    client = MagicMock()
    client.session = MagicMock()

    class FakeRedirect:
        url = "https://soundcloud.com/discover/sets/your-playback::pineapplesounddesign:2026?si=abc"

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    client.session.get.return_value = FakeRedirect()

    async def fake_api_request(path: str, params=None, headers=None):
        if path == "resolve":
            return (
                {
                    "kind": "system-playlist",
                    "title": "Your 2026 Playback",
                    "tracks": [
                        {
                            "id": 101,
                            "title": "Already Resolved",
                            "user": {"username": "Uploader1"},
                            "media": {"transcodings": []},
                        },
                        {"id": 202},
                        {"id": 999},  # Deleted/missing stub
                    ],
                },
                200,
            )
        if path == "tracks":
            assert params == {"ids": "202,999"}
            return (
                [
                    {
                        "id": 202,
                        "title": "Wellerman (Sea Shanty)",
                        "user": {"username": "Nathan Evans"},
                        "publisher_metadata": {
                            "artist": "Nathan Evans",
                            "isrc": "GBUM72100297",
                        },
                        "media": {"transcodings": []},
                    }
                ],
                200,
            )
        raise AssertionError(f"Unexpected path {path}")

    client._api_request = AsyncMock(side_effect=fake_api_request)

    tracks, info = asyncio.run(
        get_soundcloud_tracks_Async(
            "https://on.soundcloud.com/FHGNXgMqCGTJ0RQVGB", client=client
        )
    )
    assert info == {"is_playlist": True, "name": "Your 2026 Playback"}
    assert [t["id"] for t in tracks] == ["101", "202"]
    assert tracks[0]["artist"] == "Uploader1"
    assert tracks[1]["artist"] == "Nathan Evans"
    assert tracks[1]["isrc"] == "GBUM72100297"


def test_get_soundcloud_tracks_resolves_user_likes_with_pagination() -> None:
    client = MagicMock()
    client.session = MagicMock()

    async def fake_api_request(path: str, params=None, headers=None):
        if path == "resolve":
            return (
                {"kind": "user", "id": 777, "username": "DJTest"},
                200,
            )
        if path == "users/777/track_likes":
            return (
                {
                    "collection": [
                        {
                            "track": {
                                "id": 1,
                                "title": "Liked One",
                                "user": {"username": "ArtistA"},
                                "media": {"transcodings": []},
                            }
                        }
                    ],
                    "next_href": "https://api-v2.soundcloud.com/users/777/track_likes?offset=1",
                },
                200,
            )
        raise AssertionError(f"Unexpected path {path}")

    client._api_request = AsyncMock(side_effect=fake_api_request)
    client._request = AsyncMock(
        return_value=(
            {
                "collection": [
                    {
                        "track": {
                            "id": 2,
                            "title": "Liked Two",
                            "user": {"username": "ArtistB"},
                            "media": {"transcodings": []},
                        }
                    }
                ],
                "next_href": None,
            },
            200,
        )
    )

    tracks, info = asyncio.run(
        get_soundcloud_tracks_Async(
            "https://soundcloud.com/djtest/likes", client=client
        )
    )
    assert info == {"is_playlist": True, "name": "DJTest Likes"}
    assert [t["title"] for t in tracks] == ["Liked One", "Liked Two"]


def test_build_soundcloud_metadata_handles_missing_artwork_and_dates() -> None:
    album, meta = build_soundcloud_metadata(
        {
            "id": 12345,
            "title": "  Club Edit  ",
            "user": {"username": "DJ Producer", "avatar_url": None},
            "artwork_url": None,
            "created_at": None,
            "publisher_metadata": None,
        }
    )
    assert album.covers.empty() is True
    assert album.year == ""
    assert meta.artist == "DJ Producer"
    assert meta.title == "Club Edit"
    assert meta.discnumber == 1


def test_download_soundcloud_track_handles_fmp4_init_segment_and_tags(
    tmp_path, monkeypatch
) -> None:
    sc_client = MagicMock()
    sc_client.session = MagicMock()
    sc_client._request = AsyncMock(
        return_value=({"url": "https://stream.soundcloud.test/playlist.m3u8"}, 200)
    )

    m3u8_text = (
        "#EXTM3U\n"
        "#EXT-X-VERSION:7\n"
        '#EXT-X-MAP:URI="https://stream.soundcloud.test/init.mp4"\n'
        "#EXTINF:10.0,\n"
        "https://stream.soundcloud.test/seg0.m4s\n"
        "#EXTINF:10.0,\n"
        "https://stream.soundcloud.test/seg1.m4s\n"
    )

    class FakeHTTPResp:
        def __init__(self, url: str):
            self.url = url

        def raise_for_status(self):
            pass

        async def text(self, *_):
            return m3u8_text

        async def read(self):
            if "init.mp4" in self.url:
                return b"INIT|"
            if "seg0.m4s" in self.url:
                return b"SEG0|"
            return b"SEG1"

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    sc_client.session.get.side_effect = lambda url, **_: FakeHTTPResp(url)

    captured_raw = []

    class FakeProc:
        returncode = 0

        async def communicate(self):
            return b"", b""

    async def fake_subprocess_exec(*cmd, **kwargs):
        raw_input = cmd[cmd.index("-i") + 1]
        out_mp3 = cmd[-1]
        with open(raw_input, "rb") as f:
            captured_raw.append(f.read())
        with open(out_mp3, "wb") as f:
            f.write(b"FAKE_MP3")
        return FakeProc()

    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_subprocess_exec)
    monkeypatch.setattr("shutil.which", lambda *_: "/usr/bin/ffmpeg")
    tag_mock = AsyncMock()
    monkeypatch.setattr("src.soundcloud.tag_file", tag_mock)
    monkeypatch.setattr(
        "src.soundcloud.download_artwork", AsyncMock(return_value=(None, None))
    )

    config = SimpleNamespace(
        session=SimpleNamespace(
            downloads=SimpleNamespace(folder=str(tmp_path), max_connections=4),
            artwork=SimpleNamespace(),
            filepaths=SimpleNamespace(
                track_format="{artist} - {title}{explicit}",
                restrict_characters=False,
                truncate_to=120,
            ),
            cli=SimpleNamespace(progress_bars=False),
            conversion=SimpleNamespace(enabled=False),
        )
    )
    db = MagicMock()
    db.downloaded.return_value = False

    track_item = {
        "id": "555",
        "artist": "GRiZ",
        "title": "Feel So Good",
        "isrc": None,
        "soundcloud_track": {
            "id": 555,
            "title": "Feel So Good",
            "streamable": True,
            "policy": "ALLOW",
            "user": {"username": "GRiZ"},
            "artwork_url": "https://i1.sndcdn.com/artworks-abc-large.jpg",
            "media": {
                "transcodings": [
                    {
                        "url": "https://api-v2.soundcloud.com/stream/555",
                        "preset": "aac_160k",
                        "snipped": False,
                        "format": {
                            "protocol": "hls",
                            "mime_type": 'audio/mp4; codecs="mp4a.40.2"',
                        },
                    }
                ]
            },
        },
    }

    outcomes = []
    status, label = asyncio.run(
        download_soundcloud_track(
            sc_client,
            config,
            track_item,
            db=db,
            duplicate_mode="skip",
            outcome_callback=lambda s, m, p: outcomes.append((s, m, p)),
        )
    )
    assert status == "downloaded"
    assert label == "Feel So Good by GRiZ"
    assert captured_raw == [b"INIT|SEG0|SEG1"]
    expected_file = tmp_path / "GRiZ - Feel So Good.mp3"
    assert expected_file.exists()
    tag_mock.assert_awaited_once()
    db.set_downloaded.assert_called_once_with("555")
    assert outcomes == [("downloaded", "Download completed", str(expected_file))]


def test_drm_soundcloud_track_falls_back_to_deezer_by_isrc(
    tmp_path, monkeypatch
) -> None:
    from src import core

    monkeypatch.setattr(
        "src.config.load_config_with_path",
        lambda **_: ({"deezer": {"arl": "VALID"}}, None),
    )
    monkeypatch.setattr(
        "src.config.ensure_streamrip_config_exists", lambda: str(tmp_path / "sr.toml")
    )
    monkeypatch.setattr("src.config.apply_config_overrides", lambda *_: None)

    fake_cfg = SimpleNamespace(
        session=SimpleNamespace(
            downloads=SimpleNamespace(folder=str(tmp_path)),
            database=SimpleNamespace(
                downloads_enabled=False,
                downloads_path="",
                failed_downloads_enabled=False,
                failed_downloads_path="",
            ),
            update_toml=lambda: None,
        ),
        file=SimpleNamespace(downloads=SimpleNamespace(folder=str(tmp_path))),
    )
    monkeypatch.setattr(core, "Config", lambda *_: fake_cfg)

    dz_instance = MagicMock(session=None)
    dz_instance.login = AsyncMock()
    monkeypatch.setattr(core, "DeezerClient", lambda *_: dz_instance)

    sc_instance = MagicMock(session=None)
    sc_instance.login = AsyncMock()
    monkeypatch.setattr(
        "streamrip.client.soundcloud.SoundcloudClient", lambda *_: sc_instance
    )

    candidates = [
        {
            "id": "111",
            "album_id": "1",
            "title": "Wellerman (Remix)",
            "artist": "Nathan Evans",
            "album": "Remix",
            "track": {"id": "111", "isrc": "GBUM72100298"},
        },
        {
            "id": "222",
            "album_id": "2",
            "title": "Wellerman (Sea Shanty)",
            "artist": "Nathan Evans",
            "album": "Wellerman",
            "track": {"id": "222", "isrc": "GBUM72100297"},
        },
    ]
    monkeypatch.setattr(
        core,
        "search_track_candidates_with_client",
        AsyncMock(return_value=candidates),
    )
    dz_download = AsyncMock(
        return_value=("downloaded", "Wellerman (Sea Shanty) by Nathan Evans")
    )
    monkeypatch.setattr(core, "download_track_with_client", dz_download)

    drm_track = {
        "id": "973047190",
        "artist": "Nathan Evans",
        "title": "Wellerman (Sea Shanty)",
        "isrc": "GBUM72100297",
        "soundcloud_track": {
            "id": 973047190,
            "title": "Wellerman (Sea Shanty)",
            "streamable": True,
            "policy": "MONETIZE",
            "user": {"username": "Nathan Evans"},
            "publisher_metadata": {
                "artist": "Nathan Evans",
                "isrc": "GBUM72100297",
            },
            "media": {
                "transcodings": [
                    {
                        "url": "https://api-v2.soundcloud.com/enc",
                        "preset": "aac_160k",
                        "snipped": False,
                        "format": {
                            "protocol": "cbc-encrypted-hls",
                            "mime_type": 'audio/mp4; codecs="mp4a.40.2"',
                        },
                    }
                ]
            },
        },
    }

    asyncio.run(core.download_multiple_tracks([drm_track]))
    dz_instance.login.assert_awaited_once()
    assert dz_download.call_args.kwargs["selected_candidate"]["id"] == "222"


def test_soundcloud_playlist_does_not_require_deezer_login_when_unencrypted(
    tmp_path, monkeypatch
) -> None:
    from src import core

    monkeypatch.setattr("src.config.load_config_with_path", lambda **_: ({}, None))
    monkeypatch.setattr(
        "src.config.ensure_streamrip_config_exists", lambda: str(tmp_path / "sr.toml")
    )
    monkeypatch.setattr("src.config.apply_config_overrides", lambda *_: None)

    fake_cfg = SimpleNamespace(
        session=SimpleNamespace(
            downloads=SimpleNamespace(folder=str(tmp_path)),
            database=SimpleNamespace(
                downloads_enabled=False,
                downloads_path="",
                failed_downloads_enabled=False,
                failed_downloads_path="",
            ),
            update_toml=lambda: None,
        ),
        file=SimpleNamespace(downloads=SimpleNamespace(folder=str(tmp_path))),
    )
    monkeypatch.setattr(core, "Config", lambda *_: fake_cfg)
    dz_ctor = MagicMock(
        side_effect=AssertionError("DeezerClient should not be created")
    )
    monkeypatch.setattr(core, "DeezerClient", dz_ctor)

    sc_instance = MagicMock(session=None)
    sc_instance.login = AsyncMock()
    monkeypatch.setattr(
        "streamrip.client.soundcloud.SoundcloudClient", lambda *_: sc_instance
    )
    sc_dl = AsyncMock(return_value=("downloaded", "Track by Artist"))
    monkeypatch.setattr("src.soundcloud.download_soundcloud_track", sc_dl)

    track = {
        "id": "100",
        "artist": "Artist",
        "title": "Track",
        "isrc": None,
        "soundcloud_track": {"id": 100, "title": "Track"},
    }
    asyncio.run(core.download_multiple_tracks([track]))
    sc_dl.assert_awaited_once()
    dz_ctor.assert_not_called()


def test_bare_soundcloud_link_dispatches_in_cli_and_workflow(monkeypatch) -> None:
    import sys
    from src import downloader
    from src.workflow import expand_input

    process_sc = AsyncMock()
    monkeypatch.setattr("src.legacy_cli.process_soundcloud_link", process_sc)
    monkeypatch.setattr("src.config.load_config", lambda: {"deezer": {"arl": "test"}})
    monkeypatch.setattr("src.config.ensure_mdl_config_complete", lambda: None)
    monkeypatch.setattr(
        sys, "argv", ["mdl", "https://on.soundcloud.com/FHGNXgMqCGTJ0RQVGB"]
    )
    downloader.main()
    process_sc.assert_awaited_once()
    assert (
        process_sc.call_args.args[0] == "https://on.soundcloud.com/FHGNXgMqCGTJ0RQVGB"
    )

    monkeypatch.setattr(
        "src.soundcloud.get_soundcloud_tracks_Async",
        AsyncMock(
            return_value=(
                [
                    {
                        "id": "1",
                        "artist": "GRiZ",
                        "title": "Flip",
                        "soundcloud_track": {"id": 1},
                    }
                ],
                {"is_playlist": True, "name": "Your 2026 Playback"},
            )
        ),
    )
    expanded = asyncio.run(expand_input("https://on.soundcloud.com/FHGNXgMqCGTJ0RQVGB"))
    assert expanded == [
        {
            "query": "GRiZ Flip",
            "candidate": {
                "id": "1",
                "artist": "GRiZ",
                "title": "Flip",
                "soundcloud_track": {"id": 1},
            },
        }
    ]


def test_workflow_download_item_handles_soundcloud_and_deezer_fallback(
    tmp_path, monkeypatch
) -> None:
    from src.workflow import download_item

    fake_cfg = SimpleNamespace(
        session=SimpleNamespace(
            downloads=SimpleNamespace(folder=str(tmp_path)),
            database=SimpleNamespace(
                downloads_enabled=False,
                downloads_path="",
                failed_downloads_enabled=False,
                failed_downloads_path="",
            ),
            soundcloud=SimpleNamespace(client_id="cid", app_version="v1"),
        )
    )
    monkeypatch.setattr("src.config.Config", lambda *_: fake_cfg)
    monkeypatch.setattr(
        "src.config.ensure_streamrip_config_exists", lambda: str(tmp_path / "sr.toml")
    )
    monkeypatch.setattr("src.config.load_config", lambda: {})
    monkeypatch.setattr("src.config.apply_config_overrides", lambda *_: None)

    sc_instance = MagicMock(session=None)
    sc_instance.login = AsyncMock()
    monkeypatch.setattr(
        "streamrip.client.soundcloud.SoundcloudClient", lambda *_: sc_instance
    )

    dz_instance = MagicMock(session=None)
    dz_instance.login = AsyncMock()
    monkeypatch.setattr("streamrip.client.DeezerClient", lambda *_: dz_instance)

    dz_candidate = {
        "id": "222",
        "album_id": "2",
        "title": "Wellerman",
        "artist": "Nathan Evans",
        "album": "Wellerman",
        "track": {"id": "222", "isrc": "GBUM72100297"},
    }
    monkeypatch.setattr(
        "src.workflow.search_track_candidates_with_client",
        AsyncMock(return_value=[dz_candidate]),
    )

    async def fake_dz_download(
        client,
        config,
        query,
        db=None,
        verbose=False,
        duplicate_mode="skip",
        selected_candidate=None,
        outcome_callback=None,
    ):
        if outcome_callback:
            outcome_callback(
                "downloaded", "Download completed", str(tmp_path / "out.mp3")
            )
        return "downloaded", "Wellerman by Nathan Evans"

    monkeypatch.setattr("src.core.download_track_with_client", fake_dz_download)

    drm_candidate = {
        "id": "973047190",
        "artist": "Nathan Evans",
        "title": "Wellerman",
        "isrc": "GBUM72100297",
        "soundcloud_track": {
            "id": 973047190,
            "title": "Wellerman",
            "streamable": True,
            "policy": "MONETIZE",
            "media": {
                "transcodings": [
                    {
                        "url": "https://api-v2.soundcloud.com/enc",
                        "snipped": False,
                        "format": {"protocol": "cbc-encrypted-hls"},
                    }
                ]
            },
        },
    }

    outcome = asyncio.run(
        download_item("Nathan Evans Wellerman", candidate=drm_candidate)
    )
    assert outcome.status == "downloaded"
    assert outcome.candidate_id == "222"
    assert outcome.candidate == dz_candidate
    assert outcome.path == str(tmp_path / "out.mp3")


def test_session_overrides_preserve_nonempty_soundcloud_tokens() -> None:
    from src.config import _apply_to_session

    session = SimpleNamespace(
        soundcloud=SimpleNamespace(
            client_id="existing_cid", app_version="existing_ver", quality=0
        )
    )
    _apply_to_session(
        session, {"soundcloud": {"client_id": "", "app_version": "", "quality": 0}}
    )
    assert session.soundcloud.client_id == "existing_cid"
    assert session.soundcloud.app_version == "existing_ver"


def test_get_soundcloud_tracks_handles_user_tabs_and_api_collections() -> None:
    client = MagicMock()
    client.session = MagicMock()

    async def fake_api_request(path: str, params=None, headers=None):
        if path == "resolve":
            url = (params or {}).get("url", "")
            if url.endswith("/popular-tracks"):
                return (None, 404)
            return ({"kind": "user", "id": 777, "username": "Felid"}, 200)
        if path == "users/777/toptracks":
            return (
                {
                    "collection": [
                        {
                            "id": 10,
                            "title": "Top Hit",
                            "user": {"username": "Felid"},
                            "media": {"transcodings": []},
                        }
                    ],
                    "next_href": None,
                },
                200,
            )
        if path == "users/777/playlists":
            return (
                {
                    "collection": [
                        {
                            "kind": "playlist",
                            "id": 900,
                            "tracks": [
                                {
                                    "id": 20,
                                    "title": "Set Track",
                                    "user": {"username": "Felid"},
                                    "media": {"transcodings": []},
                                }
                            ],
                        }
                    ],
                    "next_href": None,
                },
                200,
            )
        if path == "tracks/10/related":
            return (
                {
                    "collection": [
                        {
                            "id": 30,
                            "title": "Related Track",
                            "user": {"username": "Other"},
                            "media": {"transcodings": []},
                        }
                    ],
                    "next_href": None,
                },
                200,
            )
        raise AssertionError(f"Unexpected path {path} with params {params}")

    client._api_request = AsyncMock(side_effect=fake_api_request)

    top_tracks, top_info = asyncio.run(
        get_soundcloud_tracks_Async(
            "https://soundcloud.com/felid/popular-tracks", client=client
        )
    )
    assert top_info == {"is_playlist": True, "name": "Felid Popular Tracks"}
    assert [t["id"] for t in top_tracks] == ["10"]

    set_tracks, set_info = asyncio.run(
        get_soundcloud_tracks_Async("https://soundcloud.com/felid/sets", client=client)
    )
    assert set_info == {"is_playlist": True, "name": "Felid Sets"}
    assert [t["id"] for t in set_tracks] == ["20"]

    rel_tracks, rel_info = asyncio.run(
        get_soundcloud_tracks_Async(
            "https://api-v2.soundcloud.com/tracks/10/related", client=client
        )
    )
    assert rel_info == {"is_playlist": True, "name": "SoundCloud Collection"}
    assert [t["id"] for t in rel_tracks] == ["30"]
