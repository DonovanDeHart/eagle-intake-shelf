"""Single-instance guard lock behavior."""
import os


def test_lock_file_guard_rejects_second_active_instance(tmp_path):
    from eagle_intake_shelf.single_instance import LockFileGuard

    lock_path = tmp_path / "shelf.lock"
    first = LockFileGuard(lock_path)
    second = LockFileGuard(lock_path)

    assert first.acquire() is True
    assert second.acquire() is False

    first.release()
    assert second.acquire() is True
    second.release()


def test_lock_file_guard_recovers_stale_lock(tmp_path):
    from eagle_intake_shelf.single_instance import LockFileGuard

    lock_path = tmp_path / "shelf.lock"
    lock_path.write_text("99999999", encoding="utf-8")

    guard = LockFileGuard(lock_path, process_exists=lambda pid: False)

    assert guard.acquire() is True
    assert lock_path.read_text(encoding="utf-8") == str(os.getpid())
    guard.release()


def test_lock_file_guard_keeps_other_process_lock(tmp_path):
    from eagle_intake_shelf.single_instance import LockFileGuard

    lock_path = tmp_path / "shelf.lock"
    lock_path.write_text("12345", encoding="utf-8")

    guard = LockFileGuard(lock_path, process_exists=lambda pid: True)

    assert guard.acquire() is False
    assert lock_path.read_text(encoding="utf-8") == "12345"
