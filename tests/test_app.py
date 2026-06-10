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


def test_preview_production_approval_flag_routes_before_normal_startup(monkeypatch):
    from eagle_intake_shelf import app as shelf_app
    from eagle_intake_shelf import approval_preview

    events = []

    class GuardMustNotRun:
        def acquire(self):
            raise AssertionError("SingleInstanceGuard must not run for preview mode")

    def config_must_not_load(*args, **kwargs):
        raise AssertionError("ShelfConfig.load must not run for preview mode")

    def main_window_must_not_construct(*args, **kwargs):
        raise AssertionError("MainWindow must not be constructed for preview mode")

    def live_flag_must_not_parse(*args, **kwargs):
        raise AssertionError("--live-session parsing must not run for preview mode")

    def preview_runner(argv):
        events.append(tuple(argv))
        return 7

    monkeypatch.setattr(shelf_app.sys, "argv", ["shelf", "--preview-production-approval", "--live-session"])
    monkeypatch.setattr(shelf_app, "SingleInstanceGuard", GuardMustNotRun)
    monkeypatch.setattr(shelf_app.ShelfConfig, "load", config_must_not_load)
    monkeypatch.setattr(shelf_app, "MainWindow", main_window_must_not_construct)
    monkeypatch.setattr(shelf_app, "parse_live_session_flag", live_flag_must_not_parse)
    monkeypatch.setattr(approval_preview, "run_preview", preview_runner)

    assert shelf_app.run() == 7
    assert events == [("shelf", "--preview-production-approval", "--live-session")]
