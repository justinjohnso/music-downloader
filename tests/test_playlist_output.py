from src.playlists import write_playlist


def test_playlist_uses_actual_paths_formats_and_source_order(tmp_path):
    unrelated = tmp_path / "unrelated.mp3"
    unrelated.write_bytes(b"audio")
    nested = tmp_path / "Disc 2" / "z.flac"
    nested.parent.mkdir()
    nested.write_bytes(b"audio")
    converted = tmp_path / "a.m4a"
    converted.write_bytes(b"audio")
    playlist = write_playlist(
        tmp_path, "Test / Playlist", [nested, converted, tmp_path / "missing.mp3"]
    )
    assert playlist.read_text().splitlines() == ["Disc 2/z.flac", "a.m4a"]
    assert "unrelated" not in playlist.read_text()


def test_no_playlist_when_nothing_downloaded(tmp_path):
    assert write_playlist(tmp_path, "Empty", []) is None
    assert not list(tmp_path.iterdir())


def test_unsafe_playlist_name_has_safe_fallback(tmp_path):
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"audio")
    playlist = write_playlist(tmp_path, "../", [audio])
    assert playlist.name == "Playlist.m3u"


def test_batch_keeps_duplicate_redownload_in_original_position(tmp_path, monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock
    import src.core as core

    settings = SimpleNamespace(
        session=SimpleNamespace(
            downloads=SimpleNamespace(folder=str(tmp_path)), update_toml=lambda: None
        )
    )
    client = SimpleNamespace(login=AsyncMock())
    monkeypatch.setattr(core, "Config", lambda *_: settings)
    monkeypatch.setattr(core, "DeezerClient", lambda *_: client)
    monkeypatch.setattr(core, "_build_database_from_config", lambda *_: MagicMock())
    monkeypatch.setattr("src.config.load_config_with_path", lambda **kwargs: ({}, None))
    monkeypatch.setattr("src.config.apply_config_overrides", lambda *_: None)
    monkeypatch.setattr(core, "_offer_duplicate_review", lambda items: items)

    async def immediate_sleep(*args):
        return None

    monkeypatch.setattr(core.asyncio, "sleep", immediate_sleep)

    async def download(
        client,
        config,
        query,
        db,
        verbose,
        duplicate_mode="prompt",
        *,
        selection_callback=None,
        result_limit=10,
        selected_candidate=None,
        candidate_callback=None,
        outcome_callback=None,
    ):
        if candidate_callback is not None:
            candidate_callback({"id": "1" if "First" in query else "2"})
        if "First" in query and duplicate_mode == "skip":
            return "duplicate_skipped", "First"
        path = tmp_path / ("first.flac" if "First" in query else "second.mp3")
        path.write_bytes(b"audio")
        if outcome_callback is not None:
            outcome_callback("downloaded", "Download completed", str(path))
        return "downloaded", query

    monkeypatch.setattr(core, "download_track_with_client", download)
    asyncio.run(
        core.download_multiple_tracks(
            [
                {"artist": "Artist", "title": "First"},
                {"artist": "Artist", "title": "Second"},
            ],
            config_path="unused",
            is_playlist=True,
            playlist_name="Order",
        )
    )
    assert (tmp_path / "Order.m3u").read_text().splitlines() == [
        "first.flac",
        "second.mp3",
    ]


def test_soundcloud_playlist_preserves_order_with_redownload_and_fallback(
    tmp_path, monkeypatch
):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock
    import src.core as core

    (tmp_path / "unrelated.mp3").write_bytes(b"audio")
    settings = SimpleNamespace(
        session=SimpleNamespace(
            downloads=SimpleNamespace(folder=str(tmp_path)), update_toml=lambda: None
        )
    )
    dz_client = SimpleNamespace(login=AsyncMock())
    sc_client = SimpleNamespace(login=AsyncMock())
    monkeypatch.setattr(core, "Config", lambda *_: settings)
    monkeypatch.setattr(core, "DeezerClient", lambda *_: dz_client)
    monkeypatch.setattr(
        "streamrip.client.soundcloud.SoundcloudClient", lambda *_: sc_client
    )
    monkeypatch.setattr("src.soundcloud.login_soundcloud_client", AsyncMock())
    monkeypatch.setattr(core, "_build_database_from_config", lambda *_: MagicMock())
    monkeypatch.setattr("src.config.load_config_with_path", lambda **kwargs: ({}, None))
    monkeypatch.setattr("src.config.apply_config_overrides", lambda *_: None)
    monkeypatch.setattr(core, "_offer_duplicate_review", lambda items: items)
    monkeypatch.setattr(core.asyncio, "sleep", AsyncMock())

    async def fake_sc_download(
        sc_client,
        config,
        track_item,
        *,
        db=None,
        verbose=False,
        duplicate_mode="prompt",
        deezer_fallback=None,
        candidate_callback=None,
        outcome_callback=None,
    ):
        if track_item["id"] == "sc2":
            return await deezer_fallback(track_item)
        if candidate_callback is not None:
            candidate_callback(track_item)
        if track_item["id"] == "sc1" and duplicate_mode == "skip":
            return "duplicate_skipped", "SC First"
        path = tmp_path / f"{track_item['id']}.mp3"
        path.write_bytes(b"audio")
        if outcome_callback is not None:
            outcome_callback("downloaded", "Download completed", str(path))
        return "downloaded", track_item["title"]

    async def fake_dz_download(
        client,
        config,
        query,
        db,
        verbose,
        duplicate_mode="prompt",
        *,
        selection_callback=None,
        result_limit=10,
        selected_candidate=None,
        candidate_callback=None,
        outcome_callback=None,
    ):
        path = tmp_path / "fallback.flac"
        path.write_bytes(b"audio")
        if outcome_callback is not None:
            outcome_callback("downloaded", "Download completed", str(path))
        return "downloaded", query

    monkeypatch.setattr("src.soundcloud.download_soundcloud_track", fake_sc_download)
    monkeypatch.setattr(core, "download_track_with_client", fake_dz_download)

    asyncio.run(
        core.download_multiple_tracks(
            [
                {"id": "sc1", "artist": "A", "title": "First", "soundcloud_track": {}},
                {
                    "id": "sc2",
                    "artist": "B",
                    "title": "Fallback",
                    "soundcloud_track": {},
                },
            ],
            config_path="unused",
            is_playlist=True,
            playlist_name="SC Mix",
        )
    )
    assert (tmp_path / "SC Mix.m3u").read_text().splitlines() == [
        "sc1.mp3",
        "fallback.flac",
    ]


def test_write_playlist_expands_tilde_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    folder = tmp_path / "music"
    folder.mkdir()
    audio = folder / "track.mp3"
    audio.write_bytes(b"audio")
    playlist = write_playlist("~/music", "Home Mix", [audio])
    assert playlist == folder / "Home Mix.m3u"
    assert playlist.read_text().splitlines() == ["track.mp3"]
