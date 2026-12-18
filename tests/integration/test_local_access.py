import sys
from unittest.mock import Mock

import pytest

import run
from config import configuration


@pytest.mark.parametrize("mode,port", [("demo", 5000), ("test", 5001)])
def test_local_listener(monkeypatch, mode, port):
    app = Mock(config=configuration(mode))
    monkeypatch.setattr(sys, "argv", ["run.py", "--mode", mode])
    monkeypatch.setattr(run, "create_app", Mock(return_value=app))
    monkeypatch.setattr(run, "Thread", Mock())
    run.main()
    run.create_app.assert_called_once_with(mode)
    app.run.assert_called_once_with(host="127.0.0.1", port=port, debug=False,
                                    use_reloader=False, threaded=True)


@pytest.mark.parametrize("mode", ["demo", "test"])
@pytest.mark.parametrize("address", ["0.0.0.0", "192.168.1.100"])
def test_external_binding_rejected(mode, address):
    with pytest.raises(ValueError, match="监听地址"):
        configuration(mode, {"HOST": address})
