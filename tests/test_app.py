def test_second_live_session_launch_logs_flag_was_not_applied(monkeypatch, caplog):
    from eagle_intake_shelf import app as shelf_app

    class BlockingGuard:
        def acquire(self):
            return False

        def release(self):
            raise AssertionError("blocked guard should not release")

    def fail_qapplication(*args, **kwargs):
        raise AssertionError("Qt app should not start for blocked second instance")

    monkeypatch.setattr(shelf_app, "SingleInstanceGuard", BlockingGuard)
    monkeypatch.setattr(shelf_app, "QApplication", fail_qapplication)
    monkeypatch.setattr(shelf_app.sys, "argv", ["shelf", "--live-session"])

    assert shelf_app.run() == 0
    assert "--live-session was not applied" in caplog.text


def test_second_normal_launch_keeps_generic_single_instance_log(monkeypatch, caplog):
    from eagle_intake_shelf import app as shelf_app

    class BlockingGuard:
        def acquire(self):
            return False

        def release(self):
            raise AssertionError("blocked guard should not release")

    monkeypatch.setattr(shelf_app, "SingleInstanceGuard", BlockingGuard)
    monkeypatch.setattr(shelf_app.sys, "argv", ["shelf"])

    assert shelf_app.run() == 0
    assert "Another Eagle Intake Shelf instance is already running; exiting." in caplog.text
    assert "--live-session was not applied" not in caplog.text
