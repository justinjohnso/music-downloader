import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import stat
import tomlkit
import pytest
from PyQt6.QtWidgets import QApplication, QLineEdit
from src.gui import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def window(app, tmp_path):
    path = tmp_path / "mdl-config.toml"
    path.write_text(
        '# preserved\n[deezer]\narl = "secret"\nquality = 1\n[metadata]\nexclude = ["title"]\n[custom]\nvalue = "keep"\n'
    )
    widget = MainWindow(config_path=path)
    yield widget, path
    widget.close()


def candidate(identifier="1", artist="Artist", album="Album"):
    return {
        "id": identifier,
        "artist": artist,
        "album": album,
        "title": "Track",
        "track": {"id": identifier, "album": {"id": "2"}},
    }


def test_grouped_results_and_queue_selection(window):
    widget, _ = window
    widget.show_candidates([candidate(), candidate("3")])
    assert widget.results.topLevelItemCount() == 1
    album = widget.results.topLevelItem(0).child(0)
    assert album.childCount() == 2
    widget.results.setCurrentItem(album.child(1))
    widget.queue_selected()
    assert widget.queue_items[0]["candidate"]["id"] == "3"
    assert widget.queue_table.rowCount() == 1


def test_config_save_preserves_lists_comments_and_external_edits(window):
    widget, path = window
    doc = tomlkit.parse(path.read_text())
    doc["custom"]["value"] = "external"
    path.write_text(tomlkit.dumps(doc))
    field = widget.config_widgets[("deezer", "quality")]
    field.setValue(2)
    widget.save_config()
    saved = tomlkit.parse(path.read_text())
    assert saved["metadata"]["exclude"] == ["title"]
    assert saved["custom"]["value"] == "external"
    assert saved["deezer"]["quality"] == 2
    assert "# preserved" in path.read_text()
    assert (
        widget.config_widgets[("deezer", "arl")].echoMode()
        == QLineEdit.EchoMode.Password
    )
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_invalid_array_does_not_write(window):
    widget, path = window
    before = path.read_bytes()
    widget.config_widgets[("metadata", "exclude")].setText("invalid [")
    widget.save_config()
    assert path.read_bytes() == before
    assert "Error" in widget.config_status.text()


def test_group_selection_deduplicates_queue_and_formats_metadata(window):
    widget, _ = window
    first = candidate()
    first.update(duration=123, explicit=True)
    widget.show_candidates([first, candidate("3")])
    artist = widget.results.topLevelItem(0)
    artist.setSelected(True)
    artist.child(0).child(0).setSelected(True)
    widget.queue_selected()
    widget.queue_selected()
    assert [item["candidate"]["id"] for item in widget.queue_items] == ["1", "3"]
    assert artist.child(0).child(0).text(1) == "2:03"
    assert artist.child(0).child(0).text(2) == "Yes"


def test_retry_resets_selected_queue_item(window):
    widget, _ = window
    widget.show_candidates([candidate()])
    widget.results.topLevelItem(0).setSelected(True)
    widget.queue_selected()
    widget.queue_items[0]["status"] = "Failed"
    widget.queue_table.selectRow(0)
    widget.retry_selected()
    assert widget.queue_items[0]["status"] == "Pending"
    assert widget.config_widgets[("deezer", "quality")].toolTip()


def test_replace_queue_match_updates_identity_and_status(window):
    widget, _ = window
    widget.show_candidates([candidate()])
    widget.results.topLevelItem(0).setSelected(True)
    widget.queue_selected()
    widget.queue_items[0]["status"] = "Failed"
    widget.replace_queue_candidate(0, candidate("7", album="Rematch"))
    assert widget.queue_items[0]["candidate"]["id"] == "7"
    assert widget.queue_items[0]["status"] == "Pending"
    assert "Rematch" in widget.queue_table.item(0, 0).text()


def test_gui_config_picker_and_worker_share_queue_options(window, monkeypatch):
    from src.gui import Worker
    from unittest.mock import AsyncMock
    import asyncio
    from src.workflow import DownloadOutcome

    widget, _ = window
    monkeypatch.setattr(
        "src.gui.QFileDialog.getOpenFileName", lambda *args: ("/custom/engine.toml", "")
    )
    widget.choose_engine_config()
    assert widget.engine_config_path == "/custom/engine.toml"
    queue = AsyncMock(return_value=[DownloadOutcome("query", "skipped", "Duplicate")])
    monkeypatch.setattr("src.gui.run_queue", queue)
    worker = Worker(
        "download",
        "query",
        candidate=candidate(),
        engine_config_path=widget.engine_config_path,
        retries=2,
    )
    assert asyncio.run(worker.execute()) is True
    assert queue.call_args.kwargs["config_path"] == "/custom/engine.toml"
    assert queue.call_args.kwargs["retries"] == 2


def test_gui_batch_keeps_all_outcomes(window):
    widget, _ = window
    widget.show_candidates([candidate()])
    widget.results.topLevelItem(0).setSelected(True)
    widget.queue_selected()
    widget.active_row = 0
    widget.record_outcome({"status": "failed", "query": "first"})
    widget.record_outcome({"status": "downloaded", "query": "second"})
    assert widget.queue_items[0]["status"] == "failed"
    assert len(widget.queue_items[0]["outcomes"]) == 2


def test_cancelled_batch_overrides_earlier_success(window):
    widget, _ = window
    widget.show_candidates([candidate()])
    widget.results.topLevelItem(0).setSelected(True)
    widget.queue_selected()
    widget.active_row = 0
    widget.record_outcome({"status": "downloaded", "query": "first"})
    widget.worker_completed(False, "Cancelled")
    assert widget.queue_items[0]["status"] == "cancelled"
    assert len(widget.queue_items[0]["outcomes"]) == 1


def test_queue_does_not_reassign_row_while_worker_runs(window):
    from unittest.mock import MagicMock

    widget, _ = window
    widget.show_candidates([candidate(), candidate("2")])
    widget.results.topLevelItem(0).setSelected(True)
    widget.queue_selected()
    widget.active_row = 0
    widget.queue_items[0]["status"] = "Running"
    widget.worker = MagicMock()
    widget.worker.isRunning.return_value = True
    widget.next_queued()
    assert widget.active_row == 0
    assert widget.queue_items[1]["status"] == "Pending"
    widget.worker.isRunning.return_value = False


def test_retry_retains_internal_candidate_without_exporting_it(window):
    widget, _ = window
    widget.show_candidates([candidate()])
    widget.results.topLevelItem(0).setSelected(True)
    widget.queue_selected()
    widget.active_row = 0
    widget.queue_items[0].pop("candidate")
    outcome = {"status": "failed", "query": "query", "candidate": candidate("19")}
    widget.record_outcome(outcome)
    assert widget.queue_items[0]["candidate"]["id"] == "19"
    assert "candidate" not in widget.queue_items[0]["outcome"]


def test_gui_soundcloud_search_queue_and_batch_retry(window, monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock
    from src.gui import Worker
    from src.soundcloud import build_soundcloud_track_entry
    from src.workflow import DownloadOutcome

    widget, _ = window
    sc_entry = build_soundcloud_track_entry(
        {
            "id": 1,
            "title": "SC Track",
            "user": {"username": "SC Artist"},
            "duration": 30_000,
            "full_duration": 185_000,
            "publisher_metadata": {"album_title": "SC EP", "explicit": True},
        }
    )
    assert sc_entry["album"] == "SC EP"
    assert sc_entry["duration"] == 185
    assert sc_entry["explicit"] is True

    emitted = []
    monkeypatch.setattr(
        "src.gui.get_soundcloud_tracks_Async",
        AsyncMock(return_value=([sc_entry], {"is_playlist": False, "name": None})),
    )
    search_worker = Worker(
        "search",
        "https://soundcloud.com/sc-artist/sc-track",
        engine_config_path="/custom/engine.toml",
    )
    search_worker.candidates.connect(emitted.append)
    assert asyncio.run(search_worker.execute()) is True
    assert emitted == [[sc_entry]]

    # Same numeric id as Deezer candidate("1") should not collide in the queue.
    widget.show_candidates([candidate("1"), sc_entry])
    for i in range(widget.results.topLevelItemCount()):
        widget.results.topLevelItem(i).setSelected(True)
    widget.queue_selected()
    assert len(widget.queue_items) == 2

    # Batch SoundCloud row retains retry_batch rather than collapsing to one candidate.
    sc_url = "https://soundcloud.com/sc-artist/sets/mix"
    widget.queue_items.append({"query": sc_url, "status": "Running"})
    row = widget.queue_table.rowCount()
    widget.queue_table.insertRow(row)
    from PyQt6.QtWidgets import QTableWidgetItem

    widget.queue_table.setItem(row, 0, QTableWidgetItem(sc_url))
    widget.queue_table.setItem(row, 1, QTableWidgetItem("Running"))
    widget.active_row = row
    widget.record_outcome(
        {"status": "failed", "query": "SC Artist SC Track", "candidate": sc_entry}
    )
    assert "candidate" not in widget.queue_items[row]
    assert len(widget.queue_items[row]["retry_items"]) == 1

    # Batch download forwards engine_config_path to expand_input.
    expand_mock = AsyncMock(
        return_value=[{"query": "SC Artist SC Track", "candidate": sc_entry}]
    )
    queue_mock = AsyncMock(
        return_value=[DownloadOutcome("SC Artist SC Track", "downloaded", "ok")]
    )
    monkeypatch.setattr("src.workflow.expand_input", expand_mock)
    monkeypatch.setattr("src.gui.run_queue", queue_mock)
    dl_worker = Worker("download", sc_url, engine_config_path="/custom/engine.toml")
    assert asyncio.run(dl_worker.execute()) is True
    assert expand_mock.call_args.kwargs["config_path"] == "/custom/engine.toml"


def test_gui_studio_layout_tokens_columns_and_collapsible_sections(window):
    from PyQt6.QtWidgets import QHeaderView
    from src.gui import APP_STYLESHEET, TOKENS

    widget, _ = window
    assert TOKENS["bg_surface_alt"] in APP_STYLESHEET
    assert "alternate-background-color" in APP_STYLESHEET
    assert (
        widget.results.header().sectionResizeMode(0) == QHeaderView.ResizeMode.Stretch
    )
    assert (
        widget.queue_table.horizontalHeader().sectionResizeMode(0)
        == QHeaderView.ResizeMode.Stretch
    )

    # Secondary streamrip sections start collapsed but stay bound in config_widgets.
    assert widget.other_sections_toggle is not None
    assert widget.other_sections_container is not None
    assert widget.other_sections_container.isHidden() is True
    assert ("metadata", "exclude") in widget.config_widgets
    widget.other_sections_toggle.setChecked(True)
    assert widget.other_sections_container.isHidden() is False

    # Queue summary tracks status transitions.
    assert widget.queue_summary.text() == "0 queued items"
    widget.show_candidates([candidate("1"), candidate("2")])
    widget.results.topLevelItem(0).setSelected(True)
    widget.queue_selected()
    assert "2 queued items" in widget.queue_summary.text()
    assert "2 pending" in widget.queue_summary.text()
    widget.active_row = 0
    widget.record_outcome({"status": "downloaded", "query": "first"})
    assert "1 downloaded" in widget.queue_summary.text()
    assert "1 pending" in widget.queue_summary.text()


def test_gui_studio_graphite_state_machine_queue_ops_and_reload(window):
    from src.gui import QualityComboBox

    widget, path = window

    # Idle / empty states keep destructive & selection-dependent controls disabled.
    assert widget.results_stack.currentIndex() == 0
    assert widget.queue_stack.currentIndex() == 0
    assert widget.cancel_button.isEnabled() is False
    assert widget.queue_button.isEnabled() is False
    assert widget.start_button.isEnabled() is False
    assert widget.stop_button.isEnabled() is False
    assert widget.remove_button.isEnabled() is False
    assert widget.clear_finished_button.isEnabled() is False
    assert widget.export_button.isEnabled() is False
    assert widget.show_log.isChecked() is False
    assert widget.log_drawer.isHidden() is True

    # Deezer quality uses QualityComboBox and preserves unexpected values.
    q_widget = widget.config_widgets[("deezer", "quality")]
    assert isinstance(q_widget, QualityComboBox)
    assert q_widget.value() == 1
    q_widget.setValue(9)
    assert q_widget.value() == 9
    q_widget.setValue(2)
    assert q_widget.value() == 2

    # Results reveal tree; Queue supports Remove and Clear finished cleanly.
    widget.show_candidates([candidate("1"), candidate("2"), candidate("3")])
    assert widget.results_stack.currentIndex() == 1
    widget.results.topLevelItem(0).setSelected(True)
    assert widget.queue_button.isEnabled() is True
    widget.queue_selected()
    assert widget.queue_stack.currentIndex() == 1
    assert widget.start_button.isEnabled() is True

    # Mark row 0 downloaded and row 1 skipped, verify progress states & Clear finished.
    widget.active_row = 0
    widget.record_outcome({"status": "downloaded", "query": "first"})
    widget.worker_completed(True, "ok")
    assert widget.queue_table.cellWidget(0, 2).property("state") == "done"

    widget.active_row = 1
    widget.record_outcome({"status": "skipped", "query": "second"})
    widget.worker_completed(True, "ok")
    assert widget.queue_table.cellWidget(1, 2).property("state") == "skipped"

    assert widget.clear_finished_button.isEnabled() is True
    widget.clear_finished()
    assert len(widget.queue_items) == 1
    assert widget.queue_items[0]["candidate"]["id"] == "3"

    widget.queue_table.selectRow(0)
    assert widget.remove_button.isEnabled() is True
    widget.remove_selected()
    assert len(widget.queue_items) == 0
    assert widget.queue_stack.currentIndex() == 0

    # In-place reload refreshes fields without adding duplicate tabs.
    assert widget.tabs.count() == 3
    widget.reload_config_fields()
    assert widget.tabs.count() == 3
    assert ("deezer", "quality") in widget.config_widgets
