"""Power requests use the existing modal and require explicit confirmation."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from harness import make_desk


with TemporaryDirectory(prefix="pleb-power-") as tmp:
    with patch.dict(os.environ, {"PLEB_POWER_BUTTON_RUNTIME": tmp}):
        desk = make_desk()
    shell = desk.shell
    path = Path(tmp, "request.json")
    request = {
        "schema": "pleb.power-button-session/v1",
        "action": "kilix95.shutdown_dialog",
        "show_dialog": True,
        "allow_save": True,
        "poweroff": False,
        "suspend": False,
    }

    with patch.object(shell, "_power_off") as power_off:
        path.write_text(json.dumps({**request, "poweroff": True}))
        shell.poll_power_button(0)
        assert desk.wm.modal_top() is None
        assert not path.exists()

        path.write_text(json.dumps(request))
        shell.poll_power_button(0)
        first = desk.wm.modal_top()
        assert first is not None and "Shut Down" in first.title
        assert not path.exists()

        path.write_text(json.dumps(request))
        shell.poll_power_button(0)
        assert desk.wm.modal_top() is first

        first.close()
        shell.poll_power_button(0)
        assert desk.wm.modal_top() is None

        path.write_text(json.dumps(request))
        shell.poll_power_button(0)
        assert desk.wm.modal_top() is not first
        power_off.assert_not_called()
