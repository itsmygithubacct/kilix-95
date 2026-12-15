"""Presence, removal, model policy and desktop/menu activation share one inventory."""
from pathlib import Path
from types import SimpleNamespace as NS
import tempfile
from unittest.mock import patch

import harness as H
import applications as A
import xdgapps


def model(key, provider="kilix-bonsai"):
    return NS(asset_id=key, provider=provider)


def interfaces_require_models_and_respect_declines():
    assets = [(model("bonsai-image-4b-ternary-gemlite"), Path("/models/image")),
              (model("bonsai-8b"), Path("/models/chat")),
              (model("faster-whisper-small-en", "kilix-voice"), Path("/models/whisper"))]
    with patch.object(A, "executable", side_effect=lambda name, *a, **kw: "/bin/" + name):
        empty, _ = A.model_records([], {}, local_models={})
        assert [r["id"] for r in empty] == ["model-store"]
        rows, _ = A.model_records(assets, {}, local_models={"sample:1b": {}})
        by_id = {r["id"]: r for r in rows}
        assert {"bonsai-image", "bonsai-enlarge", "llm-chat", "avatar", "whisper"} <= by_id.keys()
        assert by_id["bonsai-enlarge"]["argv"] == ("/bin/kilix-bonsai-enlarge",)
        assert by_id["bonsai-enlarge"]["label"] == "Bonsai Image Enlarge"
        assert by_id["bonsai-enlarge"]["icon"] == "doc_image"
        assert by_id["whisper"]["argv"][-1] == "--audio"
        assert by_id["avatar"]["argv"][-2:] == ("--model", "sample:1b")
        rows, _ = A.model_records(assets, {"image": {"answer": "no"},
                                           "system-local-llm": {"answer": "no"}},
                                 local_models={"sample:1b": {}})
        assert not {"bonsai-image", "bonsai-enlarge", "avatar"} & {r["id"] for r in rows}
    with patch.object(A, "executable", return_value=None):
        assert not A.model_records(assets, {}, local_models={"sample:1b": {}})[0]
    # An older kilix-bonsai without the enlarge command keeps the image row only.
    with patch.object(A, "executable", side_effect=lambda name, *a, **kw:
                      None if name == "kilix-bonsai-enlarge" else "/bin/" + name):
        ids = {r["id"] for r in A.model_records(assets, {}, local_models={})[0]}
        assert "bonsai-image" in ids and "bonsai-enlarge" not in ids
    # Without image weights there is nothing to enlarge with.
    with patch.object(A, "executable", side_effect=lambda name, *a, **kw: "/bin/" + name):
        ids = {r["id"] for r in A.model_records(assets[1:], {}, local_models={})[0]}
        assert "bonsai-enlarge" not in ids


def no_loop_gguf_adds_kilix_llm_chat_and_avatar_beside_existing_rows():
    assert A.model_wizard.group(dict(id=A.NO_LOOP_MODEL, provider="kilix-llm")) == "chat", \
        "this Kilix host does not file kilix-llm assets under the chat page"
    no_loop = (model("qwen-0.8b-no-loop-02", "kilix-llm"), Path("/models/no loop"))
    weights = "/models/no loop/qwen-0.8b-no-loop-02.gguf"
    seen = []

    def installed(name, *args, **kwargs):
        seen.append((name, *args))
        return "/bin/" + name
    with patch.object(A, "executable", side_effect=installed):
        rows, _ = A.model_records([no_loop], {}, local_models={})
        by_id = {r["id"]: r for r in rows}
        # The GGUF alone opens no Bonsai chat.
        assert set(by_id) == {"model-store", "llm-chat-no-loop", "avatar-no-loop"}
        assert ("kilix-llm", "KILIX_LLM_PREFIX") in seen
        assert "kilix-bonsai-chat" not in {name for name, *_ in seen}
        chat, avatar = by_id["llm-chat-no-loop"], by_id["avatar-no-loop"]
        assert (chat["label"], chat["icon"]) == ("LLM Chat (no-loop)", "chat")
        assert chat["argv"] == ("/bin/kilix-llm", "chat", "--model-id", "qwen-0.8b-no-loop-02",
                                "--model", weights, "--gpu-layers", "0")
        # Thinking mode stays off: the 0.8B does worse with it (kilix-llm warns on --think).
        assert "--think" not in chat["argv"] and "--think" not in avatar["argv"]
        assert (avatar["label"], avatar["icon"]) == ("Kilix Avatar (no-loop)", "avatar")
        assert avatar["argv"] == ("/bin/kilix-avatar", "--chat", "--model", "qwen-0.8b-no-loop-02",
                                  "--model-file", weights)
        # Bonsai, Ollama and the no-loop rows coexist with distinct ids and labels.
        rows, _ = A.model_records([(model("bonsai-8b"), Path("/models/chat")), no_loop], {},
                                  local_models={"sample:1b": {}})
        by_id = {r["id"]: r for r in rows}
        assert by_id["llm-chat"]["argv"] == ("/bin/kilix-bonsai-chat",)
        assert by_id["avatar"]["argv"] == ("/bin/kilix-avatar", "--chat", "--model", "sample:1b")
        assert {"llm-chat-no-loop", "avatar-no-loop"} <= by_id.keys()
        for item in (chat, avatar):
            assert by_id[item["id"]]["label"] == item["label"]
            assert "qwen" not in item["label"].casefold()
        assert len({r["id"] for r in rows}) == len({r["label"].casefold() for r in rows}) == len(rows)
        # An Ollama chat asset still offers Bonsai's chat, as before.
        rows, _ = A.model_records([(model("qwen3.5-4b", "kilix-ollama"), Path("/models/q"))], {},
                                  local_models={})
        assert [r["id"] for r in rows] == ["model-store", "llm-chat"]
        rows, _ = A.model_records([no_loop], {"chat": {"answer": "no"}}, local_models={})
        assert [r["id"] for r in rows] == ["model-store"]
    with patch.object(A, "executable",
                      side_effect=lambda name, *a, **kw: None if name == "kilix-avatar" else "/bin/" + name):
        ids = {r["id"] for r in A.model_records([no_loop], {}, local_models={})[0]}
        assert "llm-chat-no-loop" in ids and "avatar-no-loop" not in ids
    with patch.object(A, "executable",
                      side_effect=lambda name, *a, **kw: None if name == "kilix-llm" else "/bin/" + name):
        ids = {r["id"] for r in A.model_records([no_loop], {}, local_models={})[0]}
        assert not {"llm-chat-no-loop", "avatar-no-loop", "llm-chat"} & ids


def partial_and_removed_files_are_not_models():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        spec = NS(files=[NS(path="weights.bin", bytes=4)])
        installer = NS(asset_destination=lambda _: root)
        assert not A.asset_present(spec, installer)
        (root / "weights.bin").write_bytes(b"123")
        assert not A.asset_present(spec, installer)
        (root / "weights.bin").write_bytes(b"1234")
        assert A.asset_present(spec, installer)
        (root / "weights.bin").unlink()
        assert not A.asset_present(spec, installer)


def desktop_and_menu_launch_same_app_and_refresh_removes_it():
    desk = H.make_desk()
    row = A.command_record("test-chat", "Sample Chat", "chat", ["/bin/true"])
    desk.shell.installed_applications = [row]
    desk.shell.refresh()
    item = next(i for i in desk.shell.grid.items if i["label"] == "Sample Chat")
    seen = []
    desk.shell._tab = lambda argv, label: seen.append((argv, label))
    desk.shell._activate(item)
    desk.shell.installed_application_menu_items()[0].action()
    assert seen == [(["/bin/true"], "Sample Chat")] * 2
    desk.shell.installed_applications = []
    desk.shell.refresh()
    assert not any(i["label"] == "Sample Chat" for i in desk.shell.grid.items)
    assert not desk.shell.installed_application_menu_items()


def installed_desktop_entry_is_discovered_on_desktop():
    desk = H.make_desk()
    entry = dict(id="sample.desktop", name="Sample Installed App", exec="/bin/true",
                 categories=["Office"], terminal=False, path="/apps/sample.desktop")
    with patch.object(xdgapps, "scan", return_value=[entry]):
        desk.shell.refresh()
    item = next(i for i in desk.shell.grid.items if i["label"] == entry["name"])
    with patch.object(xdgapps, "launch") as launch:
        desk.shell._activate(item)
        launch.assert_called_once_with(desk.shell, entry)

def empty_inventory_does_not_install_models_or_programs():
    with patch("system_llm.installed", return_value={}), \
            patch.object(A, "executable", return_value=None), \
            patch.object(A.content.Installer, "ensure") as install:
        assert A.inventory() == []
    install.assert_not_called()


interfaces_require_models_and_respect_declines()
no_loop_gguf_adds_kilix_llm_chat_and_avatar_beside_existing_rows()
partial_and_removed_files_are_not_models()
desktop_and_menu_launch_same_app_and_refresh_removes_it()
installed_desktop_entry_is_discovered_on_desktop()
empty_inventory_does_not_install_models_or_programs()
print("ok")
